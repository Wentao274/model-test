"""辰希科技 AGDC2-101（副本edgeai-P0测试异常结果.xlsx）用例提取器。

输入：ones工单/辰希科技/AGDC2-101/副本edgeai-P0测试异常结果.xlsx
输出：tests/data/cxkj_agdc2_101_cases.json（程序化产物——勿手工编辑）

17 行全部提取：id/标题/协议/请求体（model 占位替换为环境注入）/期望/
实测/缺陷说明。
"""
import json
import os

import openpyxl

SRC = (r"D:\Maas\客户项目\客户反馈问题\ones工单\辰希科技\AGDC2-101"
       r"\副本edgeai-P0测试异常结果.xlsx")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "..", "tests", "data", "cxkj_agdc2_101_cases.json")

PROTO_MAP = {"Chat": "chat", "Messages": "anthropic", "Responses": "responses"}

wb = openpyxl.load_workbook(SRC, data_only=True)
ws = wb["不通过明细"]
rows = list(ws.iter_rows(values_only=True))
header = [str(c) if c else "" for c in rows[0]]

cases = []
seq = 0
for cells in rows[1:]:
    if all(c is None for c in cells):
        continue
    rec = dict(zip(header, cells))
    seq += 1
    body_text = str(rec.get("请求体（JSON）") or "").strip()
    try:
        payload = json.loads(body_text)
    except ValueError:
        payload = {"_raw_unparsed": body_text}
    if isinstance(payload, dict):
        payload.pop("model", None)  # model 环境注入
    proto = PROTO_MAP.get(str(rec.get("协议")), "chat")
    cases.append({
        "idx": seq,
        "xid": str(rec.get("检验项编号") or rec.get("序号")),
        "title": str(rec.get("检验项名称") or ""),
        "protocol": proto,
        "path": str(rec.get("请求路径") or ""),
        "payload": payload,
        "expect": str(rec.get("期望结果") or ""),
        "actual": str(rec.get("实测结果") or ""),
        "verdict": str(rec.get("判定") or ""),
        "defect": str(rec.get("缺陷说明") or ""),
    })

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    json.dump(cases, f, ensure_ascii=False, indent=2)
print(f"提取 {len(cases)} 用例 → {OUT}")
for c in cases:
    print(f"  [{c['idx']:02d}] {c['xid']} {c['title'][:40]} ({c['protocol']})")
