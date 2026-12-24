"""界云网络 AGDC2-99 图片 URL 下载时限与 422 映射复验（7 用例，10 轮）。

截图定位：外链图片在下载响应内容时超过默认 REQUEST_TIMEOUT=3s，随后被
通用异常处理转换为 HTTP 500；不是 GPU OOM 或模型进程崩溃，也不能直接认定
客户源站故障。验收目标为总下载时限 6s，下载失败统一 422，不得 500。

场景：正常快速下载、响应体 4s 成功、响应体 7s 超时、分块累计 7s 超时、
连接/首字节两轮延迟、404/500/连接重置三类即时失败，以及截图中的真实境外
URL 超时 422。前六项使用 JYWL_AGDC2_99_MEDIA_BASE_URL 指向被测服务可访问的
可控媒体服务；未配置且 API 不是本机 mock 时明确 SKIP。真实 URL 始终执行，
200/500/其他状态均 FAIL，不因其外部可变性改为跳过。

模型名由运行配置注入，不注入 stream、输出预算或采样参数。默认收集排除，
不添加 P0/P1，不进 SPECIFIC_TEST；全轮次生成 CYTS 风格 HTML+Markdown。
"""

import copy
import json
import os
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import pytest
import requests

from base.api_client import ModelAPIClient
from base.logger import TestLogger

_JYWL99_RECORDER: List[Dict[str, Any]] = []
_PENDING_ROUNDS: List[Dict[str, Any]] = []
_CHAT_PATH = "/v1/chat/completions"
_MEDIA_ENV = "JYWL_AGDC2_99_MEDIA_BASE_URL"
_REAL_OVERSEAS_URL = (
    "https://assets.tokengo.love/2026/11/26/"
    "2f7a3726-944e-41c2-bd04-3c90ed1dab5e.png"
)
_CURRENT_LOGGER = None


def _spec(path: str, expected: int, scene: str,
          max_elapsed: Optional[float] = None) -> Dict[str, Any]:
    return {
        "path": path, "expected": expected, "scene": scene,
        "max_elapsed": max_elapsed,
    }


def _case(cid: str, title: str, expect: str,
          requestspecs: List[Dict[str, Any]], controlled: bool = True) -> Dict[str, Any]:
    return {
        "cid": cid, "title": title, "expect": expect,
        "requests": requestspecs, "expected_rounds": len(requestspecs),
        "controlled": controlled,
    }


def _cases() -> List[Dict[str, Any]]:
    return [
        _case(
            "JY99-FAST", "AGDC2-99：正常图片 URL 快速下载不受影响",
            "1 秒内返回合法 PNG；HTTP 200；正确识别红色，不得 422/500",
            [_spec("/fast.png", 200, "正常图片 1 秒内下载")]),
        _case(
            "JY99-BODY-4S", "AGDC2-99：响应体下载 4 秒在 6 秒内放行",
            "完整响应体约 4 秒；旧 3 秒限制不得再触发；HTTP 200 并识别红色",
            [_spec("/slow-body-4.png", 200, "响应体分块下载约 4 秒")]),
        _case(
            "JY99-BODY-7S", "AGDC2-99：响应体下载 7 秒超时返回 422",
            "总下载超过 6 秒；HTTP 422；不得 500；9 秒内返回明确错误",
            [_spec("/slow-body-7.png", 422, "响应体下载约 7 秒，应 6 秒中止", 9)]),
        _case(
            "JY99-TRICKLE", "AGDC2-99：分块累计超过 6 秒仍返回 422",
            "每块小于 6 秒但累计约 7 秒；总时限不得退化为单次 read 超时",
            [_spec("/trickle-7.png", 422, "逐块慢传累计约 7 秒，应 6 秒中止", 9)]),
        _case(
            "JY99-CONNECT-HEADER", "AGDC2-99：连接与响应头阶段超时均返回 422",
            "连接建立和响应头等待两种子场景均 422；不得 500 或无限等待",
            [
                _spec("/slow-connect-7.png", 422, "连接建立延迟约 7 秒", 9),
                _spec("/slow-headers-7.png", 422, "响应头等待约 7 秒", 9),
            ]),
        _case(
            "JY99-DOWNLOAD-FAIL", "AGDC2-99：非超时下载失败统一返回 422",
            "源站 404、源站 500、连接重置均 422；不得映射为 500 或空成功",
            [
                _spec("/status-404.png", 422, "源站 HTTP 404"),
                _spec("/status-500.png", 422, "源站 HTTP 500"),
                _spec("/reset.png", 422, "下载连接被重置"),
            ]),
        _case(
            "JY99-REAL-OVERSEAS", "AGDC2-99：真实境外图片 URL 超时返回 422",
            "使用截图中的 assets.tokengo.love 原始 URL；必须 422，200/500/挂起均 FAIL",
            [{
                "url": _REAL_OVERSEAS_URL, "expected": 422,
                "scene": "真实境外 URL 下载超时", "max_elapsed": None,
            }], controlled=False),
    ]


def _media_base(api_client: ModelAPIClient) -> Optional[str]:
    configured = os.environ.get(_MEDIA_ENV, "").strip().rstrip("/")
    if configured:
        return configured
    hostname = (urlparse(api_client.base_url).hostname or "").lower()
    if hostname in {"127.0.0.1", "localhost", "::1"}:
        return api_client.base_url.rstrip("/") + "/media"
    return None


def _payload(api_client: ModelAPIClient, url: str) -> Dict[str, Any]:
    return {
        "model": api_client.model_name,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": "这张图片是什么颜色？只回答颜色。"},
                {"type": "image_url", "image_url": {"url": url}},
            ],
        }],
    }


def _content_text(message: Dict[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            str(block.get("text") or "") for block in content
            if isinstance(block, dict))
    return ""


def _post(api_client: ModelAPIClient, case: Dict[str, Any],
          spec: Dict[str, Any], url: str) -> Dict[str, Any]:
    payload = _payload(api_client, url)
    TestLogger.log_request(
        _CURRENT_LOGGER, payload["messages"],
        {"endpoint": _CHAT_PATH, "stream": False,
         "scene": f"{case['cid']} {spec['scene']}"})
    started = time.time()
    out: Dict[str, Any] = {
        "status": None, "request_id": None, "text": "", "data": None,
        "choices": [], "content": "", "error": None, "elapsed": 0,
    }
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    response = None
    try:
        response = api_client.session.post(
            f"{api_client.base_url}{_CHAT_PATH}", json=payload,
            headers=headers, timeout=30 if spec["expected"] == 200 else 15,
            stream=False)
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
            out["choices"] = data.get("choices") or []
            out["error"] = data.get("error")
            if out["choices"]:
                out["content"] = _content_text(
                    (out["choices"][0] or {}).get("message") or {})
    except requests.RequestException as exc:
        out["text"] = str(exc)
        out["error"] = str(exc)
    finally:
        out["elapsed"] = time.time() - started
        if response is not None:
            response.close()
    _PENDING_ROUNDS.append({
        "scene": spec["scene"], "endpoint": "chat", "path": _CHAT_PATH,
        "expected_status": spec["expected"], "media_url": url,
        "req_body": copy.deepcopy(payload),
        "resp_body": {
            "status": out.get("status"), "request_id": out.get("request_id"),
            "content": (out.get("content") or "")[:600],
            "error": out.get("error"),
            "text_head": (out.get("text") or "")[:600],
            "raw_response": out.get("text") or "",
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 3),
    })
    return out


def _validate(result: Dict[str, Any], spec: Dict[str, Any]) -> List[str]:
    expected = spec["expected"]
    failures: List[str] = []
    if result.get("status") != expected:
        failures.append(
            f"HTTP {result.get('status')}（应 {expected}），error={result.get('error')!r}，"
            f"响应={result.get('text', '')[:400]!r}")
        return failures
    data = result.get("data")
    if not isinstance(data, dict):
        failures.append("响应不是合法 JSON 对象")
        return failures
    if spec.get("max_elapsed") is not None and (result.get("elapsed") or 0) > spec["max_elapsed"]:
        failures.append(
            f"下载失败响应耗时 {result['elapsed']:.3f}s，超过 {spec['max_elapsed']}s 上限")
    if expected == 200:
        if data.get("error"):
            failures.append(f"HTTP 200 但包含 error：{data['error']!r}")
        choices = result.get("choices") or []
        if not choices:
            failures.append("正常图片下载应返回非空 choices")
        content = result.get("content") or ""
        if not content.strip():
            failures.append("正常图片下载后正文为空")
        elif "红" not in content and "red" not in content.lower():
            failures.append(f"未正确识别测试图片颜色，正文={content[:200]!r}")
        return failures
    error = data.get("error")
    if not isinstance(error, dict):
        failures.append(f"422 响应缺少 error 对象：{error!r}")
    else:
        message = str(error.get("message") or "")
        lowered = message.lower()
        keywords = ("图片", "下载", "资源", "image", "media", "download", "url", "unprocessable")
        if not message or not any(keyword in lowered for keyword in keywords):
            failures.append(f"422 error.message 未说明图片/资源下载失败：{message!r}")
        if any(marker in lowered for marker in ("traceback", "requests.exceptions", "gpu oom", "out of memory")):
            failures.append(f"422 不应暴露内部异常堆栈或 GPU/OOM 误导信息：{message!r}")
    if result.get("choices"):
        failures.append("下载失败返回 422 时不得同时返回生成 choices")
    return failures


def _finish(case: Dict[str, Any], failures: List[str], test_logger) -> None:
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    if len(rounds) != case["expected_rounds"]:
        failures.append(f"实际执行 {len(rounds)} 轮，应执行 {case['expected_rounds']} 轮")
    last = rounds[-1] if rounds else {}
    _JYWL99_RECORDER.append({
        "cid": case["cid"], "title": case["title"],
        "ref": "AGDC2-99 图片 URL 下载 3s→6s 与失败 500→422 验收",
        "expect": case["expect"],
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures, "rounds": rounds,
        "endpoint": "chat", "path": _CHAT_PATH,
        "req_body": last.get("req_body"), "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": round(sum(item.get("elapsed") or 0 for item in rounds), 3),
    })
    if failures:
        test_logger.info("AGDC2-99 验证失败（逐轮软收集）: 共 %s 项", len(failures))
        for failure in failures:
            test_logger.info("  - %s", failure)
    assert not failures, f"{case['title']} 断言失败:\n" + "\n".join(failures)


def _execute(api_client: ModelAPIClient, case: Dict[str, Any], test_logger) -> None:
    global _CURRENT_LOGGER
    _CURRENT_LOGGER = test_logger
    base = _media_base(api_client) if case["controlled"] else ""
    if case["controlled"] and not base:
        pytest.skip(f"需设置 {_MEDIA_ENV} 为被测服务可访问的可控媒体服务根地址")
    failures: List[str] = []
    for spec in case["requests"]:
        url = spec.get("url") or f"{base}{spec['path']}"
        result = _post(api_client, case, spec, url)
        round_failures = _validate(result, spec)
        failures.extend(round_failures)
        _PENDING_ROUNDS[-1]["verdict"] = "FAIL" if round_failures else "PASS"
        _PENDING_ROUNDS[-1]["failures"] = list(round_failures)
    _finish(case, failures, test_logger)


@pytest.mark.jywl_agdc2_99
class TestJywlAGDC2_99:
    """AGDC2-99：总下载 6 秒与失败 422，不再返回 500。"""

    def test_01_fast_image_url_success(self, api_client, test_logger):
        _execute(api_client, _cases()[0], test_logger)

    def test_02_response_body_four_seconds_succeeds(
            self, api_client, test_logger):
        _execute(api_client, _cases()[1], test_logger)

    def test_03_response_body_over_six_seconds_returns_422(
            self, api_client, test_logger):
        _execute(api_client, _cases()[2], test_logger)

    def test_04_chunked_total_over_six_seconds_returns_422(
            self, api_client, test_logger):
        _execute(api_client, _cases()[3], test_logger)

    def test_05_connect_and_header_timeouts_return_422(
            self, api_client, test_logger):
        _execute(api_client, _cases()[4], test_logger)

    def test_06_immediate_download_failures_return_422(
            self, api_client, test_logger):
        _execute(api_client, _cases()[5], test_logger)

    def test_07_real_overseas_image_url_timeout_returns_422(
            self, api_client, test_logger):
        _execute(api_client, _cases()[6], test_logger)
