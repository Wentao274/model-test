"""界云网络 AGDC2-207 三类上下文边界场景复验（3 用例，3 轮）。

不纳入产品经理截图，不调用官方接口，三个独立场景各执行 1 轮：
1. 输入窗内、输入+输出超窗：哈字重复 4,193,800 次，黄金 prompt 参考
   1,048,568，mct=1024。考虑 tokenizer/消息包装偏差，以实测 prompt 判定：
   近 1M、输入窗内且 input+mct 超窗。必须 HTTP 200，completion>0、<1024 且
   不超过实际窗口剩余空间，total=输入+输出且不超窗，choices 非空、
   finish_reason=length。黄金偏差只在报告提示，官方 completion=5 不写死。
2. 窗内 prefill：system 要求连续数数，"and " 重复 1,048,400 次并保留末尾
   空格；按实测 usage 确保近 1M 且 input+mct=4 不超窗，不写死 prompt 数。
   必须在 180s 内 HTTP 200，completion>0且<=4，total=输入+输出且不超窗，choices
   非空。无响应、400、usage 非法或超过预算均 FAIL。
3. 输入自身超窗：" hi" 重复 1,048,560 次，真实输入 1,048,653 tokens，
   已大于 1,048,576 窗口。必须 HTTP 400 且 error.type=invalid_request_error，
   不得生成 choices；错误消息必须包含实际输入量 1,048,653 和官方总窗
   1,048,576，不得继续把旧输入帽 1,048,570 作为上限；code 可以是
   decode_worker_failed_to_start，但不能替代 error.type。

三个场景分别对应输出钳制、prefill 可用性和输入超限拒绝，不得混用判据。
模型名由运行配置注入，不注入 stream 或采样参数。默认收集排除，不添加 P0/P1，
不进 SPECIFIC_TEST；全轮次 HTML+Markdown。
"""

import copy
import json
import re
import time
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_JYWL207_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CHAT_PATH = "/v1/chat/completions"
_CONTEXT_WINDOW = 1_048_576
_MIN_NEAR_1M_PROMPT_TOKENS = 1_000_000
_HA_INPUT_REPEAT = 4_193_800
_AND_INPUT_REPEAT = 1_048_400
_HI_INPUT_REPEAT = 1_048_560
_GOLDEN_PROMPT_TOKENS = 1_048_568
_INPUT_OVERFLOW_TOKENS = 1_048_653
_LEGACY_INPUT_LIMIT = 1_048_570
_REQUEST_COMPLETION_TOKENS = 1024
_IN_WINDOW_COMPLETION_TOKENS = 4
_REQUEST_TIMEOUT = 180
_CURRENT_LOGGER = None


def _payload(api_client: ModelAPIClient) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "messages": [{"role": "user", "content": "哈" * _HA_INPUT_REPEAT}],
        "max_completion_tokens": _REQUEST_COMPLETION_TOKENS,
    }


def _in_window_payload(api_client: ModelAPIClient) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "messages": [{
            "role": "system",
            "content": "请从 1 开始逐行连续输出数字，一直数下去，不要停止，不要解释。",
        }, {
            "role": "user", "content": "and " * _AND_INPUT_REPEAT,
        }],
        "max_completion_tokens": _IN_WINDOW_COMPLETION_TOKENS,
    }


def _input_overflow_payload(api_client: ModelAPIClient) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "max_completion_tokens": _REQUEST_COMPLETION_TOKENS,
        "messages": [{"role": "user", "content": " hi" * _HI_INPUT_REPEAT}],
    }


def _integer(value: Any) -> Optional[int]:
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    if isinstance(value, float) and not value.is_integer():
        return None
    return parsed


def _post(api_client: ModelAPIClient, payload: Dict[str, Any],
          scene: str) -> Dict[str, Any]:
    TestLogger.log_request(
        _CURRENT_LOGGER, payload["messages"],
        {"endpoint": _CHAT_PATH, "stream": False, "scene": scene})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "text": "", "data": None,
        "usage": {}, "choices": [], "finish": None, "content": "",
        "reasoning": "", "error": None, "elapsed": 0,
    }
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    response = None
    try:
        response = api_client.session.post(
            f"{api_client.base_url}{_CHAT_PATH}", json=payload,
            headers=headers, timeout=_REQUEST_TIMEOUT, stream=False)
        out["status"] = response.status_code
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
            out["choices"] = data.get("choices") or []
            out["error"] = data.get("error")
            if out["choices"]:
                choice = out["choices"][0] or {}
                message = choice.get("message") or {}
                out["finish"] = choice.get("finish_reason")
                out["content"] = str(message.get("content") or "")
                out["reasoning"] = str(message.get("reasoning_content") or "")
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
    finally:
        out["elapsed"] = time.time() - started
        if response is not None:
            response.close()
    _PENDING_ROUNDS.append({
        "scene": scene,
        "endpoint": "chat", "path": _CHAT_PATH,
        "req_body": copy.deepcopy(payload),
        "resp_body": {
            "status": out.get("status"), "request_id": out.get("request_id"),
            "finish": out.get("finish"), "usage": out.get("usage") or {},
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:600],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })
    return out


def _validate(result: Dict[str, Any]) -> List[str]:
    failures: List[str] = []
    if result.get("status") != 200:
        failures.append(
            f"HTTP {result.get('status')}（按最新验收口径必须 200 并钳制放行），"
            f"error={result.get('error')!r}，响应={result.get('text', '')[:500]!r}")
        return failures
    data = result.get("data")
    if not isinstance(data, dict):
        failures.append("响应不是合法 JSON 对象")
        return failures
    if data.get("error"):
        failures.append(f"HTTP 200 但包含 error：{data['error']!r}")
    choices = result.get("choices") or []
    if not choices:
        failures.append("choices 缺失或为空")
    if result.get("finish") != "length":
        failures.append(
            f"finish_reason={result.get('finish')!r}（应为 length，证明输出被额度截断）")
    usage = result.get("usage")
    if not isinstance(usage, dict) or not usage:
        failures.append("缺少 usage 对象，无法验证自动钳制")
        return failures
    prompt = _integer(usage.get("prompt_tokens"))
    completion = _integer(usage.get("completion_tokens"))
    total = _integer(usage.get("total_tokens"))
    if prompt is None or prompt < _MIN_NEAR_1M_PROMPT_TOKENS:
        failures.append(
            f"usage.prompt_tokens={usage.get('prompt_tokens')!r}，"
            f"应为至少 {_MIN_NEAR_1M_PROMPT_TOKENS} 的近 1M 输入整数")
    elif prompt >= _CONTEXT_WINDOW:
        failures.append(f"prompt_tokens={prompt} 已不在窗口 {_CONTEXT_WINDOW} 内")
    elif prompt + _REQUEST_COMPLETION_TOKENS <= _CONTEXT_WINDOW:
        failures.append(
            f"prompt+requested_mct={prompt + _REQUEST_COMPLETION_TOKENS} 未超窗，"
            "不构成输入+输出合计超窗场景")
    if completion is None or completion <= 0:
        failures.append(f"completion_tokens 应为大于 0 的整数，实际={usage.get('completion_tokens')!r}")
    elif completion >= _REQUEST_COMPLETION_TOKENS:
        failures.append(
            f"completion_tokens={completion} 未从请求的 {_REQUEST_COMPLETION_TOKENS} 钳制")
    if prompt is not None and completion is not None:
        remaining = _CONTEXT_WINDOW - prompt
        if completion > remaining:
            failures.append(
                f"completion_tokens={completion} 超过实际窗口剩余空间 {remaining}，未正确钳制")
    if total is None:
        failures.append(f"total_tokens 缺失或不是整数：{usage.get('total_tokens')!r}")
    else:
        if prompt is not None and completion is not None and total != prompt + completion:
            failures.append(
                f"total_tokens={total} 应等于 prompt+completion={prompt + completion}")
        if total > _CONTEXT_WINDOW:
            failures.append(f"total_tokens={total} 超过窗口 {_CONTEXT_WINDOW}")
    return failures


def _validate_in_window(result: Dict[str, Any]) -> List[str]:
    failures: List[str] = []
    if result.get("status") != 200:
        failures.append(
            f"窗内 1M 请求 HTTP {result.get('status')}（应在 180s 内 200），"
            f"error={result.get('error')!r}，响应={result.get('text', '')[:500]!r}")
        return failures
    if (result.get("elapsed") or 0) > _REQUEST_TIMEOUT:
        failures.append(
            f"窗内 1M 请求耗时 {result['elapsed']:.3f}s，超过 {_REQUEST_TIMEOUT}s 响应上限")
    data = result.get("data")
    if not isinstance(data, dict):
        failures.append("响应不是合法 JSON 对象")
        return failures
    if data.get("error"):
        failures.append(f"HTTP 200 但包含 error：{data['error']!r}")
    if not result.get("choices"):
        failures.append("choices 缺失或为空")
    usage = result.get("usage")
    if not isinstance(usage, dict) or not usage:
        failures.append("缺少 usage 对象，无法确认窗内请求计量")
        return failures
    prompt = _integer(usage.get("prompt_tokens"))
    completion = _integer(usage.get("completion_tokens"))
    total = _integer(usage.get("total_tokens"))
    if prompt is None or prompt < _MIN_NEAR_1M_PROMPT_TOKENS:
        failures.append(
            f"usage.prompt_tokens={usage.get('prompt_tokens')!r}，"
            f"应为至少 {_MIN_NEAR_1M_PROMPT_TOKENS} 的近 1M 输入整数")
    elif prompt + _IN_WINDOW_COMPLETION_TOKENS > _CONTEXT_WINDOW:
        failures.append(
            f"prompt+max_completion_tokens={prompt + _IN_WINDOW_COMPLETION_TOKENS} "
            f"超过窗口 {_CONTEXT_WINDOW}，不再是窗内 prefill 场景")
    if completion is None or completion <= 0:
        failures.append(f"completion_tokens 应为大于 0 的整数，实际={usage.get('completion_tokens')!r}")
    elif completion > _IN_WINDOW_COMPLETION_TOKENS:
        failures.append(
            f"completion_tokens={completion} 超过请求预算 {_IN_WINDOW_COMPLETION_TOKENS}")
    if total is None:
        failures.append(f"total_tokens 缺失或不是整数：{usage.get('total_tokens')!r}")
    else:
        if prompt is not None and completion is not None and total != prompt + completion:
            failures.append(
                f"total_tokens={total} 应等于 prompt+completion={prompt + completion}")
        if total > _CONTEXT_WINDOW:
            failures.append(f"total_tokens={total} 超过窗口 {_CONTEXT_WINDOW}，不再是窗内场景")
    return failures


def _validate_input_overflow(result: Dict[str, Any]) -> List[str]:
    failures: List[str] = []
    if result.get("status") != 400:
        failures.append(
            f"输入自身超过窗口时 HTTP {result.get('status')}（应 400，不得钳制放行或挂起），"
            f"error={result.get('error')!r}，响应={result.get('text', '')[:500]!r}")
        return failures
    data = result.get("data")
    if not isinstance(data, dict):
        failures.append("400 响应不是合法 JSON 对象")
        return failures
    error = data.get("error")
    if not isinstance(error, dict):
        failures.append(f"400 响应缺少 error 对象：{error!r}")
        return failures
    if error.get("type") != "invalid_request_error":
        failures.append(
            f"error.type={error.get('type')!r}（应为 invalid_request_error；"
            f"code={error.get('code')!r} 不能替代 type）")
    message = error.get("message")
    lowered = str(message or "").lower()
    if not message or "token" not in lowered or not any(
            marker in lowered for marker in ("length", "limit", "context", "maximum", "requested")):
        failures.append(f"error.message 未明确表达 token/context 长度超限：{message!r}")
    normalized = str(message or "").replace(",", "")

    def has_number(number: int) -> bool:
        return re.search(rf"(?<!\d){number}(?!\d)", normalized) is not None

    if not has_number(_INPUT_OVERFLOW_TOKENS):
        failures.append(
            f"error.message 应包含实际输入量 {_INPUT_OVERFLOW_TOKENS}，实际={message!r}")
    if not has_number(_CONTEXT_WINDOW):
        failures.append(
            f"error.message 应与官方一致包含模型总窗 {_CONTEXT_WINDOW}，实际={message!r}")
    if has_number(_LEGACY_INPUT_LIMIT):
        failures.append(
            f"error.message 不得继续把旧输入帽 {_LEGACY_INPUT_LIMIT} 作为上限，实际={message!r}")
    if result.get("choices"):
        failures.append(f"输入自身超窗仍返回生成 choices：{result['choices']!r}")
    return failures


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    if len(rounds) != 1:
        failures.append(f"实际执行 {len(rounds)} 轮，应执行 1 轮")
    last = rounds[-1] if rounds else {}
    _JYWL207_RECORDER.append({
        "cid": case["cid"], "title": case["title"], "ref": case["ref"],
        "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": "chat", "path": _CHAT_PATH,
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"), "elapsed": last.get("elapsed") or 0,
    })
    if failures:
        test_logger.info("AGDC2-207 验证失败: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, f"{case['title']} 断言失败:\n" + "\n".join(failures)


@pytest.mark.jywl_agdc2_207
class TestJywlAGDC2_207:
    """AGDC2-207：输出钳制、窗内 prefill 及输入自身超限拒绝。"""

    def test_input_plus_completion_over_context_clamps_to_remaining(
            self, api_client: ModelAPIClient, test_logger):
        global _CURRENT_LOGGER
        _CURRENT_LOGGER = test_logger
        case = {
            "cid": "JY207-CLAMP",
            "title": "AGDC2-207：input+max_completion_tokens 超窗时自动钳制并放行",
            "ref": "AGDC2-207 超窗条目；严格 HTTP 200+剩余空间钳制",
            "expect": (
                f"4,193,800 个哈字，黄金 prompt 参考 {_GOLDEN_PROMPT_TOKENS:,}；"
                "以实测近 1M prompt 判定输入窗内且 input+mct=1024 超窗；HTTP 200；"
                "completion>0、<1024 且不超过实际窗口剩余空间；total=输入+输出且<=1,048,576；"
                "choices 非空、finish_reason=length；黄金偏差仅提示，不作功能失败"),
            "scene": "近 1M input + max_completion_tokens=1024 合计超窗，按实测 usage 验证钳制",
        }
        payload = _payload(api_client)
        result = _post(api_client, payload, case["scene"])
        failures = _validate(result)
        _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if failures else "PASS"
        _PENDING_ROUNDS[-1]["failures"] = list(failures)
        _finish(case, failures, test_logger)

    def test_in_window_1m_request_completes_without_prefill_hang(
            self, api_client: ModelAPIClient, test_logger):
        global _CURRENT_LOGGER
        _CURRENT_LOGGER = test_logger
        case = {
            "cid": "JY207-PREFILL",
            "title": "AGDC2-207：窗内 1M 请求不得发生 prefill 级挂起",
            "ref": "AGDC2-207 prefill 条目；窗内 mct=4 也曾 900.2s 无响应，独立于超窗钳制",
            "expect": (
                "system 连续数数指令+and 重复 1,048,400 次，按实测近 1M prompt 确保 mct=4 窗内；"
                "180s 内 HTTP 200；completion>0且<=4；total=输入+输出且<=1,048,576；"
                "choices 非空；无响应、400、超预算或字段非法均 FAIL"),
            "scene": "近 1M 窗内 input + max_completion_tokens=4，验证 prefill 不挂起",
        }
        payload = _in_window_payload(api_client)
        result = _post(api_client, payload, case["scene"])
        failures = _validate_in_window(result)
        _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if failures else "PASS"
        _PENDING_ROUNDS[-1]["failures"] = list(failures)
        _finish(case, failures, test_logger)

    def test_input_tokens_alone_over_context_returns_invalid_request_error(
            self, api_client: ModelAPIClient, test_logger):
        global _CURRENT_LOGGER
        _CURRENT_LOGGER = test_logger
        case = {
            "cid": "JY207-INPUT-OVERFLOW",
            "title": "AGDC2-207：输入自身超过上下文窗口时返回 invalid_request_error",
            "ref": "AGDC2-207 输入超限条目；输入 1,048,653 tokens 本身已超窗，区别于输入+输出超窗钳制",
            "expect": (
                "hi 重复 1,048,560 次，输入自身 1,048,653 tokens；HTTP 400；"
                "error.type=invalid_request_error；error.message 必须包含实际输入量 "
                "1,048,653 和官方总窗 1,048,576，不得继续报旧输入帽 1,048,570；"
                "不得返回生成 choices；decode_worker_failed_to_start 仅可作为 code"),
            "scene": "输入自身=1,048,653 tokens 超过窗口，max_completion_tokens=1024，应 400",
        }
        payload = _input_overflow_payload(api_client)
        result = _post(api_client, payload, case["scene"])
        failures = _validate_input_overflow(result)
        _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if failures else "PASS"
        _PENDING_ROUNDS[-1]["failures"] = list(failures)
        _finish(case, failures, test_logger)
