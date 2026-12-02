"""北京九章 kimi-k3.1-pro 报告（AGDC2-87）用例提取器。

输入：报告 MD（请求/响应原文）
输出：tests/data/shjb_k31_agdc2_87_cases.json（程序化产物——勿手工编辑）

每用例提取：id/title/pipeline/conclusion/reason/endpoint/requests
（payload 原文+stream）/evidence（各请求 HTTP 状态/usage 摘要/正文预览）。
"""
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

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    json.dump(cases, f, ensure_ascii=False, indent=2)

print(f"提取 {len(cases)} 用例 → {OUT}")
from collections import Counter
print("按流水线:", dict(Counter(c["pipeline"] for c in cases)))
print("按结论:", dict(Counter(c["conclusion"] for c in cases)))
print("无端点请求用例:", [c["slug"] for c in cases if not c["requests"]])
