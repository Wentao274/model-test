"""磐桓工单 AGDC2-143 官号行为一致性核验套件（7 用例）。

来源：WARN复测与双网关对比报告_20261203.md 与产品经理 9 组官 key
截图反馈。原始报告的 EsenCloud 结论不直接作为契约，按产品经理最新
官号实测口径执行：
- FUNC-012 未实现端点矩阵（image3/image4 智普官方口径）：/v1/embeddings
  参数错误 400/空 body 200，embeddings 与 chat/completions 无版本段错误基址
  均 405；moderations 400、images/generation 500、audio/transcriptions 400、
  fine_tuning/jobs 404、不存在路径 404、models/{model}/xxx 200；两个
  count_tokens 别名均 404；
- BILL-010 同一用例对比两个输出预算字段：max_completion_tokens=8 按官 key
  不限制生成，要求 stop、completion_tokens>8 且正文非空；max_tokens=8 才限制
  正文+思考总量，要求 length 且 completion_tokens=8；
- FUNC-046 logprobs 官号 200 静默不处理（与客户原期望不同，但仍按
  官号对齐）；
- FUNC-052 官号三轮均 high 思考量 > low，内部同构三轮复现；
- FUNC-067 约 115 万汉字超窗口输入应 1s 内 400，error.code=1261、
  message=Prompt 超长。

明确不纳入（产品经理「当前 case 不修改」）：FUNC-040
temperature 越界、top_p 越界、非流式 stop 丢正文、seed+temp0 幂等、
FUNC-065 双 token 字段优先级；原报告其余 WARN 未获新增口径，不扩展。
路径映射只取协议等价关系：OpenAI 走 api_prefix（默认 /v1），Anthropic
走 base_url/anthropic，不硬编码官号 /api/paas/v4；/embeddings 与
/chat/completions 不带版本段用于复现截图中的错误基址 405，正常
/v1/chat/completions 仍按可用端点执行，不混入该负例。

报告与 Jenkins 逻辑参考 weiy_agdc2_141：全轮次录制 _PANH_RECORDER，
conftest 会话末导出 panh_records.json 并调用
base/panh_agdc2_143_html_report.py 生成 HTML+MD；仅 marker 执行
（panh_agdc2_143，不进 SPECIFIC_TEST；默认收集排除，显式点名执行）。
"""

import json
import time
from typing import Any, Dict, List, Optional

import pytest

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_PANH_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE: str = ""


# ---------------------------------------------------------------- 引擎


def _full_url(api_client: ModelAPIClient, path: str,
              anthropic: bool = False, unversioned: bool = False) -> str:
    if anthropic:
        return f"{api_client.base_url}/{path.lstrip('/')}"
    if unversioned:
        return f"{api_client.base_url}/{path.lstrip('/')}"
    if path == "embeddings":
        # 截图中的错误基址：故意不带 /v1 版本段，与正确路由区分。
        return f"{api_client.base_url}/embeddings"
    if path.startswith("v1/"):
        # 已含版本段的显式路径不再重复拼接 api_prefix。
        return f"{api_client.base_url}/{path}"
    return f"{api_client.api_prefix}/{path.lstrip('/')}"


def _append_round(path: str, payload: Any, out: Dict[str, Any]) -> None:
    msh_headers = {
        k: v for k, v in (out.get("headers") or {}).items()
        if k.lower().startswith(("msh-", "x-msh-"))
    }
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": "anthropic" if "anthropic/" in path else "chat",
        "path": "/" + path.lstrip("/"),
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "finish": out.get("finish"),
            "done": out.get("status") is not None,
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "header_count": len(out.get("headers") or {}),
            "msh_headers": msh_headers,
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _request(api_client: ModelAPIClient, path: str,
             payload: Any = None, raw: Optional[str] = None,
             content_type: str = "application/json", method: str = "POST",
              timeout: int = 60, anthropic: bool = False,
              log_full: bool = True, unversioned: bool = False) -> Dict[str, Any]:
    """直发协议等价路径，支持原始 body、自定义 Content-Type 与 GET。"""
    headers = {"Content-Type": content_type}
    if anthropic:
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = _full_url(api_client, path, anthropic=anthropic,
                    unversioned=unversioned)
    if log_full and isinstance(payload, dict):
        TestLogger.log_request(
            _CURRENT_LOGGER,
            payload.get("messages") or [payload],
            {"endpoint": "/" + path.lstrip("/"), "scene": _CURRENT_SCENE})
    else:
        _CURRENT_LOGGER.info(f"[{_CURRENT_SCENE}] {method} {url}，"
                             f"body类型={type(payload).__name__}")
    started = time.time()
    try:
        if method == "GET":
            resp = api_client.session.get(url, headers=headers,
                                          timeout=timeout)
        elif raw is not None:
            resp = api_client.session.post(url, data=raw, headers=headers,
                                           timeout=timeout)
        else:
            resp = api_client.session.post(url, json=payload,
                                           headers=headers, timeout=timeout)
    except Exception as exc:  # 网络/超时统一留证，由场景判据汇总
        elapsed = time.time() - started
        out = {"status": None, "headers": {}, "text": str(exc), "usage": {},
               "content": "", "reasoning": "", "finish": None,
               "elapsed": elapsed, "json": None, "error": str(exc)}
        _append_round(path, payload if raw is None else raw, out)
        return out
    elapsed = time.time() - started
    text = resp.text
    try:
        data = resp.json()
    except ValueError:
        data = None
    out: Dict[str, Any] = {
        "status": resp.status_code, "headers": dict(resp.headers),
        "text": text, "usage": (data or {}).get("usage") or {},
        "content": "", "reasoning": "", "finish": None, "elapsed": elapsed,
        "json": data, "error": None,
    }
    if isinstance(data, dict):
        choices = data.get("choices") or []
        if choices:
            message = choices[0].get("message") or {}
            out["content"] = str(message.get("content") or "")
            out["reasoning"] = str(message.get("reasoning_content") or "")
            out["finish"] = choices[0].get("finish_reason")
        else:
            blocks = data.get("content") or []
            if isinstance(blocks, list):
                for block in blocks:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "text":
                        out["content"] += str(block.get("text") or "")
                    elif block.get("type") == "thinking":
                        out["reasoning"] += str(block.get("thinking") or "")
            out["finish"] = data.get("stop_reason")
    _append_round(path, payload if raw is None else raw, out)
    return out


def _finish(cid: str, rule: str, title: str, protocol: str, path: str,
            expect: str, failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _PANH_RECORDER.append({
        "cid": cid,
        "rule": rule,
        "title": title,
        "protocol": protocol,
        "path": path,
        "expect": expect,
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "rounds": rounds,
        "endpoint": last.get("endpoint"),
        "req_body": last.get("req_body"),
        "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum((x.get("elapsed") or 0) for x in rounds), 3),
    })
    if failures:
        test_logger.info("客户问题整改验证失败（软收集汇总）: 共 %s 项断言未"
                         "过，逐条如下:", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{cid}] {title} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures))


def _expect_status(failures: List[str], tag: str, result: Dict[str, Any],
                   expected: int) -> None:
    if result.get("error"):
        failures.append(f"[{tag}] 请求异常: {result['error']}（应 HTTP "
                        f"{expected}）")
    elif result["status"] != expected:
        failures.append(f"[{tag}] HTTP {result['status']}（官号应 "
                        f"{expected}），响应截400={result['text'][:400]!r}")


def _expect_json_error(failures: List[str], tag: str,
                       result: Dict[str, Any]) -> None:
    if not isinstance(result.get("json"), dict):
        failures.append(f"[{tag}] 响应不是可解析 JSON 错误体: "
                        f"{result['text'][:300]!r}")


def _run_scenario(api_client: ModelAPIClient, test_logger, failures: List[str],
                  tag: str, path: str, expected: int,
                  payload: Any = None, raw: Optional[str] = None,
                  method: str = "POST", anthropic: bool = False,
                  require_json_error: bool = False,
                  unversioned: bool = False) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = tag
    _CURRENT_LOGGER = test_logger
    result = _request(api_client, path, payload=payload, raw=raw,
                      method=method, anthropic=anthropic,
                      unversioned=unversioned)
    test_logger.info(f"[{tag}] HTTP {result['status']}，"
                     f"耗时={result['elapsed']:.3f}s，"
                     f"响应截300={result['text'][:300]!r}")
    _expect_status(failures, tag, result, expected)
    if require_json_error and expected == 404:
        _expect_json_error(failures, tag, result)


# ---------------------------------------------------------------- 套件类


class TestPanhAGDC2_143:
    """磐桓 AGDC2-143 官号行为一致性核验（7 用例）。"""

    @pytest.mark.panh_agdc2_143
    def test_01_func012_embeddings_official_matrix(self, api_client,
                                                   test_logger):
        """P01：embeddings 矩阵及 chat/embeddings 无版本段错误基址 405。"""
        fail: List[str] = []
        base = {"model": api_client.model_name, "input": "hello",
                "max_tokens": 16}
        _run_scenario(api_client, test_logger, fail,
                      "P01 embeddings messages+input", "v1/embeddings", 400,
                      dict(base, messages=[{"role": "user", "content": "hello"}]))
        _run_scenario(api_client, test_logger, fail,
                      "P01 embeddings messages=[]", "v1/embeddings", 400,
                      dict(base, messages=[]))
        _run_scenario(api_client, test_logger, fail,
                      "P01 embeddings 空 body", "v1/embeddings", 200, raw="")
        _run_scenario(api_client, test_logger, fail,
                      "P01 embeddings 无版本段错误基址", "embeddings", 405,
                      payload=base)
        _run_scenario(api_client, test_logger, fail,
                      "P01 chat 无版本段错误基址", "chat/completions", 405,
                      payload={"model": api_client.model_name,
                               "messages": [{"role": "user", "content": "hello"}]},
                      unversioned=True)
        _finish("P01", "FUNC-012 未实现端点矩阵",
                "embeddings 矩阵及 chat/embeddings 无版本段错误基址 405", "chat",
                "/v1/embeddings（错误基址 /embeddings、/chat/completions）",
                "messages+input 400、messages=[] 400、空 body 200、"
                "embeddings/chat 无版本段错误基址均 405",
                fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_02_func012_other_unimplemented_endpoints(self, api_client,
                                                      test_logger):
        """P02：其他未实现端点 400/500/400/404 与模型子路径 200。"""
        fail: List[str] = []
        scenarios = [
            ("moderations", "moderations", 400,
             {"model": api_client.model_name, "input": "hello"}),
            ("images/generation", "images/generation", 500,
             {"model": api_client.model_name, "prompt": "a cat"}),
            ("audio/transcriptions", "audio/transcriptions", 400,
             {"model": api_client.model_name, "file": "x"}),
            ("fine_tuning/jobs", "fine_tuning/jobs", 404,
             {"model": api_client.model_name, "training_file": "file-x"}),
            ("纯不存在路径", "this_endpoint_does_not_exist", 404, None),
        ]
        for name, path, expected, payload in scenarios:
            _run_scenario(api_client, test_logger, fail, f"P02 {name}", path,
                          expected, payload=payload, require_json_error=True)
        _run_scenario(api_client, test_logger, fail,
                      "P02 模型子路径正向对照",
                      f"models/{api_client.model_name}/xxx", 200,
                      method="GET")
        _finish("P02", "FUNC-012 未实现端点矩阵",
                "其他未实现端点状态码与模型子路径对照", "chat", "/v1/*",
                "moderations 400、images 500、audio 400、fine_tuning 404、"
                "不存在路径 404、模型子路径 200", fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_03_func012_count_tokens_aliases(self, api_client, test_logger):
        """P03：两个 count_tokens 别名均应 404 JSON。"""
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": "hello"}]}
        _run_scenario(api_client, test_logger, fail,
                      "P03 Anthropic count_tokens",
                      "anthropic/v1/messages/count_tokens", 404,
                      payload=payload, anthropic=True, require_json_error=True)
        _run_scenario(api_client, test_logger, fail,
                      "P03 OpenAI count_tokens", "messages/count_tokens",
                      404, payload=payload, require_json_error=True)
        _finish("P03", "FUNC-012 未实现端点矩阵",
                "两个 count_tokens 别名均 404", "chat+anthropic",
                "/anthropic/v1/messages/count_tokens、/v1/messages/count_tokens",
                "两个别名均返回 404 且为可解析 JSON 错误体", fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_04_func046_logprobs_silent_ignore(self, api_client, test_logger):
        """P04：logprobs=true 官号 200 静默不处理（缺失或为 null）。"""
        fail: List[str] = []
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "P04 logprobs 静默不处理"
        _CURRENT_LOGGER = test_logger
        payload = {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": "只输出：OK"}],
            "max_tokens": 16, "logprobs": True, "top_logprobs": 1,
            "stream": False,
        }
        result = _request(api_client, "chat/completions", payload)
        test_logger.info(f"[P04] HTTP {result['status']}，"
                         f"响应截400={result['text'][:400]!r}")
        _expect_status(fail, "P04", result, 200)
        if result["status"] == 200:
            choices = (result["json"] or {}).get("choices") or []
            if not choices:
                fail.append("[P04] HTTP 200 但 choices 为空")
            else:
                choice_value = choices[0].get("logprobs")
                message_value = (choices[0].get("message") or {}).get("logprobs")
                if choice_value is not None or message_value is not None:
                    fail.append(f"[P04] logprobs 未按官 key 静默忽略："
                                f"choices[0].logprobs={choice_value!r}，"
                                f"message.logprobs={message_value!r}")
        _finish("P04", "FUNC-046 logprobs 支持情况",
                "logprobs=true 官号 200 静默不处理", "chat",
                "/v1/chat/completions", "HTTP 200 且 logprobs 缺失或为 null",
                fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_05_func052_reasoning_effort_high_gt_low(self, api_client,
                                                      test_logger):
        """P05：同题三轮，每轮 high 思考量均应大于 low。"""
        fail: List[str] = []
        for round_no in range(1, 4):
            values: Dict[str, Any] = {}
            for effort in ("low", "high"):
                tag = f"P05 第{round_no}轮 {effort}"
                global _CURRENT_SCENE, _CURRENT_LOGGER
                _CURRENT_SCENE = tag
                _CURRENT_LOGGER = test_logger
                payload = {
                    "model": api_client.model_name,
                    "messages": [{"role": "user",
                                  "content": "1+1 等于几？请直接给出答案。"}],
                    "reasoning_effort": effort, "max_tokens": 2048,
                    "stream": False,
                }
                result = _request(api_client, "chat/completions", payload)
                _expect_status(fail, tag, result, 200)
                usage = result["usage"]
                details = usage.get("completion_tokens_details") or {}
                rt = details.get("reasoning_tokens")
                values[effort] = rt
                test_logger.info(f"[{tag}] reasoning_tokens={rt!r}")
                if result["status"] == 200 and not isinstance(rt, int):
                    fail.append(f"[{tag}] reasoning_tokens 缺失或非整数: {rt!r}")
            low_rt, high_rt = values.get("low"), values.get("high")
            if isinstance(low_rt, int) and isinstance(high_rt, int):
                if high_rt <= low_rt:
                    fail.append(f"[P05 第{round_no}轮] high={high_rt} <= "
                                f"low={low_rt}（官号应 high>low——不稳定映射"
                                f"复现）")
        _finish("P05", "FUNC-052 reasoning_effort 控制思考量",
                "三轮 high 思考量均大于 low", "chat", "/v1/chat/completions",
                "连续三轮 high.reasoning_tokens > low.reasoning_tokens",
                fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_06_func067_oversize_input_fast_400(self, api_client,
                                                 test_logger):
        """P06：约 115 万汉字超窗口输入应 1s 内 400 code=1261。"""
        fail: List[str] = []
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "P06 超窗口输入"
        _CURRENT_LOGGER = test_logger
        content = "长" * 1150000
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": content}],
                   "stream": False}
        started = time.time()
        result = _request(api_client, "chat/completions", payload,
                          timeout=5, log_full=False)
        elapsed = time.time() - started
        test_logger.info(f"[P06] 输入字符={len(content)}，HTTP "
                         f"{result['status']}，耗时={elapsed:.3f}s，"
                         f"响应截400={result['text'][:400]!r}")
        _expect_status(fail, "P06", result, 400)
        if elapsed > 1.0:
            fail.append(f"[P06] 超窗口输入响应耗时 {elapsed:.3f}s > 1.000s"
                        f"（官号应 1s 内 400——未快速拒绝）")
        error = (result.get("json") or {}).get("error")
        if result["status"] == 400:
            if not isinstance(error, dict):
                fail.append("[P06] 400 响应缺 error 对象")
            else:
                code = error.get("code")
                if str(code) != "1261":
                    fail.append(f"[P06] error.code={code!r}（应 1261）")
                message = str(error.get("message") or "")
                if "Prompt 超长" not in message:
                    fail.append(f"[P06] error.message={message!r}（应含 "
                                f"Prompt 超长）")
        _finish("P06", "FUNC-067 超窗口输入",
                "约 115 万汉字输入应 1s 内 400 code=1261", "chat",
                "/v1/chat/completions",
                "1s 内 HTTP 400，error.code=1261、message 含 Prompt 超长",
                fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_07_bill010_token_limit_aliases_official_behavior(
            self, api_client, test_logger):
        """P07：max_completion_tokens 不限制，max_tokens 限制总输出。"""
        fail: List[str] = []
        global _CURRENT_SCENE, _CURRENT_LOGGER
        base_payload = {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": "请写一首诗，以雪天为主题"}],
            "temperature": 1.0,
            "stream": False,
        }
        for field in ("max_completion_tokens", "max_tokens"):
            _CURRENT_SCENE = f"P07 {field}=8"
            _CURRENT_LOGGER = test_logger
            result = _request(api_client, "chat/completions",
                              dict(base_payload, **{field: 8}), timeout=180)
            tag = f"P07 {field}"
            _expect_status(fail, tag, result, 200)
            usage = result["usage"]
            completion_tokens = usage.get("completion_tokens")
            reasoning_tokens = (usage.get("completion_tokens_details") or {}).get(
                "reasoning_tokens")
            finish = result["finish"]
            content = result["content"]
            test_logger.info(f"[{tag}] finish={finish!r}, "
                             f"completion_tokens={completion_tokens!r}, "
                             f"reasoning_tokens={reasoning_tokens!r}, "
                             f"正文字符数={len(content)}")
            if field == "max_completion_tokens":
                if finish != "stop":
                    fail.append(f"[{tag}] finish_reason={finish!r}（官 key 不限制时应 stop）")
                if type(completion_tokens) is not int or completion_tokens <= 8:
                    fail.append(f"[{tag}] completion_tokens={completion_tokens!r}"
                                "（官 key 不限制时应 >8）")
                if not content:
                    fail.append(f"[{tag}] 官 key 不限制时应自然完成并输出非空正文")
            else:
                if finish != "length":
                    fail.append(f"[{tag}] finish_reason={finish!r}"
                                "（max_tokens=8 限制时应 length）")
                if completion_tokens != 8 or type(completion_tokens) is not int:
                    fail.append(f"[{tag}] completion_tokens={completion_tokens!r}"
                                "（max_tokens=8 正文+思考总量应恰为 8）")
        _finish("P07", "BILL-010 输出预算字段官方行为差异",
                "max_completion_tokens 不限制，max_tokens 限制正文+思考总量", "chat",
                "/v1/chat/completions",
                "max_completion_tokens=8 时 stop、completion_tokens>8 且正文非空；"
                "max_tokens=8 时 length 且 completion_tokens=8",
                fail, test_logger)
