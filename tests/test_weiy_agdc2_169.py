"""唯元 AGDC2-169 整改清单核验套件（5 用例）。

来源：ones工单/唯元/AGDC2-169/kimi-k3.1-pro 整改清单.html 及产品经理
1-15 项回复。报告共 20 项（15 个待整改、5 个告知），完整取舍如下：
- 1.1 Responses 媒体载荷静默丢弃：与官 key 一致，不添加；
- 2.1 Chat include_usage 缺末尾独立用量帧：与官 key 一致，不添加；
- 3.1 message_start/message_delta 计数不一致：与官 key 一致，不添加；
- 3.2 Messages 长前缀 stream/nonstream 缓存：与官 key 一致，不添加；
- 3.3 Messages 非流式长前缀复用未命中：与官 key 一致，不添加；
- 3.4 Chat 多轮长前缀缓存隔离：与官 key 一致，不添加；
- 1.2 Chat PDF type=file：与官 key 一致，不添加；
- 4.1 Messages 非法参数：原报告要求 thinking.type=zqx_bogus_thinking 返回 400，
  但 2026-12-21 官方当前实测为 HTTP 200、end_turn、content=OK；W02 按当前
  官方行为改为预期 200，并校验正常 Messages 结构，top_p=2 的 W01 独立不混淆；
- 1.3 Chat 不支持的视频 URL：错误码改为 400，按报告 3 发请求纳入 W03-W05；
- 4.2 Chat 非法参数错误归因：与官 key 一致，不添加；
- 5.1 Responses previous_response_id：与官 key 一致，不添加；
- 5.2 Chat usage 结构拆分差异：与官 key 一致，不添加；
- 2.2 结构化输出+具名 tool_choice：与官 key 一致，不添加；
- 6.1 Responses reasoning.effort=none/minimal：与官 key 一致，不添加；
- 7.1 非法 Tool/Structured 参数校验：与官 key 一致，不添加；
- 3.5 Responses 未回显 prompt_cache_key、5.3 usage 扩展字段、5.4 Chat
  思考终止分隔帧、2.3 Messages usage 时机、5.5 SSE charset：均属告知项，
  不要求整改，不添加。

W01 使用 Messages 合法基础请求并设置 top_p=2，按产品经理口径仅要求
HTTP 200；W02 原样保留 HTML 的非法 thinking 请求，按当前官方行为要求
HTTP 200、stop_reason=end_turn 且正文 OK。W03-W05
均为 Chat 非流式，不自行扩展 Messages 变体。报告 Base64 被脱敏截断，W03
改为读取与 HTML 1.3-1 长度及前后缀完全匹配的
fixtures/videos/Big_Buck_Bunny_360_10s_1MB.mp4 并在运行时编码 Base64；
W05 使用完整的 fixtures/videos/seaanimals.mp4；公网 MP4 URL 保持报告原值。
三者均只验证入口状态码，不断言媒体理解或错误文案。

报告：全轮次 recorder 保存请求、响应摘要、完整原始响应、HTTP 和耗时，
由 base/weiy_agdc2_169_html_report.py 生成专属 HTML+Markdown。默认收集
排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST。
"""

import base64
import copy
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_WEIY169_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_SEAANIMALS_VIDEO_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "videos" / "seaanimals.mp4"
_SEAANIMALS_VIDEO_B64 = base64.b64encode(_SEAANIMALS_VIDEO_PATH.read_bytes()).decode("ascii")
_BIG_BUCK_BUNNY_VIDEO_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "videos" / "Big_Buck_Bunny_360_10s_1MB.mp4"
_BIG_BUCK_BUNNY_VIDEO_B64 = base64.b64encode(_BIG_BUCK_BUNNY_VIDEO_PATH.read_bytes()).decode("ascii")
_PUBLIC_MP4_URL = ("https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/360/"
                   "Big_Buck_Bunny_360_10s_1MB.mp4")


# ---------------------------------------------------------------- 请求与录制


def _append_round(case: Dict[str, Any], payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    msh_headers = {
        key: value for key, value in (out.get("headers") or {}).items()
        if key.lower().startswith(("msh-", "x-msh-"))
    }
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE, "endpoint": case["endpoint"],
        "path": case["path"], "req_body": payload,
        "resp_body": {
            "status": out.get("status"), "stream": False,
            "finish": out.get("finish"), "done": out.get("status") is not None,
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "header_count": len(out.get("headers") or {}),
            "msh_headers": msh_headers, "error": out.get("error"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any]) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if case["endpoint"] == "messages":
        headers["anthropic-version"] = "2023-06-01"
        if api_client.api_key:
            headers["x-api-key"] = api_client.api_key
    elif api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    relative_path = case["path"].removeprefix("/v1/")
    url = f"{api_client.api_prefix}/{relative_path}"
    TestLogger.log_request(
        _CURRENT_LOGGER, payload.get("messages") or [payload],
        {"endpoint": case["path"], "stream": False, "scene": _CURRENT_SCENE})
    started = time.time()
    try:
        resp = api_client.session.post(
            url, json=payload, headers=headers,
            timeout=api_client.timeout, stream=False)
        text = resp.text or ""
        status = resp.status_code
        response_headers = dict(resp.headers)
    except requests.RequestException as exc:
        out = {"status": None, "headers": {}, "text": str(exc), "usage": {},
               "content": "", "reasoning": "", "finish": None,
               "elapsed": time.time() - started, "error": str(exc)}
        _append_round(case, payload, out)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "usage": {}, "content": "", "reasoning": "", "finish": None,
        "elapsed": time.time() - started, "error": None,
    }
    try:
        data = json.loads(text) if text else None
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict):
        out["usage"] = data.get("usage") or {}
        choices = data.get("choices") or []
        if choices:
            message = choices[0].get("message") or {}
            out["content"] = str(message.get("content") or "")
            out["reasoning"] = str(message.get("reasoning_content") or "")
            out["finish"] = choices[0].get("finish_reason")
        else:
            out["finish"] = data.get("stop_reason")
            for block in data.get("content") or []:
                if block.get("type") == "text":
                    out["content"] += str(block.get("text") or "")
                elif block.get("type") == "thinking":
                    out["reasoning"] += str(block.get("thinking") or "")
    _append_round(case, payload, out)
    return out


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _WEIY169_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": case["endpoint"], "path": case["path"],
        "expect": case["expect"], "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds, "endpoint": case["endpoint"],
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


def _run_case(api_client: ModelAPIClient, test_logger, cid: str,
              endpoint: str, rule: str, title: str,
              payload: Dict[str, Any], expected_status: int,
              expect: str, expected_content: Optional[str] = None,
              expected_stop: Optional[str] = None) -> None:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    case = {"cid": cid, "endpoint": endpoint,
            "path": f"/v1/{'chat/completions' if endpoint == 'chat' else endpoint}",
            "rule": rule, "title": title, "expect": expect}
    _CURRENT_SCENE = f"{cid} {title}"
    _CURRENT_LOGGER = test_logger
    payload = copy.deepcopy(payload)
    payload["model"] = api_client.model_name
    result = _post(api_client, case, payload)
    failures: List[str] = []
    if result["status"] != expected_status:
        failures.append(f"[{cid}] HTTP {result['status']}（应 {expected_status}），"
                        f"响应截400={result['text'][:400]!r}")
    if expected_content is not None and result.get("content") != expected_content:
        failures.append(f"[{cid}] 正文={result.get('content')!r}（应 {expected_content!r}）")
    if expected_stop is not None and result.get("finish") != expected_stop:
        failures.append(f"[{cid}] stop_reason={result.get('finish')!r}（应 {expected_stop!r}）")
    _finish(case, failures, test_logger)


# ---------------------------------------------------------------- 用例入口


@pytest.mark.weiy_agdc2_169
class TestWeiyAGDC2_169:
    """AGDC2-169：仅实现产品经理要求修改及 HTML 未豁免场景。"""

    def test_01_messages_top_p_2_accepted(self, api_client, test_logger):
        """W01：产品经理明确 Messages top_p=2 改为 HTTP 200。"""
        _run_case(api_client, test_logger, "W01", "messages", "产品经理 #8 top_p",
                  "Messages top_p=2 应返回 HTTP 200",
                  {"max_tokens": 2048, "top_p": 2,
                   "messages": [{"role": "user", "content": "Reply with exactly: OK"}]},
                  200, "HTTP 200（top_p=2 按产品经理口径接受）")

    def test_02_messages_bogus_thinking_type_accepted(self, api_client,
                                                       test_logger):
        """W02：当前官方接受 zqx_bogus_thinking，返回 200、end_turn、OK。"""
        _run_case(api_client, test_logger, "W02", "messages", "HTML 4.1 非法 thinking",
                  "Messages thinking.type=zqx_bogus_thinking 按当前官方行为返回 200",
                  {"max_tokens": 2048,
                   "thinking": {"type": "zqx_bogus_thinking", "budget_tokens": 1024},
                   "messages": [{"role": "user", "content": "Reply with exactly: OK"}]},
                  200, "HTTP 200（当前官方接受 zqx_bogus_thinking）",
                  expected_content="OK", expected_stop="end_turn")

    def test_03_chat_data_video_url_rejected(self, api_client, test_logger):
        """W03：HTML 1.3-1 data:video/mp4 URL 应返回 400。"""
        _run_case(api_client, test_logger, "W03", "chat", "HTML 1.3 / 产品 #9 视频 URL",
                  "Chat data:video/mp4 URL 应返回 400",
                  {"max_tokens": 1024,
                   "messages": [{"role": "user", "content": [
                       {"type": "video_url", "video_url": {
                           "url": f"data:video/mp4;base64,{_BIG_BUCK_BUNNY_VIDEO_B64}"}},
                       {"type": "text", "text": "简要描述视频内容。"}]}]},
                  400, "HTTP 400（不支持的视频 URL；使用完整 Big_Buck_Bunny_360_10s_1MB.mp4 Base64）")

    def test_04_chat_public_video_url_rejected(self, api_client, test_logger):
        """W04：HTML 1.3-2 公网 MP4 URL 应返回 400。"""
        _run_case(api_client, test_logger, "W04", "chat", "HTML 1.3 / 产品 #9 视频 URL",
                  "Chat 公网 MP4 URL 应返回 400",
                  {"max_tokens": 1024,
                   "messages": [{"role": "user", "content": [
                       {"type": "video_url", "video_url": {"url": _PUBLIC_MP4_URL}},
                       {"type": "text", "text": "简要描述视频内容。"}]}]},
                  400, "HTTP 400（不支持的公网视频 URL）")

    def test_05_chat_data_video_detail_rejected(self, api_client, test_logger):
        """W05：HTML 1.3-3 data:video/mp4 细节提问应返回 400。"""
        _run_case(api_client, test_logger, "W05", "chat", "HTML 1.3 / 产品 #9 视频 URL",
                  "Chat data:video/mp4 细节提问应返回 400",
                  {"max_tokens": 1024,
                   "messages": [{"role": "user", "content": [
                       {"type": "video_url", "video_url": {
                           "url": f"data:video/mp4;base64,{_SEAANIMALS_VIDEO_B64}"}},
                       {"type": "text", "text": "这段视频前半段的底色和中间显示的数字是什么？后半段的底色和中间显示的数字是什么？按先后顺序一句话回答。"}]}]},
                  400, "HTTP 400（不支持的视频 URL；使用完整 seaanimals.mp4 Base64）")
