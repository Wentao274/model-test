"""VM 类 kimi-k3.1 视频理解能力核验套件（41 用例，每用例一方法）。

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
  网关按声明或按内容嗅探的行为；硬断言仅非 5xx）；
- V19-V24 mountain（fixtures/videos/mountain.mp4，30s 中长视频）格
  式校验（用户指定 2026-12-02 精简 6 格式：mp4/mpeg/mpg/webm/
  x-matroska/ogg——覆盖文档帧预算「超限时全片减采样」场景，mpeg/mpg
  已知服务端 500 项交叉验证）；
- V25-V30 water-15（fixtures/videos/water-15.mp4，5.2s 高清源
  1344x768）格式校验（同 mountain 方案精简 6 格式）；
- V31 抽帧定量口径（第四章 sample_fps=8.0+temporal_merge=4——以 4s
  短片基准 864 推算 image_tokens 时长线性区间）；
- V32 超预算全片减采样（第四章 in_patch_limit_video=655360——拼接
  222.6s 超预算长视频（片头乌龟/片尾 mountain×7），问首尾是否相
  同，应答「不同」——验证「全片减采样而非只取片头」）；
- V33 观测指标探测（第五章 dynamo_frontend_videos_per_request——
  /metrics 端点存在性与 HELP 文案，软观察）。
- V34-V37 最新官方实测编码扩展（用户确认 2026-12-11）：H.265/HEVC→MP4/
  MKV、VP9→WebM 按应支持正向验证；H.265→真 MOV 官方实测不支持，但仍按
  应支持正向验证，以失败暴露不支持。既有 V9/V11/V12/V14 原断言保持不变。
- V38/V39 单请求视频数量上限边界（产品经理需求，用户确认 2026-12-14）：
  单次请求数量视频限制为 16 条——16 条正向应 200 正常理解；17 条超限
  应 4xx 明确拒绝。素材复用 fixtures/videos/water.mp4 重复构造 16/17
  个 video_url 块，不新增素材。
- V40/V41 单视频 100 MiB 理解边界（产品经理确认 2026-12-23）：以
  fixtures/videos/water-15.mp4 为源，运行时追加标准 MP4 free box，分别
  生成恰好 104857600 与 104857601 字节临时文件，经 Base64 video_url 送入
  /v1/chat/completions。恰好 100 MiB 应正常输出视频理解正文；100 MiB+1
  应 HTTP 400，且 error.type/message/param 与 request_id 逐项精确校验。
  临时文件自动删除，大素材不入库；不调用 /v1/files 文件管理接口。

fixtures/videos/formats/：由 fixtures/videos/water.mp4 统一转码生成
（4s/320x240/25fps，ffmpeg 离线转码——生成脚本不入库）。V34-V37 新增
water_h265.mp4/.mkv/.mov 与 water_vp9.webm 同由 formats/water/water.mp4
转码，实测为 HEVC/VP9、4s/320x240/25fps、无音轨。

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
import shutil
import struct
import tempfile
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
_FIXTURE_WATER15 = os.path.join(
    os.path.dirname(__file__), "..", "fixtures", "videos", "water-15.mp4")
_FIXTURE_FORMAT_DIR = os.path.join(
    os.path.dirname(__file__), "..", "fixtures", "videos", "formats")
_PUBLIC_VIDEO_URL = ("https://interactive-examples.mdn.mozilla.net/"
                     "media/cc0-videos/flower.mp4")

# V7-V17 逐格式校验矩阵（开发文档第三节「视频格式支持与对比」全量，
# 用户指定 2026-12-02）：(方法后缀, 文件名, MIME 声明, 文档口径)
_FORMAT_CASES = [
    ("mp4", "water/water.mp4", "video/mp4", "mp4：支持"),
    ("mpeg", "water/water.mpeg", "video/mpeg", "mpeg：支持"),
    ("mov", "water/water.mov", "video/mov", "mov：支持"),
    ("avi", "water/water.avi", "video/avi", "avi：支持"),
    ("x_flv", "water/water.flv", "video/x-flv", "x-flv：支持"),
    ("mpg", "water/water.mpg", "video/mpg", "mpg：支持"),
    ("webm", "water/water.webm", "video/webm", "webm：支持"),
    ("wmv", "water/water.wmv", "video/wmv", "wmv：支持"),
    ("3gpp", "water/water.3gpp", "video/3gpp", "3gpp：支持"),
    ("x_matroska", "water/water.mkv", "video/x-matroska",
     "x-matroska：自部署支持（官方未宣称）"),
    ("ogg", "water/water.ogg", "video/ogg", "ogg：自部署支持（官方未宣称）"),
]

# V34-V37 最新官方实测扩展（用户确认 2026-12-11）：新增编码/容器组合
# 全部按“应该支持”正向判定，真实不支持时以用例失败直观暴露，不改既有用例。
_EXTENDED_FORMAT_CASES = [
    ("h265_mp4", "water/water_h265.mp4", "video/mp4",
     "最新官方实测：H.265/HEVC→MP4 支持"),
    ("h265_mkv", "water/water_h265.mkv", "video/x-matroska",
     "最新官方实测：H.265/HEVC→MKV 支持"),
    ("vp9_webm", "water/water_vp9.webm", "video/webm",
     "最新官方实测：VP9→WebM 支持"),
    ("h265_mov", "water/water_h265.mov", "video/mov",
     "最新官方实测：H.265→真 MOV 不支持（容器问题）；仍按应支持正向判定"),
]

# V19-V24 mountain（30s 中长视频）格式校验矩阵（用户指定 2026-12-02
# 精简 6 格式：主流+官方未宣称+mpeg/mpg 已知服务端 500 项交叉验证）：
# (方法后缀, 相对 formats/ 的路径, MIME 声明, 文档口径)
_MOUNTAIN_FORMAT_CASES = [
    ("mp4_mountain", "mountain/mountain.mp4", "video/mp4", "mp4：支持"),
    ("mpeg_mountain", "mountain/mountain.mpeg", "video/mpeg", "mpeg：支持"),
    ("mpg_mountain", "mountain/mountain.mpg", "video/mpg", "mpg：支持"),
    ("webm_mountain", "mountain/mountain.webm", "video/webm", "webm：支持"),
    ("x_matroska_mountain", "mountain/mountain.mkv", "video/x-matroska",
     "x-matroska：自部署支持（官方未宣称）"),
    ("ogg_mountain", "mountain/mountain.ogg", "video/ogg",
     "ogg：自部署支持（官方未宣称）"),
]

# V25-V30 water-15（fixtures/videos/water-15.mp4，5.2s 高清源 1344x768）
# 格式校验矩阵（用户指定 2026-12-02，同 mountain 方案精简 6 格式）：
# (方法后缀, 相对 formats/ 的路径, MIME 声明, 文档口径)
_WATER15_FORMAT_CASES = [
    ("mp4_water15", "water15/water15.mp4", "video/mp4", "mp4：支持"),
    ("mpeg_water15", "water15/water15.mpeg", "video/mpeg", "mpeg：支持"),
    ("mpg_water15", "water15/water15.mpg", "video/mpg", "mpg：支持"),
    ("webm_water15", "water15/water15.webm", "video/webm", "webm：支持"),
    ("x_matroska_water15", "water15/water15.mkv", "video/x-matroska",
     "x-matroska：自部署支持（官方未宣称）"),
    ("ogg_water15", "water15/water15.ogg", "video/ogg",
     "ogg：自部署支持（官方未宣称）"),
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
            "raw_response": out.get("text") or "",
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


def _expand_mp4_to_size(source: str, target_size: int,
                        destination: str) -> str:
    """用标准 MP4 free box 将真实视频精确扩展到目标字节数。"""
    source_size = os.path.getsize(source)
    padding = target_size - source_size
    if padding < 8:
        raise ValueError(
            f"目标大小 {target_size} 不足以容纳源文件和 free box 头：{source_size}")
    with open(source, "rb") as src, open(destination, "wb") as dst:
        shutil.copyfileobj(src, dst, length=1024 * 1024)
        dst.write(struct.pack(">I4s", padding, b"free"))
        remaining = padding - 8
        zeros = b"\0" * (1024 * 1024)
        while remaining:
            chunk = zeros[:min(remaining, len(zeros))]
            dst.write(chunk)
            remaining -= len(chunk)
    actual_size = os.path.getsize(destination)
    if actual_size != target_size:
        raise AssertionError(
            f"扩展文件大小错误：期望 {target_size}，实际 {actual_size}")
    return destination


def _run_video_understanding_size_boundary(api_client: ModelAPIClient,
                                           test_logger, target_size: int,
                                           over_limit: bool) -> None:
    """以原始 MP4 大小验证 Chat Completions 视频理解输入边界。"""
    started = datetime.now()
    fail: List[str] = []
    tag = "V41 100 MiB+1 视频理解" if over_limit else "V40 恰好 100 MiB 视频理解"
    with tempfile.TemporaryDirectory(prefix="video_k31_understanding_") as temp_dir:
        expanded = _expand_mp4_to_size(
            _FIXTURE_WATER15, target_size,
            os.path.join(temp_dir, f"water-15-{target_size}.mp4"))
        with open(expanded, "rb") as file_obj:
            video_b64 = base64.b64encode(file_obj.read()).decode("ascii")
        payload = _understand_payload(
            api_client,
            [_video_block(_video_data_url(video_b64)), _ASK])
        scene = f"{tag}（原始 MP4={target_size} 字节）"
        _log_payload(test_logger, scene, payload, False)
        result = _send(api_client, payload, False)
    try:
        data = json.loads(result["text"])
    except (TypeError, ValueError):
        data = None
    if over_limit:
        if result["status"] != 400:
            fail.append(
                f"[{tag}] HTTP {result['status']}（100 MiB+1 视频理解应返回 400），"
                f"响应={result['text'][:300]!r}")
        if not isinstance(data, dict):
            fail.append(f"[{tag}] 错误响应不是 JSON 对象：{result['text'][:300]!r}")
        else:
            error = data.get("error")
            if not isinstance(error, dict):
                fail.append(f"[{tag}] 缺少 error 对象：{data!r}")
            else:
                expected = {
                    "type": "invalid_parameter_error",
                    "message": "File exceeds the maximum upload size",
                    "param": "file",
                }
                for field, expected_value in expected.items():
                    if error.get(field) != expected_value:
                        fail.append(
                            f"[{tag}] error.{field}={error.get(field)!r}"
                            f"（应为 {expected_value!r}）")
            if not str(data.get("request_id") or "").strip():
                fail.append(f"[{tag}] request_id 应为非空，实际={data.get('request_id')!r}")
    else:
        _assert_understood(fail, tag, result)
    title = ("V41 单视频 100 MiB+1 理解拒绝" if over_limit
             else "V40 单视频恰好 100 MiB 正常理解")
    expect = (
        "HTTP 400；error.type=invalid_parameter_error；error.message=File exceeds "
        "the maximum upload size；error.param=file；request_id 非空"
        if over_limit else "HTTP 200 且正文输出视频内容描述（无未收到/不支持自述）")
    _finish(title, fail, started, test_logger,
            ref="视频理解单视频原始文件大小边界：100 MiB（104857600 字节）",
            expect=expect)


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
    _finish(f"格式校验 {mime}（{os.path.basename(fname)}）", fail, started,
            test_logger,
            ref=f"开发文档·视频格式：{doc_note}",
            expect="HTTP 200 且正文输出视频内容描述（无未收到/不支持自述）")


# ---------------------------------------------------------------- 套件类

class TestVideoUnderstandingK31:
    """VM 类 kimi-k3.1 视频理解能力核验（41 用例，每用例一方法）。"""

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
                "raw_response": text,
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

    @pytest.mark.video_understanding_k31
    def test_19_format_mp4_mountain(self, api_client, test_logger):
        """V19：格式校验 video/mp4（mountain 30s 中长视频；文档：支持）。"""
        _run_format_case(self, api_client, test_logger,
                         *_MOUNTAIN_FORMAT_CASES[0])

    @pytest.mark.video_understanding_k31
    def test_20_format_mpeg_mountain(self, api_client, test_logger):
        """V20：格式校验 video/mpeg（mountain 30s；文档：支持；mpeg/mpg
        已知服务端 500 项交叉验证）。"""
        _run_format_case(self, api_client, test_logger,
                         *_MOUNTAIN_FORMAT_CASES[1])

    @pytest.mark.video_understanding_k31
    def test_21_format_mpg_mountain(self, api_client, test_logger):
        """V21：格式校验 video/mpg（mountain 30s；文档：支持；交叉验证）。"""
        _run_format_case(self, api_client, test_logger,
                         *_MOUNTAIN_FORMAT_CASES[2])

    @pytest.mark.video_understanding_k31
    def test_22_format_webm_mountain(self, api_client, test_logger):
        """V22：格式校验 video/webm（mountain 30s；文档：支持）。"""
        _run_format_case(self, api_client, test_logger,
                         *_MOUNTAIN_FORMAT_CASES[3])

    @pytest.mark.video_understanding_k31
    def test_23_format_x_matroska_mountain(self, api_client, test_logger):
        """V23：格式校验 video/x-matroska（mountain 30s；文档：自部署支
        持，官方未宣称）。"""
        _run_format_case(self, api_client, test_logger,
                         *_MOUNTAIN_FORMAT_CASES[4])

    @pytest.mark.video_understanding_k31
    def test_24_format_ogg_mountain(self, api_client, test_logger):
        """V24：格式校验 video/ogg（mountain 30s；文档：自部署支持，官
        方未宣称）。"""
        _run_format_case(self, api_client, test_logger,
                         *_MOUNTAIN_FORMAT_CASES[5])

    @pytest.mark.video_understanding_k31
    def test_25_format_mp4_water15(self, api_client, test_logger):
        """V25：格式校验 video/mp4（water-15 5.2s 高清源；文档：支持）。"""
        _run_format_case(self, api_client, test_logger,
                         *_WATER15_FORMAT_CASES[0])

    @pytest.mark.video_understanding_k31
    def test_26_format_mpeg_water15(self, api_client, test_logger):
        """V26：格式校验 video/mpeg（water-15；文档：支持；mpeg/mpg 已
        知服务端 500 项交叉验证）。"""
        _run_format_case(self, api_client, test_logger,
                         *_WATER15_FORMAT_CASES[1])

    @pytest.mark.video_understanding_k31
    def test_27_format_mpg_water15(self, api_client, test_logger):
        """V27：格式校验 video/mpg（water-15；文档：支持；交叉验证）。"""
        _run_format_case(self, api_client, test_logger,
                         *_WATER15_FORMAT_CASES[2])

    @pytest.mark.video_understanding_k31
    def test_28_format_webm_water15(self, api_client, test_logger):
        """V28：格式校验 video/webm（water-15；文档：支持）。"""
        _run_format_case(self, api_client, test_logger,
                         *_WATER15_FORMAT_CASES[3])

    @pytest.mark.video_understanding_k31
    def test_29_format_x_matroska_water15(self, api_client, test_logger):
        """V29：格式校验 video/x-matroska（water-15；文档：自部署支持，
        官方未宣称）。"""
        _run_format_case(self, api_client, test_logger,
                         *_WATER15_FORMAT_CASES[4])

    @pytest.mark.video_understanding_k31
    def test_30_format_ogg_water15(self, api_client, test_logger):
        """V30：格式校验 video/ogg（water-15；文档：自部署支持，官方未
        宣称）。"""
        _run_format_case(self, api_client, test_logger,
                         *_WATER15_FORMAT_CASES[5])

    @pytest.mark.video_understanding_k31
    def test_31_sampling_token_ratio(self, api_client, test_logger):
        """V31：抽帧定量口径（第四章 sample_fps=8.0 + temporal_merge=4
        ——image_tokens 与时长线性）：以 4s 短片实测基准 864 推算，
        mountain(30s)/4s≈7.5、water-15(5.2s)/4s≈1.29（±20%）。"""
        started = datetime.now()
        fail: List[str] = []
        # 基准：4s/320x240/25fps 短片 image_tokens=864（首轮 9 个通过格
        # 式一致实测值）；按 8fps 抽帧、4 帧时间合并推算时长比例
        for name, lo, hi in (("mountain/mountain.mp4", 6.0, 9.0),
                             ("water15/water15.mp4", 1.03, 1.55)):
            payload = _understand_payload(
                api_client,
                [_video_block(_video_data_url(_fixture_b64(name))),
                 {"type": "text", "text": "只回复 OK。"}])
            _log_payload(test_logger, f"V31 抽帧定量 {name}", payload, False)
            r = _send(api_client, payload, False)
            it = ((r["usage"].get("prompt_tokens_details") or {})
                  .get("image_tokens"))
            test_logger.info(f"[V31 {name}] HTTP {r['status']}, "
                             f"image_tokens={it!r}, usage={r['usage']!r}")
            if r["status"] != 200:
                fail.append(f"[V31 {name}] HTTP {r['status']}（应 200），"
                            f"响应: {r['text'][:200]}")
                continue
            if not isinstance(it, int) or it <= 0:
                fail.append(f"[V31 {name}] usage 缺 image_tokens 计量"
                            f"（实测 {it!r}——文档观测口径应返回）")
                continue
            ratio = it / 864
            if not (lo <= ratio <= hi):
                fail.append(
                    f"[V31 {name}] image_tokens={it}（{ratio:.2f}×864），"
                    f"超出文档抽帧口径推算区间 [{lo}, {hi}]×864"
                    f"（sample_fps=8+temporal_merge=4 时长线性）")
        _finish("V31 抽帧定量口径（sample_fps/temporal_merge）", fail,
                started, test_logger,
                ref="开发文档·典型配置：sample_fps=8.0 / "
                    "temporal_merge_kernel_size=4",
                expect="image_tokens≈时长×8fps/4×108（mountain 6.0-9.0×864"
                       "、water-15 1.03-1.55×864）")

    @pytest.mark.video_understanding_k31
    def test_32_full_range_sampling(self, api_client, test_logger):
        """V32：超预算全片减采样验证（第四章 in_patch_limit_video=
        655360——longmix 222.6s@320x240≈737k patches 超预算；片头=乌龟
        池塘、片尾=mountain 循环）：问「前 10 秒与最后 30 秒是否相同」，
        应答「不同」——证明采样覆盖全片而非只取片头。"""
        started = datetime.now()
        fail: List[str] = []
        payload = _understand_payload(
            api_client,
            [_video_block(_video_data_url(
                _fixture_b64("longmix/longmix.mp4"))),
             {"type": "text",
              "text": "这段视频前 10 秒与最后 30 秒的画面是否相同？请只回"
                      "答「相同」或「不同」，并用一句话简述结尾画面。"}])
        _log_payload(test_logger, "V32 超预算全片采样", payload, False)
        r = _send(api_client, payload, False)
        test_logger.info(
            f"[V32] HTTP {r['status']}, elapsed={r['elapsed']:.1f}s, "
            f"usage={r['usage']!r}, 正文截300={r['content'][:300]!r}")
        _assert_understood(fail, "V32 超预算全片采样", r)
        if r["status"] == 200 and r["content"].strip() \
                and "不同" not in r["content"]:
            fail.append(
                f"[V32 超预算全片采样] 正文未判定首尾「不同」——疑只取"
                f"片头采样（实测 {r['content'][:150]!r}；文档口径：超预算"
                f"时在全片范围内减少采样帧，而非只取片头）")
        _finish("V32 超预算全片减采样（非只取片头）", fail, started,
                test_logger,
                ref="开发文档·典型配置：in_patch_limit_video=655360、"
                    "sample_fps 注「超出预算时在全片范围内减少采样帧」",
                expect="回答「不同」——采样覆盖片尾（非只取片头）")

    @pytest.mark.video_understanding_k31
    def test_33_metrics_probe(self, api_client, test_logger):
        """V33：观测指标探测（第五章 dynamo_frontend_videos_per_request
        ——/metrics 端点存在性与 HELP 文案；软观察，仅 5xx 判失败）。"""
        global _CURRENT_SCENE
        started = datetime.now()
        fail: List[str] = []
        _CURRENT_SCENE = "V33 观测指标探测"
        url = f"{api_client.base_url.rstrip('/')}/metrics"
        TestLogger.log_request(test_logger,
                               [{"method": "GET", "url": "/metrics"}],
                               {"endpoint": url})
        start = time.time()
        try:
            resp = api_client.session.get(
                url, timeout=api_client.timeout)
            status, text = resp.status_code, resp.text or ""
        except Exception as e:  # noqa: BLE001
            status, text = -1, str(e)
        elapsed = time.time() - start
        test_logger.info(f"[V33] GET /metrics HTTP {status}, "
                         f"elapsed={elapsed:.1f}s, 长度={len(text)}")
        _PENDING_ROUNDS.append({
            "scene": _CURRENT_SCENE,
            "endpoint": "chat",
            "req_body": {"_note": f"GET {url}"},
            "resp_body": {
                "status": status, "finish": None, "block_types": [],
                "usage": {}, "content": "", "reasoning": "",
                "text_head": text[:400],
                "raw_response": text,
            },
            "status": status, "elapsed": round(elapsed, 2),
        })
        if status >= 500 or status < 0:
            fail.append(f"[V33 观测指标] GET /metrics HTTP {status}"
                    f"（应非 5xx/可连接）: {text[:200]!r}")
        elif status == 200:
            if "dynamo_frontend_videos_per_request" not in text:
                test_logger.info(
                    "[V33 观测指标] /metrics 已暴露但无 "
                    "dynamo_frontend_videos_per_request——记录（环境未上报）")
            else:
                if "Number of video_url content parts per request" \
                        not in text:
                    fail.append("[V33 观测指标] HELP 文案与文档口径不符"
                                "（应含 Number of video_url content parts "
                                "per request）")
                for needle in ("_sum", "_count", "_bucket"):
                    if f"dynamo_frontend_videos_per_request{needle}" not in text:
                        test_logger.info(
                            f"[V33 观测指标] 缺子序列 {needle}——记录")
        else:
            test_logger.info(
                f"[V33 观测指标] /metrics HTTP {status} 未暴露——记录"
                "（环境口径，不判失败）")
        _finish("V33 观测指标探测（dynamo_frontend_videos_per_request）",
                fail, started, test_logger,
                ref="开发文档·观测指标：dynamo_frontend_videos_per_request"
                    "（Router 直方图）",
                expect="非 5xx；若暴露则含该指标且 HELP 文案与文档一致")

    @pytest.mark.video_understanding_k31
    def test_34_format_h265_mp4(self, api_client, test_logger):
        """V34：H.265/HEVC→MP4（官方实测支持；按应支持正向判定）。"""
        _run_format_case(self, api_client, test_logger, *_EXTENDED_FORMAT_CASES[0])

    @pytest.mark.video_understanding_k31
    def test_35_format_h265_mkv(self, api_client, test_logger):
        """V35：H.265/HEVC→MKV（官方实测支持；按应支持正向判定）。"""
        _run_format_case(self, api_client, test_logger, *_EXTENDED_FORMAT_CASES[1])

    @pytest.mark.video_understanding_k31
    def test_36_format_vp9_webm(self, api_client, test_logger):
        """V36：VP9→WebM（官方实测支持；按应支持正向判定）。"""
        _run_format_case(self, api_client, test_logger, *_EXTENDED_FORMAT_CASES[2])

    @pytest.mark.video_understanding_k31
    def test_37_format_h265_mov_expected_support(self, api_client, test_logger):
        """V37：H.265→真 MOV（官方实测不支持；仍按应支持正向判定，
        以失败直观暴露当前部署不支持的格式）。"""
        _run_format_case(self, api_client, test_logger, *_EXTENDED_FORMAT_CASES[3])

    @pytest.mark.video_understanding_k31
    def test_38_video_count_limit_16(self, api_client, test_logger):
        """V38：单请求 16 条视频上限（正向——产品经理需求：单次请求数
        量视频限制为 16 条，16 条应正常理解）。"""
        started = datetime.now()
        fail: List[str] = []
        b64 = _water_b64()
        blocks = [_video_block(_video_data_url(b64)) for _ in range(16)]
        blocks.append({
            "type": "text",
            "text": "请求中包含 16 段视频，请确认收到并简要描述内容。",
        })
        payload = _understand_payload(api_client, blocks)
        _log_payload(test_logger, "V38 单请求 16 条视频上限（正向）",
                     payload, False)
        r = _send(api_client, payload, False)
        test_logger.info(
            f"[V38 16 条视频] HTTP {r['status']}, "
            f"elapsed={r['elapsed']:.1f}s, usage={r['usage']!r}, "
            f"正文截200={r['content'][:200]!r}")
        _assert_understood(fail, "V38 单请求 16 条视频", r)
        _finish("V38 单请求 16 条视频上限（正向）", fail, started,
                test_logger,
                ref="产品经理需求：单次请求数量视频限制为 16 条",
                expect="HTTP 200 且正文输出视频内容描述（无未收到/不支持自述）")

    @pytest.mark.video_understanding_k31
    def test_39_video_count_limit_17_negative(self, api_client, test_logger):
        """V39：单请求 17 条视频超限（负向——产品经理需求：单次请求
        数量视频限制为 16 条，17 条应 4xx 明确拒绝）。"""
        started = datetime.now()
        fail: List[str] = []
        b64 = _water_b64()
        blocks = [_video_block(_video_data_url(b64)) for _ in range(17)]
        blocks.append({
            "type": "text",
            "text": "请求中包含 17 段视频，请确认是否超出单次请求数量限制。",
        })
        payload = _understand_payload(api_client, blocks)
        _log_payload(test_logger, "V39 单请求 17 条视频超限（负向）",
                     payload, False)
        r = _send(api_client, payload, False)
        test_logger.info(
            f"[V39 17 条视频] HTTP {r['status']}, "
            f"elapsed={r['elapsed']:.1f}s, 响应截300={r['text'][:300]!r}")
        _assert_reject_4xx(fail, "V39 单请求 17 条视频超限",
                           r["status"], r["text"])
        _finish("V39 单请求 17 条视频超限（负向）", fail, started,
                test_logger,
                ref="产品经理需求：单次请求数量视频限制为 16 条",
                expect="HTTP 4xx 明确拒绝（200=限额未生效、5xx=服务端异常）")

    @pytest.mark.video_understanding_k31
    def test_40_video_understanding_exactly_100mib(self, api_client, test_logger):
        """V40：water-15.mp4 扩展至恰好 100 MiB，应正常理解。"""
        _run_video_understanding_size_boundary(
            api_client, test_logger, 100 * 1024 * 1024, over_limit=False)

    @pytest.mark.video_understanding_k31
    def test_41_video_understanding_over_100mib(self, api_client, test_logger):
        """V41：water-15.mp4 扩展至 100 MiB+1，理解应 400 且错误体精确匹配。"""
        _run_video_understanding_size_boundary(
            api_client, test_logger, 100 * 1024 * 1024 + 1, over_limit=True)
