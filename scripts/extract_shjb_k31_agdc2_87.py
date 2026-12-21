"""北京九章 kimi-k3.1-pro 报告（AGDC2-87）用例提取器。

输入：报告 MD（请求/响应原文）
输出：tests/data/shjb_k31_agdc2_87_cases.json（程序化产物——勿手工编辑）

每用例提取：id/title/pipeline/conclusion/reason/endpoint/requests
（payload 原文+stream）/evidence（各请求 HTTP 状态/usage 摘要/正文预览）。
"""
import base64
import json
import os
import re

REPORT = (r"D:\Maas\客户项目\客户反馈问题\ones工单\数据宝\AGDC2-87\北京九章kimi-"
          r"k3.1-pro文本-kimi-k3.1-20261125-102117.md")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests", "data", "shjb_k31_agdc2_87_cases.json")

lines = open(REPORT, encoding="utf-8", errors="replace").read().split("\n")


def slugify(title: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", title.lower())
    s = re.sub(r"_+", "_", s).strip("_")
    return s[:48].strip("_")


def infer_endpoint(title: str, pipeline: str) -> str:
    low = title.lower()
    if "responses" in low:
        return "responses"
    if "messages" in low:
        return "anthropic"
    return "chat"


def extract_usage(resp_text: str):
    """从响应原文提取首个 usage 对象（花括号配对，支持嵌套子对象；
    跳过 "usage":null）。修复：原正则 \\{.*?\\} 遇嵌套
    prompt_tokens_details 即截断导致 usage 恒为 None。"""
    for m in re.finditer(r'"usage"\s*:\s*\{', resp_text):
        start = m.end() - 1
        depth = 0
        for pos in range(start, len(resp_text)):
            ch = resp_text[pos]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(resp_text[start:pos + 1])
                    except ValueError:
                        break
    return None


cases = []
pipeline = None
i = 0
while i < len(lines):
    line = lines[i]
    pm = re.match(r"^## \d+\. (.+)$", line)
    if pm:
        pipeline = pm.group(1).strip()
        i += 1
        continue
    cm = re.match(r"^### (?:✅|❌|⚠️)?\s*(.+)$", line)
    if cm and pipeline:
        title = cm.group(1).strip()
        start = i
        # 到下一个个 ### 或 ## 为止
        j = i + 1
        while j < len(lines) and not re.match(r"^### ", lines[j]) \
                and not re.match(r"^## \d+\. ", lines[j]):
            j += 1
        block = lines[start:j]
        conclusion = ""
        reason = ""
        for b in block:
            if b.startswith("**结论："):
                conclusion = b.strip("* 。结论：")
            elif b.startswith("**原因："):
                reason = b[len("**原因：**"):].strip()
        # 提取请求/响应对
        requests = []
        evidence = []
        k = 0
        while k < len(block):
            sm = re.search(
                r"<summary>请求 ID：(\d+)｜HTTP (\d+)｜([^｜]+)｜耗时 ([\d.]+) 毫秒</summary>",
                block[k])
            if sm:
                rid, status, _, elapsed = sm.groups()
                # 请求体 ```json ... ```
                req_payload = None
                resp_text = ""
                m = k + 1
                while m < len(block) and "**请求体**" not in block[m] \
                        and not block[m].startswith("<summary>"):
                    m += 1
                if m < len(block) and "**请求体**" in block[m]:
                    n = m + 1
                    while n < len(block) and "```json" not in block[n]:
                        n += 1
                    if n < len(block):
                        o = n + 1
                        buf = []
                        while o < len(block) and "```" not in block[o]:
                            buf.append(block[o])
                            o += 1
                        try:
                            req_payload = json.loads("\n".join(buf))
                        except ValueError:
                            req_payload = None
                        m = o
                # 响应体 ``` ... ```
                while m < len(block) and "**响应体**" not in block[m] \
                        and not block[m].startswith("<summary>"):
                    m += 1
                if m < len(block) and "**响应体**" in block[m]:
                    n = m + 1
                    while n < len(block) and "```" not in block[n]:
                        n += 1
                    if n < len(block):
                        o = n + 1
                        buf = []
                        while o < len(block) and "```" not in block[o]:
                            buf.append(block[o])
                            o += 1
                        resp_text = "\n".join(buf)
                        m = o
                if req_payload is not None:
                    requests.append(req_payload)
                    # usage 摘要（花括号配对提取，支持嵌套子对象）
                    usage = extract_usage(resp_text)
                    cm2 = re.search(r'"content"\s*:\s*"((?:[^"\\]|\\.)*)"',
                                    resp_text)
                    content_preview = ""
                    if cm2:
                        content_preview = cm2.group(1)[:120]
                    evidence.append({
                        "request_id": rid,
                        "status": int(status),
                        "elapsed_ms": float(elapsed),
                        "usage": usage,
                        "content_preview": content_preview,
                        "thinking_present": '"thinking"' in resp_text
                        or "reasoning_content" in resp_text,
                    })
                k = m
            k += 1
        stream = any(r.get("stream") for r in requests)
        cases.append({
            "idx": len(cases) + 1,
            "slug": slugify(title),
            "title": title,
            "pipeline": pipeline,
            "conclusion": "PASS" if "通过" in conclusion and "未通过" not in conclusion
            else "FAIL",
            "conclusion_text": conclusion,
            "reason": reason,
            "endpoint": infer_endpoint(title, pipeline),
            "stream": bool(stream),
            "requests": requests,
            "evidence": evidence,
        })
        i = j
    else:
        i += 1

# ---------------------------------------------------------------------
# 报告折叠展示文本程序化还原（用户批准 2026-12-02）
# 源报告「请求体（完整）」实为折叠展示文本（含字面标记「…[省略 N 字
# 符]…」），真实请求为完整序列。规则：报告提供完整请求体的用例原样
# 采用；折叠未提供完整的按可见格式程序化还原（K58/AGDC2-88 填充先
# 例）；idx27（aws YAML 中段非序列，无法精确还原）经用户确认保留折
# 叠展示文本。
_FOLD_RE = re.compile(r"…\[省略 (\d+) 字符\]…")


def _restore_record_series(text: str) -> str:
    """「记录 NNNN：…」序列：可见 0000-0015/0304-0319+省略标记 → 完整
    0000-0319 重生成（所有记录同构，仅编号不同）。"""
    if not _FOLD_RE.search(text):
        return text
    recs = re.findall(r"记录 (\d{4})：", text)
    if len(recs) < 2:
        return text
    unit_m = re.search(r"(记录 \d{4}：[^\n]*)\n", text)
    if not unit_m:
        return text
    unit_fmt = unit_m.group(1)

    def unit(n):
        return re.sub(r"\d{4}", "%04d" % n, unit_fmt, count=1)

    lo = min(int(x) for x in recs)
    hi = max(int(x) for x in recs)
    first = re.search(r"记录 \d{4}：", text)
    last = list(re.finditer(r"记录 \d{4}：[^\n]*\n?", text))[-1]
    head, tail = text[:first.start()], text[last.end():]
    body = "".join(unit(n) + "\n" for n in range(lo, hi + 1))
    return head + body + tail


def _restore_essay(text: str) -> str:
    """【第N段】重复模板（idx9）：可见 1-5/519-521+省略标记 → 1-521
    全量重生成（段落块同构，仅段号不同）。"""
    if not _FOLD_RE.search(text) or "【第" not in text:
        return text
    paras = re.findall(r"【第(\d+)段】", text)
    if not paras:
        return text
    unit_m = re.search(r"(【第\d+段】[^\n]*)\n", text)
    if not unit_m:
        return text
    unit_fmt = unit_m.group(1)

    def unit(n):
        return re.sub(r"【第\d+段】", "【第%d段】" % n, unit_fmt, count=1)

    lo = min(int(x) for x in paras)
    hi = max(int(x) for x in paras)
    first = re.search(r"【第\d+段】", text)
    last = list(re.finditer(r"【第\d+段】[^\n]*\n?", text))[-1]
    head, tail = text[:first.start()], text[last.end():]
    body = "".join(unit(n) + "\n" for n in range(lo, hi + 1))
    return head + body + tail


def _restore_repeat_prefix(text: str) -> str:
    """同号编号重复前缀（idx32 system/idx38 instructions）：按省略字
    符数补齐「缓存协议校验-0123456789；」重复次数。"""
    m = _FOLD_RE.search(text)
    unit = "缓存协议校验-0123456789；"
    if not m or unit not in text:
        return text
    omitted = int(m.group(1))
    head = text[:text.find(unit)]
    target = len(text) - len(m.group(0)) + omitted
    n = max(1, round((target - len(head)) / len(unit)))
    return head + unit * n


def _restore_text(text: str) -> str:
    if "省略" not in text:
        return text
    for fn in (_restore_record_series, _restore_essay,
               _restore_repeat_prefix):
        new = fn(text)
        if new != text:
            return new
    return text


def _restore_in_payload(payload: dict) -> None:
    for msg in payload.get("messages") or []:
        c = msg.get("content")
        if isinstance(c, str):
            msg["content"] = _restore_text(c)
        elif isinstance(c, list):
            for blk in c:
                if isinstance(blk, dict) and isinstance(blk.get("text"), str):
                    blk["text"] = _restore_text(blk["text"])
    for msg in payload.get("input") or []:
        c = msg.get("content")
        if isinstance(c, str):
            msg["content"] = _restore_text(c)
    if isinstance(payload.get("instructions"), str):
        payload["instructions"] = _restore_text(payload["instructions"])
    sysc = payload.get("system")
    if isinstance(sysc, str):
        payload["system"] = _restore_text(sysc)
    elif isinstance(sysc, list):
        for blk in sysc:
            if isinstance(blk, dict) and isinstance(blk.get("text"), str):
                blk["text"] = _restore_text(blk["text"])


def _restore_folded_requests():
    for c in cases:
        if c["idx"] == 27:
            continue  # 用户确认 2026-12-02：YAML 中段非序列，保留折叠文本
        for r in c["requests"]:
            _restore_in_payload(r)


_restore_folded_requests()

# ---------------------------------------------------------------------
# idx26/28 冷写去跨轮热度伪影（用户确认 2026-12-02）：报告原文 10 字
# 符随机前缀替换为占位标签 __COLD_PREFIX__，测试运行时按轮次替换为
# 唯一标签（idx26 写读对共用同标签保证回读命中；原平台即以随机前缀
# 做冷写隔离）。idx35/41 的占位由下方镜像步骤从 idx28 继承。
def _add_cold_prefix_placeholders():
    for c in cases:
        if c["idx"] not in (26, 28):
            continue
        for r in c["requests"]:
            for msg in r.get("messages") or []:
                ctt = msg.get("content")
                if isinstance(ctt, str):
                    msg["content"] = re.sub(
                        r"^[A-Z]{10}(?=Cache TTL 写入验证)",
                        "__COLD_PREFIX__", ctt)


_add_cold_prefix_placeholders()

# ---------------------------------------------------------------------
# idx35/idx41 镜像构造（用户批准 2026-12-02）
# 源报告「Kimi · Messages/Responses 缓存 TTL 写入（流式）」为无逐请求记
# 录评估条目；客户反馈 2026-12-02 的失败签名与 idx28 逐字相同（流式响
# 应头缺失 Msh-Usage-Cache-Write-Tokens-5m/1h）。以 idx28 请求为蓝本镜
# 像到协议原生形态，套用同款双头断言：
# - anthropic：user content 块携带 cache_control ephemeral ttl=5m/1h；
# - responses：prompt_cache_options implicit ttl=5m/1h（同 chat 形态）。
def _mirror_ttl_stream_requests():
    src = next((c for c in cases
                if c["title"] == "protocol_kimi_chat_cache_ttl_stream"), None)
    if not src or not src["requests"]:
        return
    by_title = {c["title"]: c for c in cases}
    for title, ep in (("Kimi · Messages 缓存 TTL 写入（流式）", "anthropic"),
                      ("Kimi · Responses 缓存 TTL 写入（流式）", "responses")):
        c = by_title.get(title)
        if c is None or c["requests"]:
            continue
        mirrored = []
        for p in src["requests"]:
            ttl = (p.get("prompt_cache_options") or {}).get("ttl", "5m")
            text = (p.get("messages") or [{}])[0].get("content") or ""
            # 冷写去热度伪影（用户确认 2026-12-02 方案B）：idx28 的前
            # 缀已由 _add_cold_prefix_placeholders 替换为占位标签
            # __COLD_PREFIX__（此处继承；若为旧数据则兜底再替换一次）
            text = re.sub(r"^[A-Z]{10}(?=Cache TTL 写入验证)",
                          "__COLD_PREFIX__", text)
            if ep == "anthropic":
                mirrored.append({
                    "model": p.get("model"),
                    "max_tokens": p.get("max_tokens", 4096),
                    "stream": True,
                    "messages": [{"role": "user", "content": [
                        {"type": "text", "text": text,
                         "cache_control": {"type": "ephemeral",
                                           "ttl": ttl}}]}],
                })
            else:
                mirrored.append({
                    "model": p.get("model"),
                    "max_output_tokens": 4096,
                    "stream": True,
                    "store": False,
                    "prompt_cache_options": {"mode": "implicit", "ttl": ttl},
                    "input": [{"role": "user", "content": text}],
                })
        c["requests"] = mirrored
        c["stream"] = True


_mirror_ttl_stream_requests()

# idx33/34/39/40 非流式缓存镜像（用户确认 2026-12-21）：原报告这四项
# 仅标记“通过”且明确“无逐请求记录”，不能提取原请求体。沿用同报告
# idx26（5m/1h 非流式写入/回读）与 idx27（合法/非法缓存参数）蓝本，
# 按协议原生字段补齐，覆盖相同测试点而不冒充原文请求。
def _mirror_ttl_nonstream_requests():
    by_idx = {c["idx"]: c for c in cases}
    src_write = by_idx[26]
    src_params = by_idx[27]
    for idx, endpoint in ((33, "anthropic"), (39, "responses")):
        case = by_idx[idx]
        if case["requests"]:
            continue
        mirrored = []
        for payload in src_write["requests"]:
            ttl = payload["prompt_cache_options"]["ttl"]
            text = payload["messages"][0]["content"]
            if endpoint == "anthropic":
                mirrored.append({
                    "model": payload["model"],
                    "max_tokens": payload["max_tokens"],
                    "stream": False,
                    "system": [{"type": "text", "text": text}],
                    "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
                    "cache_control": {"type": "ephemeral", "ttl": ttl},
                })
            else:
                mirrored.append({
                    "model": payload["model"],
                    "max_output_tokens": payload["max_tokens"],
                    "stream": False,
                    "store": False,
                    "prompt_cache_options": {"mode": "implicit", "ttl": ttl},
                    "input": [{"role": "system", "content": text},
                              {"role": "user", "content": "Reply with exactly: OK"}],
                })
        case["requests"] = mirrored
        case["stream"] = False

    for idx, endpoint in ((34, "anthropic"), (40, "responses")):
        case = by_idx[idx]
        if case["requests"]:
            continue
        mirrored = []
        for payload in src_params["requests"]:
            options = payload.get("prompt_cache_options") or {}
            ttl = options.get("ttl", "5m")
            mode = options.get("mode", "implicit")
            text = payload["messages"][0]["content"]
            if endpoint == "anthropic":
                cache_control = {"type": "ephemeral", "ttl": ttl}
                if mode != "implicit":
                    cache_control["type"] = "not-a-mode"
                mirrored.append({
                    "model": payload["model"],
                    "max_tokens": payload.get("max_completion_tokens", 4096),
                    "stream": False,
                    "system": [{"type": "text", "text": text}],
                    "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
                    "cache_control": cache_control,
                })
            else:
                invalid_options = dict(options)
                if mode != "implicit":
                    invalid_options["mode"] = "not-a-mode"
                mirrored.append({
                    "model": payload["model"],
                    "max_output_tokens": payload.get("max_completion_tokens", 4096),
                    "stream": False,
                    "store": False,
                    "prompt_cache_options": invalid_options,
                    "input": [{"role": "system", "content": text},
                              {"role": "user", "content": "Reply with exactly: OK"}],
                })
        case["requests"] = mirrored
        case["stream"] = False


_mirror_ttl_nonstream_requests()

# idx20 视频素材修复（用户确认 2026-12-21）：原报告 Base64 含折叠省略
# 标记，不能用于复测。改用仓库内有效 MP4，重新生成完整 data URI。
def _replace_video_with_fixture():
    fixture = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                           "fixtures", "videos", "people are walking.mp4")
    encoded = base64.b64encode(open(fixture, "rb").read()).decode("ascii")
    case = next(c for c in cases if c["idx"] == 20)
    for message in case["requests"][0]["messages"]:
        content = message.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if isinstance(block, dict) and block.get("type") == "video_url":
                block["video_url"]["url"] = f"data:video/mp4;base64,{encoded}"


_replace_video_with_fixture()

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    json.dump(cases, f, ensure_ascii=False, indent=2)

print(f"提取 {len(cases)} 用例 → {OUT}")
from collections import Counter
print("按流水线:", dict(Counter(c["pipeline"] for c in cases)))
print("按结论:", dict(Counter(c["conclusion"] for c in cases)))
print("无端点请求用例:", [c["slug"] for c in cases if not c["requests"]])
