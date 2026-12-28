"""磐桓工单 AGDC2-143 官号行为一致性核验套件（24 个独立用例）。

按用户指定规则：一个客户问题可对应多个用例，但一个用例只能归属一个
客户问题；标题包含工单号、问题编号和场景编号。原始 WARN 报告与产品
经理口径只作场景来源，以下预期以 2026-12-28 智谱官方 glm-5.3 实测为准：

- BILL-009：max_tokens=64 限制思考+正文总预算，finish=length 且
  completion_tokens=64；不要求正文必须为空。
- BILL-010：max_completion_tokens 不限制总输出，max_tokens 才限制总量。
- FUNC-010：按用户最新指定的实测口径，Anthropic count_tokens 返回 HTTP 200
  且 JSON 含非负整数 input_tokens；FUNC-011 仍按官方 404 JSON 校验。
- FUNC-012：12 个独立端点场景。最新官方较旧截图有三处变化：空 body
  embeddings=400（不再 200）、images/generation=404（不再 500）、模型
  子路径 HTTP 200 但 body.code=404/success=false。其余保持：/v1/embeddings
  按供应商实测 400 code=1213、错误版本路径按供应商实测 404（/v2）、
  moderations 400、audio 400、fine_tuning 404、不存在路径 404。
- FUNC-040/041：temperature=2.5、top_p=1.5/-0.5 均 HTTP 200 接受。
- FUNC-044：stop=["乙"] 后 content="" 且 finish_reason=stop，不再按客户
  旧期望「甲、」断言。
- FUNC-045：n=2 官方仍静默返回单个 choices，不能断言 choices=2。
- FUNC-046：按客户支持返回对数概率的预期，HTTP 200 且 choice.logprobs.content
  为非空数组，元素含 token 和数值型 logprob；message.logprobs 可为空。
- FUNC-065：双预算同传按 max_tokens=64 截断，不按 max_completion_tokens=8。
- FUNC-067：不验证官方，按产品经理口径要求 1s 内 HTTP 400、code=1261、
  message 含 Prompt 超长。

不纳入 FUNC-040/041 之外的 seed 幂等、FUNC-047、FUNC-085、FUNC-092/093
等未指定场景。默认收集排除，不进 SPECIFIC_TEST；全轮次生成 HTML+MD。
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
_CURRENT_LOGGER = None


def _full_url(api_client: ModelAPIClient, path: str,
              anthropic: bool = False, unversioned: bool = False) -> str:
    if anthropic or unversioned:
        return f"{api_client.base_url}/{path.lstrip('/')}"
    if path == "embeddings":
        return f"{api_client.base_url}/embeddings"
    if path.startswith("v1/"):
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
            _CURRENT_LOGGER, payload.get("messages") or [payload],
            {"endpoint": "/" + path.lstrip("/"), "scene": _CURRENT_SCENE})
    else:
        _CURRENT_LOGGER.info(f"[{_CURRENT_SCENE}] {method} {url}，"
                             f"body类型={type(payload).__name__}")
    started = time.time()
    try:
        if method == "GET":
            resp = api_client.session.get(url, headers=headers, timeout=timeout)
        elif raw is not None:
            resp = api_client.session.post(url, data=raw, headers=headers,
                                           timeout=timeout)
        else:
            resp = api_client.session.post(url, json=payload,
                                           headers=headers, timeout=timeout)
    except Exception as exc:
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
        "cid": cid, "rule": rule, "title": title, "protocol": protocol,
        "path": path, "expect": expect,
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": last.get("endpoint"), "req_body": last.get("req_body"),
        "resp_body": last.get("resp_body"), "status": last.get("status"),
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
        failures.append(f"[{tag}] 请求异常: {result['error']}（应 HTTP {expected}）")
    elif result["status"] != expected:
        failures.append(f"[{tag}] HTTP {result['status']}（官号应 {expected}），"
                        f"响应截400={result['text'][:400]!r}")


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
                  unversioned: bool = False) -> Dict[str, Any]:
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
    return result


def _chat_payload(model_name: str, content: str = "只输出：OK", **kwargs) -> Dict[str, Any]:
    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": content}],
        "max_tokens": 16,
        "stream": False,
    }
    payload.update(kwargs)
    return payload


def _finish_p12(cid: str, title: str, path: str, expect: str,
                failures: List[str], test_logger) -> None:
    _finish(cid, "FUNC-012 未实现端点行为",
            f"[AGDC2-143][FUNC-012][{cid}] {title}", "chat", path,
            expect, failures, test_logger)


class TestPanhAGDC2_143:
    """磐桓 AGDC2-143：24 个独立问题场景。"""

    @pytest.mark.panh_agdc2_143
    def test_01_bill009_max_tokens_total_budget(self, api_client, test_logger):
        fail: List[str] = []
        payload = _chat_payload(api_client.model_name, "写一首很长的诗",
                                max_tokens=64)
        result = _run_scenario(api_client, test_logger, fail,
                               "BILL-009 max_tokens=64", "chat/completions", 200,
                               payload)
        usage = result["usage"]
        completion = usage.get("completion_tokens")
        if result["status"] == 200:
            if result["finish"] != "length":
                fail.append(f"[BILL-009] finish={result['finish']!r}（应 length）")
            if completion != 64 or type(completion) is not int:
                fail.append(f"[BILL-009] completion_tokens={completion!r}（思考+正文总预算应64）")
        _finish("BILL-009", "BILL-009 max_tokens 总预算",
                "[AGDC2-143][BILL-009][P01] max_tokens 限制思考+正文总量",
                "chat", "/v1/chat/completions",
                "HTTP 200、finish=length、completion_tokens=64；正文允许为空",
                fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_02_bill010_token_limit_aliases(self, api_client, test_logger):
        fail: List[str] = []
        base_payload = {
            "model": api_client.model_name,
            "messages": [{"role": "user", "content": "请写一首诗，以雪天为主题"}],
            "temperature": 1.0,
            "stream": False,
        }
        for field in ("max_completion_tokens", "max_tokens"):
            payload = dict(base_payload, **{field: 8})
            result = _run_scenario(api_client, test_logger, fail,
                                   f"BILL-010 {field}=8", "chat/completions", 200,
                                   payload)
            usage = result["usage"]
            completion = usage.get("completion_tokens")
            if field == "max_completion_tokens":
                if result["finish"] != "stop":
                    fail.append(f"[BILL-010] finish={result['finish']!r}（不限制时应 stop）")
                if type(completion) is not int or completion <= 8:
                    fail.append(f"[BILL-010] completion={completion!r}（不限制应>8）")
                if not result["content"]:
                    fail.append("[BILL-010] 不限制时应自然完成且正文非空")
            else:
                if result["finish"] != "length":
                    fail.append(f"[BILL-010] finish={result['finish']!r}（max_tokens 应 length）")
                if completion != 8 or type(completion) is not int:
                    fail.append(f"[BILL-010] completion={completion!r}（max_tokens 应=8）")
        _finish("BILL-010", "BILL-010 输出预算字段差异",
                "[AGDC2-143][BILL-010][P02] max_completion_tokens 不限制，max_tokens 限制总量",
                "chat", "/v1/chat/completions",
                "max_completion_tokens=8 时 stop+completion>8+正文非空；max_tokens=8 时 length+completion=8",
                fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_03_func010_anthropic_count_tokens(self, api_client, test_logger):
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": "hello"}]}
        result = _run_scenario(api_client, test_logger, fail,
                               "FUNC-010 Anthropic count_tokens",
                               "anthropic/v1/messages/count_tokens", 200,
                               payload, anthropic=True)
        if result["status"] == 200:
            data = result.get("json")
            if not isinstance(data, dict):
                fail.append("[FUNC-010] HTTP 200 但响应不是 JSON 对象")
            else:
                input_tokens = data.get("input_tokens")
                if (isinstance(input_tokens, bool)
                        or not isinstance(input_tokens, int) or input_tokens < 0):
                    fail.append(
                        f"[FUNC-010] input_tokens 应为非负整数，实际={input_tokens!r}")
        _finish("FUNC-010", "FUNC-010 Anthropic count_tokens",
                "[AGDC2-143][FUNC-010][P03] Anthropic count_tokens 返回 JSON input_tokens",
                "anthropic", "/anthropic/v1/messages/count_tokens",
                "按客户原始预期及当前实测：HTTP 200，JSON 对象含非负整数 input_tokens",
                fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_04_func011_openai_count_tokens(self, api_client, test_logger):
        fail: List[str] = []
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": "hello"}]}
        _run_scenario(api_client, test_logger, fail,
                      "FUNC-011 OpenAI count_tokens", "messages/count_tokens", 404,
                      payload, require_json_error=True)
        _finish("FUNC-011", "FUNC-011 OpenAI count_tokens",
                "[AGDC2-143][FUNC-011][P04] OpenAI count_tokens 官方 404 JSON",
                "chat", "/v1/messages/count_tokens",
                "官方当前 404 且为可解析 JSON 错误体；不要求 input_tokens",
                fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_05_p12_chat_normal(self, api_client, test_logger):
        fail: List[str] = []
        _run_scenario(api_client, test_logger, fail, "P12-01 chat normal",
                      "chat/completions", 200, _chat_payload(api_client.model_name))
        _finish_p12("P12-01", "Chat 正常对照 HTTP 200", "/v1/chat/completions",
                    "正常 Chat 请求 HTTP 200", fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_06_p12_embeddings_messages_input(self, api_client, test_logger):
        fail: List[str] = []
        base = {"model": api_client.model_name, "input": "hello", "max_tokens": 16}
        _run_scenario(api_client, test_logger, fail,
                      "P12-02 embeddings messages+input", "v1/embeddings", 400,
                      dict(base, messages=[{"role": "user", "content": "hello"}]))
        _finish_p12("P12-02", "embeddings messages+input 参数错误 400",
                    "/v1/embeddings", "messages+input 参数组合 HTTP 400", fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_07_p12_embeddings_empty_messages(self, api_client, test_logger):
        fail: List[str] = []
        base = {"model": api_client.model_name, "input": "hello", "max_tokens": 16}
        _run_scenario(api_client, test_logger, fail,
                      "P12-03 embeddings messages=[]", "v1/embeddings", 400,
                      dict(base, messages=[]))
        _finish_p12("P12-03", "embeddings messages=[] 参数错误 400",
                    "/v1/embeddings", "messages=[] HTTP 400", fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_08_p12_embeddings_empty_body(self, api_client, test_logger):
        fail: List[str] = []
        _run_scenario(api_client, test_logger, fail,
                      "P12-04 embeddings 空 body", "v1/embeddings", 400, raw="")
        _finish_p12("P12-04", "embeddings 空 body 400（最新官方）",
                    "/v1/embeddings", "空 body 当前官方 HTTP 400，不再按旧截图 200",
                    fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_09_p12_embeddings_wrong_version(self, api_client, test_logger):
        fail: List[str] = []
        payload = {"model": api_client.model_name, "input": "hello", "max_tokens": 16}
        result = _run_scenario(api_client, test_logger, fail,
                               "P12-05 embeddings /v1 实测 400", "v1/embeddings", 400,
                               payload)
        if result["status"] == 400:
            data = result.get("json")
            if not isinstance(data, dict):
                fail.append("[P12-05] 400 响应不是 JSON 对象")
            else:
                error = data.get("error")
                if not isinstance(error, dict):
                    fail.append("[P12-05] 400 响应缺 error 对象")
                else:
                    if str(error.get("code")) != "1213":
                        fail.append(f"[P12-05] error.code={error.get('code')!r}（应1213）")
                    if "未正常接收到prompt参数" not in str(error.get("message") or ""):
                        fail.append(f"[P12-05] error.message={error.get('message')!r}（应含未正常接收到prompt参数）")
        _finish_p12("P12-05", "embeddings /v1 实测 400 code=1213",
                    "/v1/embeddings",
                    "按供应商实测：HTTP 400，error.code=1213，"
                    "error.message 含未正常接收到prompt参数",
                    fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_10_p12_chat_wrong_version(self, api_client, test_logger):
        fail: List[str] = []
        result = _run_scenario(api_client, test_logger, fail,
                               "P12-06 chat 错误版本段 /v2", "v2/chat/completions", 404,
                               _chat_payload(api_client.model_name),
                               unversioned=True, require_json_error=True)
        if result["status"] == 404:
            data = result.get("json")
            if not isinstance(data, dict):
                fail.append("[P12-06] 404 响应不是 JSON 对象")
            else:
                error = data.get("error")
                if not isinstance(error, dict):
                    fail.append("[P12-06] 404 响应缺 error 对象")
                else:
                    if error.get("type") != "invalid_request_error":
                        fail.append(f"[P12-06] error.type={error.get('type')!r}（应 invalid_request_error）")
                    message = str(error.get("message") or "")
                    if "Invalid URL" not in message or "/v2/chat/completions" not in message:
                        fail.append(f"[P12-06] error.message={message!r}（应含 Invalid URL 和 /v2/chat/completions）")
        _finish_p12("P12-06", "chat 错误版本段 /v2 实测 404 JSON",
                    "/v2/chat/completions",
                    "按供应商实测：HTTP 404 JSON，error.type=invalid_request_error，"
                    "message 含 Invalid URL 和 /v2/chat/completions",
                    fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_11_p12_moderations(self, api_client, test_logger):
        fail: List[str] = []
        _run_scenario(api_client, test_logger, fail,
                      "P12-07 moderations", "moderations", 400,
                      {"model": api_client.model_name, "input": "hello"},
                      require_json_error=True)
        _finish_p12("P12-07", "moderations 参数错误 400", "/v1/moderations",
                    "moderations 当前官方 HTTP 400", fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_12_p12_images_generation(self, api_client, test_logger):
        fail: List[str] = []
        _run_scenario(api_client, test_logger, fail,
                      "P12-08 images/generation", "images/generation", 404,
                      {"model": api_client.model_name, "prompt": "a cat"},
                      require_json_error=True)
        _finish_p12("P12-08", "images/generation 当前官方 404",
                    "/v1/images/generation", "当前官方 HTTP 404 JSON，不再按旧截图 500",
                    fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_13_p12_audio_transcriptions(self, api_client, test_logger):
        fail: List[str] = []
        _run_scenario(api_client, test_logger, fail,
                      "P12-09 audio/transcriptions", "audio/transcriptions", 400,
                      {"model": api_client.model_name, "file": "x"})
        _finish_p12("P12-09", "audio/transcriptions 参数错误 400",
                    "/v1/audio/transcriptions", "audio/transcriptions HTTP 400",
                    fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_14_p12_fine_tuning_jobs(self, api_client, test_logger):
        fail: List[str] = []
        _run_scenario(api_client, test_logger, fail,
                      "P12-10 fine_tuning/jobs", "fine_tuning/jobs", 404,
                      {"model": api_client.model_name, "training_file": "file-x"},
                      require_json_error=True)
        _finish_p12("P12-10", "fine_tuning/jobs 未实现 404",
                    "/v1/fine_tuning/jobs", "fine_tuning/jobs HTTP 404 JSON",
                    fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_15_p12_nonexistent_path(self, api_client, test_logger):
        fail: List[str] = []
        _run_scenario(api_client, test_logger, fail,
                      "P12-11 纯不存在路径", "this_endpoint_does_not_exist", 404,
                      require_json_error=True)
        _finish_p12("P12-11", "纯不存在路径 404 JSON",
                    "/v1/this_endpoint_does_not_exist", "不存在路径 HTTP 404 JSON",
                    fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_16_p12_model_subpath(self, api_client, test_logger):
        fail: List[str] = []
        result = _run_scenario(api_client, test_logger, fail,
                               "P12-12 模型子路径", f"models/{api_client.model_name}/xxx",
                               200, method="GET")
        if result["status"] == 200:
            data = result.get("json")
            if not isinstance(data, dict):
                fail.append("[P12-12] HTTP 200 但 body 不是 JSON 对象")
            else:
                if data.get("code") != 404:
                    fail.append(f"[P12-12] body.code={data.get('code')!r}（官号应404）")
                if data.get("success") is not False:
                    fail.append(f"[P12-12] body.success={data.get('success')!r}（应 False）")
        _finish_p12("P12-12", "模型子路径 HTTP 200 但 body.code=404",
                    f"/v1/models/{api_client.model_name}/xxx",
                    "HTTP 200 且 body.code=404、success=false（与官号完整响应一致）",
                    fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_17_func040_temperature_out_of_range(self, api_client, test_logger):
        fail: List[str] = []
        _run_scenario(api_client, test_logger, fail,
                      "FUNC-040 temperature=2.5", "chat/completions", 200,
                      _chat_payload(api_client.model_name, temperature=2.5))
        _finish("FUNC-040.t25", "FUNC-040.t25 temperature 越界",
                "[AGDC2-143][FUNC-040.t25][P17] temperature=2.5 官方接受 200",
                "chat", "/v1/chat/completions", "官方当前 HTTP 200 接受，不要求 400",
                fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_18_func041_top_p_15(self, api_client, test_logger):
        fail: List[str] = []
        _run_scenario(api_client, test_logger, fail,
                      "FUNC-041 top_p=1.5", "chat/completions", 200,
                      _chat_payload(api_client.model_name, top_p=1.5))
        _finish("FUNC-041.p15", "FUNC-041.p15 top_p 越界",
                "[AGDC2-143][FUNC-041.p15][P18] top_p=1.5 官方接受 200",
                "chat", "/v1/chat/completions", "官方当前 HTTP 200 接受，不要求 400",
                fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_19_func041_top_p_negative(self, api_client, test_logger):
        fail: List[str] = []
        _run_scenario(api_client, test_logger, fail,
                      "FUNC-041 top_p=-0.5", "chat/completions", 200,
                      _chat_payload(api_client.model_name, top_p=-0.5))
        _finish("FUNC-041.pn", "FUNC-041.pn top_p 越界",
                "[AGDC2-143][FUNC-041.pn][P19] top_p=-0.5 官方接受 200",
                "chat", "/v1/chat/completions", "官方当前 HTTP 200 接受，不要求 400",
                fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_20_func044_stop_empty_content(self, api_client, test_logger):
        fail: List[str] = []
        payload = _chat_payload(api_client.model_name, "请只输出：甲、乙、丙，不要输出其他内容。",
                                stop=["乙"], temperature=0, max_tokens=64)
        result = _run_scenario(api_client, test_logger, fail,
                               "FUNC-044 stop 命中", "chat/completions", 200, payload)
        if result["status"] == 200:
            if result["content"] != "":
                fail.append(f"[FUNC-044] content={result['content']!r}（官号应为空）")
            if result["finish"] != "stop":
                fail.append(f"[FUNC-044] finish={result['finish']!r}（应 stop）")
        _finish("FUNC-044.s", "FUNC-044.s stop 命中",
                "[AGDC2-143][FUNC-044.s][P20] stop 命中后空正文",
                "chat", "/v1/chat/completions",
                "stop=[乙] 时 content='' 且 finish_reason=stop，与当前官方一致",
                fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_21_func045_single_choice(self, api_client, test_logger):
        fail: List[str] = []
        payload = _chat_payload(api_client.model_name, n=2, temperature=0)
        result = _run_scenario(api_client, test_logger, fail,
                               "FUNC-045 n=2", "chat/completions", 200, payload)
        if result["status"] == 200:
            choices = (result.get("json") or {}).get("choices") or []
            if len(choices) != 1:
                fail.append(f"[FUNC-045] choices 长度={len(choices)}（官号静默返回 1）")
        _finish("FUNC-045", "FUNC-045 n=2 多候选",
                "[AGDC2-143][FUNC-045][P21] n=2 静默返回单候选",
                "chat", "/v1/chat/completions", "HTTP 200 且 choices 长度=1，与官方一致",
                fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_22_func046_logprobs_supported(self, api_client, test_logger):
        fail: List[str] = []
        payload = _chat_payload(api_client.model_name, max_tokens=16,
                                logprobs=True, top_logprobs=1, temperature=0)
        result = _run_scenario(api_client, test_logger, fail,
                               "FUNC-046 logprobs 支持返回", "chat/completions", 200,
                               payload)
        if result["status"] == 200:
            choices = (result.get("json") or {}).get("choices") or []
            if not choices:
                fail.append("[FUNC-046] HTTP 200 但 choices 为空")
            else:
                logprobs = choices[0].get("logprobs")
                content = (logprobs or {}).get("content")
                if not isinstance(content, list) or not content:
                    fail.append(
                        f"[FUNC-046] logprobs.content 应为非空数组，实际={content!r}")
                else:
                    for item in content:
                        if not isinstance(item, dict):
                            fail.append(f"[FUNC-046] logprobs.content 元素应为对象: {item!r}")
                            continue
                        token = item.get("token")
                        logprob = item.get("logprob")
                        if not isinstance(token, str) or not token:
                            fail.append(f"[FUNC-046] logprobs token 应为非空字符串: {token!r}")
                        if (isinstance(logprob, bool)
                                or not isinstance(logprob, (int, float))):
                            fail.append(
                                f"[FUNC-046] logprob 应为数值，实际={logprob!r}")
        _finish("FUNC-046", "FUNC-046 logprobs 支持情况",
                "[AGDC2-143][FUNC-046][P22] logprobs=true 支持返回对数概率",
                "chat", "/v1/chat/completions",
                "HTTP 200；choices[0].logprobs.content 为非空数组，"
                "元素含非空 token 和数值型 logprob；message.logprobs 可为空",
                fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_24_func065_max_tokens_precedence(self, api_client, test_logger):
        fail: List[str] = []
        payload = _chat_payload(api_client.model_name, "写一首很长的诗",
                                max_tokens=64, max_completion_tokens=8)
        result = _run_scenario(api_client, test_logger, fail,
                               "FUNC-065 双输出预算", "chat/completions", 200, payload)
        completion = result["usage"].get("completion_tokens")
        if result["status"] == 200:
            if result["finish"] != "length":
                fail.append(f"[FUNC-065] finish={result['finish']!r}（应 length）")
            if completion != 64 or type(completion) is not int:
                fail.append(f"[FUNC-065] completion={completion!r}（应按 max_tokens=64）")
        _finish("FUNC-065", "FUNC-065 双输出预算优先级",
                "[AGDC2-143][FUNC-065][P24] 双预算按 max_tokens=64 截断",
                "chat", "/v1/chat/completions",
                "max_tokens=64 与 max_completion_tokens=8 同传时 completion=64、finish=length",
                fail, test_logger)

    @pytest.mark.panh_agdc2_143
    def test_25_func067_oversize_input_fast_400(self, api_client, test_logger):
        fail: List[str] = []
        global _CURRENT_SCENE, _CURRENT_LOGGER
        _CURRENT_SCENE = "FUNC-067 超窗口输入"
        _CURRENT_LOGGER = test_logger
        content = "长" * 1150000
        payload = {"model": api_client.model_name,
                   "messages": [{"role": "user", "content": content}],
                   "stream": False}
        started = time.time()
        result = _request(api_client, "chat/completions", payload,
                          timeout=5, log_full=False)
        elapsed = time.time() - started
        test_logger.info(f"[FUNC-067] 输入字符={len(content)}，HTTP "
                         f"{result['status']}，耗时={elapsed:.3f}s，"
                         f"响应截400={result['text'][:400]!r}")
        _expect_status(fail, "FUNC-067", result, 400)
        if elapsed > 1.0:
            fail.append(f"[FUNC-067] 响应耗时 {elapsed:.3f}s > 1.000s（应 1s 内 400）")
        error = (result.get("json") or {}).get("error")
        if result["status"] == 400:
            if not isinstance(error, dict):
                fail.append("[FUNC-067] 400 响应缺 error 对象")
            else:
                if str(error.get("code")) != "1261":
                    fail.append(f"[FUNC-067] error.code={error.get('code')!r}（应1261）")
                if "Prompt 超长" not in str(error.get("message") or ""):
                    fail.append("[FUNC-067] error.message 应含 Prompt 超长")
        _finish("FUNC-067", "FUNC-067 超窗口输入",
                "[AGDC2-143][FUNC-067][P25] 约 115 万汉字输入应 1s 内 400",
                "chat", "/v1/chat/completions",
                "1s 内 HTTP 400，error.code=1261、message 含 Prompt 超长",
                fail, test_logger)
