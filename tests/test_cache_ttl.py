"""缓存 TTL 专项测试套件（94 个报告检查项 + 7 个计时/隔离场景）。

报告来源：ones工单/杭州耘擎智联/AGDC2-75/九章kimi-k3测试报告_
20261119-192419.html。完整回放其中 94 个缓存检查项（上下文缓存、
通用协议完整性、缓存响应头、缓存真实性），不因 test_yqzl_agdc2_75.py
已有覆盖而删减。原报告 PASS 按通过语义断言，FAIL 按应有行为验证并
复现缺陷，REVIEW 只留证不强判；TTL 报告项不重复历史等待，真实计时由
本套件 7 个专项场景负责：

1. 5m 存活期内再次请求应命中；
2. 5m 恰好 300s 时再次请求应命中；
3. 5m 空闲 301s 后原缓存应失效；
4. 180s 第一次回读续期、360s 第二次回读续期、540s 第三次回读仍应命中（覆盖两次续期，超过第一次续期到期点）；
5. 1h 空闲 360s（超过 5m、小于 1h）仍应命中；
6. 1h 内命中，超过 3600s 后失效（3601s）；
7. key1 写入并命中后，key2 同请求不得命中 key1 缓存（租户隔离）。

所有专项均为 Chat 非流式，prompt_cache_options.mode=implicit，使用运行时
唯一 220 条库存记录前缀。真实计时采用 time.monotonic()，等待完整响应后
开始计算无活动时间。7 个专项均标记 slow_ttl。

报告：全轮次 recorder，conftest 会话末导出 cache_ttl_records.json，并由
base/cache_ttl_html_report.py 生成 CYTS 同款专属 HTML+MD。Jenkins 仅
marker 执行，不进 SPECIFIC_TEST；TTL_API_KEY 仅第 7 场景读取，报告只用
key1/key2 和 $API_KEY/$TTL_API_KEY 别名，不保存真实鉴权头。
"""

import copy
import json
import os
import time
import uuid
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_CASES_PATH = __file__.replace("test_cache_ttl.py", "data/yqzl_agdc2_75_cases.json")
with open(_CASES_PATH, encoding="utf-8") as _f:
    _ALL_YQZL_CASES = json.load(_f)
_CACHE_CATEGORIES = {"上下文缓存", "通用协议完整性", "缓存响应头", "缓存真实性"}
CACHE_CASES = [c for c in _ALL_YQZL_CASES if c["category"] in _CACHE_CATEGORIES]
assert len(CACHE_CASES) == 94, len(CACHE_CASES)

_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""


# ---------------------------------------------------------------- 请求与计量


def _url(api_client: ModelAPIClient, endpoint: str) -> str:
    if endpoint == "responses":
        return f"{api_client.api_prefix}/responses"
    if endpoint == "anthropic":
        return f"{api_client.base_url}/anthropic/v1/messages"
    return f"{api_client.api_prefix}/chat/completions"


def _headers_for(api_client: ModelAPIClient, endpoint: str,
                 auth_env: str = "API_KEY") -> Dict[str, str]:
    key = os.environ.get(auth_env, "") if auth_env == "TTL_API_KEY" else api_client.api_key
    headers = {"Content-Type": "application/json"}
    if endpoint == "anthropic":
        headers["anthropic-version"] = "2023-06-01"
        if key:
            headers["x-api-key"] = key
    elif key:
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _msh_headers(headers: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in headers.items()
            if str(k).lower().startswith(("msh-", "x-msh-"))}


def _append_round(endpoint: str, payload: Dict[str, Any], out: Dict[str, Any],
                  wait_seconds: float = 0, auth_env: str = "API_KEY") -> None:
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": endpoint,
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"),
            "finish": out.get("finish"),
            "block_types": out.get("block_types"),
            "event_types": out.get("event_types"),
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:200],
            "text_head": (out.get("text") or "")[:400],
            "msh_headers": _msh_headers(out.get("headers") or {}),
            "done": out.get("done"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 2),
        "wait_seconds": round(wait_seconds, 3),
        "auth_env": auth_env,
    })


def _send(api_client: ModelAPIClient, endpoint: str, payload: Dict[str, Any],
          stream: bool, auth_env: str = "API_KEY") -> Dict[str, Any]:
    started = time.time()
    try:
        resp = api_client.session.post(
            _url(api_client, endpoint), json=payload,
            headers=_headers_for(api_client, endpoint, auth_env),
            timeout=api_client.timeout, stream=stream)
    except requests.RequestException as exc:
        return {"status": None, "headers": {}, "text": str(exc), "usage": {},
                "content": "", "reasoning": "", "block_types": [],
                "event_types": [], "finish": None, "elapsed": time.time() - started,
                "done": False}
    out: Dict[str, Any] = {
        "status": resp.status_code, "headers": dict(resp.headers), "text": "",
        "usage": {}, "content": "", "reasoning": "", "block_types": [],
        "event_types": [], "finish": None, "elapsed": 0, "done": False,
    }
    if not stream:
        out["text"] = resp.text
        try:
            data = resp.json()
        except ValueError:
            out["elapsed"] = time.time() - started
            return out
        out["usage"] = data.get("usage") or {}
        if endpoint == "chat":
            choices = data.get("choices") or []
            if choices:
                msg = choices[0].get("message") or {}
                out["content"] = str(msg.get("content") or "")
                out["reasoning"] = str(msg.get("reasoning_content") or "")
                out["finish"] = choices[0].get("finish_reason")
                out["tool_calls"] = msg.get("tool_calls") or []
        elif endpoint == "anthropic":
            for block in data.get("content") or []:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                out["block_types"].append(btype)
                if btype == "text":
                    out["content"] += str(block.get("text") or "")
                elif btype == "thinking":
                    out["reasoning"] += str(block.get("thinking") or "")
                elif btype == "tool_use":
                    out.setdefault("tool_calls", []).append(block)
            out["finish"] = data.get("stop_reason")
        else:
            for item in data.get("output") or []:
                if not isinstance(item, dict):
                    continue
                itype = item.get("type")
                out["block_types"].append(itype)
                if itype == "message":
                    for block in item.get("content") or []:
                        if isinstance(block, dict) and block.get("type") == "output_text":
                            out["content"] += str(block.get("text") or "")
                elif itype == "reasoning":
                    for block in item.get("content") or []:
                        if isinstance(block, dict):
                            out["reasoning"] += str(block.get("text") or "")
                    summary = item.get("summary")
                    if isinstance(summary, str):
                        out["reasoning"] += summary
                    elif isinstance(summary, list):
                        for block in summary:
                            if isinstance(block, dict):
                                out["reasoning"] += str(block.get("text") or "")
            out["finish"] = data.get("status")
        out["elapsed"] = time.time() - started
        return out

    raw_lines: List[str] = []
    for raw in resp.iter_lines():
        if raw:
            raw_lines.append(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
    out["text"] = "\n".join(raw_lines)
    if resp.status_code != 200:
        try:
            data = resp.json()
            out["usage"] = data.get("usage") or {}
        except ValueError:
            pass
        out["elapsed"] = time.time() - started
        return out
    for line in raw_lines:
        if not line.startswith("data:"):
            continue
        data_text = line[5:].strip()
        if data_text == "[DONE]":
            out["done"] = True
            continue
        try:
            frame = json.loads(data_text)
        except (ValueError, TypeError):
            continue
        if not isinstance(frame, dict):
            continue
        event_type = frame.get("type")
        if event_type:
            out["event_types"].append(event_type)
        if isinstance(frame.get("usage"), dict) and frame["usage"]:
            out["usage"].update(frame["usage"])
        if endpoint == "responses":
            if event_type == "response.output_text.delta":
                out["content"] += str(frame.get("delta") or "")
            elif event_type.startswith("response.reasoning"):
                out["reasoning"] += str(frame.get("delta") or "")
            elif event_type == "response.completed":
                response = frame.get("response") or {}
                out["finish"] = response.get("status")
                if isinstance(response.get("usage"), dict):
                    out["usage"].update(response["usage"])
        elif endpoint == "anthropic":
            if event_type == "content_block_start":
                out["block_types"].append((frame.get("content_block") or {}).get("type"))
            elif event_type == "content_block_delta":
                delta = frame.get("delta") or {}
                if delta.get("type") == "text_delta":
                    out["content"] += str(delta.get("text") or "")
                elif delta.get("type") == "thinking_delta":
                    out["reasoning"] += str(delta.get("thinking") or "")
            elif event_type == "message_delta":
                out["finish"] = (frame.get("delta") or {}).get("stop_reason")
        else:
            choices = frame.get("choices") or []
            if not choices:
                continue
            choice = choices[0]
            delta = choice.get("delta") or {}
            out["content"] += str(delta.get("content") or "")
            out["reasoning"] += str(delta.get("reasoning_content") or "")
            if choice.get("finish_reason"):
                out["finish"] = choice["finish_reason"]
            if delta.get("tool_calls"):
                out.setdefault("tool_calls", []).extend(delta["tool_calls"])
            if isinstance(choice.get("usage"), dict) and choice["usage"]:
                out["usage"].update(choice["usage"])
    out["elapsed"] = time.time() - started
    return out


def _header_int(headers: Dict[str, Any], name: str) -> Optional[int]:
    for key, value in headers.items():
        if key.lower() == name.lower():
            try:
                return int(str(value).strip())
            except (TypeError, ValueError):
                return None
    return None


def _cached_tokens(out: Dict[str, Any], endpoint: str) -> Optional[int]:
    usage = out.get("usage") or {}
    if endpoint == "chat":
        details = usage.get("prompt_tokens_details") or {}
        value = details.get("cached_tokens")
    elif endpoint == "responses":
        details = usage.get("input_tokens_details") or {}
        value = details.get("cached_tokens")
    else:
        value = usage.get("cache_read_input_tokens")
    return value if isinstance(value, int) else None


def _write_tokens(out: Dict[str, Any], endpoint: str, ttl: str) -> Optional[int]:
    usage = out.get("usage") or {}
    if endpoint == "chat":
        value = (usage.get("prompt_tokens_details") or {}).get("cache_write_tokens")
    elif endpoint == "responses":
        value = (usage.get("input_tokens_details") or {}).get("cache_write_tokens")
    else:
        value = usage.get("cache_creation_input_tokens")
        creation = usage.get("cache_creation") or {}
        value = creation.get(f"ephemeral_{ttl}_input_tokens", value)
    if isinstance(value, int):
        return value
    return _header_int(out.get("headers") or {}, f"Msh-Usage-Cache-Write-Tokens-{ttl}")


def _wait_until(target: float) -> None:
    time.sleep(max(0.0, target - time.monotonic()))


def _cache_payload(api_client: ModelAPIClient, ttl: str, tag: str) -> Dict[str, Any]:
    records = "\n".join(f"Warehouse item {i}: standard inventory record."
                        for i in range(220))
    return {
        "model": api_client.model_name,
        "max_completion_tokens": 512,
        "messages": [{"role": "user", "content": f"{tag}\n{records}\nReply OK only."}],
        "prompt_cache_options": {"mode": "implicit", "ttl": ttl},
        "stream": False,
    }


def _require_200(fail: List[str], tag: str, out: Dict[str, Any]) -> bool:
    if out["status"] != 200:
        fail.append(f"[{tag}] HTTP {out['status']}（应 200），{out['text'][:300]}")
        return False
    return True


def _require_hit(fail: List[str], tag: str, first: Dict[str, Any],
                 second: Dict[str, Any], ttl: str) -> None:
    if not _require_200(fail, tag, second):
        return
    pre_hit = _cached_tokens(first, "chat")
    hit = _cached_tokens(second, "chat")
    write = _write_tokens(first, "chat", ttl)
    second_write = _write_tokens(second, "chat", ttl)
    if pre_hit is None or hit is None or write is None or write <= 0:
        fail.append(f"[{tag}] 缓存计量不完整：前置={pre_hit!r}，命中={hit!r}，"
                    f"首次写入={write!r}")
        return
    if hit - pre_hit != write:
        fail.append(f"[{tag}] 命中 {hit} − 前置 {pre_hit} = {hit - pre_hit} "
                    f"!= 首次写入 {write}")
    if second_write != 0:
        fail.append(f"[{tag}] 纯回读不应重复写入，实际写入={second_write!r}")


def _require_miss(fail: List[str], tag: str, first: Dict[str, Any],
                  second: Dict[str, Any], ttl: str) -> None:
    if not _require_200(fail, tag, second):
        return
    pre_hit = _cached_tokens(first, "chat")
    hit = _cached_tokens(second, "chat")
    write = _write_tokens(first, "chat", ttl)
    second_write = _write_tokens(second, "chat", ttl)
    if pre_hit is None or hit is None or write is None or write <= 0:
        fail.append(f"[{tag}] 过期计量不完整：前置={pre_hit!r}，命中={hit!r}，"
                    f"首次写入={write!r}")
        return
    if hit - pre_hit >= write:
        fail.append(f"[{tag}] 原缓存已过期但仍完整命中：命中 {hit} − 前置 "
                    f"{pre_hit} = {hit - pre_hit}，首次写入={write}")
    if not isinstance(second_write, int) or second_write <= 0:
        fail.append(f"[{tag}] 过期后应重新写入，实际写入={second_write!r}")


def _write_once(api_client: ModelAPIClient, test_logger, ttl: str, tag: str,
                scene: str) -> Dict[str, Any]:
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    payload = _cache_payload(api_client, ttl, tag)
    TestLogger.log_request(
        test_logger, payload["messages"],
        {"endpoint": "/v1/chat/completions", "stream": False, "scene": scene})
    out = _send(api_client, "chat", payload, False)
    _append_round("chat", payload, out)
    return out


def _read_once(api_client: ModelAPIClient, test_logger, ttl: str, tag: str,
               scene: str, wait_seconds: float = 0) -> Dict[str, Any]:
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    payload = _cache_payload(api_client, ttl, tag)
    if wait_seconds > 0:
        _wait_until(time.monotonic() + wait_seconds)
    TestLogger.log_request(
        test_logger, payload["messages"],
        {"endpoint": "/v1/chat/completions", "stream": False, "scene": scene})
    out = _send(api_client, "chat", payload, False)
    _append_round("chat", payload, out, wait_seconds)
    return out


# ---------------------------------------------------------------- 用例收口


def _record(title: str, ref: str, expect: str, verdict: str,
            failures: List[str]) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _RECORDER.append({
        "title": title, "ref": ref, "expect": expect, "verdict": verdict,
        "failures": failures, "rounds": rounds,
        "endpoint": last.get("endpoint"), "req_body": last.get("req_body"),
        "resp_body": last.get("resp_body"), "status": last.get("status"),
        "elapsed": last.get("elapsed"),
    })


def _finish(title: str, ref: str, expect: str, verdict: str,
            failures: List[str], test_logger) -> None:
    _record(title, ref, expect, verdict, failures)
    if failures:
        for failure in failures:
            test_logger.info("  - %s", failure)
    if verdict == "FAIL":
        assert not failures, f"{title} 断言失败 {len(failures)} 项:\n" + "\n".join(failures)


# ---------------------------------------------------------------- 报告回放


def _replay_case(api_client: ModelAPIClient, case: Dict[str, Any], test_logger) -> None:
    global _CURRENT_SCENE
    failures: List[str] = []
    results = []
    for request in case["requests"]:
        payload = copy.deepcopy(request["payload"])
        payload["model"] = api_client.model_name
        _CURRENT_SCENE = f"{case['id']} 请求{request['n']}"
        out = _send(api_client, case["kind"], payload, case["stream"])
        _append_round(case["kind"], payload, out)
        results.append(out)

    cid = case["id"]
    if cid == "EX-CACHE-INVALID-ttl":
        for out in results:
            if not (400 <= out["status"] < 500):
                failures.append(f"非法 TTL 应 4xx，实际 HTTP {out['status']}")
    elif cid == "EX-CACHE-INVALID-mode":
        for out in results:
            if not (400 <= out["status"] < 500):
                failures.append(f"非法 mode 应 4xx，实际 HTTP {out['status']}（原缺陷复现）")
    elif cid == "CACHE-REPEAT":
        for out in results:
            _require_200(failures, cid, out)
        if results and (_cached_tokens(results[-1], "chat") or 0) < 256:
            failures.append("第二次起应出现 cached_tokens>=256 的明确命中")
    else:
        for out in results:
            _require_200(failures, cid, out)
        if case["category"] == "缓存响应头":
            if cid.endswith("-HEADERS"):
                for out in results:
                    for ttl in ("5m", "1h"):
                        value = _header_int(out["headers"], f"Msh-Usage-Cache-Write-Tokens-{ttl}")
                        if value is None or value < 0:
                            failures.append(f"{cid} 响应头 {ttl} 缺失或非负整数：{value!r}")
            elif cid.endswith("-CONSISTENCY"):
                for out in results:
                    values = [_header_int(out["headers"],
                                          f"Msh-Usage-Cache-Write-Tokens-{ttl}")
                              for ttl in ("5m", "1h")]
                    if any(value is None or value < 0 for value in values):
                        # 原报告缺少可比遥测时保留待复核，不将缺失误判为 0。
                        continue
                    for ttl, header_value in zip(("5m", "1h"), values):
                        body_value = _write_tokens(out, case["kind"], ttl)
                        if body_value is None:
                            continue
                        if header_value != body_value:
                            failures.append(
                                f"{cid} {ttl} 响应头写入 {header_value} != "
                                f"正文写入 {body_value}")
        elif case["category"] == "通用协议完整性":
            for out in results:
                if not out["usage"]:
                    failures.append(f"{cid} 缺少 usage")
                if case["stream"]:
                    if not out["done"]:
                        failures.append(f"{cid} 流式未以 [DONE] 结束")
                    if case["kind"] == "responses" and "response.completed" not in out["event_types"]:
                        failures.append(f"{cid} 缺少 response.completed")
                    if case["kind"] == "anthropic" and "message_stop" not in out["event_types"]:
                        failures.append(f"{cid} 缺少 message_stop")
                    if case["kind"] == "chat" and out["finish"] is None:
                        failures.append(f"{cid} 缺少 finish_reason")
                elif out["finish"] is None:
                    failures.append(f"{cid} 缺少结束状态")
        elif case["category"] == "缓存真实性":
            pass  # 原报告仅要求保存两次响应，无独立计费/缓存真实性证据。
        elif case["category"] == "上下文缓存":
            pass  # 原 TTL 报告项仅记录行为，本套件专项场景负责真实计时。

    verdict = "REVIEW" if case["badge"] == "REVIEW" and not failures else (
        "FAIL" if failures else "PASS")
    if case["category"] == "缓存响应头" and not results:
        verdict = "FAIL"
    _finish(case["title"], f"AGDC2-75 {cid}（原结论 {case['badge']}）",
            case["expect"], verdict, failures, test_logger)


class TestCacheTTL:
    @pytest.mark.cache_ttl
    @pytest.mark.parametrize("case", CACHE_CASES, ids=lambda c: c["id"])
    def test_report_cache_case(self, api_client, test_logger, case):
        _replay_case(api_client, case, test_logger)

    # ---------------------------------------------------------- 专项场景

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_01_ttl_5m_hit_within_lifetime(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "5m 存活期内首次写入")
        if _require_200(failures, "5m 首次写入", first):
            second = _read_once(api_client, test_logger, "5m", tag, "5m 存活期内回读")
            _require_hit(failures, "5m 存活期内回读", first, second, "5m")
        _finish("5m 存活期内再次请求应命中", "专项场景1", "HTTP 200 且命中−前置命中==写入量，纯读不重复写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_02_ttl_5m_hit_at_exact_300s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "5m 恰好 300s 首次写入")
        if _require_200(failures, "5m 300s 首次写入", first):
            second = _read_once(api_client, test_logger, "5m", tag, "5m 恰好 300s 回读", 300)
            _require_hit(failures, "5m 恰好 300s 回读", first, second, "5m")
        _finish("5m 恰好 300s 再次请求应命中", "专项场景2", "等待 300s 后命中−前置命中==写入量",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_03_ttl_5m_expires_at_301s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "5m 301s 首次写入")
        if _require_200(failures, "5m 301s 首次写入", first):
            second = _read_once(api_client, test_logger, "5m", tag, "5m 301s 回读", 301)
            _require_miss(failures, "5m 301s 原缓存失效", first, second, "5m")
        _finish("5m 空闲 301s 原缓存应失效", "专项场景3", "等待 301s 后不得完整命中，且应重新写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_04_ttl_5m_renewed_twice_hit_at_540s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "5m 续期首次写入")
        if _require_200(failures, "5m 续期首次写入", first):
            second = _read_once(api_client, test_logger, "5m", tag, "180s 第一次回读续期", 180)
            _require_hit(failures, "180s 第一次回读续期", first, second, "5m")
            third = _read_once(api_client, test_logger, "5m", tag, "360s 第二次回读续期", 180)
            _require_hit(failures, "360s 第二次回读续期", first, third, "5m")
            fourth = _read_once(api_client, test_logger, "5m", tag, "540s 两次续期内回读", 180)
            _require_hit(failures, "540s 两次续期内回读", first, fourth, "5m")
        _finish("180s/360s 两次续期后 540s 仍应命中", "专项场景4",
                "180s 第一次续期、360s 第二次续期后，540s（超过第一次续期到期点）仍命中",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_05_ttl_1h_hit_after_360s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "1h", tag, "1h 360s 首次写入")
        if _require_200(failures, "1h 360s 首次写入", first):
            second = _read_once(api_client, test_logger, "1h", tag, "1h 360s 回读", 360)
            _require_hit(failures, "1h 360s 回读", first, second, "1h")
        _finish("1h 超过 5m 小于 1h 仍应命中", "专项场景5", "等待 360s 后命中−前置命中==写入量",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_06_ttl_1h_hit_within_and_expired_after_3601s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "1h", tag, "1h 首次写入")
        if _require_200(failures, "1h 首次写入", first):
            second = _read_once(api_client, test_logger, "1h", tag, "1h 内回读", 10)
            _require_hit(failures, "1h 内回读", first, second, "1h")
            third = _read_once(api_client, test_logger, "1h", tag, "超过 1h 回读", 3591)
            _require_miss(failures, "超过 1h 原缓存失效", first, third, "1h")
        _finish("1h 内命中，超过 1h 失效", "专项场景6", "1h 内命中；3601s 后失效并重新写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_07_cache_tenant_isolation_with_ttl_api_key(self, api_client, test_logger):
        key2 = os.environ.get("TTL_API_KEY", "")
        if not key2 or key2 == api_client.api_key:
            _record("双 Key 租户隔离", "专项场景7", "TTL_API_KEY 必须存在且不同于 API_KEY",
                    "SKIP", ["TTL_API_KEY 未设置或与 API_KEY 相同，无法执行隔离验证"])
            pytest.skip("TTL_API_KEY 未设置或与 API_KEY 相同")
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "key1 首次写入")
        if _require_200(failures, "key1 首次写入", first):
            second = _read_once(api_client, test_logger, "5m", tag, "key1 10s 内回读", 10)
            _require_hit(failures, "key1 10s 内回读", first, second, "5m")
            global _CURRENT_SCENE
            _CURRENT_SCENE = "key2 立即同请求"
            payload = _cache_payload(api_client, "5m", tag)
            key2_out = _send(api_client, "chat", payload, False, auth_env="TTL_API_KEY")
            _append_round("chat", payload, key2_out, auth_env="TTL_API_KEY")
            pre_hit = _cached_tokens(first, "chat")
            key2_hit = _cached_tokens(key2_out, "chat")
            key2_write = _write_tokens(key2_out, "chat", "5m")
            if pre_hit is None or key2_hit is None:
                failures.append("key2 缺少缓存命中计量，无法验证租户隔离")
            else:
                write = _write_tokens(first, "chat", "5m")
                if write is not None and key2_hit - pre_hit >= write:
                    failures.append(f"key2 命中 key1 缓存：key2 命中 {key2_hit} − "
                                    f"key1 前置 {pre_hit} >= key1 写入 {write}")
            if not isinstance(key2_write, int) or key2_write <= 0:
                failures.append(f"key2 应产生独立缓存写入，实际={key2_write!r}")
            third = _read_once(api_client, test_logger, "5m", tag, "key1 再次回读", 0)
            _require_hit(failures, "key1 再次回读", first, third, "5m")
        _finish("key1 与 key2 缓存租户隔离", "专项场景7", "key1 命中，key2 不命中且独立写入，key1 后续仍命中",
                "FAIL" if failures else "PASS", failures, test_logger)
