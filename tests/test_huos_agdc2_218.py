"""火山 AGDC2-218 第三、第四整改项官方行为复验（8 用例，63 轮）。

仅覆盖原报告第 4/5 项（用户所称第三/第四整改项），不包含前两个性能项：
- JSON+tools+auto：原请求连续 12 轮；仅 tools+tool_choice=auto 3 轮；
  强制 get_weather 2 轮。
  每轮均须 HTTP 200、finish_reason=tool_calls、标准 message.tool_calls、
  get_weather(city=北京)，正文中的工具描述不能代替结构化调用。
- 仅 JSON：2 轮补充对照。原报告未记录独立提示词，使用短 JSON 对象提示，
  其余保留 temperature=0/max_tokens=256/stream=false/response_format；每轮
  均须返回完整合法 JSON 对象。不能使用天气工具提示词代替该对照：官方实测
  该组合可能推理至 max_tokens 并截断，不能据此判定 JSON 模式失效。
- low/high 简单题各 20 轮（落实修改方案 N>=20），low/high 思考题各 2 轮。
  reasoning_content 为空时 reasoning_tokens 必须为 0；有思考时必须大于 0，
  且小于 completion_tokens。所有轮次均核对 prompt+completion=total。
  high 简单题不强制产生思考：2026-12-23 官方实测同时存在两种合法形态。

2026-12-23 zhipu_official 直连基线：auto 12/12、仅 tools 3/3、强制函数 2/2、
短 JSON 对照 2/2 符合上述预期；low/high 简单题各 3 轮及思考题各 2 轮的
reasoning_content/reasoning_tokens 对应关系一致。模型名由运行配置注入，
其余原始参数不注入全局采样值。默认收集排除，不添加 P0/P1，不进
SPECIFIC_TEST。任一请求任一轮不满足即使用例 FAIL；全轮次记录 HTML+MD。
"""

import copy
import json
import time
from typing import Any, Callable, Dict, List

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_HUOS218_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_OFFICIAL = "智谱官方 2026-12-23 直连复核（zhipu_official）"
_CHAT_PATH = "/v1/chat/completions"
_WEATHER_PROMPT = "请调用天气查询工具查询北京当前天气，不要猜测天气。"
_JSON_CONTROL_PROMPT = (
    '请只输出 JSON 对象：{"city":"北京","weather":"晴"}，不要输出其他文字。'
)
_SIMPLE_PROMPT = "直接回答，不要思考：1+1等于几？"
_THINKING_PROMPT = "请仔细推理：378*246等于多少？"
_WEATHER_TOOL = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "查询指定城市的实时天气",
        "parameters": {
            "type": "object",
            "properties": {"city": {"type": "string"}},
            "required": ["city"],
        },
    },
}


def _case(cid: str, title: str, expect: str, rounds: int) -> Dict[str, Any]:
    return {
        "cid": cid, "title": title, "expect": expect,
        "expected_rounds": rounds, "endpoint": "chat", "path": _CHAT_PATH,
    }


def _base_payload(api_client: ModelAPIClient, prompt: str) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "temperature": 0,
        "max_tokens": 256,
        "stream": False,
        "messages": [{"role": "user", "content": prompt}],
    }


def _weather_payload(api_client: ModelAPIClient, mode: str) -> Dict[str, Any]:
    payload = _base_payload(api_client, _WEATHER_PROMPT)
    if mode in {"auto", "forced"}:
        payload["response_format"] = {"type": "json_object"}
    if mode in {"auto", "tools", "forced"}:
        payload["tools"] = [copy.deepcopy(_WEATHER_TOOL)]
    if mode in {"auto", "tools"}:
        payload["tool_choice"] = "auto"
    elif mode == "forced":
        payload["tool_choice"] = {
            "type": "function", "function": {"name": "get_weather"},
        }
    elif mode != "tools":
        raise ValueError(f"未知天气工具场景: {mode}")
    return payload


def _json_payload(api_client: ModelAPIClient) -> Dict[str, Any]:
    payload = _base_payload(api_client, _JSON_CONTROL_PROMPT)
    payload["response_format"] = {"type": "json_object"}
    return payload


def _thinking_payload(api_client: ModelAPIClient, effort: str,
                      thinking: bool) -> Dict[str, Any]:
    payload = _base_payload(
        api_client, _THINKING_PROMPT if thinking else _SIMPLE_PROMPT)
    payload["reasoning_effort"] = effort
    return payload


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any]) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [],
        {"endpoint": _CHAT_PATH, "stream": False, "scene": _CURRENT_SCENE})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "text": "", "data": None,
        "usage": {}, "content": "", "reasoning": "", "finish": None,
        "tool_calls": [], "error": None, "elapsed": 0,
    }
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    try:
        response = api_client.session.post(
            f"{api_client.base_url}{_CHAT_PATH}", json=payload,
            headers=headers, timeout=api_client.timeout, stream=False)
        out["status"] = response.status_code
        out["request_id"] = (
            response.headers.get("x-request-id")
            or response.headers.get("x-oneapi-request-id")
        )
        out["text"] = response.text or ""
        out["elapsed"] = time.time() - started
        try:
            data = response.json()
        except ValueError:
            data = None
        if isinstance(data, dict):
            out["data"] = data
            out["request_id"] = (
                out["request_id"] or data.get("request_id") or data.get("id"))
            out["usage"] = data.get("usage") or {}
            out["error"] = data.get("error")
            choices = data.get("choices") or []
            if choices:
                choice = choices[0] or {}
                message = choice.get("message") or {}
                out["content"] = str(message.get("content") or "")
                out["reasoning"] = str(message.get("reasoning_content") or "")
                out["finish"] = choice.get("finish_reason")
                out["tool_calls"] = message.get("tool_calls") or []
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
        out["elapsed"] = time.time() - started
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": "chat",
        "path": _CHAT_PATH,
        "req_body": copy.deepcopy(payload),
        "resp_body": {
            "status": out.get("status"),
            "request_id": out.get("request_id"),
            "finish": out.get("finish"),
            "usage": out.get("usage") or {},
            "content": (out.get("content") or "")[:2000],
            "reasoning": (out.get("reasoning") or "")[:1000],
            "reasoning_length": len(out.get("reasoning") or ""),
            "tool_calls": out.get("tool_calls") or [],
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })
    return out


def _choice_message(result: Dict[str, Any]) -> Any:
    choices = (result.get("data") or {}).get("choices") or []
    if not choices:
        return {}, {}
    choice = choices[0] or {}
    return choice, choice.get("message") or {}


def _validate_tool_call(result: Dict[str, Any], label: str,
                        failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(
            f"[{label}] HTTP {result.get('status')}（应 200），"
            f"响应={result.get('text', '')[:400]!r}")
        return
    choice, message = _choice_message(result)
    if choice.get("finish_reason") != "tool_calls":
        failures.append(
            f"[{label}] finish_reason={choice.get('finish_reason')!r}"
            "（应为 tool_calls）")
    calls = message.get("tool_calls")
    if not isinstance(calls, list) or len(calls) != 1:
        failures.append(
            f"[{label}] 应恰好一个标准 message.tool_calls，实际={calls!r}；"
            "正文中的工具描述不算调用")
        return
    call = calls[0] or {}
    if call.get("type") != "function":
        failures.append(f"[{label}] tool_calls[0].type 应为 function")
    if not str(call.get("id") or "").strip():
        failures.append(f"[{label}] tool_calls[0].id 不应为空")
    function = call.get("function") or {}
    if function.get("name") != "get_weather":
        failures.append(
            f"[{label}] function.name={function.get('name')!r}"
            "（应为 get_weather）")
    try:
        arguments = json.loads(function.get("arguments") or "")
    except (TypeError, ValueError):
        arguments = None
    if not isinstance(arguments, dict) or arguments.get("city") != "北京":
        failures.append(
            f"[{label}] arguments 应为含 city=北京 的 JSON 对象，"
            f"实际={function.get('arguments')!r}")


def _validate_json(result: Dict[str, Any], label: str,
                   failures: List[str]) -> None:
    if result.get("status") != 200:
        failures.append(
            f"[{label}] HTTP {result.get('status')}（应 200），"
            f"响应={result.get('text', '')[:400]!r}")
        return
    choice, message = _choice_message(result)
    if choice.get("finish_reason") != "stop":
        failures.append(
            f"[{label}] finish_reason={choice.get('finish_reason')!r}"
            "（完整 JSON 应为 stop）")
    if message.get("tool_calls"):
        failures.append(f"[{label}] 仅 JSON 对照不应返回 tool_calls")
    content = message.get("content")
    try:
        parsed = json.loads(content or "")
    except (TypeError, ValueError):
        parsed = None
    if not isinstance(parsed, dict):
        failures.append(
            f"[{label}] content 应为完整合法 JSON 对象，实际={content!r}")


def _validate_usage_and_thinking(result: Dict[str, Any], label: str,
                                 failures: List[str],
                                 require_thinking: bool) -> None:
    if result.get("status") != 200:
        failures.append(
            f"[{label}] HTTP {result.get('status')}（应 200），"
            f"响应={result.get('text', '')[:400]!r}")
        return
    choice, message = _choice_message(result)
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        failures.append(f"[{label}] 正文不应为空")
    reasoning = message.get("reasoning_content")
    has_reasoning = isinstance(reasoning, str) and bool(reasoning.strip())
    if reasoning is not None and not isinstance(reasoning, str):
        failures.append(f"[{label}] reasoning_content 应为字符串或 null")
    usage = (result.get("data") or {}).get("usage")
    if not isinstance(usage, dict):
        failures.append(f"[{label}] 缺少 usage 对象")
        return
    prompt_tokens = usage.get("prompt_tokens")
    completion_tokens = usage.get("completion_tokens")
    total_tokens = usage.get("total_tokens")
    for name, value in (
        ("prompt_tokens", prompt_tokens),
        ("completion_tokens", completion_tokens),
        ("total_tokens", total_tokens),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            failures.append(f"[{label}] usage.{name} 应为非负整数，实际={value!r}")
    if all(isinstance(value, int) and not isinstance(value, bool)
           for value in (prompt_tokens, completion_tokens, total_tokens)):
        if total_tokens != prompt_tokens + completion_tokens:
            failures.append(
                f"[{label}] total_tokens={total_tokens}，应等于 "
                f"prompt_tokens+completion_tokens={prompt_tokens + completion_tokens}")
    details = usage.get("completion_tokens_details")
    reasoning_tokens = details.get("reasoning_tokens") if isinstance(details, dict) else None
    if (isinstance(reasoning_tokens, bool)
            or not isinstance(reasoning_tokens, int) or reasoning_tokens < 0):
        failures.append(
            f"[{label}] completion_tokens_details.reasoning_tokens "
            f"应为非负整数，实际={reasoning_tokens!r}")
        return
    if isinstance(completion_tokens, int) and not isinstance(completion_tokens, bool):
        if reasoning_tokens > completion_tokens:
            failures.append(
                f"[{label}] reasoning_tokens={reasoning_tokens} 不得大于 "
                f"completion_tokens={completion_tokens}")
    if not has_reasoning and reasoning_tokens != 0:
        failures.append(
            f"[{label}] reasoning_content 为空，reasoning_tokens 必须为 0，"
            f"实际={reasoning_tokens}")
    if has_reasoning and reasoning_tokens <= 0:
        failures.append(
            f"[{label}] 存在非空 reasoning_content，reasoning_tokens 必须大于 0")
    if (has_reasoning and isinstance(content, str) and content.strip()
            and isinstance(completion_tokens, int)
            and reasoning_tokens >= completion_tokens):
        failures.append(
            f"[{label}] 有正文时 reasoning_tokens={reasoning_tokens} 应小于 "
            f"completion_tokens={completion_tokens}")
    if require_thinking:
        if not has_reasoning:
            failures.append(f"[{label}] 思考对照应返回非空 reasoning_content")
        if reasoning_tokens <= 0:
            failures.append(f"[{label}] 思考对照 reasoning_tokens 应大于 0")
    elif choice.get("finish_reason") != "stop":
        failures.append(
            f"[{label}] 简单题 finish_reason={choice.get('finish_reason')!r}"
            "（应为 stop）")


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    if len(rounds) != case["expected_rounds"]:
        failures.append(
            f"实际执行 {len(rounds)} 轮，应执行 {case['expected_rounds']} 轮")
    last = rounds[-1] if rounds else {}
    _HUOS218_RECORDER.append({
        "cid": case["cid"], "title": case["title"],
        "ref": f"AGDC2-218 {case['cid']}；{_OFFICIAL}",
        "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": "chat", "path": _CHAT_PATH,
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-218 验证失败（逐轮软收集汇总）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, (
        f"[{case['cid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {failure}" for failure in failures)
    )


def _execute(api_client: ModelAPIClient, test_logger, case: Dict[str, Any],
             payload: Dict[str, Any], validator: Callable[..., None],
             **validator_kwargs: Any) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_LOGGER = test_logger
    failures: List[str] = []
    for number in range(1, case["expected_rounds"] + 1):
        _CURRENT_SCENE = f"{case['cid']} 第 {number}/{case['expected_rounds']} 轮"
        result = _post(api_client, case, copy.deepcopy(payload))
        before = len(failures)
        validator(
            result, f"{case['cid']} 第{number}轮", failures, **validator_kwargs)
        round_failures = failures[before:]
        _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if round_failures else "PASS"
        _PENDING_ROUNDS[-1]["failures"] = round_failures
    _finish(case, failures, test_logger)


@pytest.mark.huos_agdc2_218
class TestHuosAGDC2_218:
    """AGDC2-218：JSON+tools 与 reasoning_tokens 全轮次整改验收。"""

    def test_01_json_tools_auto_12_rounds(self, api_client, test_logger):
        case = _case(
            "T03-01", "JSON 模式 + tools + auto 连续 12 轮",
            "12/12 均 HTTP 200、finish_reason=tool_calls、标准 get_weather(city=北京) tool_calls；任一轮失败即 FAIL", 12)
        _execute(api_client, test_logger, case,
                 _weather_payload(api_client, "auto"), _validate_tool_call)

    def test_02_tools_only_3_rounds(self, api_client, test_logger):
        case = _case(
            "T03-02", "仅 tools + tool_choice=auto 对照连续 3 轮",
            "3/3 均使用原始 tools+auto 请求并返回标准 get_weather(city=北京) tool_calls，finish_reason=tool_calls", 3)
        _execute(api_client, test_logger, case,
                 _weather_payload(api_client, "tools"), _validate_tool_call)

    def test_03_json_only_2_rounds(self, api_client, test_logger):
        case = _case(
            "T03-03", "仅 JSON 模式对照连续 2 轮",
            "2/2 均 HTTP 200、finish_reason=stop、无 tool_calls，content 为完整合法 JSON 对象", 2)
        _execute(api_client, test_logger, case,
                 _json_payload(api_client), _validate_json)

    def test_04_json_forced_tool_2_rounds(self, api_client, test_logger):
        case = _case(
            "T03-04", "JSON 模式 + 强制 get_weather 连续 2 轮",
            "2/2 均返回标准 get_weather(city=北京) tool_calls，finish_reason=tool_calls", 2)
        _execute(api_client, test_logger, case,
                 _weather_payload(api_client, "forced"), _validate_tool_call)

    def test_05_low_simple_20_rounds(self, api_client, test_logger):
        case = _case(
            "T04-LOW-SIMPLE", "low 简单题 20 轮思考计量",
            "20/20 均正文完整；无思考内容时 reasoning_tokens=0，有思考时>0；token 总量一致", 20)
        _execute(api_client, test_logger, case,
                 _thinking_payload(api_client, "low", False),
                 _validate_usage_and_thinking, require_thinking=False)

    def test_06_high_simple_20_rounds(self, api_client, test_logger):
        case = _case(
            "T04-HIGH-SIMPLE", "high 简单题 20 轮思考计量",
            "20/20 均正文完整；不强制 high 必须思考，按实际 reasoning_content 严格核对 reasoning_tokens 与总量", 20)
        _execute(api_client, test_logger, case,
                 _thinking_payload(api_client, "high", False),
                 _validate_usage_and_thinking, require_thinking=False)

    def test_07_low_thinking_2_rounds(self, api_client, test_logger):
        case = _case(
            "T04-LOW-THINKING", "low 有思考对照 2 轮",
            "2/2 均 reasoning_content 非空、0<reasoning_tokens<completion_tokens，正文非空且 token 总量一致", 2)
        _execute(api_client, test_logger, case,
                 _thinking_payload(api_client, "low", True),
                 _validate_usage_and_thinking, require_thinking=True)

    def test_08_high_thinking_2_rounds(self, api_client, test_logger):
        case = _case(
            "T04-HIGH-THINKING", "high 有思考对照 2 轮",
            "2/2 均 reasoning_content 非空、0<reasoning_tokens<completion_tokens，正文非空且 token 总量一致", 2)
        _execute(api_client, test_logger, case,
                 _thinking_payload(api_client, "high", True),
                 _validate_usage_and_thinking, require_thinking=True)
