"""深空数能 AGDC2-171 prediction 非法参数校验兼容性套件（17 用例）。

来源：ones工单/深空数能/AGDC2-171/prediction非法参数校验兼容性复测说明-
kimi-k3.1-20261212.md、供应商截图 kr2a77ej6a.png、官 key 对照 image1.png、
合法 prediction 对照 image_shihui.png，以及产品经理 3.1-3.4 修复口径。
基础请求沿用附录 A.1：POST /v1/chat/completions，messages 为
「1+1等于几？只回答数字。」，max_completion_tokens=64，model 运行时注入。

原始问题、请求体与预期行为全量提取及取舍：
- 3.1 prediction={"type":"file"} 非流式/流式当前均 200；产品经理要求
  均改为 400。S01/S02 同时依据原报告和官 key 截图校验错误文案
  「prediction.type must be 'content'」。
- 3.2 prediction={"type":"blob"}、{"type":123}、123、"abc"、
  {"foo":"bar"} 当前均 200；产品经理要求均改为 400，纳入 S03-S07。
  file 非流式已由 S01 覆盖，不重复增加同请求用例。
- 原报告另记录 prediction=null、foo="bar"、unknownparam={"x":1} 均 200。
  2026-12-14 使用 agdc2_87_keys.json 的 kimi_official 实测官 key
  kimi-k3.1-pro：三者均 HTTP 200、finish=stop 且正常生成，按官方行为
  补充 S12-S14，不再将其推断为非法请求。S12-S14 仅断言 HTTP 200 和
  正文非空，不断言 finish_reason，避免推理长度耗尽 64 token 预算造成
  与参数兼容性无关的失败。
- 3.3 model="kimi-nonexistent" 官 key 实测 HTTP 404，错误信息为
  「Not found the model kimi-nonexistent or Permission denied」，补充 S15；
  后续环境实测同为 404，文案为「Model 'kimi-nonexistent' not found」，
  两种模型不存在文案均兼容。
  缺 messages、stream="yes"、temperature="abc"、max_tokens=-5 按产品经理
  的新文案分别纳入 S08-S11。
- 3.4 合法 prediction={"type":"content","content":TARGET} 与不带
  prediction 的对照，经官 key 实测均 HTTP 200、finish=stop、正常复述，
  均无 accepted/rejected_prediction_tokens；按官方行为补充 S16/S17，
  不硬编码特定 completion_tokens 数值。

报告：全轮次 recorder 记录标题、追溯、期望、断言结果、失败原因及每轮
请求体、响应摘要、HTTP 和耗时；conftest 导出 sksn_agdc2_171_records.json，
并由 base/sksn_agdc2_171_html_report.py 生成专属 HTML+Markdown。默认收集
排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST。
"""

import copy
import json
import time
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_SKSN171_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_PATH = "/v1/chat/completions"
_TARGET = "春眠不觉晓，处处闻啼鸟。夜来风雨声，花落知多少。"

_PREDICTION_CASES = [
    {
        "cid": "S01", "rule": "3.1 非法 prediction",
        "title": "prediction.type=file 非流式应 400",
        "overrides": {"prediction": {"type": "file"}},
        "expected_message": "prediction.type must be 'content'",
        "expect": "HTTP 400，错误信息包含 prediction.type must be 'content'（当前 200 为缺陷）",
    },
    {
        "cid": "S02", "rule": "3.1 非法 prediction",
        "title": "prediction.type=file 流式应 400",
        "overrides": {"prediction": {"type": "file"}, "stream": True},
        "expected_message": "prediction.type must be 'content'",
        "expect": "流式请求同样 HTTP 400，错误信息包含 prediction.type must be 'content'（当前 200 为缺陷）",
    },
    {
        "cid": "S03", "rule": "3.2 非法 prediction 边界",
        "title": "prediction.type=blob 任意非法字符串应 400",
        "overrides": {"prediction": {"type": "blob"}},
        "expected_message": "",
        "expect": "HTTP 400（当前 200 静默忽略为缺陷）",
    },
    {
        "cid": "S04", "rule": "3.2 非法 prediction 边界",
        "title": "prediction.type=123 枚举值类型错误应 400",
        "overrides": {"prediction": {"type": 123}},
        "expected_message": "",
        "expect": "HTTP 400（当前 200 静默忽略为缺陷）",
    },
    {
        "cid": "S05", "rule": "3.2 非法 prediction 边界",
        "title": "prediction=123 整体数字类型错误应 400",
        "overrides": {"prediction": 123},
        "expected_message": "",
        "expect": "HTTP 400（当前 200 静默忽略为缺陷）",
    },
    {
        "cid": "S06", "rule": "3.2 非法 prediction 边界",
        "title": "prediction=abc 整体字符串类型错误应 400",
        "overrides": {"prediction": "abc"},
        "expected_message": "",
        "expect": "HTTP 400（当前 200 静默忽略为缺陷）",
    },
    {
        "cid": "S07", "rule": "3.2 非法 prediction 边界",
        "title": "prediction.foo=bar 结构错误应 400",
        "overrides": {"prediction": {"foo": "bar"}},
        "expected_message": "",
        "expect": "HTTP 400（当前 200 静默忽略为缺陷）",
    },
]

_FIELD_CASES = [
    {
        "cid": "S08", "rule": "3.3 已知字段校验文案",
        "title": "缺 messages 应 400 且使用新文案",
        "omit": ("messages",), "overrides": {},
        "expected_message": "messages must not be empty",
        "expect": "HTTP 400，错误信息包含 messages must not be empty",
    },
    {
        "cid": "S09", "rule": "3.3 已知字段校验文案",
        "title": "stream=yes 字符串应 400 且提示 bool",
        "omit": (), "overrides": {"stream": "yes"},
        "expected_message": "the `stream` field in the request (expected type bool)",
        "expect": "HTTP 400，错误信息包含 stream 字段定位及 expected type bool",
    },
    {
        "cid": "S10", "rule": "3.3 已知字段校验文案",
        "title": "temperature=abc 应 400 且提示 float",
        "omit": (), "overrides": {"temperature": "abc"},
        "expected_message": "the `temperature` field in the request (expected type float)",
        "expect": "HTTP 400，错误信息包含 temperature 字段定位及 expected type float",
    },
    {
        "cid": "S11", "rule": "3.3 已知字段校验文案",
        "title": "max_tokens=-5 应 400 且提示不得为负",
        "omit": (), "overrides": {"max_tokens": -5},
        "expected_message": "must not be negative",
        "expect": "HTTP 400，错误信息包含 must not be negative",
    },
]

_OFFICIAL_ADDITIONAL_CASES = [
    {
        "cid": "S12", "rule": "官方补充验证",
        "title": "prediction=null 按官方行为正常生成",
        "overrides": {"prediction": None}, "expected_status": 200,
        "expect_content_nonempty": True, "expected_message": "",
        "expect": "HTTP 200 且正常生成，不将 null 误判为非法；不断言 finish_reason，避免 token 预算干扰",
    },
    {
        "cid": "S13", "rule": "官方补充验证",
        "title": "未知顶层 foo=bar 按官方行为正常生成",
        "overrides": {"foo": "bar"}, "expected_status": 200,
        "expect_content_nonempty": True, "expected_message": "",
        "expect": "HTTP 200 且正常生成，未知字段静默忽略；不断言 finish_reason，避免 token 预算干扰",
    },
    {
        "cid": "S14", "rule": "官方补充验证",
        "title": "未知顶层 unknownparam 按官方行为正常生成",
        "overrides": {"unknownparam": {"x": 1}}, "expected_status": 200,
        "expect_content_nonempty": True, "expected_message": "",
        "expect": "HTTP 200 且正常生成，未知对象字段静默忽略；不断言 finish_reason，避免 token 预算干扰",
    },
    {
        "cid": "S15", "rule": "官方补充验证",
        "title": "不存在模型应 404 且错误信息兼容官方与实测文案",
        "overrides": {"model": "kimi-nonexistent"}, "expected_status": 404,
        "expected_message_any": (
            "Not found the model kimi-nonexistent or Permission denied",
            "Model 'kimi-nonexistent' not found",
        ),
        "expect": "HTTP 404；错误信息兼容官 key 原文或 Model 'kimi-nonexistent' not found",
    },
    {
        "cid": "S16", "rule": "3.4 合法 prediction 官方行为",
        "title": "合法 prediction 正常复述且无预测计量字段",
        "overrides": {
            "messages": [{"role": "user", "content": f"请逐字复述以下文本，不要添加任何内容：{_TARGET}"}],
            "max_completion_tokens": 600, "reasoning_effort": "none",
            "prediction": {"type": "content", "content": _TARGET},
        },
        "expected_status": 200, "expected_finish": "stop",
        "expected_content_contains": _TARGET, "forbid_prediction_metrics": True,
        "expected_message": "",
        "expect": "官 key 实测 HTTP 200、finish=stop、正常复述，usage 无 accepted/rejected_prediction_tokens",
    },
    {
        "cid": "S17", "rule": "3.4 合法 prediction 官方行为",
        "title": "无 prediction 对照正常复述且无预测计量字段",
        "overrides": {
            "messages": [{"role": "user", "content": f"请逐字复述以下文本，不要添加任何内容：{_TARGET}"}],
            "max_completion_tokens": 600, "reasoning_effort": "none",
        },
        "expected_status": 200, "expected_finish": "stop",
        "expected_content_contains": _TARGET, "forbid_prediction_metrics": True,
        "expected_message": "",
        "expect": "官 key 实测 HTTP 200、finish=stop、正常复述，usage 无 accepted/rejected_prediction_tokens",
    },
]


# ---------------------------------------------------------------- 请求与录制


def _append_round(payload: Dict[str, Any], out: Dict[str, Any],
                  stream: bool) -> None:
    msh_headers = {
        key: value for key, value in (out.get("headers") or {}).items()
        if key.lower().startswith(("msh-", "x-msh-"))
    }
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": "chat",
        "path": _PATH,
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "stream": stream,
            "finish": out.get("finish"),
            "done": out.get("done"),
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "header_count": len(out.get("headers") or {}),
            "msh_headers": msh_headers,
            "error": out.get("error"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _send(api_client: ModelAPIClient, payload: Dict[str, Any],
          stream: bool) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = f"{api_client.api_prefix}/chat/completions"
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [payload],
        {"endpoint": _PATH, "stream": stream, "scene": _CURRENT_SCENE})
    started = time.time()
    try:
        resp = api_client.session.post(
            url, json=payload, headers=headers,
            timeout=api_client.timeout, stream=stream)
        text = resp.text or ""
        status = resp.status_code
        response_headers = dict(resp.headers)
    except requests.RequestException as exc:
        out = {"status": None, "headers": {}, "text": str(exc), "json": None,
               "usage": {}, "content": "", "reasoning": "", "finish": None,
               "done": False, "elapsed": time.time() - started,
               "error": str(exc)}
        _append_round(payload, out, stream)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "done": status == 200 and not stream,
        "elapsed": time.time() - started, "error": None,
    }
    try:
        data = json.loads(text) if text else None
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict):
        out["json"] = data
        out["usage"] = data.get("usage") or {}
        choices = data.get("choices") or []
        if choices:
            message = choices[0].get("message") or {}
            out["content"] = str(message.get("content") or "")
            out["reasoning"] = str(message.get("reasoning_content") or "")
            out["finish"] = choices[0].get("finish_reason")

    if stream and data is None:
        for line in text.splitlines():
            if not line.startswith("data:"):
                continue
            data_text = line[5:].strip()
            if data_text == "[DONE]":
                out["done"] = True
                continue
            try:
                frame = json.loads(data_text)
            except (TypeError, ValueError):
                continue
            if not isinstance(frame, dict):
                continue
            usage = frame.get("usage")
            if isinstance(usage, dict):
                out["usage"].update(usage)
            choices = frame.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            out["content"] += str(delta.get("content") or "")
            out["reasoning"] += str(delta.get("reasoning_content") or "")
            if choices[0].get("finish_reason"):
                out["finish"] = choices[0]["finish_reason"]
    _append_round(payload, out, stream)
    return out


def _error_message(result: Dict[str, Any]) -> str:
    data = result.get("json")
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or error)
        if error:
            return str(error)
        if data.get("message"):
            return str(data["message"])
    return result.get("text") or ""


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _SKSN171_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": "chat", "path": _PATH, "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL", "failures": failures,
        "rounds": rounds, "endpoint": "chat",
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum((item.get("elapsed") or 0) for item in rounds), 3),
    })
    if failures:
        test_logger.info("客户问题整改验证失败（软收集汇总）: 共 %s 项断言未"
                         "过，逐条如下:", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures))


def _prediction_metric_paths(value: Any, prefix: str = "usage") -> List[str]:
    """递归查找 accepted/rejected_prediction_tokens 的完整字段路径。"""
    found: List[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            path = f"{prefix}.{key}"
            if key in ("accepted_prediction_tokens", "rejected_prediction_tokens"):
                found.append(path)
            found.extend(_prediction_metric_paths(item, path))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found.extend(_prediction_metric_paths(item, f"{prefix}[{index}]"))
    return found


def _run_case(api_client: ModelAPIClient, test_logger,
              case: Dict[str, Any]) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"{case['cid']} {case['title']}"
    _CURRENT_LOGGER = test_logger
    payload: Dict[str, Any] = {
        "model": api_client.model_name,
        "messages": [{"role": "user", "content": "1+1等于几？只回答数字。"}],
        "max_completion_tokens": 64,
    }
    for key in case.get("omit") or ():
        payload.pop(key, None)
    payload.update(copy.deepcopy(case.get("overrides") or {}))
    stream = payload.get("stream") is True
    result = _send(api_client, payload, stream)
    failures: List[str] = []
    expected_status = case.get("expected_status", 400)
    if result["status"] != expected_status:
        failures.append(
            f"[{case['cid']}] HTTP {result['status']}（应 {expected_status}），"
            f"响应截400={result['text'][:400]!r}")
    expected_message = case.get("expected_message") or ""
    if expected_message:
        actual_message = _error_message(result)
        if expected_message not in actual_message:
            failures.append(
                f"[{case['cid']}] 错误信息未含 {expected_message!r}，"
                f"实际={actual_message[:400]!r}")
    expected_message_any = case.get("expected_message_any") or ()
    if expected_message_any:
        actual_message = _error_message(result)
        if not any(message in actual_message for message in expected_message_any):
            failures.append(
                f"[{case['cid']}] 错误信息未含任一兼容文案 {expected_message_any!r}，"
                f"实际={actual_message[:400]!r}")
    if result["status"] == expected_status:
        expected_finish = case.get("expected_finish") or ""
        if expected_finish and result.get("finish") != expected_finish:
            failures.append(f"[{case['cid']}] finish={result.get('finish')!r}"
                            f"（应 {expected_finish!r}）")
        if case.get("expect_content_nonempty") and not result["content"].strip():
            failures.append(f"[{case['cid']}] 正常生成场景的正文为空")
        expected_content = case.get("expected_content_contains") or ""
        if expected_content and expected_content not in result["content"]:
            failures.append(f"[{case['cid']}] 正文未包含预期复述文本 {expected_content!r}，"
                            f"实际={result['content'][:300]!r}")
        if case.get("forbid_prediction_metrics"):
            metric_paths = _prediction_metric_paths(result.get("usage") or {})
            if metric_paths:
                failures.append(f"[{case['cid']}] 官 key 无 prediction 计量字段，"
                                f"实际出现={metric_paths}")
    test_logger.info("[%s] HTTP %s，错误信息=%r", case["cid"],
                     result["status"], _error_message(result)[:300])
    _finish(case, failures, test_logger)


# ---------------------------------------------------------------- 用例入口


@pytest.mark.sksn_agdc2_171
class TestSksnAGDC2_171:
    """AGDC2-171：11 个整改场景 + 6 个官 key 实测补充场景。"""

    @pytest.mark.parametrize("case", _PREDICTION_CASES,
                             ids=lambda item: item["cid"])
    def test_invalid_prediction_official_400(self, case, api_client,
                                             test_logger):
        """3.1/3.2：非法 prediction 必须与官 key 一样返回 400。"""
        _run_case(api_client, test_logger, case)

    @pytest.mark.parametrize("case", _FIELD_CASES,
                             ids=lambda item: item["cid"])
    def test_known_field_error_message(self, case, api_client, test_logger):
        """3.3：已知字段保持 400，并按产品经理口径校验新文案。"""
        _run_case(api_client, test_logger, case)

    @pytest.mark.parametrize("case", _OFFICIAL_ADDITIONAL_CASES,
                             ids=lambda item: item["cid"])
    def test_additional_official_behavior(self, case, api_client, test_logger):
        """补充：按 2026-12-14 官 key 实测行为校验，不依赖推测。"""
        _run_case(api_client, test_logger, case)
