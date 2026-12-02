"""VM 类 kimi-k3.1 视频理解能力核验套件（18 用例，每用例一方法）。

依据：《kimi-k31-视频理解特性对比说明.md》（自部署 kimi k3.1 视频理
解开发文档，用户指定 2026-12-02）：
- 视频内容传递方式：base64 编码传递支持；开放公网 URL 目前支持
  （后续建议禁用）；上传获内部文件 id 的方式不支持；
- 视频格式（第三节 视频格式支持与对比，逐格式校验——用户指定
  2026-12-02）：mp4/mpeg/mov/avi/x-flv/mpg/webm/wmv/3gpp 均支持，
  x-matroska/ogg 自部署支持（官方未宣称）；
- 观测指标：dynamo_frontend_videos_per_request（单请求多视频概念）。

用例（断言强度：宽松——用户确认 2026-12-02：HTTP 200+正文非空+无
「未收到/无法观看/不支持」自述；负向要求 4xx 明确拒绝）：
- V1 base64 mp4 视频理解（fixtures/videos/water.mp4 真实视频）；
- V2 公网 URL 视频理解（MDN flower.mp4——仓内现有地址）；
- V3 单请求双视频块（观测指标 per_request 概念正向验证）；
- V4 文件上传获内部 id（负向：文档声明不支持，应 4xx 明确拒绝）；
- V5 非法视频内容（负向：伪 base64 应 400 明确拒绝）；
- V6 流式视频理解（stream=true 聚合正文）；
- V7-V17 逐格式校验（fixtures/videos/formats/ 真实格式文件——同片
  源转码：mp4/mpeg/mov/avi/x-flv/mpg/webm/wmv/3gpp/x-matroska/ogg，
  逐一断言可理解）；
- V18 格式声明探测（软观察：同 mp4 内容换 MIME 声明 webm/avi，记录
  网关按声明或按内容嗅探的行为；硬断言仅非 5xx）。

fixtures/videos/formats/：由 fixtures/videos/water.mp4 统一转码生成
（4s/320x240/25fps，ffmpeg 离线转码——生成脚本不入库）。

报告构造（cyts 四要素同款）：全轮次录制 _VIDEO_K31_RECORDER（内存
态），conftest 会话末导出 video_k31_records.json 并由
base/video_k31_html_report.py 生成 HTML+MD（每用例全轮次分节+实测
结果块+期望结果后置）至 --summary-report-dir。base64 载荷录制折叠
（>2000 字符截断标注，实际发送为完整体）。

Jenkins：仅 marker 执行（不进 SPECIFIC_TEST——用户指定 2026-12-02）。
"""

import base64
import json
import os
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import pytest

from base.api_client import ModelAPIClient
from base.logger import TestLogger

# 全量用例录制（报告数据源）：每用例一条（含全轮次 rounds），内存态；
# conftest 在会话末导出 JSON 并生成 HTML/MD 报告（base/video_k31_html_report.py）。
_VIDEO_K31_RECORDER: List[Dict[str, Any]] = []
# 当前用例的轮次暂存（_send 每调用追加一轮；_record 随记录收口清空）
_PENDING_ROUNDS: List[Dict[str, Any]] = []
# 当前轮次场景标签（_log_payload 每次调用更新）
_CURRENT_SCENE: str = ""

_FIXTURE_VIDEO = os.path.join(
    os.path.dirname(__file__), "..", "fixtures", "videos", "water.mp4")
_FIXTURE_FORMAT_DIR = os.path.join(
    os.path.dirname(__file__), "..", "fixtures", "videos", "formats")
_PUBLIC_VIDEO_URL = ("https://interactive-examples.mdn.mozilla.net/"
                     "media/cc0-videos/flower.mp4")

# V7-V17 逐格式校验矩阵（开发文档第三节「视频格式支持与对比」全量，
# 用户指定 2026-12-02）：(方法后缀, 文件名, MIME 声明, 文档口径)
_FORMAT_CASES = [
    ("mp4", "water.mp4", "video/mp4", "mp4：支持"),
    ("mpeg", "water.mpeg", "video/mpeg", "mpeg：支持"),
    ("mov", "water.mov", "video/mov", "mov：支持"),
    ("avi", "water.avi", "video/avi", "avi：支持"),
    ("x_flv", "water.flv", "video/x-flv", "x-flv：支持"),
    ("mpg", "water.mpg", "video/mpg", "mpg：支持"),
    ("webm", "water.webm", "video/webm", "webm：支持"),
    ("wmv", "water.wmv", "video/wmv", "wmv：支持"),
    ("3gpp", "water.3gpp", "video/3gpp", "3gpp：支持"),
    ("x_matroska", "water.mkv", "video/x-matroska",
     "x-matroska：自部署支持（官方未宣称）"),
    ("ogg", "water.ogg", "video/ogg", "ogg：自部署支持（官方未宣称）"),
]

# 正文自述未理解视频的形态（出现即判失败——宽松断言的下限）
_REFUSAL_PATTERNS = (
    "没有收到", "未收到视频", "没有看到", "无法观看", "无法识别视频",
    "无法处理视频", "不支持视频", "不支持该", "image input only",
    "video_url is not supported", "not supported", "无法读取视频",
)


# ---------------------------------------------------------------- 引擎

def _url(api_client: ModelAPIClient) -> str:
    return f"{api_client.api_prefix}/chat/completions"


def _sanitize_payload(payload: Any, limit: int = 2000) -> Any:
    """录制用载荷脱敏折叠：超长字符串（base64 视频）截断标注——实际发
    送为完整体。"""
    if isinstance(payload, dict):
        return {k: _sanitize_payload(v, limit) for k, v in payload.items()}
    if isinstance(payload, list):
        return [_sanitize_payload(v, limit) for v in payload]
    if isinstance(payload, str) and len(payload) > limit:
        return (payload[:200]
                + f"…[录制折叠 {len(payload) - 200} 字符，实际发送为完整体]…")
    return payload


def _append_round(payload: Dict[str, Any], out: Dict[str, Any]) -> None:
    """追加一轮收发录制（scene 取最近一次 _log_payload 标签）。"""
    _PENDING_ROUNDS.append({
        "scene": _CURRENT_SCENE,
        "endpoint": "chat",
        "req_body": _sanitize_payload(payload),
        "resp_body": {
            "status": out.get("status"),
            "finish": out.get("finish"),
            "block_types": out.get("block_types"),
            "usage": out.get("usage"),
            "content": (out.get("content") or "")[:600],
            "reasoning": (out.get("reasoning") or "")[:300],
            "text_head": (out.get("text") or "")[:400],
        },
        "status": out.get("status"),
        "elapsed": round(out.get("elapsed") or 0, 2),
    })


def _send(api_client: ModelAPIClient, payload: Dict[str, Any],
          stream: bool = False) -> Dict[str, Any]:
    """发送 chat 请求并聚合（非流式 JSON / SSE）。"""
    headers = {"Content-Type": "application/json"}
    if api_client.api_key:
        headers["Authorization"] = f"Bearer {api_client.api_key}"
    start = time.time()
    resp = api_client.session.post(
        _url(api_client), json=payload, headers=headers,
        timeout=api_client.timeout, stream=True)
    elapsed = time.time() - start
    out: Dict[str, Any] = {
        "status": resp.status_code, "headers": dict(resp.headers),
        "text": "", "usage": {}, "content": "", "reasoning": "",
        "block_types": [], "finish": None, "elapsed": elapsed,
    }
    if not stream:
        out["text"] = resp.text
        try:
            data = resp.json()
        except ValueError:
            _append_round(payload, out)
            return out
        out["usage"] = data.get("usage") or {}
        choices = data.get("choices") or []
        if choices:
            msg = choices[0].get("message") or {}
            out["content"] = str(msg.get("content") or "")
            out["reasoning"] = str(msg.get("reasoning_content") or "")
            out["finish"] = choices[0].get("finish_reason")
        _append_round(payload, out)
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
        choices = frame.get("choices") or []
        if not choices:
            continue
        delta = choices[0].get("delta") or {}
        out["content"] += str(delta.get("content") or "")
        out["reasoning"] += str(delta.get("reasoning_content") or "")
        if choices[0].get("finish_reason"):
            out["finish"] = choices[0]["finish_reason"]
    _append_round(payload, out)
    return out


def _log_payload(test_logger, scene: str, payload: Dict[str, Any],
                 stream: bool) -> None:
    global _CURRENT_SCENE
    _CURRENT_SCENE = scene
    TestLogger.log_request(
        test_logger,
        payload.get("messages") or [payload],
        {"endpoint": "/v1/chat/completions", "stream": stream,
         "base64载荷": "录制折叠"})


# ---------------------------------------------------------------- 断言

def _assert_understood(fail: List[str], tag: str, r: Dict[str, Any]) -> None:
    """视频被理解的基础断言（宽松口径）：200+正文非空+无未收到/不支持
    自述。"""
    if r["status"] != 200:
        fail.append(f"[{tag}] HTTP {r['status']}（应 200——视频理解应支"
                    f"持），响应: {r['text'][:200]}")
        return
    if not r["content"].strip():
        fail.append(f"[{tag}] HTTP 200 但正文为空（应输出视频内容描述）")
        return
    for pat in _REFUSAL_PATTERNS:
        if pat in r["content"]:
            fail.append(f"[{tag}] 正文自述未理解视频（含 {pat!r}）："
                        f"{r['content'][:120]!r}")
            return


def _assert_reject_4xx(fail: List[str], tag: str, status: int,
                       text: str) -> None:
    """负向断言：4xx 明确拒绝（200=被静默接受，5xx=服务端异常，均不
    符合「不支持/非法应明确拒绝」口径）。"""
    if not (400 <= status < 500):
        fail.append(f"[{tag}] HTTP {status}（应 4xx 明确拒绝——200 表示"
                    f"被静默接受、5xx 表示服务端异常），响应截: "
                    f"{text[:200]!r}")


# ---------------------------------------------------------------- 用例基座

def _record(title: str, failures: List[str], started: datetime,
            ref: str = "", expect: str = "") -> None:
    """录制一条用例结果（含全轮次 rounds；内存态，会话末由 conftest
    导出）。"""
    rounds = list(_PENDING_ROUNDS)
    del _PENDING_ROUNDS[:]
    last = rounds[-1] if rounds else {}
    _VIDEO_K31_RECORDER.append({
        "title": title,
        "ref": ref,
        "expect": expect,
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "rounds": rounds,
        "endpoint": last.get("endpoint"),
        "req_body": last.get("req_body"),
        "resp_body": last.get("resp_body"),
        "status": last.get("status"),
        "elapsed": last.get("elapsed"),
    })


def _finish(title: str, failures: List[str], started: datetime,
            test_logger, ref: str = "", expect: str = "") -> None:
    _record(title, failures, started, ref=ref, expect=expect)
    if failures:
        test_logger.info("断言未过（汇总）: 共 %s 项，逐条如下:", len(failures))
        for f in failures:
            test_logger.info("  - %s", f)
    assert not failures, (
        f"{title} 断言失败 {len(failures)} 项:\n"
        + "\n".join(f"  - {f}" for f in failures))


# ---------------------------------------------------------------- 共享构造

def _water_b64() -> str:
    with open(_FIXTURE_VIDEO, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def _fixture_b64(name: str) -> str:
    with open(os.path.join(_FIXTURE_FORMAT_DIR, name), "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def _video_data_url(b64: str, mime: str = "video/mp4") -> str:
    return f"data:{mime};base64,{b64}"


def _understand_payload(api_client: ModelAPIClient,
                        content_parts: List[Dict[str, Any]],
                        stream: bool = False) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "model": api_client.model_name,
        "max_completion_tokens": 8192,
        "messages": [
            {"role": "system",
             "content": "你是一个视频内容理解助手，请识别并总结视频内容。"},
            {"role": "user", "content": content_parts},
        ],
    }
    if stream:
        payload["stream"] = True
        payload["stream_options"] = {"include_usage": True}
    return payload


def _video_block(url: str) -> Dict[str, Any]:
    return {"type": "video_url", "video_url": {"url": url}}


_ASK = {"type": "text",
        "text": "请识别并总结这个视频的内容，包括：1. 视频主题；2. 主要场景。"}


def _run_format_case(self, api_client, test_logger, suffix, fname, mime,
                     doc_note):
    """V7-V17 逐格式校验共用执行体：真实格式文件 base64 发送，宽松断言
    （200+正文非空+无未收到/不支持自述）。"""
    started = datetime.now()
    fail: List[str] = []
    tag = f"格式 {mime}"
    payload = _understand_payload(
        api_client,
        [_video_block(_video_data_url(_fixture_b64(fname), mime)), _ASK])
    _log_payload(test_logger, tag, payload, False)
    r = _send(api_client, payload, False)
    test_logger.info(
        f"[{tag}] HTTP {r['status']}, elapsed={r['elapsed']:.1f}s, "
        f"usage={r['usage']!r}, 正文截200={r['content'][:200]!r}")
    _assert_understood(fail, tag, r)
    _finish(f"格式校验 {mime}（{fname}）", fail, started, test_logger,
            ref=f"开发文档·视频格式：{doc_note}",
            expect="HTTP 200 且正文输出视频内容描述（无未收到/不支持自述）")


# ---------------------------------------------------------------- 套件类

class TestVideoUnderstandingK31:
    """VM 类 kimi-k3.1 视频理解能力核验（7 用例，每用例一方法）。"""

    @pytest.mark.video_understanding_k31
    def test_01_base64_mp4(self, api_client, test_logger):
        """V1：base64 mp4 视频理解（文档：base64 传递支持）。"""
        started = datetime.now()
        fail: List[str] = []
        payload = _understand_payload(
            api_client, [_video_block(_video_data_url(_water_b64())), _ASK])
        _log_payload(test_logger, "V1 base64 mp4 视频理解", payload, False)
        r = _send(api_client, payload, False)
        test_logger.info(
            f"[V1] HTTP {r['status']}, elapsed={r['elapsed']:.1f}s, "
            f"usage={r['usage']!r}, 正文截200={r['content'][:200]!r}")
        _assert_understood(fail, "V1 base64 mp4", r)
        _finish("V1 base64 mp4 视频理解", fail, started, test_logger,
                ref="开发文档·传递方式：base64 支持",
                expect="HTTP 200 且正文输出视频内容描述（无未收到/不支持自述）")

    @pytest.mark.video_understanding_k31
    def test_02_public_url(self, api_client, test_logger):
        """V2：公网 URL 视频理解（文档：开放 URL 目前支持）。"""
        started = datetime.now()
        fail: List[str] = []
        payload = _understand_payload(
            api_client, [_video_block(_PUBLIC_VIDEO_URL), _ASK])
        _log_payload(test_logger, "V2 公网 URL 视频理解", payload, False)
        r = _send(api_client, payload, False)
        test_logger.info(
            f"[V2] HTTP {r['status']}, elapsed={r['elapsed']:.1f}s, "
            f"usage={r['usage']!r}, 正文截200={r['content'][:200]!r}")
        _assert_understood(fail, "V2 公网 URL", r)
        _finish("V2 公网 URL 视频理解", fail, started, test_logger,
                ref="开发文档·传递方式：开放 URL 目前支持（后续建议禁用）",
                expect="HTTP 200 且正文输出视频内容描述（无未收到/不支持自述）")

    @pytest.mark.video_understanding_k31
    def test_03_multi_video(self, api_client, test_logger):
        """V3：单请求双视频块（文档观测指标 videos_per_request 概念）。"""
        started = datetime.now()
        fail: List[str] = []
        b64 = _water_b64()
        payload = _understand_payload(
            api_client,
            [_video_block(_video_data_url(b64)),
             _video_block(_video_data_url(b64)),
             {"type": "text",
              "text": "请求中包含两段视频，请确认收到视频数量并简要描述内容。"}])
        _log_payload(test_logger, "V3 单请求双视频块", payload, False)
        r = _send(api_client, payload, False)
        test_logger.info(
            f"[V3] HTTP {r['status']}, elapsed={r['elapsed']:.1f}s, "
            f"usage={r['usage']!r}, 正文截200={r['content'][:200]!r}")
        _assert_understood(fail, "V3 单请求双视频", r)
        _finish("V3 单请求双视频块", fail, started, test_logger,
                ref="开发文档·观测指标 dynamo_frontend_videos_per_request",
                expect="HTTP 200 且正文非空（无未收到/不支持自述）")

    @pytest.mark.video_understanding_k31
    def test_04_file_upload_negative(self, api_client, test_logger):
        """V4：文件上传获内部文件 id（负向——文档声明不支持，应 4xx）。"""
        global _CURRENT_SCENE
        started = datetime.now()
        fail: List[str] = []
        _CURRENT_SCENE = "V4 文件上传（负向）"
        url = f"{api_client.api_prefix}/files"
        headers = {}
        if api_client.api_key:
            headers["Authorization"] = f"Bearer {api_client.api_key}"
        TestLogger.log_request(
            test_logger, [{"multipart": "file=water.mp4, purpose=assistant"}],
            {"endpoint": "/v1/files", "method": "POST multipart"})
        start = time.time()
        with open(_FIXTURE_VIDEO, "rb") as f:
            resp = api_client.session.post(
                url, files={"file": ("water.mp4", f, "video/mp4")},
                data={"purpose": "assistant"}, headers=headers,
                timeout=api_client.timeout)
        elapsed = time.time() - start
        text = resp.text or ""
        test_logger.info(f"[V4] HTTP {resp.status_code}, "
                         f"elapsed={elapsed:.1f}s, 响应截300={text[:300]!r}")
        _PENDING_ROUNDS.append({
            "scene": _CURRENT_SCENE,
            "endpoint": "chat",
            "req_body": {"_note": "POST /v1/files multipart（water.mp4 "
                                  "+ purpose=assistant）"},
            "resp_body": {
                "status": resp.status_code, "finish": None,
                "block_types": [], "usage": {}, "content": "",
                "reasoning": "", "text_head": text[:400],
            },
            "status": resp.status_code, "elapsed": round(elapsed, 2),
        })
        _assert_reject_4xx(fail, "V4 文件上传", resp.status_code, text)
        _finish("V4 文件上传获内部文件 id（负向）", fail, started, test_logger,
                ref="开发文档·传递方式：上传获内部文件 id 不支持",
                expect="HTTP 4xx 明确拒绝（200=被静默接受、5xx=服务端异常）")

    @pytest.mark.video_understanding_k31
    def test_05_invalid_base64_negative(self, api_client, test_logger):
        """V5：非法视频内容（负向——伪 base64 应 400 明确拒绝）。"""
        started = datetime.now()
        fail: List[str] = []
        garbage = base64.b64encode(b"this is not a real video file").decode()
        payload = _understand_payload(
            api_client, [_video_block(_video_data_url(garbage)), _ASK])
        _log_payload(test_logger, "V5 非法视频内容（负向）", payload, False)
        r = _send(api_client, payload, False)
        test_logger.info(f"[V5] HTTP {r['status']}, 响应截300={r['text'][:300]!r}")
        _assert_reject_4xx(fail, "V5 非法视频内容", r["status"], r["text"])
        _finish("V5 非法视频内容（负向）", fail, started, test_logger,
                ref="参数校验负向",
                expect="HTTP 4xx 明确拒绝（200=垃圾被静默接受、5xx=服务端异常）")

    @pytest.mark.video_understanding_k31
    def test_06_stream_base64(self, api_client, test_logger):
        """V6：流式视频理解（stream=true 聚合正文）。"""
        started = datetime.now()
        fail: List[str] = []
        payload = _understand_payload(
            api_client, [_video_block(_video_data_url(_water_b64())), _ASK],
            stream=True)
        _log_payload(test_logger, "V6 流式视频理解", payload, True)
        r = _send(api_client, payload, True)
        test_logger.info(
            f"[V6] HTTP {r['status']}, elapsed={r['elapsed']:.1f}s, "
            f"usage={r['usage']!r}, 正文截200={r['content'][:200]!r}")
        _assert_understood(fail, "V6 流式", r)
        _finish("V6 流式视频理解", fail, started, test_logger,
                ref="开发文档·传递方式：base64 支持（流式形态）",
                expect="HTTP 200 且 SSE 聚合正文输出视频内容描述")

    @pytest.mark.video_understanding_k31
    def test_07_format_mp4(self, api_client, test_logger):
        """V7：格式校验 video/mp4（文档：支持）。"""
        _run_format_case(self, api_client, test_logger, *_FORMAT_CASES[0])

    @pytest.mark.video_understanding_k31
    def test_08_format_mpeg(self, api_client, test_logger):
        """V8：格式校验 video/mpeg（文档：支持）。"""
        _run_format_case(self, api_client, test_logger, *_FORMAT_CASES[1])

    @pytest.mark.video_understanding_k31
    def test_09_format_mov(self, api_client, test_logger):
        """V9：格式校验 video/mov（文档：支持）。"""
        _run_format_case(self, api_client, test_logger, *_FORMAT_CASES[2])

    @pytest.mark.video_understanding_k31
    def test_10_format_avi(self, api_client, test_logger):
        """V10：格式校验 video/avi（文档：支持）。"""
        _run_format_case(self, api_client, test_logger, *_FORMAT_CASES[3])

    @pytest.mark.video_understanding_k31
    def test_11_format_x_flv(self, api_client, test_logger):
        """V11：格式校验 video/x-flv（文档：支持）。"""
        _run_format_case(self, api_client, test_logger, *_FORMAT_CASES[4])

    @pytest.mark.video_understanding_k31
    def test_12_format_mpg(self, api_client, test_logger):
        """V12：格式校验 video/mpg（文档：支持）。"""
        _run_format_case(self, api_client, test_logger, *_FORMAT_CASES[5])

    @pytest.mark.video_understanding_k31
    def test_13_format_webm(self, api_client, test_logger):
        """V13：格式校验 video/webm（文档：支持）。"""
        _run_format_case(self, api_client, test_logger, *_FORMAT_CASES[6])

    @pytest.mark.video_understanding_k31
    def test_14_format_wmv(self, api_client, test_logger):
        """V14：格式校验 video/wmv（文档：支持）。"""
        _run_format_case(self, api_client, test_logger, *_FORMAT_CASES[7])

    @pytest.mark.video_understanding_k31
    def test_15_format_3gpp(self, api_client, test_logger):
        """V15：格式校验 video/3gpp（文档：支持）。"""
        _run_format_case(self, api_client, test_logger, *_FORMAT_CASES[8])

    @pytest.mark.video_understanding_k31
    def test_16_format_x_matroska(self, api_client, test_logger):
        """V16：格式校验 video/x-matroska（文档：自部署支持，官方未宣称）。"""
        _run_format_case(self, api_client, test_logger, *_FORMAT_CASES[9])

    @pytest.mark.video_understanding_k31
    def test_17_format_ogg(self, api_client, test_logger):
        """V17：格式校验 video/ogg（文档：自部署支持，官方未宣称）。"""
        _run_format_case(self, api_client, test_logger, *_FORMAT_CASES[10])

    @pytest.mark.video_understanding_k31
    def test_18_mime_declaration_probe(self, api_client, test_logger):
        """V7：格式声明探测（软观察——同 mp4 内容换 MIME 声明，记录网关
        按声明或按内容嗅探的行为；硬断言仅非 5xx）。"""
        started = datetime.now()
        fail: List[str] = []
        b64 = _water_b64()
        for mime in ("video/webm", "video/avi"):
            tag = f"V7 声明 {mime}"
            payload = _understand_payload(
                api_client, [_video_block(_video_data_url(b64, mime)), _ASK])
            _log_payload(test_logger, tag, payload, False)
            r = _send(api_client, payload, False)
            test_logger.info(
                f"[{tag}] HTTP {r['status']}, 正文截120={r['content'][:120]!r},"
                f" 错误截={r['text'][:150]!r}")
            if r["status"] >= 500:
                fail.append(f"[{tag}] HTTP {r['status']}（应非 5xx——探测"
                            f"记录，200/4xx 均为可接受形态），响应: "
                            f"{r['text'][:200]}")
        _finish("V7 格式声明探测（软观察）", fail, started, test_logger,
                ref="开发文档·视频格式：webm/avi 均在支持列表",
                expect="非 5xx（200=按内容嗅探通过、4xx=按声明校验拒绝——两形态均记录）")
