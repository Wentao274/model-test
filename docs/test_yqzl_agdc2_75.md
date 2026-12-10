# Y. 杭州耘擎智联 kimi-k3 功能测试报告重放

## 概述

杭州耘擎智联工单 AGDC2-75 kimi-k3 功能测试报告 **239 用例重放**套件（`tests/test_yqzl_agdc2_75.py`，marker `yqzl_agdc2_75`）。

数据源（用户指定 2026-11-23）：九章 kimi-k3 测试报告 `九章kimi-k3测试报告_20261119-192419.html`（7.9MB，239 个 case-detail section）——用例定义经程序化提取至 **`tests/data/yqzl_agdc2_75_cases.json`**（id/标题/类别/总判定/场景期望/逐项判定/每请求 payload 与实测状态/kind/流式/auth/curl URL；**提取产物，勿手工编辑**）。

报告构成与总判定分布：

| 维度 | 内容 |
|------|------|
| 类别 | 基础响应（BASIC/PARAM/REASON/AUTH/BUDGET）、JSON 模式、工具选择与 Agent（TOOL/AGENT/STRICT）、长上下文与记忆（MEMORY/CONTEXT/REPEAT/HISTORY）、类型/角色/content 校验（EX-TYPE/EX-ROLE/EX-CONTENT/EX-EFFORT/EX-THINK）、输出边界（EX-OUT/EX-LOGPROBS/EX-STOP/EX-MODEL）、Responses 协议（RESP-\*）、缓存协议矩阵（PROTO-\* 72 条 + CACHE-TRUTH + EX-CACHE + TTL）、视觉与文件（VISION/FILES） |
| 总判定 | PASS 123 / REVIEW 82 / FAIL 33 / SKIP 1 |
| 协议 | chat 175 / responses 35 / messages（Anthropic）28 / compact 1 |
| 请求数 | 单请求为主；多请求组按序全部重放（AGENT-multi 3 轮、CACHE-REPEAT/TTL/缓存组 2 轮） |

## 断言口径（用户确认 2026-11-23）

- **请求**：按报告「实际请求参数」**原样重放**（仅 model 字段运行时替换为部署模型名；超长上下文原文原样保留；采样参数豁免——conftest `RAW_SAMPLING_EXEMPT_FILES` 整模块豁免，不注入采样参数）；
- **断言基准 = 报告「规范要求 / 场景期望」与「逐项判定」清单**（用户口径：报告里有预期先按报告行为断言）：
  - 逐项判定文本经**映射器**转为可执行断言（HTTP 状态/结构字段/流式收束/工具调用/缓存头与命中/needle 读取等约 50 类规则）；
  - **原 REVIEW 的 82 条**按标题、场景期望与规范要求派生明确 PASS/FAIL：可解释 2xx 或结构化 4xx 为兼容通过，5xx/畸形响应/传输错误为失败；缓存一致性与复用证据必须完整，TTL 必须按等待时长命中或过期；缺少必要证据或判定映射时明确 FAIL，不再以观察或空 PASS 兜底；
  - 其他 badge 的**记录式判定项**仍只记录不判；未映射项仅在这些非 REVIEW 用例中降级为观察；
- **skip 规则**（用户口径：没有场景期望的先标记跳过）：
  - 报告 badge=SKIP（VISION-VIDEO——依赖文件上传成功）；
  - 报告无请求信息；
  - 无场景期望且无逐项判定；
  - **不适用项**：FILES-VIDEO（标准 multipart 文件上传，fixture 视频文件未随报告提供）；FILES-VIDEO-EXTENSION 不再跳过，改为使用仓库既有 `fixtures/videos/water.mp4` 向 `{api_prefix}/files` 发送真实 multipart（purpose=video、运行时模型名），fixture 缺失属于 harness FAIL；
- **auth 变体**：AUTH-missing 不带鉴权头、AUTH-invalid 携带无效 token（预期 401）；
- **多请求用例**：按报告请求顺序全部重放（缓存组依赖顺序——先写后读）。

## 原 REVIEW 用例的 PASS/FAIL 派生规则

原报告中的 REVIEW 仅表示历史待复核，不再直接决定本次执行结果。本次重放按标题和期望形成以下可执行判据：

- **兼容性观察项**：合法 2xx 且协议结构完整可解释为 PASS；带明确 `error.message` 或 `code` 的结构化 4xx 也属于允许的兼容结果；5xx、无结构 2xx、错误内嵌、SSE 未完整结束或无错误详情的 4xx 均为 FAIL；
- **并行工具调用**：按 id/index 去重逻辑调用，`parallel_tool_calls=False` 单轮至多一个逻辑调用；`True` 至少两个不同 `lookup` 逻辑调用且参数分别查询 A/B，不再误用 False 限制或把重复分片计为并行调用；
- **指定函数 + 旧 thinking 形态**：结构化 4xx 可兼容拒绝，接受 2xx 时必须实际调用指定 `lookup`；
- **缓存响应头/正文一致性**：分别读取 5m、1h 精确响应头及协议对应的正文写入量，要求 `header_5m + header_1h == body_write`；缺失、非数值、负数或不相等均 FAIL；
- **缓存复用证据**：两次响应均成功且第二次 `cached/read tokens > 0`，不要求第二次大于第一次（允许首次已命中历史缓存）；只证明服务端自报的同前缀复用，不宣称独立账单或后端真实性；
- **TTL**：从场景期望提取实际等待时长（保留 300.1s），按 TTL 判断命中或过期；等待/TTL 参数未知、cached/read 计数缺失均 FAIL，绝不把缺失误判为 0 或过期；
- **判定覆盖保护**：原 REVIEW 用例若仍返回未映射观察结果，按 mapper/oracle FAIL 处理，禁止空 PASS。

## TTL 缓存边界探针组（TTL-001~007，slow_ttl 慢速标记）

TTL-001~007 为报告的 5m/1h 缓存 TTL 边界探针（报告场景期望：两次同前缀请求、期间静默等待 180/300.1/300/301/360/600/600s，首次 `cache_write_tokens=None`、二次 `cached_tokens=1728`）。报告自身对该组口径为「只记录行为，不因边界时序直接判通过或失败」（REVIEW 待复核）。

本套件将该组独立为 `test_ttl_boundary[TTL-00X]` 专用参数化方法。**判定口径**：初版（2026-11-23 方案 A）复刻报告行为（二次命中即 PASS）；复测 20261124 复现「5m TTL 在 360s 等待后仍命中 1728」后，按用户确认（2026-11-24 方案 B）改为**严格 TTL 语义**：

- **执行**：请求 1（缓存写入）→ `time.sleep(报告等待时长)` → 请求 2（同前缀）；
- **公共断言**：首次请求 HTTP 200（写入前提）、二次请求 HTTP 200；
- **分组判定**（TTL 取自请求 1 `prompt_cache_options.ttl`：5m=300s、1h=3600s）：
  - **过期探针组**（等待 ≥ TTL → 缓存应已过期，断言二次 `cached_tokens == 0`）：TTL-002（5m/300.1s，仅超边界 0.1s——用户确认严格断言）、TTL-003（5m/360s）、TTL-004（5m/600s）——仍命中即 FAIL「**TTL 未生效：缓存未按设置过期**」（原报告与复测 20261124 均实测超 TTL 等待后命中 1728——复现九章报告「待复核」现象；缺陷或 TTL 档位口径差异需人工复核）；
  - **命中控制组**（等待 < TTL → 缓存应存活，断言二次 `cached_tokens > 0`）：TTL-001（5m/180s）、TTL-005/006（1h/300s/301s）、TTL-007（1h/600s）——未命中即 FAIL「缓存未生效或提前过期」（属缺陷需人工复核）；
- **观察**：首次 `cache_write_tokens`/`cached_tokens`、二次 `cached_tokens` 数值（记录式，与报告 1728 对照）；
- **慢速标记**：`@pytest.mark.slow_ttl`——7 条等待合计约 **44 分钟**，默认随套件执行，可用 `-m "yqzl_agdc2_75 and not slow_ttl"` 快速排除（232 条）。

## 运行方式

```bash
# 运行整套 Y 套件（239 用例，含 2 条 skip + 7 条 slow_ttl 约 44 分钟）
pytest -m yqzl_agdc2_75 -v

# 快速跑（排除 slow_ttl 慢速边界探针，232 条）
pytest -m "yqzl_agdc2_75 and not slow_ttl" -v

# 运行单用例（参数化节点名=报告用例 id）
pytest "tests/test_yqzl_agdc2_75.py::TestYqzlAGDC2_75::test_case[BASIC-JSON]" -v
pytest "tests/test_yqzl_agdc2_75.py::TestYqzlAGDC2_75::test_case[CONTEXT-256-lines]" -v
pytest "tests/test_yqzl_agdc2_75.py::TestYqzlAGDC2_75::test_ttl_boundary[TTL-001]" -v

# Jenkins：勾选 MARKER_YQZL_AGDC2_75 跑整套
#（Y 用例不进 SPECIFIC_TEST 用例选择参数——同 Z/S 套件口径）
```

不进 smoke 集；无 P0/P1/P2 标记（客户报告重放套件）。**默认收集不含 Y 用例**（conftest 收集排除与 Jenkinsfile `MARKER_ALL` 排除双层口径）：裸 `pytest` / `pytest -m p0` 等不会执行 Y 用例；仅 `pytest -m yqzl_agdc2_75`、显式指定文件/节点、Jenkins 勾选 `MARKER_YQZL_AGDC2_75` 执行。

## 测试报告

Y 套件运行自动生成专用报告（同 L/Z/S 套件接线模式）：

- **请求录制**（`_yqzl_send` 内 `_YQZL_RECORDER`）：每请求一条内存记录——所属用例（栈回溯 + case_id）、URL/协议 kind（chat/responses/messages/compact）/请求头（鉴权打码）/请求体/状态码/耗时/响应头/响应体全文（SSE 为事件行 join）/发送异常；**观察项**（`_YQZL_OBS`）：记录式判定项与未映射判定项；
- **会话末导出与生成**（conftest `pytest_terminal_summary` 接线，无 yqzl 节点时零导入零输出）：
  - 录制记录+观察写 `yqzl_records.json`（allure-results 同级，`{"records": [...], "obs": {...}}`，可离线重生成）；
  - **纯 yqzl 运行**：顶替通用 Markdown 汇总与 `test_reports/` 报告，仅生成 Y 套件 HTML + 汇总 MD（输出至 `--summary-report-dir`）；
  - **混合运行**：通用报告照旧，Y 套件 HTML/MD 额外生成（lexin/zjxm/sksn 行为不变）；
- **HTML 报告**（`base/yqzl_html_report.py`）：任务概要 / 测试结果统计（含**报告类别分组统计**与报告总判定对照徽章）/ 用例结果总览（全部 239 用例 + 场景期望列 + 每请求子行，HTTP 状态中性徽章）/ 用例明细（左侧报告期望与逐项判定（含报告原判定 ✅/❌/➖）、右侧实测观察 + 请求/响应折叠，报文全量不截断）；
- **汇总 MD**：章节名与通用报告一致（`## 统计汇总` / `## 分类统计`（按报告类别）/ `## 测试结论` / `## 跳过用例说明`）+ **能力观察清单**（记录式/未映射判定项逐用例列出）；
- **Jenkins**：HTML 报告随 `*.html` 拉取到 `reports/<构建号>/`，检测到即追加为邮件附件——复用 L/Z/S 套件通用链路，无需额外接线；
- **CLI 离线重生成**：`python -m base.yqzl_html_report --alluredir <目录> [--records <json>] [--out-dir <目录>] --model <模型名> --base-url <接入点>`。

## 注意事项

- 套件不计入 README/checkpoints 的「9 大类 × N 测试点」口径（同 L/Z/S 套件口径，Y 单列）；
- 用例定义为**报告提取产物**（`tests/data/yqzl_agdc2_75_cases.json`）——报告更新时重新运行提取脚本覆盖，勿手工编辑；
- 报告 FAIL 总判定的 33 条（如 CONTEXT-256-lines 位置读取）按场景期望断言——重放环境若已修复则 PASS（修复验证），未修复则 FAIL（缺陷复现），两种结果均为有效信号；
- 原 REVIEW 总判定的 82 条已全部按标题与规范派生为严格 PASS/FAIL（详见上节）；报告中的 REVIEW 只保留为历史追溯信息，本次执行不再以观察或空 PASS 兜底，必要证据缺失或映射遗漏均判 FAIL；
- 缓存协议矩阵（PROTO-\*）的命中类断言（cached_tokens>0）依赖同前缀缓存生效——首跑可能因缓存未建立而不命中，属环境时序因素，重跑通常恢复；
- TTL 边界探针组（TTL-001~007）为 slow_ttl 慢速用例（详见上节），Jenkins 全量跑含约 44 分钟等待；
- 流式用例的结构断言（响应标识/模型标识/对象类型）兼容流式形态——标识取自首条 SSE 事件顶层（非流式取 JSON 顶层）；
- CONTEXT-8192-lines 为超长上下文用例（payload 约 60KB），单次请求耗时长——整套运行时间主要消耗在长上下文组；
- 用例 nodeid 为参数化形式 `test_case[<报告用例ID>]`，Jenkins SPECIFIC_TEST 暂不支持该套件（同 Z/S 口径）。
