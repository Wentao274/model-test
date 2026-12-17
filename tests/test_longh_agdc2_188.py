"""珑琥 AGDC2-188 图片输入兼容性官方行为复验套件（14 用例）。

来源：ones工单/珑琥/AGDC2-188/Kimi-K3.1-失败项复现-POC功能复核报告-
20261216.html。仅使用报告中的 OpenAI Chat Completions 协议，不扩展 Anthropic
或其他协议；不添加 P0/P1 优先级 marker。

场景：user/tool 消息中的 PNG/JPEG/GIF/BMP/WEBP/HEIC 字符串 image_url，以及
user/tool 消息中的 HEIC 对象 image_url。请求体保持 max_tokens=4096、
thinking.type=disabled 和原消息结构，仅 model 由运行环境注入。全部场景按
官方实测期望 HTTP 200、finish_reason=stop、无推理且正文为 red。官方 429
仅为原报告中的环境未验证记录，不作为放宽供应商结果的依据。

图片数据：tests/data/longh_agdc2_188_images.json。BMP 的 data URL 以无损
zlib+base64 保存，运行时还原为报告原字符串，其他格式直接保留原字符串。

报告：全轮次 recorder 保存请求、响应摘要、完整原始 JSON、HTTP、耗时、期望
与失败原因，由 base/longh_agdc2_188_html_report.py 生成专属 HTML+Markdown。
默认收集排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST。整模块保持
原始请求参数，不参与全局采样覆盖。
"""

import base64
import copy
import json
import time
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_LONGH188_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CURRENT_SCENE = ""
_CURRENT_LOGGER = None
_DATA = json.loads(
    (Path(__file__).parent / "data" / "longh_agdc2_188_images.json")
    .read_text(encoding="utf-8")
)
_IMAGES = _DATA["images"]
_CASES = _DATA["cases"]
_EXPECT = "HTTP 200；finish_reason=stop；无推理；输出 red（官方行为）"


def _case(case: Dict[str, Any]) -> Dict[str, Any]:
    return dict(
        case,
        endpoint="chat",
        path="/v1/chat/completions",
        rule="AGDC2-188 官方图片输入行为对齐",
        expect=_EXPECT,
    )


def _image_url(mime: str) -> str:
    if mime == "bmp":
        return zlib.decompress(base64.b64decode(_IMAGES["bmp_zlib_base64"])).decode("ascii")
    return _IMAGES[mime]


def _image_value(case: Dict[str, Any]) -> Any:
    url = _image_url(case["format"])
    return {"url": url} if case["object"] else url


def _payload(api_client: ModelAPIClient, case: Dict[str, Any]) -> Dict[str, Any]:
    image_part = {"type": "image_url", "image_url": _image_value(case)}
    text_part = {
        "type": "text",
        "text": "What color is the image? Reply only red, green or blue.",
    }
    if case["role"] == "user":
        messages = [{"role": "user", "content": [text_part, image_part]}]
    else:
        messages = [
            {"role": "user", "content": "Use the image result to identify its color."},
            {
                "role": "assistant", "content": None,
                "tool_calls": [{
                    "id": "image_1", "type": "function",
                    "function": {"name": "get_image", "arguments": "{}"},
                }],
            },
            {
                "role": "tool", "tool_call_id": "image_1",
                "content": [text_part, image_part],
            },
        ]
    return {
        "max_tokens": 4096,
        "messages": messages,
        "thinking": {"type": "disabled"},
        "model": api_client.model_name,
    }


def _append_round(case: Dict[str, Any], payload: Dict[str, Any],
                  out: Dict[str, Any]) -> None:
    headers = out.get("headers") or {}
    request_id = next(
        (value for key, value in headers.items()
         if key.lower() in ("msh-request-id", "x-request-id", "x-oneapi-request-id")),
        None,
    )
    content_type = next(
        (value for key, value in headers.items() if key.lower() == "content-type"),
        None,
    )
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE, "endpoint": "chat", "path": case["path"],
        "req_body": payload,
        "resp_body": {
            "status": out.get("status"), "stream": False,
            "finish": out.get("finish"), "done": out.get("status") == 200,
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:500],
            "raw_response": out.get("text") or "",
            "header_count": len(headers), "content_type": content_type,
            "request_id": request_id, "error": out.get("error"),
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          payload: Dict[str, Any]) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json", "x-api-key": None}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    url = f"{api_client.api_prefix}/chat/completions"
    log_messages = payload.get("messages") or [payload]
    TestLogger.log_request(
        _CURRENT_LOGGER, log_messages,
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
        out = {"status": None, "headers": {}, "text": str(exc), "json": None,
               "usage": {}, "content": "", "reasoning": "", "finish": None,
               "elapsed": time.time() - started, "error": str(exc)}
        _append_round(case, payload, out)
        return out

    out: Dict[str, Any] = {
        "status": status, "headers": response_headers, "text": text,
        "json": None, "usage": {}, "content": "", "reasoning": "",
        "finish": None, "elapsed": time.time() - started, "error": None,
    }
    try:
        data = json.loads(text) if text else None
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict):
        out["json"] = data
        out["usage"] = data.get("usage") or {}
        choices = data.get("choices") or []
        if choices and isinstance(choices[0], dict):
            message = choices[0].get("message") or {}
            out["content"] = str(message.get("content") or "")
            out["reasoning"] = str(message.get("reasoning_content") or "")
            out["finish"] = choices[0].get("finish_reason")
    _append_round(case, payload, out)
    return out


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _LONGH188_RECORDER.append({
        "cid": case["cid"], "rule": case["rule"], "title": case["title"],
        "protocol": "chat", "path": case["path"],
        "expect": case["expect"], "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "observations": case.get("observations") or [],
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


def _run(api_client: ModelAPIClient, test_logger, case: Dict[str, Any]) -> Dict[str, Any]:
    global _CURRENT_SCENE, _CURRENT_LOGGER
    _CURRENT_SCENE = f"{case['cid']} {case['title']}"
    _CURRENT_LOGGER = test_logger
    return _post(api_client, case, _payload(api_client, case))


@pytest.mark.longh_agdc2_188
class TestLonghAGDC2_188:
    """AGDC2-188：14 个 OpenAI Chat 图片输入官方行为复验场景。"""

    @pytest.mark.parametrize("case", _CASES, ids=[case["cid"] for case in _CASES])
    def test_image_official_behavior(self, api_client, test_logger, case):
        registered = _case(case)
        result = _run(api_client, test_logger, registered)
        data = result.get("json")
        failures: List[str] = []
        if result["status"] != 200:
            failures.append(f"[{case['cid']}] HTTP {result['status']}（应 200）")
        if not isinstance(data, dict):
            failures.append(f"[{case['cid']}] 响应不是正常 Chat JSON 对象")
            _finish(registered, failures, test_logger)
            return
        choices = data.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            failures.append(f"[{case['cid']}] choices 为空或首项不是对象")
            _finish(registered, failures, test_logger)
            return
        message = choices[0].get("message") or {}
        content = str(message.get("content") or "")
        if content.strip().lower() != "red":
            failures.append(f"[{case['cid']}] 正文={content!r}（应 red）")
        finish = choices[0].get("finish_reason")
        if finish != "stop":
            failures.append(f"[{case['cid']}] finish_reason={finish!r}（应 stop）")
        reasoning = str(message.get("reasoning_content") or "")
        if reasoning:
            failures.append(f"[{case['cid']}] thinking.disabled 但仍返回推理内容: {reasoning[:200]!r}")
        _finish(registered, failures, test_logger)
