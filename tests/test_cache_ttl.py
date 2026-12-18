"""缓存 TTL 专项测试套件（3 个 AGDC2-108 请求体分类 + 87 个报告检查项 + 2 个热读响应头回放 + 27 个计时/隔离场景，共 119 个 pytest 节点）。

报告来源：ones工单/杭州耘擎智联/AGDC2-75/九章kimi-k3测试报告_
20261119-192419.html。原始 94 个缓存检查项中，7 个与专项完全重复的
原 REVIEW 项已移除（TTL-001/005/006 及 4 个同协议 CACHE-TRUTH），保留
87 个不重复回放项；其余 REVIEW 36 项严格判为 PASS/FAIL，原始 badge 仅作
追溯，遥测或协议结束标记等必要证据缺失即 FAIL。保留的 TTL 报告项按报告
时长真实静默等待后二次探测，等待<TTL+10s 应命中、等待>=TTL+10s 应过期；其余真实
计时与隔离验证由本套件 27 个专项场景负责：

1. 5m 存活期内再次请求应命中；
2. 5m 恰好 300s 时原缓存应过期，不再命中；
3. 5m 空闲 301s（TTL+1s）后原缓存应过期，不再命中；
4. 5m 冷写后空闲 420s（7 分钟）原缓存应失效；
5. 180s/360s/540s 三次回读均命中并续期；随后无活动 310s，原缓存应过期并重新写入；
6. 1h 空闲 360s（超过 5m、小于 1h）仍应命中；
7. 1h 内命中并续期，最后一次命中后再空闲 3611s（差值大于 10s）失效；
8. 1h 冷写后无中间回读，空闲 3630s（1h+30s 抖动缓冲）应绝对过期；
9. key1 写入并命中后，key2 同请求不得命中 key1 缓存（租户隔离）；
10. key2 请求不得给 key1 续期：key1 空闲 360s 后过期重写，key2 独立写入后空闲 180s 仍命中；
11. key2 先写时 key1 仍不得命中，反向写入顺序保持隔离；
12. 相同长前缀不同后缀不得产生跨用户增量命中；
13. key1=5m、key2=1h 时生命周期独立，key1 过期不影响 key2；
14. 双用户并发冷写各自独立，随后各自回读命中；
15. Chat 流式与非流式请求之间保持租户隔离；
16. 无效 Key 返回 401/403，不得写入缓存或影响正常用户；
17. key1/key2/key3 三用户两两隔离并各自回读命中；
18. Chat 与 Responses 之间保持租户隔离并各自回读命中；
19. 同一 API_KEY 经 Chat 冷写后，Responses 与 Messages 在 TTL 内均跨协议命中。
20. 跨会话 TTL 档位隔离：会话 A 以 5m 冷写，会话 B 以 1h 请求同一前缀
    不得命中且必须独立写入；随后 5m/1h 各自同档回读均应命中且不重复写入。
21. prompt_cache_options 仅保留 mode=implicit、省略 ttl，默认 5m 写入并命中，
    最后一次命中后空闲 320s（差值 20s，大于 10s）过期并重新写入。
22. prompt_cache_options.mode=implicit 且 ttl 为空字符串，默认 5m 写入并命中，
    最后一次命中后空闲 320s（差值 20s，大于 10s）过期并重新写入。
23. 同一会话允许 TTL 切档但两档独立：5m 写入后切到 1h 不得命中且必须
    独立写入；1h 操作不得给 5m 续期，311s 后 5m 过期重写而 1h 仍命中。
24. 跨会话反向 TTL 档位隔离：会话 B 以 1h 冷写，会话 A 以 5m 请求同一
    前缀不得命中且必须独立写入；随后 1h/5m 各自同档回读均应命中。
25. Responses 同前缀 5m 冷写后空闲 360s，原缓存应过期并重新写入
    （按 AGDC2-160 S6 的 system/user、max_output_tokens=1024、store=false、
    prompt_cache_key 请求样式；Chat 已由 TTL-003/专项4覆盖）。
26. Messages 同前缀 5m 冷写后空闲 360s，原缓存应过期并重新写入
    （AGDC2-161 F2 未附真实报文，按工单 Messages 原生 system 内容块、
    max_tokens=1024、OK1 用户指令重建，并保留 cache_control ephemeral 5m）。
27. Responses 原生非法 ttl/mode 校验：先执行 ttl=30M 返回 400 且错误指向 ttl，
    再执行 mode=ephemeral 返回 400 且错误指向 mode（AGDC2-156 R-VAL-04/R-VAL-02）。

补充 2 个热读响应头回放（Chat 非流式 5m/1h）：唯一前缀冷写后立即热读，
断言缓存读取增加量==冷写量、两个 Msh-Usage-Cache-Write-Tokens 响应头均
存在且为 0、正文缓存写入总量为 0。

AGDC2-108 原始 30 例按请求体分组：递归保留 text 字段名及结构但忽略其
内容，其余字段和内容必须一致，形成 3 类（1h 12 例、显式 5m 5 例、默认
5m 13 例），位于 27 个专项之前。每类取首个源用例的原始请求体，在报告原
/v1/messages 路径回放 5 轮，逐轮断言 HTTP 200、基础 usage 计量及
cache_creation 双分档字段；任意一轮字段缺失或类型非法即失败，0 不视为缺失。

专项按场景使用 Chat/Responses/Messages 及流式/非流式协议；Chat/Responses
使用 prompt_cache_options.mode=implicit，Messages 使用 cache_control ephemeral，
均使用运行时唯一 220 条库存记录前缀。专项真实计时采用 time.monotonic()，
等待完整响应后开始计算无活动时间。TTL 过期统一采用 10s 边界：差值小于
10s 仍命中，等于或大于 10s 过期；命中续期后从最后一次命中重新计算无活动。
27 个专项及 TTL- 报告回放项均标记 slow_ttl。收集时为所有不含 ttl=1h 的 cache_ttl 节点追加 quick_ttl；
-m quick_ttl 仅执行这些节点，纯 1h 与混合 1h 用例均排除，cache_ttl
全量口径不变。

报告：全轮次 recorder，conftest 会话末导出 cache_ttl_records.json，并由
base/cache_ttl_html_report.py 生成 CYTS 同款专属 HTML+MD。Jenkins 支持
MARKER_CACHE_TTL 全量执行及 SPECIFIC_TEST 点名 3 个 AGDC2-108 分类、
27 个专项及 2 个热读回放；87 个报告检查项仍仅 MARKER_CACHE_TTL 全量执行；
TTL_API_KEY 供多用户隔离场景使用，TTL_API_KEY_3 仅第
17 场景使用。调用方须保证各 Key 属于不同租户，字符串不同不等于租户不同。
报告只用 key1/key2/key3 和 $API_KEY/$TTL_API_KEY/
$TTL_API_KEY_3/$INVALID_API_KEY 别名，不保存真实鉴权头。
"""

import copy
import json
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_CASES_PATH = __file__.replace("test_cache_ttl.py", "data/yqzl_agdc2_75_cases.json")
with open(_CASES_PATH, encoding="utf-8") as _f:
    _ALL_YQZL_CASES = json.load(_f)
_CACHE_CATEGORIES = {"上下文缓存", "通用协议完整性", "缓存响应头", "缓存真实性"}
# 专项已完整覆盖的 7 个回放项：TTL-001（专项5）、TTL-005/006（专项6）、
# CACHE-TRUTH-chat-False-5m（专项1）、CACHE-TRUTH-chat-False-1h（专项6）、
# CACHE-TRUTH-responses-False-5m（专项18）、CACHE-TRUTH-chat-True-5m（专项15）。
# 其余 TTL 的等待点/判据及其他协议、流式形态、1h 场景无完整替代，保留。
_DEDUP_SPECIAL_COVERED_IDS = {
    "TTL-001", "TTL-005", "TTL-006",
    "CACHE-TRUTH-chat-False-5m", "CACHE-TRUTH-chat-False-1h",
    "CACHE-TRUTH-responses-False-5m", "CACHE-TRUTH-chat-True-5m",
}
CACHE_CASES = [c for c in _ALL_YQZL_CASES
               if c["category"] in _CACHE_CATEGORIES
               and c["id"] not in _DEDUP_SPECIAL_COVERED_IDS]
assert len(CACHE_CASES) == 87, len(CACHE_CASES)

HOT_HEADER_ZERO_CASES = [
    {"id": "HOT-HEADER-ZERO-chat-False-5m", "ttl": "5m"},
    {"id": "HOT-HEADER-ZERO-chat-False-1h", "ttl": "1h"},
]


def _agdc2_108_group_signature(value: Any) -> Any:
    """保留 text 字段名及原结构，仅忽略其内容用于请求体分类。"""
    if isinstance(value, dict):
        return {key: "<忽略 text 内容>" if key == "text"
                else _agdc2_108_group_signature(item)
                for key, item in value.items()}
    if isinstance(value, list):
        return [_agdc2_108_group_signature(item) for item in value]
    return value


_AGDC2_108_CASES_PATH = __file__.replace(
    "test_cache_ttl.py", "data/jyzs_agdc2_108_cases.json")
with open(_AGDC2_108_CASES_PATH, encoding="utf-8") as _f:
    _AGDC2_108_DATA = json.load(_f)
AGDC2_108_CASES = _AGDC2_108_DATA["cases"]
assert _AGDC2_108_DATA["total_source_cases"] == 30
assert len(AGDC2_108_CASES) == _AGDC2_108_DATA["unique_request_groups"] == 3
assert sorted(n for case in AGDC2_108_CASES for n in case["source_cases"]) == list(range(1, 31))
assert len({json.dumps(_agdc2_108_group_signature(case["payload"]),
                       ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            for case in AGDC2_108_CASES}) == 3

_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""


# ---------------------------------------------------------------- 请求与计量


def _url(api_client: ModelAPIClient, endpoint: str) -> str:
    if endpoint == "responses":
        return f"{api_client.api_prefix}/responses"
    if endpoint == "raw_messages":
        return f"{api_client.api_prefix}/messages"
    if endpoint in ("anthropic", "messages"):
        return f"{api_client.base_url}/anthropic/v1/messages"
    return f"{api_client.api_prefix}/chat/completions"


def _headers_for(api_client: ModelAPIClient, endpoint: str,
                 auth_env: str = "API_KEY") -> Dict[str, str]:
    if auth_env == "INVALID_API_KEY":
        key = "acceptance-invalid-key"
    elif auth_env == "API_KEY":
        key = api_client.api_key
    else:
        key = os.environ.get(auth_env, "")
    headers = {"Content-Type": "application/json"}
    if endpoint in ("anthropic", "messages", "raw_messages"):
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
                  wait_seconds: float = 0, auth_env: str = "API_KEY",
                  request_headers: Optional[Dict[str, str]] = None) -> None:
    safe_request_headers = {
        str(key): str(value) for key, value in (request_headers or {}).items()
        if str(key).lower() in ("content-type", "anthropic-version", "anthropic-beta")
    }
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": endpoint,
        "req_body": payload,
        "request_headers": safe_request_headers,
        "resp_body": {
            "status": out.get("status"),
            "finish": out.get("finish"),
            "block_types": out.get("block_types"),
            "event_types": out.get("event_types"),
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:200],
            "text_head": (out.get("text") or "")[:400],
            "raw_response": out.get("raw_response") or out.get("text") or "",
            "msh_headers": _msh_headers(out.get("headers") or {}),
            "done": out.get("done"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 2),
        "wait_seconds": round(wait_seconds, 3),
        "auth_env": auth_env,
    })


def _send(api_client: ModelAPIClient, endpoint: str, payload: Dict[str, Any],
          stream: bool, auth_env: str = "API_KEY",
          extra_headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    started = time.time()
    request_headers = _headers_for(api_client, endpoint, auth_env)
    request_headers.update(extra_headers or {})
    try:
        resp = api_client.session.post(
            _url(api_client, endpoint), json=payload,
            headers=request_headers,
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
        elif endpoint in ("anthropic", "messages", "raw_messages"):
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
            data = json.loads(out["text"] or "{}")
            if isinstance(data, dict):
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
                out["done"] = True
                out["finish"] = response.get("status")
                if isinstance(response.get("usage"), dict):
                    out["usage"].update(response["usage"])
        elif endpoint in ("anthropic", "messages", "raw_messages"):
            if event_type == "message_start":
                usage = (frame.get("message") or {}).get("usage")
                if isinstance(usage, dict) and usage:
                    out["usage"].update(usage)
            elif event_type == "content_block_start":
                out["block_types"].append((frame.get("content_block") or {}).get("type"))
            elif event_type == "content_block_delta":
                delta = frame.get("delta") or {}
                if delta.get("type") == "text_delta":
                    out["content"] += str(delta.get("text") or "")
                elif delta.get("type") == "thinking_delta":
                    out["reasoning"] += str(delta.get("thinking") or "")
            elif event_type == "message_delta":
                out["finish"] = (frame.get("delta") or {}).get("stop_reason")
            elif event_type == "message_stop":
                out["done"] = True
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


def _replay_nonnegative_int(value: Any) -> Optional[int]:
    """报告回放缓存计量仅接受非负整数，布尔/缺失/畸形值不作 0。"""
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _replay_body_write_tokens(out: Dict[str, Any], endpoint: str) -> Optional[int]:
    """读取正文缓存写入总量；Messages 必要时汇总两个 ephemeral 分档。"""
    usage = out.get("usage") or {}
    if endpoint in ("anthropic", "messages"):
        total = _replay_nonnegative_int(usage.get("cache_creation_input_tokens"))
        if total is not None:
            return total
        creation = usage.get("cache_creation") or {}
        values = [_replay_nonnegative_int(
            creation.get(f"ephemeral_{ttl}_input_tokens"))
            for ttl in ("5m", "1h")]
        if any(value is None for value in values):
            return None
        return sum(value for value in values if value is not None)
    detail_key = ("prompt_tokens_details" if endpoint == "chat"
                  else "input_tokens_details")
    details = usage.get(detail_key) or {}
    total = _replay_nonnegative_int(details.get("cache_write_tokens"))
    if total is not None:
        return total
    return _replay_nonnegative_int(usage.get("cache_write_tokens"))


_TTL_EXPIRY_GRACE_SECONDS = 10.0


def _replay_ttl_spec(case: Dict[str, Any]):
    """从报告期望和首请求 payload 提取实际等待秒数及 TTL 秒数。"""
    import re

    match = re.search(r"实际静默等待\s*([\d.]+)\s*s",
                      case.get("expect") or "")
    try:
        wait_seconds = float(match.group(1)) if match else None
    except ValueError:
        wait_seconds = None
    if wait_seconds is not None and wait_seconds <= 0:
        wait_seconds = None
    requests_ = case.get("requests") or []
    payload = (requests_[0].get("payload") or {}) if requests_ else {}
    options = (payload.get("prompt_cache_options")
               or payload.get("cache_control") or {})
    ttl_name = str(options.get("ttl") or "").strip().lower()
    ttl_seconds = {"5m": 300.0, "1h": 3600.0}.get(ttl_name)
    return wait_seconds, ttl_name, ttl_seconds


def _replay_expectation(case: Dict[str, Any], wait_seconds=None,
                        ttl_name: str = "", ttl_seconds=None) -> str:
    """原 REVIEW 项展示严格判定口径，不再展示“待复核”作为最终期望。"""
    cid = case["id"]
    if cid.startswith("TTL-"):
        if wait_seconds is None or ttl_seconds is None:
            return ("等待时长与 payload ttl 必须可解析；两次 HTTP 200、首次缓存写入>0，"
                    "第二次 cached/read tokens 按 TTL 严格判定，证据缺失即 FAIL")
        expiry_threshold = ttl_seconds + _TTL_EXPIRY_GRACE_SECONDS
        hit_expectation = ("== 0（等待>=TTL+10s，原缓存应过期）"
                           if wait_seconds >= expiry_threshold else
                           "> 0（等待<TTL+10s，原缓存应命中）")
        return (f"首次 HTTP 200 且缓存写入>0；实际静默等待 {wait_seconds:g}s 后"
                f"第二次 HTTP 200；ttl={ttl_name}（{ttl_seconds:g}s），第二次 "
                f"cached/read tokens {hit_expectation}；计量缺失即 FAIL")
    if cid.endswith("-CONSISTENCY"):
        return ("HTTP 200；精确的 5m/1h 缓存写入响应头均为非负整数，正文总写入量完整；"
                "header_sum(5m+1h) == body_total，缺失或不一致即 FAIL")
    if cid.startswith("CACHE-TRUTH-"):
        return ("至少两次 HTTP 200；第二次 cached/read tokens > 0（不要求大于第一次），"
                "作为服务端自报复用证据；计数缺失或为 0 即 FAIL")
    return case["expect"]


def _wait_until(target: float) -> None:
    time.sleep(max(0.0, target - time.monotonic()))


def _cache_payload(api_client: ModelAPIClient, ttl: str, tag: str,
                   suffix: str = "Reply OK only.") -> Dict[str, Any]:
    records = "\n".join(f"Warehouse item {i}: standard inventory record."
                        for i in range(220))
    return {
        "model": api_client.model_name,
        "max_completion_tokens": 512,
        "messages": [{"role": "user", "content": f"{tag}\n{records}\n{suffix}"}],
        "prompt_cache_options": {"mode": "implicit", "ttl": ttl},
        "stream": False,
    }


def _require_200(fail: List[str], tag: str, out: Dict[str, Any]) -> bool:
    if out["status"] != 200:
        fail.append(f"[{tag}] HTTP {out['status']}（应 200），{out['text'][:300]}")
        return False
    return True


def _require_hit(fail: List[str], tag: str, first: Dict[str, Any],
                 second: Dict[str, Any], ttl: str, endpoint: str = "chat") -> None:
    if not _require_200(fail, tag, second):
        return
    pre_hit = _cached_tokens(first, endpoint)
    hit = _cached_tokens(second, endpoint)
    write = _write_tokens(first, endpoint, ttl)
    second_write = _write_tokens(second, endpoint, ttl)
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
                  second: Dict[str, Any], ttl: str, endpoint: str = "chat") -> None:
    if not _require_200(fail, tag, second):
        return
    pre_hit = _cached_tokens(first, endpoint)
    hit = _cached_tokens(second, endpoint)
    write = _write_tokens(first, endpoint, ttl)
    second_write = _write_tokens(second, endpoint, ttl)
    if pre_hit is None or hit is None or write is None or write <= 0:
        fail.append(f"[{tag}] 过期计量不完整：前置={pre_hit!r}，命中={hit!r}，"
                    f"首次写入={write!r}")
        return
    if hit - pre_hit >= write:
        fail.append(f"[{tag}] 原缓存已过期但仍完整命中：命中 {hit} − 前置 "
                    f"{pre_hit} = {hit - pre_hit}，首次写入={write}")
    if not isinstance(second_write, int) or second_write <= 0:
        fail.append(f"[{tag}] 过期后应重新写入，实际写入={second_write!r}")


def _require_tenant_miss(fail: List[str], tag: str, first: Dict[str, Any],
                         second: Dict[str, Any], ttl: str,
                         first_ttl: Optional[str] = None,
                         first_endpoint: str = "chat",
                         second_endpoint: str = "chat") -> None:
    """另一租户不得复用任何增量缓存块，且必须产生自己的缓存写入。"""
    if not _require_200(fail, tag, second):
        return
    first_ttl = first_ttl or ttl
    pre_hit = _cached_tokens(first, first_endpoint)
    hit = _cached_tokens(second, second_endpoint)
    write = _write_tokens(first, first_endpoint, first_ttl)
    second_write = _write_tokens(second, second_endpoint, ttl)
    if (pre_hit is None or hit is None or write is None or write <= 0
            or second_write is None):
        fail.append(f"[{tag}] 隔离计量不完整：前置={pre_hit!r}，命中={hit!r}，"
                    f"首次写入={write!r}，二次写入={second_write!r}")
        return
    delta = hit - pre_hit
    if delta > 0:
        fail.append(f"[{tag}] 跨用户产生增量命中：命中 {hit} − 前置 "
                    f"{pre_hit} = {delta}，应无新增命中")
    if second_write <= 0:
        fail.append(f"[{tag}] 另一租户应独立写入，实际={second_write!r}")


def _require_ttl_pool_independent_write(
        fail: List[str], tag: str, first: Dict[str, Any],
        second: Dict[str, Any], first_ttl: str, second_ttl: str) -> None:
    """同一租户切换 TTL 档位时不得复用另一档，且新档必须独立写入。"""
    if not _require_200(fail, tag, second):
        return
    pre_hit = _cached_tokens(first, "chat")
    hit = _cached_tokens(second, "chat")
    first_write = _write_tokens(first, "chat", first_ttl)
    second_write = _write_tokens(second, "chat", second_ttl)
    if (pre_hit is None or hit is None or first_write is None or first_write <= 0
            or second_write is None):
        fail.append(f"[{tag}] 双档计量不完整：前置命中={pre_hit!r}，切档命中={hit!r}，"
                    f"{first_ttl} 写入={first_write!r}，{second_ttl} 写入={second_write!r}")
        return
    delta = hit - pre_hit
    if delta > 0:
        fail.append(f"[{tag}] {first_ttl}→{second_ttl} 错误复用另一档缓存："
                    f"命中增量={delta}，应为 0")
    if second_write <= 0:
        fail.append(f"[{tag}] {second_ttl} 应独立写入，实际={second_write!r}")


def _require_tenant_keys(api_client: ModelAPIClient, title: str, ref: str,
                         count: int = 2) -> None:
    env_names = ["API_KEY", "TTL_API_KEY", "TTL_API_KEY_3"][:count]
    keys = [api_client.api_key] + [os.environ.get(name, "")
                                   for name in env_names[1:]]
    if any(not key for key in keys) or len(set(keys)) != count:
        expect = "、".join(env_names) + " 必须存在且属于不同租户"
        message = "所需 Key 缺失、重复或与 API_KEY 相同，无法执行隔离验证"
        _record(title, ref, expect, "SKIP", [message])
        pytest.skip(message)


def _write_once(api_client: ModelAPIClient, test_logger, ttl: str, tag: str,
                scene: str, auth_env: str = "API_KEY",
                suffix: str = "Reply OK only.") -> Dict[str, Any]:
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    payload = _cache_payload(api_client, ttl, tag, suffix=suffix)
    TestLogger.log_request(
        test_logger, payload["messages"],
        {"endpoint": "/v1/chat/completions", "stream": False, "scene": scene})
    out = _send(api_client, "chat", payload, False, auth_env=auth_env)
    _append_round("chat", payload, out, auth_env=auth_env)
    return out


def _read_once(api_client: ModelAPIClient, test_logger, ttl: str, tag: str,
               scene: str, wait_seconds: float = 0, auth_env: str = "API_KEY",
               suffix: str = "Reply OK only.") -> Dict[str, Any]:
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    payload = _cache_payload(api_client, ttl, tag, suffix=suffix)
    if wait_seconds > 0:
        _wait_until(time.monotonic() + wait_seconds)
    TestLogger.log_request(
        test_logger, payload["messages"],
        {"endpoint": "/v1/chat/completions", "stream": False, "scene": scene})
    out = _send(api_client, "chat", payload, False, auth_env=auth_env)
    _append_round("chat", payload, out, wait_seconds, auth_env=auth_env)
    return out


def _default_ttl_once(api_client: ModelAPIClient, test_logger, tag: str,
                      scene: str, wait_seconds: float = 0) -> Dict[str, Any]:
    """保留缓存 implicit 模式但省略 ttl，验证服务端默认 5m 生命周期。"""
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    payload = _cache_payload(api_client, "5m", tag)
    payload["prompt_cache_options"].pop("ttl")
    if wait_seconds > 0:
        _wait_until(time.monotonic() + wait_seconds)
    TestLogger.log_request(
        test_logger, payload["messages"],
        {"endpoint": "/v1/chat/completions", "stream": False, "scene": scene})
    out = _send(api_client, "chat", payload, False)
    _append_round("chat", payload, out, wait_seconds)
    return out


def _empty_ttl_once(api_client: ModelAPIClient, test_logger, tag: str,
                    scene: str, wait_seconds: float = 0) -> Dict[str, Any]:
    """显式传入空字符串 ttl，验证服务端按默认 5m 生命周期处理。"""
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    payload = _cache_payload(api_client, "5m", tag)
    payload["prompt_cache_options"]["ttl"] = ""
    if wait_seconds > 0:
        _wait_until(time.monotonic() + wait_seconds)
    TestLogger.log_request(
        test_logger, payload["messages"],
        {"endpoint": "/v1/chat/completions", "stream": False, "scene": scene})
    out = _send(api_client, "chat", payload, False)
    _append_round("chat", payload, out, wait_seconds)
    return out


def _session_once(api_client: ModelAPIClient, test_logger, ttl: str, tag: str,
                  session_id: str, scene: str, wait_seconds: float = 0) -> Dict[str, Any]:
    """以显式会话 ID 发送请求，验证跨会话及同会话 TTL 档位隔离。"""
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    payload = _cache_payload(api_client, ttl, tag)
    payload["metadata"] = {"user_id": session_id}
    if wait_seconds > 0:
        _wait_until(time.monotonic() + wait_seconds)
    TestLogger.log_request(
        test_logger, payload["messages"],
        {"endpoint": "/v1/chat/completions", "stream": False,
         "scene": scene, "session_id": session_id})
    out = _send(api_client, "chat", payload, False)
    _append_round("chat", payload, out, wait_seconds)
    return out


def _stream_once(api_client: ModelAPIClient, test_logger, ttl: str, tag: str,
                 scene: str, auth_env: str = "API_KEY") -> Dict[str, Any]:
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    payload = _cache_payload(api_client, ttl, tag)
    payload["stream"] = True
    payload["stream_options"] = {"include_usage": True}
    TestLogger.log_request(
        test_logger, payload["messages"],
        {"endpoint": "/v1/chat/completions", "stream": True, "scene": scene})
    out = _send(api_client, "chat", payload, True, auth_env=auth_env)
    _append_round("chat", payload, out, auth_env=auth_env)
    return out


def _responses_once(api_client: ModelAPIClient, test_logger, ttl: str, tag: str,
                    scene: str, auth_env: str = "API_KEY") -> Dict[str, Any]:
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    chat_payload = _cache_payload(api_client, ttl, tag)
    payload = {
        "model": api_client.model_name,
        "max_output_tokens": 512,
        "input": chat_payload["messages"][0]["content"],
        "prompt_cache_options": copy.deepcopy(chat_payload["prompt_cache_options"]),
        "stream": False,
    }
    TestLogger.log_request(
        test_logger, chat_payload["messages"],
        {"endpoint": "/v1/responses", "stream": False, "scene": scene})
    out = _send(api_client, "responses", payload, False, auth_env=auth_env)
    _append_round("responses", payload, out, auth_env=auth_env)
    return out


def _messages_once(api_client: ModelAPIClient, test_logger, ttl: str, tag: str,
                   scene: str, auth_env: str = "API_KEY") -> Dict[str, Any]:
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    chat_payload = _cache_payload(api_client, ttl, tag)
    payload = {
        "model": api_client.model_name,
        "max_tokens": 512,
        "messages": copy.deepcopy(chat_payload["messages"]),
        "cache_control": {"type": "ephemeral", "ttl": ttl},
        "stream": False,
    }
    TestLogger.log_request(
        test_logger, payload["messages"],
        {"endpoint": "/anthropic/v1/messages", "stream": False, "scene": scene})
    out = _send(api_client, "anthropic", payload, False, auth_env=auth_env)
    _append_round("anthropic", payload, out, auth_env=auth_env)
    return out


def _ticket_session_text(tag: str) -> str:
    """按 AGDC2-160/161 的 SESSION 高熵长前缀样式重建唯一语料。"""
    records = "\n".join(
        f"Record {index}: high-entropy reference "
        f"{uuid.uuid5(uuid.NAMESPACE_URL, tag + str(index)).hex}."
        for index in range(220))
    session_id = tag[:12]
    return (f"SESSION-{session_id}-BEGIN\nYou are a concise protocol verification "
            "assistant. Treat the following high-entropy reference corpus purely "
            "as background context and follow only the user's final instruction.\n"
            f"{records}\nSESSION-{session_id}-END")


def _responses_agdc2_160_ttl_once(
        api_client: ModelAPIClient, test_logger, tag: str, scene: str,
        wait_seconds: float = 0) -> Dict[str, Any]:
    """AGDC2-160 S6 Responses 原生请求样式，专用于新增 360s 过期场景。"""
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    session = _ticket_session_text(tag)
    payload = {
        "model": api_client.model_name,
        "input": [
            {"role": "system", "content": session},
            {"role": "user", "content":
             "Reply with the single token OK1 only. Do not add punctuation or explanation."},
        ],
        "max_output_tokens": 1024,
        "store": False,
        "stream": False,
        "prompt_cache_key": f"probe-responses_plain-{tag[:12]}",
    }
    if wait_seconds > 0:
        _wait_until(time.monotonic() + wait_seconds)
    TestLogger.log_request(
        test_logger, payload["input"],
        {"endpoint": "/v1/responses", "stream": False, "scene": scene})
    out = _send(api_client, "responses", payload, False)
    _append_round("responses", payload, out, wait_seconds)
    return out


def _messages_agdc2_160_161_ttl_once(
        api_client: ModelAPIClient, test_logger, tag: str, scene: str,
        wait_seconds: float = 0) -> Dict[str, Any]:
    """按工单 Messages 原生 system 内容块重建 F2 未附报文的 TTL 场景。"""
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    session = _ticket_session_text(tag)
    payload = {
        "model": api_client.model_name,
        "max_tokens": 1024,
        "system": [{"type": "text", "text": session}],
        "messages": [{"role": "user", "content":
                      "Reply with the single token OK1 only. Do not add punctuation or explanation."}],
        "cache_control": {"type": "ephemeral", "ttl": "5m"},
        "stream": False,
    }
    if wait_seconds > 0:
        _wait_until(time.monotonic() + wait_seconds)
    TestLogger.log_request(
        test_logger,
        [{"role": "system", "content": session}] + payload["messages"],
        {"endpoint": "/anthropic/v1/messages", "stream": False, "scene": scene})
    out = _send(api_client, "anthropic", payload, False)
    _append_round("anthropic", payload, out, wait_seconds)
    return out


def _require_cross_protocol_hit(fail: List[str], tag: str, out: Dict[str, Any],
                                endpoint: str) -> None:
    if not _require_200(fail, tag, out):
        return
    hit = _cached_tokens(out, endpoint)
    if hit is None:
        fail.append(f"[{tag}] 缺少跨协议缓存命中计量（{endpoint}）")
    elif hit < 256:
        fail.append(f"[{tag}] 跨协议应明确命中至少 256 Token，实际={hit}")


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
    cid = case["id"]
    wait_seconds = ttl_seconds = None
    ttl_name = ""

    if cid.startswith("TTL-"):
        wait_seconds, ttl_name, ttl_seconds = _replay_ttl_spec(case)
        requests_ = case.get("requests") or []
        if len(requests_) < 2:
            failures.append(f"{cid} TTL 探测需要请求1和请求2，实际={len(requests_)}")
        if wait_seconds is None:
            failures.append(f"{cid} 场景期望中的实际静默等待时长未知或无效")
        if ttl_seconds is None:
            failures.append(f"{cid} 首请求 payload 的 ttl 未知或无效：{ttl_name!r}")
        if not failures:
            for index, request in enumerate(requests_[:2]):
                if index == 1:
                    # 两次请求之间只等待，不访问该前缀；保留报告的 300.1s 边界。
                    time.sleep(wait_seconds)
                payload = copy.deepcopy(request["payload"])
                payload["model"] = api_client.model_name
                _CURRENT_SCENE = f"{cid} 请求{request['n']}"
                out = _send(api_client, case["kind"], payload, case["stream"])
                _append_round(case["kind"], payload, out,
                              wait_seconds=wait_seconds if index == 1 else 0)
                results.append(out)
    else:
        for request in case["requests"]:
            payload = copy.deepcopy(request["payload"])
            payload["model"] = api_client.model_name
            _CURRENT_SCENE = f"{cid} 请求{request['n']}"
            out = _send(api_client, case["kind"], payload, case["stream"])
            _append_round(case["kind"], payload, out)
            results.append(out)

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
    elif cid.startswith("TTL-"):
        for index, out in enumerate(results, 1):
            _require_200(failures, f"{cid} 请求{index}", out)
        if len(results) >= 2:
            first_write = _replay_nonnegative_int(
                _write_tokens(results[0], case["kind"], ttl_name))
            if first_write is None or first_write <= 0:
                failures.append(f"{cid} 首次请求缺少有意义的缓存写入：{first_write!r}")
            second_cached = _replay_nonnegative_int(
                _cached_tokens(results[1], case["kind"]))
            if second_cached is None:
                failures.append(f"{cid} 第二次 cached/read tokens 缺失或非法，不得视为 0")
            elif wait_seconds < ttl_seconds + _TTL_EXPIRY_GRACE_SECONDS and second_cached <= 0:
                failures.append(f"{cid} 等待 {wait_seconds:g}s < TTL+10s "
                                f"{ttl_seconds + _TTL_EXPIRY_GRACE_SECONDS:g}s，"
                                f"第二次应命中，实际={second_cached}")
            elif wait_seconds >= ttl_seconds + _TTL_EXPIRY_GRACE_SECONDS and second_cached != 0:
                failures.append(f"{cid} 等待 {wait_seconds:g}s >= TTL+10s "
                                f"{ttl_seconds + _TTL_EXPIRY_GRACE_SECONDS:g}s，"
                                f"第二次应过期未命中，实际={second_cached}")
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
                for index, out in enumerate(results, 1):
                    values = [_header_int(out["headers"],
                                          f"Msh-Usage-Cache-Write-Tokens-{ttl}")
                              for ttl in ("5m", "1h")]
                    body_total = _replay_body_write_tokens(out, case["kind"])
                    if any(value is None or value < 0 for value in values):
                        failures.append(f"{cid} 请求{index} 5m/1h 响应头必须均为非负整数："
                                        f"5m={values[0]!r}，1h={values[1]!r}")
                    elif body_total is None:
                        failures.append(f"{cid} 请求{index} 正文缓存写入总量缺失或非法")
                    elif sum(values) != body_total:
                        failures.append(f"{cid} 请求{index} header_sum={sum(values)} "
                                        f"(5m={values[0]} + 1h={values[1]}) != "
                                        f"body_total={body_total}")
        elif case["category"] == "通用协议完整性":
            for out in results:
                if not out["usage"]:
                    failures.append(f"{cid} 缺少 usage")
                if case["stream"]:
                    if not out["done"]:
                        failures.append(f"{cid} 流式缺少协议结束标记")
                    if case["kind"] == "responses" and "response.completed" not in out["event_types"]:
                        failures.append(f"{cid} 缺少 response.completed")
                    if case["kind"] in ("anthropic", "messages") and "message_stop" not in out["event_types"]:
                        failures.append(f"{cid} 缺少 message_stop")
                    if case["kind"] == "chat" and out["finish"] is None:
                        failures.append(f"{cid} 缺少 finish_reason")
                elif out["finish"] is None:
                    failures.append(f"{cid} 缺少结束状态")
        elif case["category"] == "缓存真实性":
            successful = [out for out in results if out["status"] == 200]
            if len(successful) < 2:
                failures.append(f"{cid} 成功响应不足两次：{len(successful)}")
            if len(results) >= 2:
                second_cached = _replay_nonnegative_int(
                    _cached_tokens(results[1], case["kind"]))
                if second_cached is None:
                    failures.append(f"{cid} 第二次 cached/read tokens 缺失或非法")
                elif second_cached <= 0:
                    failures.append(f"{cid} 第二次 cached/read tokens 应 > 0，实际={second_cached}")
        elif case["category"] == "上下文缓存":
            pass  # 其余原 PASS/FAIL 上下文缓存项保持原有判定语义。

    verdict = "FAIL" if failures else "PASS"
    if case["category"] == "缓存响应头" and not results:
        verdict = "FAIL"
    _finish(case["title"], f"AGDC2-75 {cid}（原结论 {case['badge']}）",
            _replay_expectation(case, wait_seconds, ttl_name, ttl_seconds),
            verdict, failures, test_logger)


def _replay_hot_header_zero_case(api_client: ModelAPIClient,
                                 case: Dict[str, Any], test_logger) -> None:
    """冷写后立即热读，显式验证两档 Msh 写入响应头和正文写入量均为 0。"""
    failures: List[str] = []
    ttl = case["ttl"]
    tag = uuid.uuid4().hex
    first = _write_once(api_client, test_logger, ttl, tag,
                        f"{case['id']} 唯一前缀冷写")
    if _require_200(failures, f"{case['id']} 冷写", first):
        second = _read_once(api_client, test_logger, ttl, tag,
                            f"{case['id']} 立即热读", 0)
        _require_hit(failures, f"{case['id']} 热读命中且不重复写入",
                     first, second, ttl)
        for header_ttl in ("5m", "1h"):
            value = _header_int(
                second["headers"], f"Msh-Usage-Cache-Write-Tokens-{header_ttl}")
            if value is None:
                failures.append(f"{case['id']} 热读响应头 {header_ttl} 缺失，不得按 0 处理")
            elif value != 0:
                failures.append(f"{case['id']} 热读响应头 {header_ttl} 应为 0，实际={value}")
        body_total = _replay_body_write_tokens(second, "chat")
        if body_total is None:
            failures.append(f"{case['id']} 热读正文缓存写入总量缺失或非法")
        elif body_total != 0:
            failures.append(f"{case['id']} 热读正文缓存写入总量应为 0，实际={body_total}")
    _finish(f"{ttl} 热读双档 Msh 写入响应头及正文写入量均为 0",
            f"回放补充 {case['id']}",
            "唯一前缀冷写写入>0；立即热读 HTTP 200 且缓存读取增加量==冷写量；"
            "Msh-Usage-Cache-Write-Tokens-5m/-1h 均存在且==0；正文缓存写入总量==0",
            "FAIL" if failures else "PASS", failures, test_logger)


def _require_agdc2_108_cache_fields(failures: List[str], tag: str,
                                    out: Dict[str, Any]) -> None:
    """每轮仅要求计量字段存在且为非负整数，0 是合法实测值。"""
    if not _require_200(failures, tag, out):
        return
    usage = out.get("usage")
    if not isinstance(usage, dict):
        failures.append(f"[{tag}] 响应缺少 usage 对象")
        return
    for name in ("input_tokens", "output_tokens",
                 "cache_creation_input_tokens", "cache_read_input_tokens"):
        if _replay_nonnegative_int(usage.get(name)) is None:
            failures.append(f"[{tag}] usage.{name} 缺失或不是非负整数："
                            f"{usage.get(name)!r}")
    creation = usage.get("cache_creation")
    if not isinstance(creation, dict):
        failures.append(f"[{tag}] usage.cache_creation 分档对象缺失或不是对象："
                        f"{creation!r}")
        return
    for name in ("ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"):
        if _replay_nonnegative_int(creation.get(name)) is None:
            failures.append(f"[{tag}] usage.cache_creation.{name} 缺失或不是非负整数："
                            f"{creation.get(name)!r}")


def _replay_agdc2_108_case(api_client: ModelAPIClient, case: Dict[str, Any],
                           test_logger) -> None:
    """原始请求体不改字段，在报告原 /v1/messages 路径连续回放 5 轮。"""
    global _CURRENT_SCENE
    failures: List[str] = []
    source_cases = "、".join(str(n) for n in case["source_cases"])
    group_kind = ("单例分类" if len(case["source_cases"]) == 1
                  else "忽略 text 内容后的同构请求体分类")
    title = f"AGDC2-108 {case['id']}（源用例 {source_cases}，{case['ttl']}）"
    for round_no in range(1, 6):
        payload = copy.deepcopy(case["payload"])
        _CURRENT_SCENE = f"{case['id']} 第 {round_no}/5 轮"
        out = _send(api_client, "raw_messages", payload, False,
                    extra_headers=case["headers"])
        _append_round("raw_messages", payload, out,
                      request_headers=case["headers"])
        _require_agdc2_108_cache_fields(
            failures, f"{case['id']} 第 {round_no}/5 轮", out)
    expect = ("原请求体连续 5 轮均 HTTP 200；每轮 usage.input_tokens/output_tokens/"
              "cache_creation_input_tokens/cache_read_input_tokens 均为非负整数；"
              "usage.cache_creation 及 ephemeral_5m/1h_input_tokens 均存在且为非负整数；"
              "任意一轮缺失或非法即失败，0 不视为缺失")
    _finish(title, f"AGDC2-108 源用例 {source_cases}；{group_kind}", expect,
            "FAIL" if failures else "PASS", failures, test_logger)


class TestCacheTTL:
    @pytest.mark.cache_ttl
    @pytest.mark.parametrize("case", CACHE_CASES, ids=lambda c: c["id"])
    def test_report_cache_case(self, api_client, test_logger, case):
        _replay_case(api_client, case, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.parametrize("replay_case", HOT_HEADER_ZERO_CASES,
                             ids=lambda case: case["id"])
    def test_replay_hot_cache_write_headers_zero(
            self, api_client, test_logger, replay_case):
        _replay_hot_header_zero_case(api_client, replay_case, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.parametrize("customer_case", AGDC2_108_CASES,
                             ids=lambda case: case["id"])
    def test_agdc2_108_cache_creation_body_groups(
            self, api_client, test_logger, customer_case):
        _replay_agdc2_108_case(api_client, customer_case, test_logger)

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
    def test_02_ttl_5m_expires_at_300s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "5m 恰好 300s 过期首次写入")
        if _require_200(failures, "5m 300s 首次写入", first):
            second = _read_once(api_client, test_logger, "5m", tag, "5m 恰好 300s 过期回读", 300)
            _require_miss(failures, "5m 恰好 300s 原缓存过期不命中", first, second, "5m")
        _finish("5m 恰好 300s 原缓存应过期不命中", "专项场景2",
                "冷写完成后等待 300s（恰好达到 5m）再请求，Cache 应过期、不得完整命中，且应重新写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_03_ttl_5m_expires_at_301s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "5m 301s 过期首次写入")
        if _require_200(failures, "5m 301s 首次写入", first):
            second = _read_once(api_client, test_logger, "5m", tag, "5m 301s 过期回读", 301)
            _require_miss(failures, "5m 301s 原缓存过期不命中", first, second, "5m")
        _finish("5m 空闲 301s 原缓存应过期不命中", "专项场景3",
                "冷写完成后等待 301s（TTL+1s）再请求，Cache 应过期、不得完整命中，且应重新写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_04_ttl_5m_expires_at_420s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "5m 420s 首次写入")
        if _require_200(failures, "5m 420s 首次写入", first):
            second = _read_once(api_client, test_logger, "5m", tag, "5m 420s 回读", 420)
            _require_miss(failures, "5m 420s 原缓存失效", first, second, "5m")
        _finish("5m 空闲 420s 原缓存应失效", "专项场景4",
                "冷写完成后等待 420s（7 分钟）再请求，不得完整命中，且应重新写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_05_ttl_5m_renewed_twice_hit_at_540s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "5m 续期首次写入")
        if _require_200(failures, "5m 续期首次写入", first):
            second = _read_once(api_client, test_logger, "5m", tag, "180s 第一次回读续期", 180)
            _require_hit(failures, "180s 第一次回读续期", first, second, "5m")
            third = _read_once(api_client, test_logger, "5m", tag, "360s 第二次回读续期", 180)
            _require_hit(failures, "360s 第二次回读续期", first, third, "5m")
            fourth = _read_once(api_client, test_logger, "5m", tag, "540s 第三次回读续期", 180)
            _require_hit(failures, "540s 第三次回读续期", first, fourth, "5m")
            fifth = _read_once(api_client, test_logger, "5m", tag, "540s 续期后空闲 310s 回读", 310)
            _require_miss(failures, "540s 续期后空闲 310s 原缓存失效", first, fifth, "5m")
        _finish("180s/360s/540s 三次续期命中后，再空闲 310s 应过期", "专项场景5",
                "180s/360s/540s 三次回读均命中并续期；最后无活动 310s 后不得完整命中，且应重新写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_06_ttl_1h_hit_after_360s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "1h", tag, "1h 360s 首次写入")
        if _require_200(failures, "1h 360s 首次写入", first):
            second = _read_once(api_client, test_logger, "1h", tag, "1h 360s 回读", 360)
            _require_hit(failures, "1h 360s 回读", first, second, "1h")
        _finish("1h 超过 5m 小于 1h 仍应命中", "专项场景6", "等待 360s 后命中−前置命中==写入量",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_07_ttl_1h_hit_within_and_expired_after_renewal_3611s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "1h", tag, "1h 首次写入")
        if _require_200(failures, "1h 首次写入", first):
            second = _read_once(api_client, test_logger, "1h", tag, "1h 内回读并续期", 10)
            _require_hit(failures, "1h 内回读并续期", first, second, "1h")
            third = _read_once(api_client, test_logger, "1h", tag,
                               "最后一次命中后空闲 3611s 回读", 3611)
            _require_miss(failures, "1h 续期后差值 11s 原缓存失效", first, third, "1h")
        _finish("1h 内命中续期，续期后空闲 3611s 失效", "专项场景7",
                "1h 内命中并续期；最后一次命中后空闲 3611s（差值 11s>10s）失效并重新写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_08_ttl_1h_hit_within_and_expired_after_3630s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "1h", tag, "1h 3630s 绝对过期首次写入")
        if _require_200(failures, "1h 3630s 绝对过期首次写入", first):
            second = _read_once(api_client, test_logger, "1h", tag, "1h 3630s 绝对过期回读", 3630)
            _require_miss(failures, "1h 3630s 绝对过期", first, second, "1h")
        _finish("1h 冷写后 3630s 绝对过期", "专项场景8",
                "冷写完成后无中间回读，空闲 3630s（1h+30s 网络抖动缓冲）后不得完整命中，且应重新写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_09_cache_tenant_isolation_with_ttl_api_key(self, api_client, test_logger):
        key2 = os.environ.get("TTL_API_KEY", "")
        if not key2 or key2 == api_client.api_key:
            _record("双 Key 租户隔离", "专项场景9", "TTL_API_KEY 必须存在且不同于 API_KEY",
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
        _finish("key1 与 key2 缓存租户隔离", "专项场景9", "key1 命中，key2 不命中且独立写入，key1 后续仍命中",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_10_cache_tenant_ttl_not_renewed_by_other_user(self, api_client, test_logger):
        _require_tenant_keys(api_client, "跨用户访问不得续期", "专项场景10")
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "key1 0s 首次写入")
        if _require_200(failures, "key1 0s 首次写入", first):
            key2_first = _read_once(api_client, test_logger, "5m", tag,
                                    "key2 180s 同请求", 180, auth_env="TTL_API_KEY")
            _require_tenant_miss(failures, "key2 180s 不得命中 key1", first, key2_first, "5m")
            key2_hit = _read_once(api_client, test_logger, "5m", tag,
                                  "key2 自身 180s 后回读", 180, auth_env="TTL_API_KEY")
            _require_hit(failures, "key2 自身缓存仍应命中", key2_first, key2_hit, "5m")
            key1_expired = _read_once(api_client, test_logger, "5m", tag,
                                      "key1 空闲 360s 后回读")
            _require_miss(failures, "key1 未被 key2 续期，360s 应过期", first, key1_expired, "5m")
        _finish("跨用户访问不得互相续期，TTL 计时独立", "专项场景10",
                "key1 空闲 360s（TTL+60s 边界余量）后过期重写；key2 在 180s 独立写入后再空闲 180s 回读仍命中",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_11_cache_tenant_isolation_reverse_write_order(self, api_client, test_logger):
        _require_tenant_keys(api_client, "反向冷写顺序隔离", "专项场景11")
        failures: List[str] = []
        tag = uuid.uuid4().hex
        key2_first = _write_once(api_client, test_logger, "5m", tag,
                                 "key2 反向首次写入", auth_env="TTL_API_KEY")
        if _require_200(failures, "key2 反向首次写入", key2_first):
            key1_first = _read_once(api_client, test_logger, "5m", tag, "key1 随后同请求")
            _require_tenant_miss(failures, "key1 不得命中 key2", key2_first, key1_first, "5m")
            key1_hit = _read_once(api_client, test_logger, "5m", tag, "key1 自身回读")
            _require_hit(failures, "key1 自身回读", key1_first, key1_hit, "5m")
            key2_hit = _read_once(api_client, test_logger, "5m", tag,
                                  "key2 自身回读", 0, auth_env="TTL_API_KEY")
            _require_hit(failures, "key2 自身回读", key2_first, key2_hit, "5m")
        _finish("反向冷写顺序仍保持租户隔离", "专项场景11",
                "key2 先写时 key1 不得命中且独立写入；双方随后各自回读均命中且不重复写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_12_cache_tenant_partial_prefix_isolation(self, api_client, test_logger):
        _require_tenant_keys(api_client, "共享部分前缀隔离", "专项场景12")
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "key1 长前缀后缀 A",
                            suffix="Reply OK only for tenant A.")
        if _require_200(failures, "key1 长前缀后缀 A", first):
            key2_out = _read_once(api_client, test_logger, "5m", tag, "key2 同长前缀后缀 B",
                                  auth_env="TTL_API_KEY", suffix="Reply OK only for tenant B.")
            _require_tenant_miss(failures, "key2 不得复用 key1 部分前缀", first, key2_out, "5m")
            key1_hit = _read_once(api_client, test_logger, "5m", tag, "key1 原后缀 A 回读",
                                  suffix="Reply OK only for tenant A.")
            _require_hit(failures, "key1 原缓存未被 key2 影响", first, key1_hit, "5m")
        _finish("共享部分前缀不得跨用户命中", "专项场景12",
                "相同长前缀不同后缀时 key2 不得产生来自 key1 的增量命中，且 key1 原缓存保持可命中",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_13_cache_tenant_independent_ttl_lifetimes(self, api_client, test_logger):
        _require_tenant_keys(api_client, "不同 TTL 生命周期隔离", "专项场景13")
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "key1 5m 首次写入")
        if _require_200(failures, "key1 5m 首次写入", first):
            key2_first = _read_once(api_client, test_logger, "1h", tag,
                                    "key2 1h 同请求", auth_env="TTL_API_KEY")
            _require_tenant_miss(failures, "key2 1h 不得命中 key1 5m", first, key2_first,
                                 "1h", first_ttl="5m")
            key1_expired = _read_once(api_client, test_logger, "5m", tag,
                                      "key1 5m 空闲 311s 后回读", 311)
            _require_miss(failures, "key1 5m 差值 11s 应过期", first, key1_expired, "5m")
            key2_hit = _read_once(api_client, test_logger, "1h", tag,
                                  "key2 1h 同期回读", 0, auth_env="TTL_API_KEY")
            _require_hit(failures, "key2 1h 不受 key1 过期影响", key2_first, key2_hit, "1h")
        _finish("不同用户的 TTL 档位和生命周期互不影响", "专项场景13",
                "311s 后 key1 的 5m 缓存过期重写，key2 的 1h 缓存仍命中且不重复写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_14_cache_tenant_concurrent_cold_write_isolation(self, api_client, test_logger):
        _require_tenant_keys(api_client, "双用户并发冷写隔离", "专项场景14")
        failures: List[str] = []
        tag = uuid.uuid4().hex
        baseline1 = _write_once(api_client, test_logger, "5m", uuid.uuid4().hex,
                                "key1 并发冷基线")
        baseline2 = _write_once(api_client, test_logger, "5m", uuid.uuid4().hex,
                                "key2 并发冷基线", auth_env="TTL_API_KEY")
        payload1 = _cache_payload(api_client, "5m", tag)
        payload2 = copy.deepcopy(payload1)
        TestLogger.log_request(test_logger, payload1["messages"],
                               {"endpoint": "/v1/chat/completions", "scene": "key1 并发冷写"})
        TestLogger.log_request(test_logger, payload2["messages"],
                               {"endpoint": "/v1/chat/completions", "scene": "key2 并发冷写"})
        client1 = copy.copy(api_client)
        client2 = copy.copy(api_client)
        client1.session = requests.Session()
        client2.session = requests.Session()
        for client in (client1, client2):
            client.session.verify = api_client.session.verify
            client.session.proxies = dict(api_client.session.proxies)
            client.session.cert = api_client.session.cert
        with ThreadPoolExecutor(max_workers=2) as pool:
            future1 = pool.submit(_send, client1, "chat", payload1, False, "API_KEY")
            future2 = pool.submit(_send, client2, "chat", payload2, False, "TTL_API_KEY")
            first = future1.result()
            key2_first = future2.result()
        client1.session.close()
        client2.session.close()
        global _CURRENT_SCENE
        for scene, payload, out, auth_env in (
                ("key1 并发冷写", payload1, first, "API_KEY"),
                ("key2 并发冷写", payload2, key2_first, "TTL_API_KEY")):
            _CURRENT_SCENE = scene
            _append_round("chat", payload, out, auth_env=auth_env)
        _require_tenant_miss(failures, "key1 并发响应不得复用其他用户缓存", baseline1,
                             first, "5m")
        _require_tenant_miss(failures, "key2 并发响应不得复用其他用户缓存", baseline2,
                             key2_first, "5m")
        control_tag = uuid.uuid4().hex
        control_first = _write_once(api_client, test_logger, "5m", control_tag,
                                    "key1 并发后隔离控制写入")
        control_key2 = _read_once(api_client, test_logger, "5m", control_tag,
                                  "key2 并发后隔离控制请求", auth_env="TTL_API_KEY")
        _require_tenant_miss(failures, "并发后仍不得跨用户命中", control_first,
                             control_key2, "5m")
        key1_hit = _read_once(api_client, test_logger, "5m", tag, "key1 并发后回读")
        _require_hit(failures, "key1 并发后自身回读", first, key1_hit, "5m")
        key2_hit = _read_once(api_client, test_logger, "5m", tag,
                              "key2 并发后回读", 0, auth_env="TTL_API_KEY")
        _require_hit(failures, "key2 并发后自身回读", key2_first, key2_hit, "5m")
        _finish("双用户并发冷写仍保持隔离", "专项场景14",
                "相同请求并发时双方均独立写入，随后各自回读命中且不重复写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_15_cache_tenant_stream_nonstream_isolation(self, api_client, test_logger):
        _require_tenant_keys(api_client, "流式与非流式租户隔离", "专项场景15")
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "key1 非流式首次写入")
        if _require_200(failures, "key1 非流式首次写入", first):
            baseline_tag = uuid.uuid4().hex
            stream_baseline = _stream_once(api_client, test_logger, "5m", baseline_tag,
                                           "key2 流式冷基线", auth_env="TTL_API_KEY")
            key2_first = _stream_once(api_client, test_logger, "5m", tag,
                                      "key2 流式同请求", auth_env="TTL_API_KEY")
            _require_tenant_miss(failures, "key2 流式不得命中 key1", stream_baseline,
                                 key2_first, "5m")
            same_mode_tag = uuid.uuid4().hex
            key1_stream = _stream_once(api_client, test_logger, "5m", same_mode_tag,
                                       "key1 同流式隔离控制")
            key2_stream = _stream_once(api_client, test_logger, "5m", same_mode_tag,
                                       "key2 同流式隔离控制", auth_env="TTL_API_KEY")
            _require_tenant_miss(failures, "同流式请求仍不得跨用户命中", key1_stream,
                                 key2_stream, "5m")
            key2_hit = _stream_once(api_client, test_logger, "5m", tag,
                                    "key2 流式自身回读", auth_env="TTL_API_KEY")
            _require_hit(failures, "key2 流式自身回读", key2_first, key2_hit, "5m")
            key1_hit = _read_once(api_client, test_logger, "5m", tag, "key1 非流式回读")
            _require_hit(failures, "key1 非流式回读", first, key1_hit, "5m")
        _finish("流式与非流式请求之间保持租户隔离", "专项场景15",
                "key2 流式不得命中 key1 非流式缓存；同流式负向控制亦不得跨用户命中；双方随后各自回读命中",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_16_cache_tenant_invalid_key_cannot_use_cache(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "key1 非法 Key 场景首次写入")
        if _require_200(failures, "key1 非法 Key 场景首次写入", first):
            invalid = _read_once(api_client, test_logger, "5m", tag, "无效 Key 同请求",
                                 auth_env="INVALID_API_KEY")
            if invalid["status"] not in (401, 403):
                failures.append(f"无效 Key 应 401/403，实际 HTTP {invalid['status']}")
            invalid_hit = _cached_tokens(invalid, "chat")
            if isinstance(invalid_hit, int) and invalid_hit > 0:
                failures.append(f"无效 Key 不得读取缓存，实际命中={invalid_hit}")
            invalid_write = _write_tokens(invalid, "chat", "5m")
            if isinstance(invalid_write, int) and invalid_write > 0:
                failures.append(f"无效 Key 不得写入缓存，实际写入={invalid_write}")
            key1_hit = _read_once(api_client, test_logger, "5m", tag, "key1 非法请求后回读")
            _require_hit(failures, "key1 缓存不受无效 Key 影响", first, key1_hit, "5m")
        _finish("无效 Key 不得利用已有缓存或影响正常用户", "专项场景16",
                "无效 Key 返回 401/403 且不产生缓存写入，key1 后续仍正常命中",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_17_cache_three_tenant_isolation_matrix(self, api_client, test_logger):
        _require_tenant_keys(api_client, "三用户两两隔离矩阵", "专项场景17", count=3)
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "key1 三用户首次写入")
        if _require_200(failures, "key1 三用户首次写入", first):
            key2_first = _read_once(api_client, test_logger, "5m", tag,
                                    "key2 三用户同请求", auth_env="TTL_API_KEY")
            _require_tenant_miss(failures, "key2 不得命中 key1", first, key2_first, "5m")
            key3_first = _read_once(api_client, test_logger, "5m", tag,
                                    "key3 三用户同请求", auth_env="TTL_API_KEY_3")
            _require_tenant_miss(failures, "key3 不得命中 key1/key2", first, key3_first, "5m")
            key1_hit = _read_once(api_client, test_logger, "5m", tag, "key1 三用户回读")
            _require_hit(failures, "key1 三用户自身回读", first, key1_hit, "5m")
            key2_hit = _read_once(api_client, test_logger, "5m", tag,
                                  "key2 三用户回读", 0, auth_env="TTL_API_KEY")
            _require_hit(failures, "key2 三用户自身回读", key2_first, key2_hit, "5m")
            key3_hit = _read_once(api_client, test_logger, "5m", tag,
                                  "key3 三用户回读", 0, auth_env="TTL_API_KEY_3")
            _require_hit(failures, "key3 三用户自身回读", key3_first, key3_hit, "5m")
        _finish("三用户两两缓存隔离", "专项场景17",
                "key2/key3 首次均不得命中其他用户且独立写入，三用户随后各自回读均命中",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_18_cache_cross_protocol_tenant_isolation(self, api_client, test_logger):
        _require_tenant_keys(api_client, "跨协议租户隔离", "专项场景18")
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "key1 Chat 首次写入")
        if _require_200(failures, "key1 Chat 首次写入", first):
            baseline_tag = uuid.uuid4().hex
            responses_baseline = _responses_once(api_client, test_logger, "5m", baseline_tag,
                                                 "key2 Responses 冷基线", auth_env="TTL_API_KEY")
            key2_first = _responses_once(api_client, test_logger, "5m", tag,
                                         "key2 Responses 同逻辑请求", auth_env="TTL_API_KEY")
            _require_tenant_miss(failures, "key2 Responses 不得命中 key1 Chat",
                                 responses_baseline, key2_first, "5m",
                                 first_endpoint="responses", second_endpoint="responses")
            same_protocol_tag = uuid.uuid4().hex
            key1_responses = _responses_once(api_client, test_logger, "5m", same_protocol_tag,
                                             "key1 同 Responses 隔离控制")
            key2_responses = _responses_once(api_client, test_logger, "5m", same_protocol_tag,
                                             "key2 同 Responses 隔离控制", auth_env="TTL_API_KEY")
            _require_tenant_miss(failures, "同 Responses 请求仍不得跨用户命中",
                                 key1_responses, key2_responses, "5m",
                                 first_endpoint="responses", second_endpoint="responses")
            key1_hit = _read_once(api_client, test_logger, "5m", tag, "key1 Chat 回读")
            _require_hit(failures, "key1 Chat 自身回读", first, key1_hit, "5m")
            key2_hit = _responses_once(api_client, test_logger, "5m", tag,
                                       "key2 Responses 回读", auth_env="TTL_API_KEY")
            _require_hit(failures, "key2 Responses 自身回读", key2_first, key2_hit,
                         "5m", endpoint="responses")
        _finish("Chat 与 Responses 之间保持租户隔离", "专项场景18",
                "key2 Responses 不得命中 key1 Chat；同 Responses 负向控制亦不得跨用户命中；双方随后各自回读命中",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_19_same_key_cross_protocol_cache_hit_within_ttl(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _write_once(api_client, test_logger, "5m", tag, "同 key Chat 首次写入")
        if _require_200(failures, "同 key Chat 首次写入", first):
            write = _write_tokens(first, "chat", "5m")
            if not isinstance(write, int) or write <= 0:
                failures.append(f"同 key Chat 应产生冷写入，实际={write!r}")
            responses = _responses_once(api_client, test_logger, "5m", tag,
                                        "同 key Responses 跨协议回读")
            _require_cross_protocol_hit(failures, "Chat → Responses 跨协议命中",
                                        responses, "responses")
            messages = _messages_once(api_client, test_logger, "5m", tag,
                                      "同 key Messages 跨协议回读")
            _require_cross_protocol_hit(failures, "Chat/Responses → Messages 跨协议命中",
                                        messages, "anthropic")
        _finish("同一 Key 在三种协议间跨协议命中", "专项场景19",
                "同一 API_KEY、同一逻辑前缀和 5m 存活期内，Chat 冷写后 Responses 与 Messages 均 HTTP 200 且命中至少 256 Token",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_20_cross_session_ttl_pool_isolated(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        session_a = f"cache-ttl-a-{tag}"
        session_b = f"cache-ttl-b-{tag}"
        five_first = _session_once(api_client, test_logger, "5m", tag, session_a,
                                   "会话 A 以 5m 冷写独立前缀")
        if _require_200(failures, "会话 A 以 5m 冷写独立前缀", five_first):
            hour_first = _session_once(api_client, test_logger, "1h", tag, session_b,
                                       "会话 B 以 1h 请求同一前缀", 0)
            _require_ttl_pool_independent_write(
                failures, "会话 B 不得命中会话 A 的 5m 缓存且应独立写入 1h",
                five_first, hour_first, "5m", "1h")
            five_hit = _session_once(api_client, test_logger, "5m", tag, session_a,
                                     "会话 A 以 5m 同档回读", 0)
            _require_hit(failures, "会话 A 以 5m 同档回读",
                         five_first, five_hit, "5m")
            hour_hit = _session_once(api_client, test_logger, "1h", tag, session_b,
                                     "会话 B 以 1h 同档回读", 0)
            _require_hit(failures, "会话 B 以 1h 同档回读",
                         hour_first, hour_hit, "1h")
        _finish("跨会话 5m/1h 两档缓存隔离", "专项场景20",
                "会话 A 以 5m 冷写，会话 B 以 1h 请求同一前缀不得命中且必须独立写入；"
                "随后 5m/1h 各自同档回读均命中且不重复写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_21_default_ttl_5m_expires_at_320s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _default_ttl_once(api_client, test_logger, tag,
                                  "省略 ttl 默认 5m 首次写入")
        if _require_200(failures, "省略 ttl 默认 5m 首次写入", first):
            second = _default_ttl_once(api_client, test_logger, tag,
                                       "省略 ttl 默认 5m 存活命中")
            _require_hit(failures, "省略 ttl 默认 5m 存活命中",
                         first, second, "5m")
            third = _default_ttl_once(api_client, test_logger, tag,
                                      "默认 5m 最后一次命中后空闲 320s", 320)
            _require_miss(failures, "省略 ttl 应按默认 5m 在差值 20s 时过期",
                          first, third, "5m")
        _finish("省略 ttl 时默认按 5m 存活和过期", "专项场景21",
                "prompt_cache_options 仅保留 mode=implicit、省略 ttl；默认缓存应写入并命中，"
                "最后一次命中后空闲 320s（差值 20s，大于 10s）应过期并重新写入 5m 缓存",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_22_empty_ttl_defaults_to_5m_expires_at_320s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _empty_ttl_once(api_client, test_logger, tag,
                                "空字符串 ttl 默认 5m 首次写入")
        if _require_200(failures, "空字符串 ttl 默认 5m 首次写入", first):
            second = _empty_ttl_once(api_client, test_logger, tag,
                                     "空字符串 ttl 默认 5m 存活命中")
            _require_hit(failures, "空字符串 ttl 默认 5m 存活命中",
                         first, second, "5m")
            third = _empty_ttl_once(api_client, test_logger, tag,
                                    "空字符串 ttl 最后一次命中后空闲 320s", 320)
            _require_miss(failures, "空字符串 ttl 应按默认 5m 在差值 20s 时过期",
                          first, third, "5m")
        _finish("显式空字符串 ttl 时默认按 5m 存活和过期", "专项场景22",
                "prompt_cache_options.mode=implicit 且 ttl 为空字符串；默认缓存应写入并命中，"
                "最后一次命中后空闲 320s（差值 20s，大于 10s）应过期并重新写入 5m 缓存",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_23_same_session_ttl_switch_isolated(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        session_a = f"cache-ttl-switch-a-{tag}"
        first = _session_once(api_client, test_logger, "5m", tag, session_a,
                              "同一会话先以 5m 写入")
        if _require_200(failures, "同一会话先以 5m 写入", first):
            switch = _session_once(api_client, test_logger, "1h", tag, session_a,
                                   "同一会话切换到 1h 请求同一前缀", 0)
            _require_ttl_pool_independent_write(
                failures, "同会话切到 1h 不得命中 5m 且应独立写入",
                first, switch, "5m", "1h")
            third = _session_once(api_client, test_logger, "5m", tag, session_a,
                                  "1h 独立写入后 311s 再请求 5m", 311)
            _require_miss(failures, "1h 操作不得给 5m 续期，311s 后 5m 应过期",
                          first, third, "5m")
            hour_hit = _session_once(api_client, test_logger, "1h", tag, session_a,
                                     "5m 过期后 1h 同档回读", 0)
            _require_hit(failures, "5m 过期不影响独立 1h 缓存",
                         switch, hour_hit, "1h")
        _finish("同一会话 TTL 切档隔离及生命周期独立", "专项场景23",
                "同一会话先以 5m 写入，切到 1h 不得命中且必须独立写入；"
                "1h 操作不得给 5m 续期，311s 后 5m 过期重写而 1h 仍命中",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_24_cross_session_reverse_ttl_pool_isolated(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        session_a = f"cache-ttl-reverse-a-{tag}"
        session_b = f"cache-ttl-reverse-b-{tag}"
        hour_first = _session_once(api_client, test_logger, "1h", tag, session_b,
                                   "会话 B 以 1h 冷写独立前缀")
        if _require_200(failures, "会话 B 以 1h 冷写独立前缀", hour_first):
            five_first = _session_once(api_client, test_logger, "5m", tag, session_a,
                                       "会话 A 以 5m 请求同一前缀", 0)
            _require_ttl_pool_independent_write(
                failures, "会话 A 不得命中会话 B 的 1h 缓存且应独立写入 5m",
                hour_first, five_first, "1h", "5m")
            hour_hit = _session_once(api_client, test_logger, "1h", tag, session_b,
                                     "会话 B 以 1h 同档回读", 0)
            _require_hit(failures, "会话 B 以 1h 同档回读",
                         hour_first, hour_hit, "1h")
            five_hit = _session_once(api_client, test_logger, "5m", tag, session_a,
                                     "会话 A 以 5m 同档回读", 0)
            _require_hit(failures, "会话 A 以 5m 同档回读",
                         five_first, five_hit, "5m")
        _finish("跨会话 1h/5m 反向两档缓存隔离", "专项场景24",
                "会话 B 以 1h 冷写，会话 A 以 5m 请求同一前缀不得命中且必须独立写入；"
                "随后 1h/5m 各自同档回读均命中且不重复写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_25_responses_ttl_5m_expires_at_360s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _responses_agdc2_160_ttl_once(
            api_client, test_logger, tag, "Responses 5m 360s 首次写入")
        if _require_200(failures, "Responses 5m 360s 首次写入", first):
            second = _responses_agdc2_160_ttl_once(
                api_client, test_logger, tag, "Responses 5m 360s 过期回读",
                wait_seconds=360)
            _require_miss(failures, "Responses 5m 360s 原缓存过期不命中",
                          first, second, "5m", endpoint="responses")
        _finish("Responses 5m 空闲 360s 原缓存应过期不命中", "专项场景25",
                "AGDC2-160/161 补充：Responses 同前缀冷写后静默等待 360s，"
                "cached_tokens 不得完整命中，且应重新写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_26_messages_ttl_5m_expires_at_360s(self, api_client, test_logger):
        failures: List[str] = []
        tag = uuid.uuid4().hex
        first = _messages_agdc2_160_161_ttl_once(
            api_client, test_logger, tag, "Messages 5m 360s 首次写入")
        if _require_200(failures, "Messages 5m 360s 首次写入", first):
            second = _messages_agdc2_160_161_ttl_once(
                api_client, test_logger, tag, "Messages 5m 360s 过期回读",
                wait_seconds=360)
            _require_miss(failures, "Messages 5m 360s 原缓存过期不命中",
                          first, second, "5m", endpoint="anthropic")
        _finish("Messages 5m 空闲 360s 原缓存应过期不命中", "专项场景26",
                "AGDC2-160/161 补充：Messages 同前缀冷写后静默等待 360s，"
                "cache_read_input_tokens 不得完整命中，且应重新写入",
                "FAIL" if failures else "PASS", failures, test_logger)

    @pytest.mark.cache_ttl
    @pytest.mark.slow_ttl
    def test_27_responses_invalid_mode_and_ttl(self, api_client, test_logger):
        global _CURRENT_SCENE
        failures: List[str] = []
        scenarios = (
            ("implicit", "30M", "ttl"),
            ("ephemeral", "5m", "mode"),
        )
        for mode, ttl, field in scenarios:
            _CURRENT_SCENE = f"Responses 非法 {field}（{mode}/{ttl}）"
            payload = {
                "model": api_client.model_name,
                "max_output_tokens": 256,
                "stream": False,
                "store": False,
                "input": [{"role": "user", "content":
                           f"{_ticket_session_text(uuid.uuid4().hex)}\n请只回复 OK"}],
                "prompt_cache_options": {"mode": mode, "ttl": ttl},
            }
            out = _send(api_client, "responses", payload, False)
            _append_round("responses", payload, out)
            if out["status"] != 400:
                failures.append(f"Responses {field}={mode if field == 'mode' else ttl} "
                                f"应 400，实际 HTTP {out['status']}：{out['text'][:400]!r}")
            if field.lower() not in out["text"].lower():
                failures.append(f"Responses 非法 {field} 的错误未定位字段 {field}，"
                                f"实际={out['text'][:400]!r}")
        _finish("Responses 非法 ttl=30M 与 mode=ephemeral 均应 400 并定位字段", "专项场景27",
                "先执行 ttl=30M 返回 400 且错误指向 ttl；再执行 mode=ephemeral 返回 400 且错误指向 mode",
                "FAIL" if failures else "PASS", failures, test_logger)
