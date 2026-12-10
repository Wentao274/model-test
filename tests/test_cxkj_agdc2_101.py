"""AGDC2-101 辰希科技 P0 测试异常结果回放套件（17 用例）。

来源：ones工单/辰希科技/AGDC2-101/副本edgeai-P0测试异常结果.xlsx
（不通过明细 17 行，模型 kimi-k3.1）。逻辑与报告样式参考
tests/test_yqzl_agdc2_75.py（数据驱动回放+断言引擎+HTML 报告）；用
例定义由 scripts/extract_cxkj_agdc2_101.py 提取（tests/data/
cxkj_agdc2_101_cases.json——程序化产物勿手工编辑）。每用例一方法，
预期行为按表格「期望结果」正向断言（实测形态=缺陷复现），TTL-4 按
表格判定「观察项」仅记录不判。

Jenkins：仅 marker 执行（不进 SPECIFIC_TEST——用户指定
2026-11-30）。报告构造同 zjxm 套件口径（用户指定 2026-12-01）：全量
请求录制 _CXKJ_RECORDER（内存态），conftest 会话末导出
cxkj_records.json（alluredir 同级）并由 base/cxkj_html_report.py 生
成 HTML+MD 至 --summary-report-dir（Jenkinsfile:
${BUILD_OUTPUT_DIR}/allure-report）。
"""

import json
import time
from typing import Any, Dict, List, Optional

import pytest

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_CASES_PATH = __file__.replace(
    "test_cxkj_agdc2_101.py", "data/cxkj_agdc2_101_cases.json")
with open(_CASES_PATH, encoding="utf-8") as _f:
    _CASES: List[Dict[str, Any]] = json.load(_f)
_BY_IDX: Dict[int, Dict[str, Any]] = {c["idx"]: c for c in _CASES}

# 全量请求录制（报告数据源）：每用例一条，内存态；conftest 在会话末
# 导出 JSON 并生成 HTML/MD 报告（base/cxkj_html_report.py）。
_CXKJ_RECORDER: List[Dict[str, Any]] = []


# ---------------------------------------------------------------- 引擎

def _url(endpoint: str, api_client: ModelAPIClient) -> str:
    if endpoint == "anthropic":
        return f"{api_client.base_url}/anthropic/v1/messages"
    if endpoint == "responses":
        return f"{api_client.api_prefix}/responses"
    return f"{api_client.api_prefix}/chat/completions"


def _send(api_client: ModelAPIClient, endpoint: str, payload: Dict[str, Any],
          stream: bool) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if endpoint == "anthropic":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    start = time.time()
    resp = api_client.session.post(
        _url(endpoint, api_client), json=payload, headers=headers,
        timeout=api_client.timeout, stream=True)
    elapsed = time.time() - start
    out: Dict[str, Any] = {
        "status": resp.status_code, "headers": dict(resp.headers),
        "text": "", "usage": {}, "content": "", "reasoning": "",
        "block_types": [], "finish": None, "elapsed": elapsed,
        "json": None,
    }
    if not stream:
        out["text"] = resp.text
        try:
            data = resp.json()
            out["json"] = data
        except ValueError:
            return out
        out["usage"] = data.get("usage") or {}
        if endpoint == "responses":
            for item in data.get("output") or []:
                if not isinstance(item, dict):
                    continue
                itype = item.get("type")
                out["block_types"].append(itype)
                if itype == "message":
                    for blk in item.get("content") or []:
                        if (isinstance(blk, dict)
                                and blk.get("type") == "output_text"):
                            out["content"] += str(blk.get("text") or "")
                elif itype == "reasoning":
                    for blk in item.get("content") or []:
                        if isinstance(blk, dict):
                            out["reasoning"] += str(blk.get("text") or "")
                    out["reasoning"] += str(item.get("summary") or "")
            out["finish"] = data.get("status")
        elif endpoint == "anthropic":
            for b in data.get("content") or []:
                if isinstance(b, dict):
                    out["block_types"].append(b.get("type"))
                    if b.get("type") == "text":
                        out["content"] += str(b.get("text") or "")
                    elif b.get("type") == "thinking":
                        out["reasoning"] += str(b.get("thinking") or "")
            out["finish"] = data.get("stop_reason")
        else:
            choices = data.get("choices") or []
            if choices:
                msg = choices[0].get("message") or {}
                out["content"] = str(msg.get("content") or "")
                out["reasoning"] = str(msg.get("reasoning_content") or "")
                out["finish"] = choices[0].get("finish_reason")
        return out
    raw_lines = []
    for raw in resp.iter_lines():
        if raw:
            raw_lines.append(raw.decode("utf-8")
                           if isinstance(raw, bytes) else raw)
    out["text"] = "\n".join(raw_lines)
    for line in raw_lines:
        if not line.startswith("data:"):
            continue
        data_str = line[5:].strip()
        if data_str == "[DONE]":
            continue
        try:
            frame = json.loads(data_str)
        except ValueError:
            continue
        if frame.get("usage"):
            out["usage"].update(frame["usage"])
        if endpoint == "responses":
            etype = frame.get("type") or ""
            if etype == "response.output_text.delta":
                out["content"] += str(frame.get("delta") or "")
                if "message" not in out["block_types"]:
                    out["block_types"].append("message")
            elif etype.startswith("response.reasoning"):
                out["reasoning"] += str(frame.get("delta") or "")
                if "reasoning" not in out["block_types"]:
                    out["block_types"].append("reasoning")
            elif etype == "response.completed":
                out["finish"] = (frame.get("response") or {}).get("status")
                ru = (frame.get("response") or {}).get("usage")
                if isinstance(ru, dict):
                    out["usage"].update(ru)
        elif endpoint == "anthropic":
            etype = frame.get("type")
            if etype == "content_block_start":
                block = frame.get("content_block") or {}
                out["block_types"].append(block.get("type"))
            elif etype == "content_block_delta":
                delta = frame.get("delta") or {}
                dtype = delta.get("type")
                if dtype == "text_delta":
                    out["content"] += str(delta.get("text") or "")
                elif dtype == "thinking_delta":
                    out["reasoning"] += str(delta.get("thinking") or "")
            elif etype == "message_delta":
                out["finish"] = (frame.get("delta") or {}).get("stop_reason")
        else:
            choices = frame.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            out["content"] += str(delta.get("content") or "")
            out["reasoning"] += str(delta.get("reasoning_content") or "")
            if choices[0].get("finish_reason"):
                out["finish"] = choices[0]["finish_reason"]
    return out


def _log(test_logger, case: Dict[str, Any], payload: Dict[str, Any]) -> None:
    TestLogger.log_request(
        test_logger,
        payload.get("messages") or payload.get("input") or [payload],
        {"endpoint": case["path"], "stream": "(表格原样)",
         "scene": f"[{case['xid']}] {case['title']}"})


def _resp_summary(r: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """响应摘要（录制留证）：finish/块类型/usage/正文截断。"""
    if r is None:
        return None
    return {
        "status": r.get("status"),
        "finish": r.get("finish"),
        "block_types": r.get("block_types"),
        "usage": r.get("usage"),
        "content": (r.get("content") or "")[:600],
        "reasoning": (r.get("reasoning") or "")[:300],
        "text_head": (r.get("text") or "")[:400],
        "raw_response": r.get("text") or "",
    }


def _finish(case: Dict[str, Any], failures: List[str],
            payload: Optional[Dict[str, Any]],
            r: Optional[Dict[str, Any]], test_logger) -> None:
    """录制一条结果记录（内存态，会话末由 conftest 导出）并收口断言。"""
    _CXKJ_RECORDER.append({
        "xid": case["xid"],
        "title": case["title"],
        "protocol": case["protocol"],
        "path": case["path"],
        "expect": case["expect"],
        "defect": case.get("defect", ""),
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "req_body": payload,
        "resp_body": _resp_summary(r),
        "status": (r or {}).get("status"),
        "elapsed": round((r or {}).get("elapsed") or 0, 2),
    })
    if failures:
        for f in failures:
            test_logger.info("  - %s", f)
    assert not failures, (
        f"[{case['xid']}] {case['title']} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {f}" for f in failures))


def _payload_of(case: Dict[str, Any], api_client: ModelAPIClient) -> Dict[str, Any]:
    p = dict(case["payload"])
    p.pop("_raw_unparsed", None)
    p["model"] = api_client.model_name
    return p


def _run_send(case: Dict[str, Any], api_client: ModelAPIClient,
              test_logger) -> "tuple[Dict[str, Any], Dict[str, Any]]":
    """构造 payload 并发送，返回 (payload, r)——payload 供录制留证。"""
    payload = _payload_of(case, api_client)
    stream = bool(payload.get("stream"))
    _log(test_logger, case, payload)
    r = _send(api_client, case["protocol"], payload, stream)
    test_logger.info(
        f"[{case['xid']}] HTTP {r['status']}, elapsed={r['elapsed']:.1f}s, "
        f"usage={r['usage']!r}, 正文截200={r['content'][:200]!r}")
    return payload, r


def _a_4xx(fail: List[str], tag: str, r: Dict[str, Any],
           expect_note: str) -> None:
    """期望 HTTP 4xx（实测 500/200 静默接受=缺陷复现）。"""
    if not (400 <= r["status"] < 500):
        fail.append(
            f"[{tag}] HTTP {r['status']}（期望 4xx——{expect_note}；实测"
            f"{'500 服务端错误' if r['status'] >= 500 else '200 静默接受'}"
            f"=缺陷复现），响应: {r['text'][:300]}")


# ---------------------------------------------------------------- 套件类

class TestCxkjAGDC2_101:
    """AGDC2-101 辰希科技 P0 测试异常结果回放（17 用例）。"""

    def _run_4xx_case(self, api_client, test_logger, idx: int,
                      expect_note: str) -> None:
        case = _BY_IDX[idx]
        fail: List[str] = []
        payload: Optional[Dict[str, Any]] = None
        r: Optional[Dict[str, Any]] = None
        try:
            payload, r = _run_send(case, api_client, test_logger)
            _a_4xx(fail, f"{case['xid']}", r, expect_note)
        except Exception as e:
            fail.append(f"用例执行异常: {e}")
        _finish(case, fail, payload, r, test_logger)

    @pytest.mark.cxkj_agdc2_101
    def test_01_messages_field_missing(self, api_client, test_logger):
        """#81-1 缺 messages 字段应 4xx（实测 500）。"""
        self._run_4xx_case(api_client, test_logger, 1,
                           "缺少 messages 字段应返回 4xx 参数错误")

    @pytest.mark.cxkj_agdc2_101
    def test_02_messages_null(self, api_client, test_logger):
        """#81-2 messages=null 应 4xx（实测 500）。"""
        self._run_4xx_case(api_client, test_logger, 2,
                           "messages=null 应返回 4xx 参数错误")

    @pytest.mark.cxkj_agdc2_101
    def test_03_messages_empty(self, api_client, test_logger):
        """#81-3 messages=[] 应 4xx（实测 500）。"""
        self._run_4xx_case(api_client, test_logger, 3,
                           "messages=[] 应返回 4xx 参数错误")

    @pytest.mark.cxkj_agdc2_101
    def test_04_temperature_string_type(self, api_client, test_logger):
        """#82 temperature="banana" 类型错误应 4xx（实测 500 unmarshal）。"""
        self._run_4xx_case(api_client, test_logger, 4,
                           "类型错误应返回 4xx（客户端会误判 500 而反复重试）")

    @pytest.mark.cxkj_agdc2_101
    def test_05_thinking_type_auto(self, api_client, test_logger):
        """#31 thinking.type=auto 非官方枚举应 4xx（实测 200 静默接受）。"""
        self._run_4xx_case(api_client, test_logger, 5,
                           "thinking.type=auto 非官方枚举应拒绝")

    @pytest.mark.cxkj_agdc2_101
    def test_06_thinking_budget_tokens_min(self, api_client, test_logger):
        """#35 thinking.budget_tokens=512<1024 最小阈值应 4xx（实测 200）。"""
        self._run_4xx_case(api_client, test_logger, 6,
                           "budget_tokens=512 低于最小阈值 1024 应拒绝")

    @pytest.mark.cxkj_agdc2_101
    def test_07_temperature_chat_over_2(self, api_client, test_logger):
        """#37a Chat temperature=2.5 越界 [0,2] 应 4xx（实测 200）。"""
        self._run_4xx_case(api_client, test_logger, 7,
                           "temperature=2.5 越界 [0,2] 应拒绝")

    @pytest.mark.cxkj_agdc2_101
    def test_08_temperature_messages_over_1(self, api_client, test_logger):
        """#37b Messages temperature=1.5 超 Anthropic [0,1] 应 4xx（实测 200）。"""
        self._run_4xx_case(api_client, test_logger, 8,
                           "Messages 协议 temperature 上限 1，1.5 应拒绝")

    @pytest.mark.cxkj_agdc2_101
    def test_09_max_tokens_zero(self, api_client, test_logger):
        """#42 max_tokens=0 无意义应 4xx（实测 200）。"""
        self._run_4xx_case(api_client, test_logger, 9,
                           "max_tokens=0 无意义应拒绝")

    @pytest.mark.cxkj_agdc2_101
    def test_10_first_message_assistant(self, api_client, test_logger):
        """#84 首条 assistant 非 prefix 模式应 4xx（实测 200）。"""
        self._run_4xx_case(api_client, test_logger, 10,
                           "首条消息为 assistant 应拒绝（Partial Mode 需显式 partial 标记）")

    @pytest.mark.cxkj_agdc2_101
    def test_11_responses_stop_truncation(self, api_client, test_logger):
        """#44 Responses stop=["CC"] 应截断为 "AA"（实测未截断=缺陷）。"""
        case = _BY_IDX[11]
        fail: List[str] = []
        payload: Optional[Dict[str, Any]] = None
        r: Optional[Dict[str, Any]] = None
        try:
            payload, r = _run_send(case, api_client, test_logger)
            if r["status"] != 200:
                fail.append(f"[{case['xid']}] HTTP {r['status']}（应 200），"
                            f"响应: {r['text'][:300]}")
            else:
                merged = r["content"].strip()
                if merged != "AA":
                    fail.append(
                        f"[{case['xid']}] 输出未按 stop=[\"CC\"] 截断为 "
                        f"\"AA\"——实测 {merged!r}（缺陷复现：Responses 协议 "
                        f"stop 参数被忽略；对照 Chat/Messages 的 stop 均正常）")
        except Exception as e:
            fail.append(f"用例执行异常: {e}")
        _finish(case, fail, payload, r, test_logger)

    @pytest.mark.cxkj_agdc2_101
    def test_12_partial_mode_prefix_continuation(self, api_client, test_logger):
        """附加 Partial Mode：assistant partial=true 应从 ```python 断点续写
        （实测 partial:true 被忽略从头生成并重复前缀=缺陷）。"""
        case = _BY_IDX[12]
        fail: List[str] = []
        payload: Optional[Dict[str, Any]] = None
        r: Optional[Dict[str, Any]] = None
        try:
            payload, r = _run_send(case, api_client, test_logger)
            if r["status"] != 200:
                fail.append(f"[{case['xid']}] HTTP {r['status']}（应 200），"
                            f"响应: {r['text'][:300]}")
            else:
                stripped = r["content"].strip()
                if not stripped:
                    fail.append(f"[{case['xid']}] HTTP 200 但正文为空")
                elif stripped.startswith("```python"):
                    fail.append(
                        f"[{case['xid']}] 正文以重复前缀 ```python 开头（实测"
                        f" {stripped[:150]!r}——缺陷复现：partial:true 被忽"
                        f"略，模型从头生成并重复前缀；应从此断点续写）")
        except Exception as e:
            fail.append(f"用例执行异常: {e}")
        _finish(case, fail, payload, r, test_logger)

    @pytest.mark.cxkj_agdc2_101
    def test_13_ttl_1h_custom_effective(self, api_client, test_logger):
        """TTL-1：1h 档自定义 TTL 生效——响应回显 prompt_cache_options.ttl
        应 == "1h"（实测回显 5m=缺陷：1h 被静默改写为 5m）。"""
        case = _BY_IDX[13]
        fail: List[str] = []
        payload: Optional[Dict[str, Any]] = None
        r: Optional[Dict[str, Any]] = None
        try:
            payload, r = _run_send(case, api_client, test_logger)
            if r["status"] != 200:
                fail.append(f"[{case['xid']}] HTTP {r['status']}（应 200），"
                            f"响应: {r['text'][:300]}")
            else:
                echo_ttl = None
                if isinstance(r["json"], dict):
                    pco = r["json"].get("prompt_cache_options")
                    if isinstance(pco, dict):
                        echo_ttl = pco.get("ttl")
                    if echo_ttl is None:
                        itd = r["json"].get("usage", {}).get(
                            "prompt_cache_options")
                        if isinstance(itd, dict):
                            echo_ttl = itd.get("ttl")
                if echo_ttl is None:
                    import re as _re
                    m = _re.search(r'"ttl"\s*:\s*"([^"]+)"', r["text"])
                    echo_ttl = m.group(1) if m else None
                test_logger.info(
                    f"[{case['xid']}] 响应回显 ttl={echo_ttl!r}")
                if echo_ttl is None:
                    fail.append(
                        f"[{case['xid']}] 响应未回显 prompt_cache_options.ttl"
                        f"（无法核验 1h 档生效——留证复核）")
                elif echo_ttl != "1h":
                    fail.append(
                        f"[{case['xid']}] 响应回显 ttl={echo_ttl!r}（期望 "
                        f"\"1h\"——缺陷复现：1h 档被静默改写为 {echo_ttl}，"
                        f"客户按 1h 规划的长会话成本优化拿不到且无报错提示）")
        except Exception as e:
            fail.append(f"用例执行异常: {e}")
        _finish(case, fail, payload, r, test_logger)

    @pytest.mark.cxkj_agdc2_101
    def test_14_ttl_5m_real_expiry(self, api_client, test_logger):
        """TTL-4：5m 档真实过期（静止 6min）——表格判定「观察项」：记录
        T+6min 首次访问 cached/write（不判 FAIL；实测仍命中=ttl 语义不严格）。"""
        case = _BY_IDX[14]
        fail: List[str] = []
        payload: Optional[Dict[str, Any]] = None
        r: Optional[Dict[str, Any]] = None
        try:
            payload, w = _run_send(case, api_client, test_logger)
            r = w
            if w["status"] != 200:
                fail.append(f"[{case['xid']}] 写入 HTTP {w['status']}（应 200）")
            else:
                test_logger.info(
                    f"[{case['xid']}] 写入完成，静止 360s 后首次回读……")
                time.sleep(360)
                payload, rr = _run_send(case, api_client, test_logger)
                r = rr
                pd = rr["usage"].get("prompt_tokens_details") or {}
                test_logger.info(
                    f"[{case['xid']}] T+6min 回读: cached_tokens="
                    f"{pd.get('cached_tokens')!r}, cache_write_tokens="
                    f"{pd.get('cache_write_tokens')!r}（观察项——表格判定"
                    f"观察不判；期望 cached=0 并重新写入，实测仍命中说明 ttl "
                    f"语义不严格）")
        except Exception as e:
            fail.append(f"用例执行异常: {e}")
        _finish(case, fail, payload, r, test_logger)

    @pytest.mark.cxkj_agdc2_101
    def test_15_multimodal_image_input(self, api_client, test_logger):
        """#99 多模态图片输入：期望 200 返回图片内容或 4xx 明确拒绝
        （实测 500=缺陷——非合理拒绝）。"""
        case = _BY_IDX[15]
        fail: List[str] = []
        payload: Optional[Dict[str, Any]] = None
        r: Optional[Dict[str, Any]] = None
        try:
            payload, r = _run_send(case, api_client, test_logger)
            if r["status"] >= 500:
                fail.append(
                    f"[{case['xid']}] HTTP {r['status']}（缺陷复现：官方声明"
                    f" kimi-k3.1-pro 支持视觉理解，图片输入应 200 返回内容或"
                    f" 4xx 明确拒绝——500 使客户无法降级处理），"
                    f"响应: {r['text'][:300]}")
        except Exception as e:
            fail.append(f"用例执行异常: {e}")
        _finish(case, fail, payload, r, test_logger)

    @pytest.mark.cxkj_agdc2_101
    def test_16_broken_image_tolerance(self, api_client, test_logger):
        """#103 损坏图片容错：非法 base64 应 4xx 参数错误（实测 500=缺陷）。"""
        self._run_4xx_case(api_client, test_logger, 16,
                           "非法 base64 属客户端参数错误应 4xx（500 会掩盖真实原因）")

    @pytest.mark.cxkj_agdc2_101
    def test_17_responses_stop_instruction(self, api_client, test_logger):
        """#44-Responses stop 指令（三协议对照保留）：同 #44 判据。"""
        case = _BY_IDX[17]
        fail: List[str] = []
        payload: Optional[Dict[str, Any]] = None
        r: Optional[Dict[str, Any]] = None
        try:
            payload, r = _run_send(case, api_client, test_logger)
            if r["status"] != 200:
                fail.append(f"[{case['xid']}] HTTP {r['status']}（应 200），"
                            f"响应: {r['text'][:300]}")
            else:
                merged = r["content"].strip()
                if merged != "AA":
                    fail.append(
                        f"[{case['xid']}] 输出未按 stop=[\"CC\"] 截断为 "
                        f"\"AA\"——实测 {merged!r}（与 #44 同一缺陷：仅 "
                        f"Responses 一路失效的三协议对照）")
        except Exception as e:
            fail.append(f"用例执行异常: {e}")
        _finish(case, fail, payload, r, test_logger)

