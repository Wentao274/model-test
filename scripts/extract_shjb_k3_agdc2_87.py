"""北京九章 kimi-k3 报告（AGDC2-87，092645）用例提取器 → k3 cases JSON。"""
import json
import os
import re

REPORT = (r"D:\Maas\客户项目\客户反馈问题\ones工单\数据宝\AGDC2-87\北京九章kimi-k3"
          r"文本-kimi-k3-20261125-092645.md")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests", "data", "shjb_k3_agdc2_87_cases.json")

lines = open(REPORT, encoding="utf-8", errors="replace").read().split("\n")


def slugify(title: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", title.lower())
    s = re.sub(r"_+", "_", s).strip("_")
    return s[:48].strip("_")


def infer_endpoint(title: str) -> str:
    low = title.lower()
    if "responses" in low:
        return "responses"
    if "messages" in low:
        return "anthropic"
    return "chat"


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
        requests = []
        evidence = []
        k = 0
        while k < len(block):
            sm = re.search(
                r"<summary>请求 ID：(\d+)｜HTTP (\d+)｜([^｜]+)｜耗时 ([\d.]+) 毫秒</summary>",
                block[k])
            if sm:
                rid, status, _, elapsed = sm.groups()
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
                    usage = None
                    um = re.search(r'"usage"\s*:\s*(\{.*?\})\s*[,}]',
                                   resp_text, re.S)
                    if um:
                        try:
                            usage = json.loads(um.group(1))
                        except ValueError:
                            usage = None
                    cm2 = re.search(r'"content"\s*:\s*"((?:[^"\\]|\\.)*)"',
                                    resp_text)
                    evidence.append({
                        "request_id": rid,
                        "status": int(status),
                        "elapsed_ms": float(elapsed),
                        "usage": usage,
                        "content_preview": cm2.group(1)[:120] if cm2 else "",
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
            "conclusion": "PASS" if "通过" in conclusion
            and "未通过" not in conclusion else "FAIL",
            "conclusion_text": conclusion,
            "reason": reason,
            "endpoint": infer_endpoint(title),
            "stream": bool(stream),
            "requests": requests,
            "evidence": evidence,
        })
        i = j
    else:
        i += 1

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    json.dump(cases, f, ensure_ascii=False, indent=2)

from collections import Counter
print(f"提取 {len(cases)} 用例 → {OUT}")
print("按流水线:", dict(Counter(c["pipeline"] for c in cases)))
print("按结论:", dict(Counter(c["conclusion"] for c in cases)))
no_req = [(c["idx"], c["title"]) for c in cases if not c["requests"]]
print("无请求用例:", no_req)
print("FAIL 用例:")
for c in cases:
    if c["conclusion"] == "FAIL":
        print(f"  [{c['idx']:02d}] {c['title']} | 原因: {c['reason'][:120]}")
