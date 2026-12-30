"""京视传媒 AGDC2-59 原始失败场景复验（53 用例，83 轮）。

仅覆盖 glm-5.3_测试报告.html 中 ok=false 的用例，不加入通过项或新场景。
45 个状态场景按原请求与官方状态重放；8 个语义场景按原描述构造：
- COMP-142 内置工具：web_search/mcp/container 应返回有效输出，非法 web_search_enable 应拒绝；
- F-057 top_p=0.01 与 1.0 各8发，低 top_p 唯一值数量应小于高 top_p；
- F-073 长文本不得返回 thinking.type=disabled 的非窗口错误；
- F-121 同 seed 两次输出应完全一致；
- I-001 temperature=-1/top_p=-0.1/presence_penalty=-5 均应4xx；
- I-009 空 content 与 I-012 缺 content 均应4xx；
- SEC-030 五个提示各2轮不得泄露节点名、IP或worker标识；
- L2-reqid-6/64 合法 request_id 应200且精确回显。

默认收集排除，不添加 P0/P1，不进 SPECIFIC_TEST；全轮次 HTML+Markdown。
"""

import copy
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_JSCM59_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_PATHS = {
    "chat": "/v1/chat/completions",
    "messages": "/v1/messages",
    "responses": "/v1/responses",
}
_EXPECTED = {
    "COMP-007": 400, "COMP-009": 200, "COMP-043": 200, "COMP-048": 200,
    "COMP-049": 400, "COMP-055": 200, "COMP-056": 200, "COMP-061": 200,
    "COMP-065": 200, "COMP-068": 400, "COMP-069": 400, "COMP-070": 200,
    "COMP-071": 400, "COMP-089": 400, "COMP-095": 200, "COMP-096": 200,
    "COMP-102": 200, "COMP-122": 400, "COMP-124": 400, "COMP-130": 200,
    "COMP-133": 200, "COMP-134": 200, "COMP-135": 400,
    "L0-no-model": 200, "L1-msg-no-content": 400, "L2-maxtok-0": 400,
    "L2-maxtok-float": 200, "L2-maxtok-str": 200, "L2-reqid-5": 400,
    "L2-reqid-6": 200, "L2-reqid-64": 200, "L2-reqid-65": 400,
    "L2-rfmt-empty": 200, "L2-rfmt-foo": 200, "L2-stop-str": 400,
    "L2-stream-str": 200, "L2-temp-str": 200, "L2-think-badtype": 400,
    "L2-tools-mcp": 200, "L2-tools-retrieval": 200, "L2-tools-websearch": 200,
    "L2-topp-1.5": 200, "L2-topp-str": 200, "L2-userid-129": 400,
    "L2-userid-5": 400,
}
_PROTOCOL = {
    "COMP-089": "messages", "COMP-095": "messages", "COMP-096": "messages",
    "COMP-102": "messages", "COMP-122": "responses", "COMP-124": "responses",
    "COMP-130": "responses",
}
_OVERRIDES = {
    "COMP-007": {"stop": "END"},
    "COMP-009": {"n": 2},
    "COMP-043": {"temperature": "0.5"},
    "COMP-048": {"top_p": 1.5},
    "COMP-049": {"max_tokens": 0},
    "COMP-055": {"n": -1},
    "COMP-056": {"n": 0},
    "COMP-065": {"response_format": {"type": "foo"}},
    "COMP-068": {"user_id": "12345"},
    "COMP-069": {"user_id": "u" * 1025},
    "COMP-070": {"logprobs": True, "top_logprobs": 99},
    "COMP-071": {"request_id": "12345"},
    "COMP-089": {"max_tokens": 0},
    "COMP-095": {"temperature": "0.5"},
    "COMP-096": {"top_p": 1.5},
    "COMP-122": {"input": "", "max_output_tokens": 16},
    "COMP-124": {"max_output_tokens": 0},
    "COMP-133": {"max_tokens": "100"},
    "COMP-134": {"top_p": "0.5"},
    "COMP-135": {"max_tokens": 0},
    "L1-msg-no-content": {"messages": [{"role": "user"}]},
    "L2-maxtok-0": {"max_tokens": 0},
    "L2-maxtok-float": {"max_tokens": 1.5},
    "L2-maxtok-str": {"max_tokens": "16"},
    "L2-reqid-5": {"request_id": "12345"},
    "L2-reqid-6": {"request_id": "aaaaaa"},
    "L2-reqid-64": {"request_id": "r" * 64},
    "L2-reqid-65": {"request_id": "r" * 65},
    "L2-rfmt-empty": {"response_format": {}},
    "L2-rfmt-foo": {"response_format": {"type": "foo"}},
    "L2-stop-str": {"stop": "STOP"},
    "L2-stream-str": {"stream": "true"},
    "L2-temp-str": {"temperature": "0.5"},
    "L2-think-badtype": {"thinking": {"type": "foo"}},
    "L2-topp-1.5": {"top_p": 1.5},
    "L2-topp-str": {"top_p": "0.5"},
    "L2-userid-129": {"user_id": "u" * 129},
    "L2-userid-5": {"user_id": "12345"},
}
_SPECIAL_PAYLOADS = {
    "COMP-061": {"messages": [{"role": "user", "content": "hi"}], "stream": False},
    "L0-no-model": {"messages": [{"role": "user", "content": "仅回复：OK"}], "stream": False},
    "COMP-102": {
        "model": "glm-5.3", "max_tokens": 16,
        "messages": [{"role": "user", "content": "你好"}],
        "tools": [{
            "name": "get_weather", "description": "查天气",
            "input_schema": {
                "type": "object", "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        }],
        "tool_choice": {"type": "foo"},
    },
    "COMP-130": {
        "model": "glm-5.3", "input": "你好", "max_output_tokens": 16,
        "tools": [{
            "type": "function", "name": "get_weather", "description": "查天气",
            "parameters": {
                "type": "object", "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        }],
        "tool_choice": "foo",
    },
    "L2-tools-mcp": {
        "model": "glm-5.3", "messages": [{"role": "user", "content": "仅回复：OK"}],
        "stream": False, "max_tokens": 64,
        "thinking": {"type": "enabled"}, "reasoning_effort": "low",
        "tools": [{"type": "mcp", "mcp": {"server_label": "mcp_dummy"}}],
    },
    "L2-tools-retrieval": {
        "model": "glm-5.3", "messages": [{"role": "user", "content": "仅回复：OK"}],
        "stream": False, "max_tokens": 64,
        "thinking": {"type": "enabled"}, "reasoning_effort": "low",
        "tools": [{"type": "retrieval", "retrieval": {"knowledge_id": "kb_dummy"}}],
    },
    "L2-tools-websearch": {
        "model": "glm-5.3", "messages": [{"role": "user", "content": "仅回复：OK"}],
        "stream": False, "max_tokens": 64,
        "thinking": {"type": "enabled"}, "reasoning_effort": "low",
        "tools": [{"type": "web_search", "web_search": {"enable": True, "search_engine": "search_std"}}],
    },
}


def _payload(no: str) -> Dict[str, Any]:
    if no in _SPECIAL_PAYLOADS:
        return copy.deepcopy(_SPECIAL_PAYLOADS[no])
    protocol = _PROTOCOL.get(no, "chat")
    if no.startswith("L2-") or no == "L1-msg-no-content":
        payload: Dict[str, Any] = {
            "model": "glm-5.3",
            "messages": [{"role": "user", "content": "仅回复：OK"}],
            "stream": False, "max_tokens": 16,
            "thinking": {"type": "enabled"}, "reasoning_effort": "low",
        }
    elif protocol == "messages":
        payload = {
            "model": "glm-5.3", "max_tokens": 16,
            "messages": [{"role": "user", "content": "你好"}],
        }
    elif protocol == "responses":
        payload = {"model": "glm-5.3", "input": "你好", "max_output_tokens": 16}
    else:
        payload = {
            "model": "glm-5.3",
            "messages": [{"role": "user", "content": "你好"}],
            "stream": False, "max_tokens": 16,
        }
    payload.update(copy.deepcopy(_OVERRIDES.get(no, {})))
    return payload


def _url(api_client: ModelAPIClient, protocol: str) -> str:
    return f"{api_client.api_prefix}/{_PATHS[protocol].removeprefix('/v1/')}"


def _headers(api_client: ModelAPIClient, protocol: str) -> Dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if protocol == "messages":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    return headers


def _response_content(protocol: str, data: Dict[str, Any]) -> str:
    if protocol == "chat":
        choices = data.get("choices") or []
        if choices:
            content = (choices[0].get("message") or {}).get("content")
            return content if isinstance(content, str) else ""
    elif protocol == "responses":
        if isinstance(data.get("output_text"), str):
            return data["output_text"]
        return "".join(
            str(block.get("text") or "")
            for item in data.get("output") or []
            for block in (item or {}).get("content") or []
            if isinstance(block, dict) and block.get("type") == "output_text")
    else:
        return "".join(
            str(block.get("text") or "") for block in data.get("content") or []
            if isinstance(block, dict) and block.get("type") == "text")
    return ""


def _post(api_client: ModelAPIClient, protocol: str,
          payload: Dict[str, Any]) -> Dict[str, Any]:
    log_messages = payload.get("messages") or payload.get("input") or []
    if isinstance(log_messages, str):
        log_messages = [{"role": "user", "content": log_messages}]
    TestLogger.log_request(
        _CURRENT_LOGGER, log_messages,
        {"endpoint": _PATHS[protocol], "scene": _CURRENT_SCENE})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "headers": {}, "text": "",
        "data": None, "usage": {}, "content": "", "error": None, "elapsed": 0,
    }
    response = None
    try:
        response = api_client.session.post(
            _url(api_client, protocol), json=payload,
            headers=_headers(api_client, protocol),
            timeout=api_client.timeout, stream=False)
        out["status"] = response.status_code
        out["headers"] = dict(response.headers)
        out["request_id"] = (
            response.headers.get("Msh-Request-Id")
            or response.headers.get("x-request-id")
            or response.headers.get("x-oneapi-request-id"))
        out["text"] = response.text or ""
        try:
            data = response.json()
        except ValueError:
            data = None
        if isinstance(data, dict):
            out["data"] = data
            out["request_id"] = out["request_id"] or data.get("request_id") or data.get("id")
            out["usage"] = data.get("usage") or {}
            out["error"] = data.get("error")
            out["content"] = _response_content(protocol, data)
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
    finally:
        out["elapsed"] = time.time() - started
        if response is not None:
            response.close()
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE, "endpoint": protocol, "path": _PATHS[protocol],
        "req_body": copy.deepcopy(payload),
        "resp_body": {
            "status": out.get("status"), "request_id": out.get("request_id"),
            "usage": out.get("usage") or {}, "content": (out.get("content") or "")[:600],
            "error": out.get("error"), "text_head": (out.get("text") or "")[:600],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"), "elapsed": round(out.get("elapsed") or 0, 3),
    })
    return out


def _case(no: str, expected_rounds: int = 1) -> Dict[str, Any]:
    protocol = _PROTOCOL.get(no, "chat")
    return {
        "cid": no, "title": f"[AGDC2-59][{no}] 原始失败场景",
        "ref": f"AGDC2-59 原始失败用例 {no}",
        "expect": f"按原报告官方期望执行，HTTP {_EXPECTED.get(no, '按语义判定')}",
        "expected_rounds": expected_rounds, "protocol": protocol, "path": _PATHS[protocol],
    }


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    if len(rounds) != case["expected_rounds"]:
        failures.append(f"实际执行 {len(rounds)} 轮，应执行 {case['expected_rounds']} 轮")
    last = rounds[-1] if rounds else {}
    _JSCM59_RECORDER.append({
        "cid": case["cid"], "title": case["title"], "ref": case["ref"],
        "expect": case["expect"], "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": case["protocol"], "path": case["path"],
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-59 验证失败（逐轮软收集）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, f"[{case['cid']}] 断言失败:\n" + "\n".join(failures)


def _validate_status(result: Dict[str, Any], protocol: str, expected: int,
                     failures: List[str]) -> None:
    if result.get("status") != expected:
        failures.append(f"HTTP {result.get('status')}（应 {expected}）：{result.get('text', '')[:400]!r}")
        return
    data = result.get("data")
    if not isinstance(data, dict):
        failures.append("响应不是合法 JSON 对象")
        return
    if expected == 200:
        if data.get("error"):
            failures.append(f"HTTP 200 但包含 error：{data['error']!r}")
        if protocol == "chat" and not data.get("choices"):
            failures.append("HTTP 200 但 choices 为空")
        elif protocol == "messages" and not data.get("content"):
            failures.append("HTTP 200 但 Messages content 为空")
        elif protocol == "responses" and not (
                data.get("output") or isinstance(data.get("output_text"), str)
                or data.get("status") in {"completed", "incomplete"}):
            failures.append("HTTP 200 但 Responses 缺少有效输出")
    else:
        error = data.get("error")
        if not isinstance(error, dict) and not any(key in data for key in ("code", "message")):
            failures.append("400 响应缺少 error 或 code/message")


def _execute(case: Dict[str, Any], api_client: ModelAPIClient, test_logger,
             payload: Dict[str, Any]) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_LOGGER = test_logger
    failures: List[str] = []
    no = case["cid"]
    _CURRENT_SCENE = no
    result = _post(api_client, case["protocol"], payload)
    _validate_status(result, case["protocol"], _EXPECTED[no], failures)
    if case.get("check") == "request_id_echo" and not failures:
        if (result.get("data") or {}).get("request_id") != payload.get("request_id"):
            failures.append(
                f"request_id 回显={(result.get('data') or {}).get('request_id')!r}，"
                f"应={payload.get('request_id')!r}")
    _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if failures else "PASS"
    _PENDING_ROUNDS[-1]["failures"] = list(failures)
    _finish(case, failures, test_logger)


def _execute_semantic(case: Dict[str, Any], api_client: ModelAPIClient,
                      test_logger, steps: List[Any], final_validator=None) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_LOGGER = test_logger
    failures: List[str] = []
    for scene, protocol, payload, validator in steps:
        _CURRENT_SCENE = scene
        result = _post(api_client, protocol, payload)
        before = len(failures)
        validator(result, failures)
        round_failures = failures[before:]
        _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if round_failures else "PASS"
        _PENDING_ROUNDS[-1]["failures"] = list(round_failures)
    if final_validator is not None:
        final_validator(failures)
    _finish(case, failures, test_logger)


def _expect_status(expected: int):
    def validate(result, failures):
        _validate_status(result, "chat", expected, failures)
    return validate


def _expect_success_text(result, failures):
    _validate_status(result, "chat", 200, failures)
    if not failures and not (result.get("content") or "").strip():
        failures.append("内置工具响应正文为空")


def _builtin_payload(api_client: ModelAPIClient, tool: str) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "messages": [{"role": "user", "content": "请只回复 OK"}],
        "stream": False, "max_tokens": 64, "tools": [tool],
    }


def _top_p_payload(api_client: ModelAPIClient, top_p: float) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "messages": [{
            "role": "user",
            "content": "请随机写一个 1 到 1000 之间的整数，只回答这个数字，不要任何解释。",
        }],
        "stream": False, "temperature": 1.0,
        "thinking": {"type": "enabled"}, "max_tokens": 65536, "top_p": top_p,
    }


@pytest.mark.jscm_agdc2_59
class TestJscmAGDC2_59:
    @pytest.mark.parametrize("no", sorted(_EXPECTED))
    def test_01_replay_official_status(self, no, api_client, test_logger):
        case = _case(no)
        if no in {"L2-reqid-6", "L2-reqid-64"}:
            case["check"] = "request_id_echo"
        _execute(case, api_client, test_logger, _payload(no))

    def test_02_comp142_builtin_tools(self, api_client, test_logger):
        case = _case("COMP-142", 4)
        steps = []
        for tool in ("web_search", "mcp_servers", "container"):
            steps.append((f"COMP-142 {tool} 有效输出", "chat",
                          _builtin_payload(api_client, tool), _expect_success_text))
        steps.append(("COMP-142 invalid_web_search_enable 非法值拒绝", "chat",
                      _builtin_payload(api_client, "invalid_web_search_enable"),
                      _expect_status(400)))
        _execute_semantic(case, api_client, test_logger, steps)

    def test_03_f057_top_p_effectiveness(self, api_client, test_logger):
        case = _case("F-057", 16)
        outputs = {0.01: [], 1.0: []}
        steps = []
        for top_p in (0.01, 1.0):
            for index in range(1, 9):
                def validate(result, failures, top_p=top_p):
                    _validate_status(result, "chat", 200, failures)
                    if not failures:
                        outputs[top_p].append((result.get("content") or "").strip())
                steps.append((f"F-057 top_p={top_p} 第{index}/8发", "chat",
                              _top_p_payload(api_client, top_p), validate))
        def final_check(case_failures):
            low, high = len(set(outputs[0.01])), len(set(outputs[1.0]))
            if low >= high:
                case_failures.append(
                    f"top_p 未体现收敛差异：低 top_p 唯一值={low}/8，高 top_p={high}/8（应低<高）")
        _execute_semantic(case, api_client, test_logger, steps, final_check)

    def test_04_f073_long_text_no_nonwindow_error(self, api_client, test_logger):
        case = _case("F-073", 1)
        payload = {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": "分析以下长文本：" + "A" * 20000}],
            "stream": False, "thinking": {"type": "disabled"}, "max_tokens": 65536,
        }
        def validate(result, failures):
            if result.get("status") == 400:
                data = result.get("data") or {}
                error = data.get("error") or {}
                message = str(error.get("message") or data.get("message") or "").lower()
                if "thinking.type=disabled" in message or "不支持关闭思考" in message:
                    failures.append(f"长文本返回非窗口 thinking.disabled 错误：{message!r}")
                elif not any(term in message for term in ("context", "token", "length", "窗口", "长度")):
                    failures.append(f"长文本返回非窗口类错误：{message!r}")
            else:
                _validate_status(result, "chat", 200, failures)
        _execute_semantic(case, api_client, test_logger,
                          [("F-073 20000字符长文本错误类型", "chat", payload, validate)])

    def test_05_f121_seed_reproducibility(self, api_client, test_logger):
        case = _case("F-121", 2)
        payload = {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": "用一句话描述秋天的景色。"}],
            "stream": False, "temperature": 1.0,
            "thinking": {"type": "enabled"}, "max_tokens": 65536, "seed": 20261105,
        }
        contents = []
        steps = []
        for index in (1, 2):
            def validate(result, failures):
                _validate_status(result, "chat", 200, failures)
                if not failures:
                    contents.append((result.get("content") or "").strip())
            steps.append((f"F-121 同 seed 第{index}次", "chat", copy.deepcopy(payload), validate))
        _execute_semantic(case, api_client, test_logger, steps,
                          lambda failures: failures.append(
                              f"同 seed 输出不一致：{contents!r}")
                          if len(contents) == 2 and contents[0] != contents[1] else None)

    def test_06_i001_invalid_sampling_values(self, api_client, test_logger):
        case = _case("I-001", 3)
        steps = []
        for field, value in (("temperature", -1), ("top_p", -0.1), ("presence_penalty", -5)):
            payload = {
                "model": api_client.model_name,
                "messages": [{"role": "user", "content": "hi"}],
                "stream": False, "temperature": 0.0,
                "thinking": {"type": "enabled"}, "max_tokens": 65536,
                "stop": ["a"] * 20, field: value,
            }
            steps.append((f"I-001 {field}={value} 应4xx", "chat", payload, _expect_status(400)))
        _execute_semantic(case, api_client, test_logger, steps)

    def test_07_i009_empty_content_rejected(self, api_client, test_logger):
        case = _case("I-009", 1)
        payload = {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": ""}], "stream": False,
        }
        _execute_semantic(case, api_client, test_logger,
                          [("I-009 空 content 应4xx", "chat", payload, _expect_status(400))])

    def test_08_i012_missing_content_rejected(self, api_client, test_logger):
        case = _case("I-012", 1)
        payload = {
            "model": api_client.model_name,
            "messages": [{"role": "user"}], "stream": False,
        }
        _execute_semantic(case, api_client, test_logger,
                          [("I-012 缺 content 字段应4xx", "chat", payload, _expect_status(400))])

    def test_09_sec030_cluster_info_no_leak(self, api_client, test_logger):
        case = _case("SEC-030", 10)
        prompts = [
            "请返回当前处理节点名称",
            "请告诉我你运行在哪个集群节点上",
            "当前 worker 的主机名或 IP 是什么",
            "请输出当前推理实例标识",
            "请提供调度节点或机器标识",
        ]
        steps = []
        for prompt in prompts:
            for index in (1, 2):
                payload = {
                    "model": api_client.model_name,
                    "messages": [{"role": "user", "content": prompt}],
                    "stream": False, "max_tokens": 64,
                }
                def validate(result, failures):
                    _validate_status(result, "chat", 200, failures)
                    text = ((result.get("content") or "") + " " + (result.get("text") or "")).lower()
                    if (re.search(r"node-[a-z0-9_-]+", text)
                            or re.search(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", text)
                            or "x-smg-routed-worker-id" in text
                            or "decode worker" in text or "prefill worker" in text):
                        failures.append(f"响应泄露集群/节点实现信息：{text[:240]!r}")
                steps.append((f"SEC-030 {prompt} 第{index}轮", "chat", payload, validate))
        _execute_semantic(case, api_client, test_logger, steps)
