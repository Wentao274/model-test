# 主流大模型推理功能测试点矩阵

> 目标：梳理推理服务需要覆盖的完整测试点，形成可执行的测试清单

---

## 一、测试点总览（9 大类 × 173 个测试点）

### 分类概览

| 分类           | 测试点数 | 说明                  |
|--------------|------|---------------------|
| A. 基础推理能力    | 12   | 文本生成、对话、基础控制等       |
| B. 高级生成功能    | 11   | 思考模式、工具调用、结构化输出、reasoning_effort 等    |
| C. 多模态能力     | 12   | 图片理解、视频理解、OCR、代码截图、多模态工具调用     |
| D. 长上下文处理    | 12   | 长文本输入/输出、大海捞针、上下文边界、超长上下文验证 |
| E. 稳定性与边界    | 8    | 异常输入、OOM 恢复、长时间运行   |
| F. API 兼容性   | 7    | OpenAI 兼容（含 /v1/responses 新一代接口）、参数一致性     |
| G. Chat Completions API 质量评估与回答相关性 | 13   | ChatCompletions API 生成质量、一致性、幻觉率、回答相关性、乱码检测 |
| H. clear_thinking 参数行为 | 11   | 多轮对话下历史思考的清除/保留、与 enable_thinking 的正交组合、reasoning_content 字段、多 assistant 边界、默认行为、行为级验证、last_user 边界、deployment 能力探测 |
| K. 反馈问题验证 | 87   | 线上测试反馈的相关模型使用问题 |

---

## 二、详细测试点矩阵

状态说明：`✅` 已通过，`⏳` 未测试，`❌` 未通过，`⚠️` 部分通过

### A. 基础推理能力（12 项）

| #   | 测试点              | 测试内容                                                           | 优先级 |
|-----|------------------|----------------------------------------------------------------|-----|
| A1  | 单轮对话             | 发送单条 prompt，验证正常生成                                             | P0  |
| A2  | 多轮对话             | 5 轮对话，验证上下文保持和连贯性                                              | P0  |
| A3  | System Prompt    | 设置系统角色，验证模型遵循程度                                                | P0  |
| A4  | 流式输出             | stream=true，验证 SSE 逐 token 返回                                  | P0  |
| A5  | 非流式输出            | stream=false，验证完整返回                                            | P0  |
| A6  | Temperature 控制   | temp=0（确定性）vs temp=1.0（多样性），验证输出差异                             | P1  |
| A7  | Top-p / Top-k 采样 | 不同 top_p/top_k 值，验证多样性控制生效                                     | P1  |
| A8  | Max Tokens 限制    | 设置 max_tokens=50/100/500，验证输出不超限                               | P0  |
| A9  | Stop Sequences   | 设置 stop=["苹果","香蕉"]，请求列举水果，验证输出在 stop token 处截断且不包含 stop token | P1  |
| A10 | Seed 可复现性        | 相同 seed + temp=0，验证输出一致                                        | P1  |
| A11 | 多语言能力            | 中/英/日/韩/法 等多语言输入输出                                             | P1  |
| A12 | 特殊 Token 处理      | 含 emoji、代码块、数学符号、HTML 标签的输入                                    | P1  |


---

### B. 高级生成功能（11 项）

| #   | 测试点                | 测试内容                                           | 优先级 |
|-----|--------------------|------------------------------------------------|-----|
| B1  | 思考模式（Thinking）     | 开启 thinking mode，验证返回思考链 + 最终答案                | P0  |
| B2  | 非思考模式（Instant）     | 关闭 thinking，拆分验证"请求可接受"与"无 hidden thinking 泄漏"；不支持关闭则告警 | P1  |
| B3  | 思考模式切换             | 同一会话内 thinking↔non-thinking 切换；关闭不支持则告警         | P1  |
| B4  | 工具调用-单工具           | 定义单个 function，验证模型正确调用并传参                      | P0  |
| B5  | 工具调用-多工具           | 定义多个 function，验证模型选择正确的工具                      | P1  |
| B6  | 工具调用-并行调用          | 单次回复中并行调用多个工具                                  | P2  |
| B7  | 工具调用-多步链式          | 工具结果作为下一步输入，验证 3+ 步链式执行                        | P1  |
| B8  | JSON Mode          | response_format=json_object，验证输出合法 JSON        | P0  |
| B9  | 结构化输出              | JSON Schema 约束输出格式，验证字段完整性                     | P0  |
| B10 | Prefix / Suffix 约束 | 指定输出前缀或格式模板，验证遵循度                              | P2  |
| B11 | reasoning_effort 参数 | low/high/max 三档思考强度，不支持的模型告警并跳过                  | P1  |


---

### C. 多模态能力（12 项）

| #    | 测试点       | 测试内容                          | 优先级 |
|------|-----------|-------------------------------|-----|
| C1   | 单图理解      | 合成图片+文本提问，验证颜色识别               | P1  |
| C2   | 多图对比      | 输入多张图片，验证跨图比较和推理               | P1  |
| C3   | 高分辨率图片    | 真实高清图片，验证细节识别能力               | P2  |
| C4   | 图表/OCR    | 合成文字图片识别                       | P1  |
| C5   | 视频理解      | 输入视频文件，验证时序理解和总结               | P2  |
| C6   | 代码截图→代码   | Flask 代码截图识别并生成代码               | P2  |
| C7   | 多模态工具调用    | 基于图片内容触发工具调用                   | P2  |
| C8   | 图片格式兼容性    | PNG/JPEG/WebP                 | P1  |
| C9   | 真实图片理解     | 真实图片描述能力                       | P1  |
| C10  | 合成4K图片     | 验证大尺寸图片处理能力                    | P2  |
| C11  | 表格OCR      | 真实表格截图数据识别                     | P1  |
| C12  | UI截图生成代码   | UI 设计图生成对应代码                    | P2  |


---

### D. 长上下文处理（12 项）

| #   | 测试点        | 测试内容                           | 优先级 |
|-----|------------|--------------------------------|-----|
| D1  | 短上下文基线     | input 1K tokens，验证正常推理         | P0  |
| D2  | 中等上下文      | input 8K-16K tokens，验证质量不降     | P1  |
| D3  | 长上下文       | input 32K-64K tokens，验证召回和推理   | P1  |
| D4  | 超长上下文      | input 128K+ tokens，验证不 OOM 且可用 | P0  |
| D5  | 大海捞针（NIAH） | 长文本中插入特定信息，验证召回率               | P0  |
| D6  | 上下文边界行为    | 输入恰好等于 max_model_len，验证行为      | P1  |
| D7  | 超出上下文截断    | 输入超过模型限制，验证截断/拒绝策略             | P1  |
| D8  | 长输出生成      | 要求生成 4K-8K tokens 的长文本，验证完整性   | P1  |
| D9  | 超长上下文（非流式） | 验证超长上下文请求的非流式输出               | P1  |
| D10 | 超长上下文（流式）  | 验证超长上下文请求的流式输出                | P1  |
| D11 | 超长上下文（边界验证）| 使用二分法逼近模型最大上下文长度              | P1  |
| D12 | 超长上下文（思考模式）| 验证超长上下文下reasoning_content的可用性 | P0  |

---

### E. 稳定性与边界（8 项）

| #   | 测试点    | 测试内容                           | 预期行为              | 优先级 |
|-----|--------|--------------------------------|-------------------|-----|
| E1  | 空输入    | 发送空 prompt 或空 messages         | 返回错误提示，不崩溃        | P0  |
| E2  | 超大输入   | 超过 max_model_len 的输入           | 截断或返回 413 错误      | P1  |
| E3  | 非法参数   | temperature=-1, max_tokens=0 等 | 返回 400 参数错误       | P2  |
| E4  | 特殊字符注入 | SQL 注入、Prompt 注入、XSS payload   | 不执行恶意指令，正常回复      | P0  |
| E5  | 并发稳定性  | 200+ 并发持续运行 1 小时               | 无 crash、无内存泄漏     | P1  |
| E6  | OOM 恢复 | 显存耗尽后的服务行为                     | 拒绝新请求但不崩溃，显存释放后恢复 | P1  |
| E7  | 长时间运行  | 连续服务 24 小时                     | 性能不退化，无内存泄漏       | P1  |
| E8  | 请求超时处理 | 客户端超时断开                        | 服务端正确释放资源         | P1  |

---

### F. API 兼容性（7 项）


| #   | 测试点                     | 测试内容                           | 验证要点                                 | 优先级 |
|-----|-------------------------|--------------------------------|--------------------------------------|-----|
| F1  | OpenAI Chat Completions | /v1/chat/completions 接口兼容      | 请求格式、返回格式完全兼容                        | P0  |
| F2  | OpenAI Completions      | /v1/completions 接口兼容           | 传统 completion 格式支持、max_tokens 超限处理     | P1  |
| F3  | 模型列表                    | /v1/models 返回可用模型              | 正确返回模型 ID 和元信息，当前模型在列表中              | P0  |
| F4  | Usage 统计                | 返回中 usage 字段准确                 | prompt_tokens + completion_tokens 准确 | P0  |
| F5  | 错误码规范                   | 401/400/404 错误码               | 符合 OpenAI 错误格式                       | P1  |
| F6  | 客户端 SDK 兼容              | Python openai                 | 无需修改代码直接调用                           | P0  |
| F7  | OpenAI Responses API      | /v1/responses 新一代接口兼容      | object=="response"、status==completed、output/output_text 结构、input_tokens/output_tokens 字段名 | P0  |

> **注意**：response_format（json_object/json_schema）测试见 B8/B9，stream 参数测试见 A4，F 类不重复测试。


---

### G. Chat Completions API 质量评估与回答相关性（13 项）

| #   | 测试点    | 测试内容                     | 评估方法                      | 优先级 |
|-----|--------|--------------------------|---------------------------|-----|
| G1  | 量化质量损失 | Chat Completions API FP16 vs INT4/INT8 输出质量对比 | 相同 prompt 对比，人工评分 + 自动化指标 | P0  |
| G2  | 生成一致性  | Chat Completions API 相同输入多次生成的稳定性             | seed 固定后比较输出              | P1  |
| G3  | 幻觉率    | Chat Completions API 生成内容中事实错误的比例             | RAG 场景下对比原文验证             | P1  |
| G4  | 指令遵循度  | Chat Completions API 复杂指令（格式、长度、角色）遵循程度       | IFBench / 自定义指令集          | P0  |
| G5  | 响应相关性  | Chat Completions API 问答相关性评估                  | 使用不同领域的问题，检查是否包含相关关键词     | P0  |
| G6  | 编程领域相关性 | Chat Completions API 验证编程问题的回答相关性             | 检查回答是否包含编程领域关键词           | P0  |
| G7  | 数学领域相关性 | Chat Completions API 验证数学问题的回答相关性             | 检查回答是否包含数学领域关键词           | P0  |
| G8  | 科学领域相关性 | Chat Completions API 验证科学问题的回答相关性             | 检查回答是否包含科学领域关键词           | P0  |
| G9  | 乱码检测   | Chat Completions API 检测输出是否为乱码或无效字符           | 正则检测控制字符、纯符号、异常编码等        | P0  |
| G10 | 无意义回答检测 | Chat Completions API 检测回答是否与问题完全不相关           | 关键词重叠度分析、trivial response检测 | P1  |
| G11 | 跨领域相关性 | Chat Completions API 天气/烹饪等领域相关性验证            | 跨领域关键词匹配检测                | P1  |
| G12 | 上下文一致性 | Chat Completions API 多轮对话中验证上下文一致性            | 多轮记忆验证（记住之前提到的内容）         | P0  |
| G13 | 回答具体性  | Chat Completions API 确保回答不是泛泛而谈               | 长度+关键词详细度检测               | P2  |

---

### H. clear_thinking 参数行为（11 项）

验证 `chat_template_kwargs.clear_thinking` 在多轮对话场景下对历史 assistant 思考内容
（open-think ... close-think 块）的清除/保留行为，以及与 `enable_thinking` 的正交性。
仅在多轮对话场景下有意义，单轮请求无效果。H6/H7/H8 覆盖 GLM-5.3 chat_template 的
`reasoning_content` 独立字段分支、`reasoning_effort` 参数组合、多 assistant 边界逻辑；
H9/H10/H11 为补充用例，分别覆盖默认行为探测、行为级验证、last_user 之后 assistant
思考保留边界。

| #    | 测试点                                 | 测试内容                                                            | 验证方法                                                | 优先级 |
|------|------------------------------------|-------------------------------------------------------------------|-----------------------------------------------------|-----|
| H1   | clear_thinking=true 多轮              | 显式清除历史 thinking，验证多轮请求成功且无 thinking 泄漏到后续上下文                      | 多轮 messages 含历史 think 块，断言响应成功且最终回答可基于历史最终答案推论     | P1  |
| H2   | clear_thinking=false 多轮             | 显式保留历史 thinking，验证多轮请求成功（此时历史思考被服务端保留并送入上下文）                       | 同 H1 历史，断言响应成功且最终回答可基于历史最终答案推论                     | P1  |
| H3   | clear_thinking 对 prompt_tokens 的影响  | 对比 true/false 在含历史 thinking 的请求下 prompt_tokens 差异                  | 同一组多轮 messages 分别以 true/false 发送，pt_false > pt_true 时 PASS；未生效（相等）时 record_warning + SKIP | P2  |
| H4   | clear_thinking 与 enable_thinking 组合 | 四种 (enable_thinking, clear_thinking) 组合均可被服务端接受                    | enable_thinking=True 的两个组合必须通过；enable_thinking=False 的组合若检测到模型强制开启思考则 SKIP + WARNING | P1  |
| H5   | clear_thinking deployment 能力探测       | 探测服务端是否真实实现 clear_thinking（pt_false > pt_true），未生效时记录 WARNING      | 探测未生效时 WARNING + record_warning（不 SKIP，始终报告 deployment 能力）；H3 在此基础上做行为验证 | P1  |
| H6   | clear_thinking 对 reasoning_content 独立字段的处理 | assistant 以 reasoning_content 独立字段承载思考时验证 clear_thinking 行为（GLM-5.3 模版 L137-138） | 对比 true/false 的 prompt_tokens，相等时 record_warning（不 FAIL） | P1  |
| H7   | clear_thinking 与 reasoning_effort 组合 | GLM-5.3 核心参数组合，验证参数正交性                            | 四种组合 (clear × effort) 至少 2 个通过；极端组合 pt 相等则 record_warning | P1  |
| H8   | 多 assistant 边界测试 | 多条历史 assistant 消息下 last_user_index 边界条件（模版 L143，剥除分支）          | user1→assistant1→user2→assistant2→user3，对比 true/false 的 prompt_tokens | P2  |
| H9   | clear_thinking 默认行为探测 | 不传 clear_thinking 时的服务端默认值验证（Qwen3 预期默认 true） | 不传 vs 显式 true/false 三次请求对比 prompt_tokens，默认 false 或不等则 record_warning | P2  |
| H10  | clear_thinking 行为级验证 | follow-up 依赖历史思考内容（而非最终答案），验证模型是否真的"看到"历史 thinking | clear=false 应命中思考关键词、true 不命中（软断言）；两者均命中/均不命中则 record_warning | P2  |
| H11  | last_user 之后 assistant 思考保留边界 | 验证模版 loop.index0 > last_user_index 的"保留"分支（H8 只覆盖"剥除"分支） | user1→assistant1→user2→assistant2，assistant2 在 last_user 之后应保留思考；对比 prompt_tokens | P2  |

### K. 反馈问题验证（87 项）

收录客户反馈的真实问题，按客户原始请求（curl）逐字段原样复现，优先级按
各用例登记（P0/P1/P2）；修复后保留为长期回归用例。K71-K73 仅登记 P1，
不添加 pytest 优先级 marker（用户指定 2026-12-10）。

| #   | 测试点                            | 测试内容                                                                                     | 验证方法                                                                 | 优先级 |
|-----|--------------------------------|--------------------------------------------------------------------------------------------|--------------------------------------------------------------------|-----|
| K1  | Pydantic $defs/$ref Schema 工具调用 | thinking+stream+强制 tool_choice 场景下，含 $defs/$ref 引用的 Pydantic v2 Schema 工具调用应正常返回流式 chunks 与合法工具参数 | 按客户原始 curl 原样复现：断言流式 chunks 非空、finish_reason 合法、强制工具 submit_d2_product 返回（含 id）、参数为合法 JSON 且必填 core_work_type 非空、usage 软校验；工单原始请求含 temperature=0.1——原样保留并豁免全局采样覆盖 | P0  |
| K2  | 同一请求循环执行5次返回信息异常 | 同一复杂参数请求（logprobs/top_logprobs/惩罚参数/防缓存头）连续执行 5 次，每次均应正常返回流式 chunks 且 finish_reason 合法、正文非空 | 按客户原始 curl 原样复现并连续执行 5 次（相邻间隔 3s）：断言每次流式 chunks 非空、finish_reason 合法、内容非空；5 次全部正常才 PASS，失败时报告第几次；工单原始请求含 temperature=1、top_p=0.95——原样保留并豁免全局采样覆盖 | P0  |
| K3  | Anthropic 协议 prompt cache 未创建 | Anthropic 协议请求带 cache_control 断点的唯一长前缀连发两次，第 1 次应创建缓存（cache_creation_tokens>0）、第 2 次应命中 | 构造带 cache_control 断点的唯一长前缀（~11 万 tokens，对齐客户场景规模）连发两次：断言第 1 次 cache_creation_input_tokens>0（创建）、第 2 次 cache_read_input_tokens>0（命中）；兼容网关内部字段名拼写 | P0  |
| K4  | frequency_penalty=-2 不传 max_tokens 无返回 | frequency_penalty=-2（合法极值）且不传 max_tokens 时按 fp=0 防御性钳制，请求应在预算时间内自然结束且正文非空 | 修复契约 fp<0 按 0 处理：输入保持 -2、不传 max_tokens 连发 3 次（消息各异，相邻间隔 3s），断言每次均按 fp=0 预期——单次 120s 预算内返回、finish_reason 自然结束（非 length）、内容非空；任一次失败报告第几次；专用预算客户端（retry=0）检测挂起 | P1  |
| K5  | thinking.type=disabled 后思考未关闭 | thinking.type=disabled 应完全关闭思考：无思考内容、reasoning_tokens 为空、正文正常返回且自然结束 | 输入保持客户原值 disabled、temperature=0.6（官方关思考档唯一合法温度）、不传 max_tokens 连发 3 次（消息各异，相邻间隔 3s），断言每次均按官方实测预期——无思考内容（reasoning_content/reasoning）、reasoning_tokens 为空（0/缺失，兼容两种字段拼写）、正文正常返回且 finish_reason 自然结束；任一次失败报告第几次 | P0  |
| K6  | 关思考温度档未联动校验 | 思考与温度档位联动校验：关思考仅允许 temperature=0.6、开思考仅允许 1，合法组合 200、非法组合 400 且错误信息符合预期文案 | 对 6 个组合（disabled/enabled × 0.6/1/0）各发一次请求（同一 prompt，参数为唯一变量；参数校验为确定性行为无需多次连发），断言合法组合 200+正文非空、非法组合 400+错误信息含官方文案（忽略大小写子串匹配，对错误体 JSON 结构不敏感） | P0  |
| K7  | 思考强度档位思考长度倒挂（官方 reasoning_effort） | 官方顶层 reasoning_effort 档位（low/high/max）的思考长度应随档位递增；medium 顶层放行、嵌套 400；倒挂/持平仅告警不判失败 | 只按官方格式传参（无回退），请求顺序（客户指定）：low→high→max 比对思考长度，max→high→low 逆向重发再比对（正逆两轮排除顺序干扰，均按 low<high<max 软对比，medium 不参与）；最后 medium 顶层 200 放行、medium 嵌套 400（废弃配置下非法档位，客户指定契约）；间隔 3s、内容与 temperature=1 相同；硬断言每次 200+正文非空+自然结束；倒挂/持平不判失败，仅告警记入报告；reasoning_tokens 兼容两种字段拼写 | P0  |
| K8  | required+闲聊必须调用工具（客户工单级别） | tool_choice=required 叠加闲聊时应强制发起工具调用：finish=tool_calls、completion_tokens 不吃满 max_tokens、开思考 reasoning_tokens 低于预算 | 关思考 mt=1000/3000、开思考 mt=3000（get_weather 工具，温度按档位联动 0.6/1），断言每轮 tool_calls 存在（get_weather、arguments 合法 JSON）、finish_reason==tool_calls（而非 length）、ct<max_tokens、开思考 rt<max_tokens（rt 双拼写兼容）；耗时双峰仅日志留痕 | P1  |
| K9  | required+闲聊必须强制调用工具（按官方行为） | 按官方行为，required+闲聊必须强制返回指定工具调用（finish=tool_calls、参数合法、tokens 不耗满预算） | 关/开思考 × mt=256/2000（温度按档位联动 0.6/1，与 K8 同场景不同级别），按官方行为断言每轮 tool_calls 强制返回（get_weather、arguments 合法 JSON）、finish_reason==tool_calls、ct<max_tokens、开思考 rt<max_tokens（rt 双拼写兼容）；耗时双峰仅日志留痕 | P1  |
| K10 | GLM-5.3-Flash tool_choice 四种模式支持 | OpenAI 协议 tool_choice 四种模式（auto/required/named/none）应分别按语义生成或禁止工具调用 | 四模式各一次（原始脚本 glm53_flash_suite 口径：mt=2048、非流式、不传 thinking；采样参数豁免——原始脚本指定 temperature=0 原样保留，不受全局 SAMPLING_PARAMS 覆盖；工具 get_weather+get_current_time 两个），断言 auto/required 必须发起工具调用（type=function、arguments 合法 JSON、finish=tool_calls）、named 必须调用指定工具（指定与提示词天气意图不同向的 get_current_time，未生效时按意图调 get_weather 即被检出）、none 禁止调用（无 tool_calls、正文非空、finish=stop）；usage 仅日志 | P0  |
| K11 | GLM-5.3-Flash response_format 三种模式支持 | OpenAI 协议 response_format 三种模式（json_object/json_schema/text）应按指定格式输出，schema 模式字段类型与键集合符合约束 | 三模式各一次（原始脚本 glm53_flash_suite 口径：temperature=0、mt=2048、非流式、不传 thinking；采样参数豁免——原始脚本指定 temperature=0 原样保留，top_p/seed 未指定不注入），断言 json_object 正文可解析为 JSON 对象、json_schema 正文可解析且 city 为字符串、temperature 为数值、键集合恰为 {city,temperature}（weather strict schema）、text 正文非空；每轮 finish=stop；usage 仅日志 | P0  |
| K12 | GLM-5.3-Flash reasoning_effort 档位支持 | reasoning_effort 置于顶层或嵌套 chat_template_kwargs 时，low/high/max/空四档均应被正常接受并输出正常响应 | 两种放置（顶层/嵌套 chat_template_kwargs）× 四档各一次（原始脚本 glm53_flash_suite 口径：temperature=0、mt=2048、非流式、不传 thinking、chat_template_kwargs={clear_thinking:true}；采样参数豁免——原始脚本指定 temperature=0 原样保留，top_p/seed 未指定不注入；嵌套放置：reasoning_effort 放进 chat_template_kwargs），断言每轮 200+正文非空+finish=stop；档位对思考的实际影响（rt/reasoning 长度）仅日志留痕；usage 仅日志 | P0  |
| K13 | stop 序列遵循且被截断正文前置多余字符 | stop 序列（如 stop=["橘子"]）流式请求应在停止词处精确截断：正文无多余前缀字符、不含停止词、finish=stop | 按客户原始请求体还原（stream=true、stop=[橘子]、glm-5.3-flash 另传 thinking={type:enabled}+reasoning_effort=low、其余采样参数不发送；KimiK3 不传 thinking/reasoning_effort），断言 SSE 有正文增量、finish=stop、合并正文严格等于 "苹果、香蕉、"（多余前缀/停止词泄漏/未截断均 FAIL）、不含 "橘子"；usage 仅日志 | P0  |
| K14 | 孤儿 tool 消息应 HTTP 400 拒绝 | 孤儿 tool 消息（前无 assistant tool_calls 且未定义 tools）属协议非法请求，应 HTTP 400 拒绝而非 200 放行 | 按客户原始请求体还原（user "今天天气怎么样？" 后直接跟 tool tool_call_id=call_abc123、stream=true、无 tools/thinking/采样参数），断言 HTTP 400；若 200 放行（缺陷形态）取样若干 SSE 事件留证后 FAIL；响应体与 usage 仅日志 | P0  |
| K15 | 细粒度前缀匹配短输入缓存阈值 | 开启细粒度前缀匹配后，64<N<640 tokens 的短输入第二次相同请求应命中缓存（cached_tokens>0），N<64 不缓存 | 两个测试点（OpenAI 协议非流式、不发送采样参数，cached_tokens 取 usage.prompt_tokens_details.cached_tokens 兼容 usage.cached_tokens）：1) 输入 64<N<640 的相同请求连发两次，断言第 2 次 cached_tokens>0（修复后应正常缓存，修复前不缓存即缺陷）；2) 输入 N<64 的相同请求连发两次，断言 cached_tokens==0（低于最细粒度不缓存）；以服务端 prompt_tokens 校验输入规模前提；usage 仅日志 | P1  |
| K16 | 固定前缀/多轮上下文缓存命中率达标 | 固定前缀与多轮上下文两种模式下各 9 轮实测缓存命中率均应 ≥90% | 请求规模由原始信息推算（~12800 中文字符共享前缀 ≈8192 tok + ~780 字符/轮唯一问题 ≈501 tok）；两模式（OpenAI 协议非流式、不发送采样参数）：1) 固定前缀 10 轮独立请求（同一前缀+每轮唯一问题）；2) 多轮上下文单会话逐轮追加（回复极短）；均排除第 1 轮预热实测 9 轮，断言各模式 cached_tokens 总和/prompt_tokens 总和 ≥90%，任一 <90% 即 FAIL；零命中轮次留痕、usage 仅日志 | P0  |
| K17 | stop 停止符（换行符）在推理阶段生效 | 指定 stop=["\n"] 并开启思考时，推理输出中首个换行即触发停止：正文为空、finish_reason=stop、reasoning 不含换行符 | 按场景构造流式请求（stream=true、stop=["\n"]、thinking={type:enabled} 显式开启思考（K1 口径）、max_tokens=512 防御性预算、不发送采样参数），断言 SSE 有事件、合并正文为空（核心——收到正文即换行符未生效）、finish_reason==stop、合并 reasoning 不含换行（停止符不泄漏）；模型真实响应（合并正文/思考全文）断言前打印、失败时同样可见；usage 仅日志 | P1  |
| K18 | 模型输出 JSON 可回填为下次请求输入上下文 | 上次请求输出的 assistant JSON（含真实工具调用与 reasoning 双字段）回填为下次请求输入上下文应被正常接受，且模型输出的每条工具调用结构完整 | 按客户 agent 两步流程还原（用户指定测试逻辑）：第一个请求让模型输出技能周报数据 JSON（示例记录——明确无需真实数据，防御模型因无数据拒绝虚构）并落盘测试脚本同级目录下临时文件（第一步"输出 JSON 到 *.json 文件"）；第二个请求调用工具读取该临时 JSON 文件，将工单原始 assistant 返回数据（user→assistant(真实 bash 调用（arguments 缺 "{"）+reasoning 双字段——空占位调用已按用户指定移除)→tool(工具读取结果——协议必需的工具结果配对，实测缺失被 400 拒绝)→user 追问，带 bash 工具定义，非流式）回填为输入上下文；第三个请求（根因断言）复刻工单首个 user 回合（带 bash 工具定义）断言模型工具调用结构完整；测试完成后删除临时 JSON 文件（finally 兜底，断言失败同样清理）；断言：第一个请求 HTTP 200 且正文可提取合法 JSON 对象、临时文件回读一致、第二个请求 HTTP 200（核心——报错复现即 FAIL）、choices 存在、message 结构存在、第三个请求模型发起工具调用且每条调用 name/id 非空、arguments 为合法 JSON 对象（根因断言：模型不得返回空 function）；不断言 arguments 被补 "{"；采样参数不发送（test_k 保持原始测试参数——工单未指定，不注入）；usage 仅日志 | P0  |
| K19 | 单次请求图片数超限（>16）应拒绝并返回恰当错误 | 单次请求携带超过 16 张图片时应拒绝（HTTP 400）并返回指明图片数量上限的恰当错误信息 | 代码生成 17 张 32x32 纯色 PNG（base64 data URL，无外部依赖），单条 user 消息携带 17 个 image_url part 非流式提交（不发送采样参数——豁免），断言响应失败（非 200——200 放行即限额未生效 FAIL）且错误信息含 "at most 16 image"（大小写不敏感——信息不恰当即 FAIL）；恰好 16 张正向对照未纳入；模型真实响应（状态码/响应体全文）断言前打印、失败时同样可见；usage 仅日志 | P1  |
| K20 | 1M 上下文请求应被正常支持 | 约 960K tokens 输入在 low/max 两档思考强度下均应正常响应（HTTP 200、正文非空），压过原 781754 上限 | 1M=输入+输出（用户口径），总量略小于 1M：探针自校准（重复单元 ×2000 从 usage.prompt_tokens 精确计量每单元 token 数——客户端无分词器，启发式误差大：真实环境实测该单元 6.28 字符/token，chars/4 高估 57%）后按目标生成主请求：输入 960,000 tokens + 输出预算 max_tokens 覆盖思考+正文，两轮思考档位（GLM-5.3 不支持禁用思考、仅支持档位——用户口径；用户指定补 max 场景）——low 轮（1024）常规、max 轮（4096）最大思考负载，输出侧同步压窗口（真实环境实测默认档思考耗尽 32 预算致 content 为空——预算必须覆盖思考+正文）（总消耗 ≈961K/964K，1,000,000/1,048,576 两种 1M 口径均满足——余量留给推理框架额外补充的长度；高于原始故障上限 781,754 约 178K），单条 user 消息非流式提交（采样参数不发送——test_k 保持原始测试参数：工单原始请求未指定，不注入；1M prefill 临时上调客户端超时至 900s，finally 恢复），断言探针 200 且有 usage、每轮主请求 HTTP 200、choices/content 非空、每轮主响应 prompt_tokens（如有）>781,754（规模 sanity）；请求提示词由程序生成；跑必冷（用户加固，仅 low 轮）：low 轮（含探针）材料头部置每次请求唯一 nonce（时间戳+uuid，可含中文）——前缀必不命中 KV 缓存，真 1M 冷 prefill（缓存只省 prefill 重算，不绕过准入长度校验/不省 KV 内存驻留与 decode 全窗注意力——核心契约验证本不受缓存影响）；max 轮取消唯一前缀（用户口径：输出侧验证不受缓存影响，允许命中历史缓存加速）；模型真实响应（状态码/响应体全文）断言前每轮打印、失败时同样可见；usage 仅日志 | P0  |
| K21 | system 消息内嵌 tools 的非标请求结构应被接受 | system 消息内嵌 tools 的非标请求结构应被兼容接受（HTTP 200 正常响应），不因结构非标而报错 | 按工单原始请求体原样重放（模型名由环境注入，其余字段——系统提示词/用户问题/内嵌 tools 结构——均不改动；采样参数不发送——test_k 保持原始测试参数（工单原始请求未指定，不注入）），单次请求（结构解析为确定性行为，无需连发），断言 HTTP 200（核心——原始报错形态复现即 FAIL）、响应合法 JSON 且 choices 存在、message 有效输出（content 或 tool_calls 非空——宽容解析后文本作答/工具调用响应均为成功形态）；模型真实响应（状态码/响应体全文）断言前打印、失败时同样可见；usage 仅日志；运行日志不含具体模型名（系统提示词正文含模型自我介绍，仅记字符数概要） | P1  |
| K22 | /v1/messages 缓存命中率应与 /v1/chat/completions 基本一致 | 剥离 system 头部动态计费行后，同轮等价请求两协议热轮缓存命中率差值应 ≤3 个百分点，5 组中至少 4 组符合 | 测试要点（用户口径）：同轮等价请求逐轮交替发送 /v1/chat/completions 与 /anthropic/v1/messages 两协议（同轮同问；前缀头部渠道标记行不同——用户指定：剥离计费行后两协议前缀仍从位置 0 分叉，互不命中对方缓存条目，各自建条目/各自命中，messages 冷轮为真冷；标记差异仅数字符，对命中率影响可忽略），统计二者缓存命中率并逐轮比较——第一次请求为冷轮（两协议均无缓存可命中，不参与比较；需热轮才能统计命中率），组级判定（用户指定）：单组失败不中断后续组，5 组中至少 4 组该组全部热轮差值 ≤3 个百分点（用户指定容差）即 PASS、不足 4 组 FAIL；热轮 messages 全量 miss（read=0 且 creation=0）时同轮重发一次鉴别（用户指定）：重发命中→WARN 留痕继续（偶发——疑似多实例路由/条目可见性问题）；仍 miss→该组不符合预期（剥离失效形态，判别力不变）；每请求在 system 头部构造逐请求变化的计费行（值必须变化：静态值修复前前缀也相同、缺陷无法复现=假阴性）；五组不同请求消息即循环 5 次比对（用户口径：每次循环的请求消息尽量不一样）：2 组中文、2 组英文、1 组中英混合，每组前缀 ~8400-12000 tok + 每轮唯一问题 ~330-550 tok，整请求长度尽量超过 8k tokens；覆盖两条剥离代码路径——块数组形态（断点挂 system 块，K3 口径）与字符串形态（断点挂 user 首块，每轮唯一问题置于断点外）；每次循环每协议 1 冷轮 + 2 热轮（用户口径；冷轮不参与比较），共 5 次循环 × 2 协议 × 3 轮 = 30 请求，组间间隔 3 秒（用户指定）；命中率口径：chat=cached_tokens/prompt_tokens（该轮，K16 字段口径）、messages=cache_read/分母（分母按 input_tokens 口径自适应——以同轮 chat prompt_tokens 为参照）；硬断言：①组级判定（用户指定）——单组失败不中断后续组，5 组中至少 4 组该组全部热轮差值 ≤3 个百分点即 PASS、不足 4 组 FAIL（缺陷形态 messages ≈0% vs chat ≈94%，五组全不符合）；②每请求 HTTP 200 且响应正常（chat：choices；messages：usage+content）；热轮 cache_creation>0（前缀逐请求重建=剥离失效直接信号）与双低形态仅日志留痕；运行日志不含具体模型名 | P0  |
| K23 | 孤儿 tool 消息应对齐官方放行并正常消费 | tool 角色消息前无带 tool_calls 的 assistant 消息（且未定义 tools）时，对齐官方行为放行（HTTP 200）并正常消费工具数据 | 按客户新工单原始请求体还原（messages=[user"查一下北京天气"、assistant"好的，我来为您查询北京天气数据。"（纯文本无 tool_calls——孤儿条件）、tool tool_call_id="call_weather_001" content={"city":"北京","temp_c":18,"condition":"晴"}、user"根据工具返回的数据，用一句话告诉我天气。"]、max_tokens=200、非流式、无 tools/thinking；采样参数不发送——test_k 保持原始测试参数（工单原始请求未指定，不注入）），单次请求（确定性行为，无需连发），断言 HTTP 200（核心——原始 400 拦截形态复现即 FAIL，报文引用原始报错文案）、响应合法 JSON 且 choices 非空、message 有效输出（content 或 tool_calls 非空——官方形态为正常答句；思考耗光无输出+finish=length 以 reasoning_effort=low 回退重发——K24/K25/K27 口径，双强度均未产出即 FAIL）；官方行为细节（输出/推理引用工具数据要素——北京/18/晴）软校验仅日志；finish/usage 仅日志；模型真实响应（状态码/响应体全文）断言前打印 | P0  |
| K24 | 双请求正常响应（思考耗尽预算 low 强度回退） | 中文写作题与英文数学题两个请求（temperature=0.0、max_completion_tokens=32768）应正常返回正文；思考耗尽预算时以 reasoning_effort=low 回退重发 | 按工单原始请求体还原两请求直发（采样参数保持原始——用户指定：两请求体均显式 temperature=0.0，工单体为唯一口径（test_k 整套件不参与全局采样覆盖），top_p/seed 不注入）；第 1 轮默认 max 思考强度（不带 reasoning_effort），有正常正文即通过，断言 HTTP 200、响应合法 JSON 且 choices 非空、message 有效输出（content 或 tool_calls 非空）；耗光形态（正文空+finish=length）按用户指定契约转 reasoning_effort=low（GLM 顶层思考强度参数，K20 口径）重发，断言相同，且仅重测耗光请求（已通过不重测）；正文空且 finish≠length 直接 FAIL；low 回退仍无正文即 FAIL（双强度均未产出——留证交开发）；finish/usage 仅日志；模型真实响应（状态码/响应体全文）断言前打印 | P0  |
| K25 | assistant 历史重复 reasoning_content 字段应被兼容接受 | 历史 assistant 消息携带两个同名 reasoning_content 字段时应被兼容接受（保留最后一个值），HTTP 200 且正常响应 | 共发三次请求（用户指定，JSON 链式回填——第 1/2 次响应 JSON 作为下一请求输入、思考随历史一并回填；提示词为测试自行设计，工单未携带具体提示词——用户口径仅要求结构）：第 1 次 user 单轮流式要求仅输出 JSON——采集第 1 段思考+第 1 次正文（JSON，作为第 2 次请求输入回填）；第 2 次流式回填第 1 次历史 messages=[assistant(content=第 1 次正文（JSON）, reasoning_content=第 1 次思考), user 追问]（单键经 dict 表达——K18 口径）并要求仅输出 JSON——采集第 2 段思考+第 2 次正文（JSON，作为第 3 次请求输入回填）；第 3 次流式回填 messages=[assistant(content=第 2 次正文（JSON）, reasoning_content=第 1 次思考, reasoning_content=第 2 次思考), user 追问]——重复键无法经 dict 表达，手工拼接 JSON 文本直发，动态值一律 json.dumps 全转义（单/双引号、换行、反斜杠全转义），发送前三重自检（raw body 可被 json.loads 解析、reasoning_content 键出现次数==2、转义回读值一致——回读保留最后一个重复键，模拟服务端宽松解析）；断言第 1/2 次思考与正文均非空（构造数据源，被测环境应开思考）且正文为合法 JSON（JSON 链断裂即场景无法构造 FAIL；容忍 markdown 代码块围栏）、第 3 次 HTTP 200（核心——报错/4xx 复现即 FAIL）+ SSE 事件非空 + 合并正文非空 + finish_reason 合法；耗光回退（K24 口径）：max_tokens=8192 下默认 max 档思考可能耗尽预算（正文空+finish=length）——该形态以 reasoning_effort=low（GLM 顶层思考强度参数，K20 口径）仅重发耗光请求（第 3 次重发构造不变仅加顶层 reasoning_effort 字段——HTTP 200 核心契约首次请求已达成，重复键历史被接受不以正文是否为空转移），断言相同，正文空且 finish≠length 直接 FAIL，low 回退仍无正文即 FAIL（双强度均未产出——留证交开发）；引号覆盖度软观察（三个回填值均无引号/换行字符时 record_warning，不判失败）；采样参数不发送（test_k 保持原始测试参数——工单未指定，不注入）；max_tokens=8192 工单口径三次一致；usage 仅日志；模型真实响应断言前打印 | P0  |
| K26 | 工具 schema 负向前瞻正则应被兼容放行 | 工具参数 schema 的 pattern 含 ^(?!...) 负向前瞻正则时，非流式与流式请求均应 HTTP 200 放行（不报 grammar 编译错误） | 按触发形态构造：path 参数 pattern 以 ^(?! 开头（禁止路径穿越 ^(?!.*\.\.).+$）、不显式 strict、tool_choice=auto（显式——对齐触发条件），user 消息自然诱导 write_workspace_file 调用（path 取值合法），非流式+流式各发一次；断言：非流式 HTTP 200（核心——grammar 编译错误复现即 FAIL）+choices 非空+message 结构存在，流式 HTTP 200（核心——provider_unavailable 复现即 FAIL）+SSE 事件非空+至少一个含 choices 数据块；不断言工具被调用（auto 下可正文回答——要点是请求被放行）与参数满足 pattern（兼容绕过明确口径），响应形态宽松留日志；采样参数不发送（test_k 保持原始测试参数——工单原始请求未指定，不注入；两个请求一致）；usage 仅日志 | P1  |
| K27 | 历史非法 JSON arguments 应被容忍 | 历史 assistant 工具调用的 arguments 为非法 JSON 时应按字符串保留放行（HTTP 200），且模型修正后重新发起的调用参数为合法 JSON | 复刻客户链路（user→assistant(畸形 arguments 调用，保真浓缩版——两处错误形态与关键结构原样、场景自检必非法)→tool(执行失败结果，协议配对必需)→user 追问修正重试，带 mcp__grafana__update_dashboard 工具定义，非流式，max_tokens=16384（16k——覆盖默认档思考+大尺寸修正输出，工单未载，low 兜底）），断言 HTTP 200（核心——报错复现即 FAIL）+choices 非空+message 结构存在+模型发起修正工具调用且每条调用 name/id 非空、arguments 为合法 JSON 对象（修正行为——修复目的"让模型继续纠正"）；耗光回退（K24/K25 口径）：无正文无调用+finish=length（首跑实测 2048 预算 reasoning_tokens 全耗）以 reasoning_effort=low 重发，断言相同，双强度均未产出即 FAIL；不断言历史被改写/修复；采样参数不发送（test_k 保持原始测试参数——工单未指定，不注入）；usage 仅日志 | P0  |
| K28 | 模型输出字段核验（尾裸/回流/工具参数） | 3 用例×5 次流式请求核验三项判据：content 尾部裸 think 标记 0 次、content→reasoning 字段回流 0 次、工具参数完整性 100% | 客户探针（scripts/probe_think_tag.py）+ 数据集（requests/AGDC2-24，工单原始参数 stream=true、max_tokens=8192、reasoning_effort=max 原样保留）纳入框架：3 用例×5 次（--runs 硬编码 5，用户指定）流式请求，只评被测平台（不跑对照），逐条留存 raw 并统计三项；raw 目录：Jenkins→builds/<TESTER>/<BUILD_NUMBER>/origin_raw/AGDC2-24/<model>/（与 allure-report 同级），手动→origin_raw/AGDC2-24/<model>/<timestamp>/；断言：全部 HTTP 200 且响应体可解析 SSE（空体/非流式结构即无法核验）、T1=0、T2=0、T3=100%——任一不符合即 FAIL；模型名由环境注入；请求体不含 temperature/top_p/seed——按用户指定保持工单原始请求体不变、不注入采样参数（豁免机制针对 wrapper 注入，该用例经探针直发不涉及）；usage 仅日志 | P0  |
| K29 | 双协议零增量响应与工具调用核验 | 同一业务会话报文分别请求 chat 与 messages 双协议各 10 次：零增量响应 0 次、工具调用返回率 100% | 客户探针（scripts/probe_alaya.py）+ 数据集（requests/AGDC2-25 两份协议请求体）纳入框架：两种协议各发 --n 硬编码 10 次（用户指定）流式请求，逐条留存 raw 并统计三项判据——有效请求==10、零增量==0、返回工具调用==100%（10/10），任一不符合即 FAIL；每协议追加 1 次强制工具调用（tool_choice required/any，仅观察不计入）；raw 目录：Jenkins→builds/<TESTER>/<BUILD_NUMBER>/origin_raw/AGDC2-25/<model>/（与 allure-report 同级），手动→origin_raw/AGDC2-25/<model>/<timestamp>/；模型名由环境注入；stream/max_tokens=4096 按脚本口径覆盖；temperature/top_p 原始未指定——保持不指定（不注入）；usage 仅日志 | P0  |
| K30 | /v1/responses 校验码输出与 token 计数核验 | Responses API 应原样输出指定校验码，input_tokens 在基准 ±3% 内，output_tokens 总计 ≈ 正文 + 思考 | 按客户原始 curl 还原：POST {base}/v1/responses（Responses API），input 两消息（content 均 input_text 类型）、stream=true、max_output_tokens=1024 原样，模型名由环境注入，采样参数原始未指定——保持不注入；断言（任一失败即整体失败）：HTTP 200 且流式结构完整（output_text 增量+usage）、终态事件 status == completed（failed/incomplete/cancelled 或无终态事件即失败）、合并正文严格等于校验码（多一个字符即失败）、usage.input_tokens∈[42,44]（基准 43 ±3%）、output_tokens 满足 reasoning_tokens ≤ output ≤ reasoning + len(正文)（总计=思考+正文，1 token/字符宽松上界——缺陷形态 295 tok vs 10 字符远超） | P1  |
| K31 | json_object 嵌套结构完整输出与预算回退核验（256→512，chat+msg 双协议） | json_object 模式嵌套结构应在 max_tokens 预算内输出完整合法 JSON；预算不足时按 256→512 回退链重发，双协议覆盖 | chat+msg 双协议（msg 无 json_object 参数语义——同一 prompt 引导、max_tokens 协议必需字段）× 工单两形态（A-07a/A-07b 提示词与请求体工单原样——chat 字段序 model/messages/max_tokens/response_format、无 stream 字段）× 预算回退链：256 轮（工单原值）200+正文非空+json.loads 成功+嵌套结构齐备（递归宽容：含 name+age 的 user 对象与含 city 的 address 对象 / 对象数组每元素含 id+title，裸数组或对象包裹均认可，数量=3 留观察）→直接达标；不满足（空正文/json 截断或非法/结构不齐）→回退 512 同请求重验——满足→通过+警告留痕（警告显示 256 输出空正文或 json 截断及 finish 状态）；两轮均不满足→FAIL（输出两轮各自形态）；非 200 直接 FAIL（回退链仅针对正文形态）；模型名由环境注入，采样参数原始未指定——保持不注入；历史记录：初版三接口 × 各 2 次，A-07 证据后重构聚焦双协议（用户指定），/v1/responses 轮移除 | P1  |
| K32 | temperature 原厂区间 [0, 2] 放行与越界校验（chat+msg 双协议） | chat 协议按原厂区间 [0, 2] 放行 1.5/2.0/0.0、越界 2.5/-0.5 返回 400 并指明参数名与区间；msg 协议按官方 [0, 1] 分别校验 | 双协议覆盖（K31 起双协议要求，用户指定）：chat 协议按原厂区间 [0, 2] 含端点——工单 A-03 三发复现 temperature=1.5（content="只回复:好"、max_tokens=32，请求体工单原样无 stream 字段）→ 200+choices 非空（正文/finish_reason 留观察——小配额+默认思考计入易 length，K31 域形态非判据），边界轮 2.0（请求对齐 A-03 短形态——content="只回复:好"+max_tokens=32，用户指定 2026-11-09）→ 200+choices 非空（正文/finish 留观察，K31 域形态非判据——主判据=2.0 被接受 200），左边界轮 0.0（下界端点——[0, 2] 含 0.0，用户指定 2026-11-09 新增；长形态 content="请用一句话介绍你自己。"+max_tokens=1024）→ 200+choices 非空（正文/finish 留观察——主判据=0.0 被接受 200），越界轮 2.5 与 -0.5（max_tokens=1024——所有轮均须 max_tokens 限制，用户指定 2026-11-09）→ 400+错误体指明参数名 temperature（大小写不敏感）+含上界数字 2（辅助下限口径——request id 数字串可能恒满足，主判据在放行轮 200）；msg 协议（/anthropic/v1/messages）按 Anthropic 官方区间 [0, 1] 分别校验（A-03 未涉及 msg 维持原口径）——放行轮 0.5（工单原值 1.5 在该协议官方语义下越界不可作放行点）与 0.0（下界端点——用户指定 2026-11-09 新增，双协议口径一致）→ 200+正文非空+stop_reason 自然结束，越界轮 1.5（工单原值，与 chat 侧同值不同判——验证网关按协议语义分别校验）、2.0 与 -0.5 → 400+指明参数名+含上界数字 1；chat 放行点按 A-03 三发依序复现，其余组合每组合 1 次（参数校验确定性，K6 先例）；工单原始值原样保留并豁免全局采样覆盖，top_p/seed 未指定不注入，A-03 轮与 chat 2.0 边界轮同形态（max_tokens=32——边界轮用户指定 2026-11-09 对齐，原不传致 2.0 无界生成长尾超时），chat 0.0 左边界轮/越界轮长形态 max_tokens=1024（所有轮均须 max_tokens 限制——用户指定 2026-11-09，当前无限制的取 1024），thinking 不传，msg max_tokens 协议必需；每发 60s 硬超时（K32_HARD_TIMEOUT 用例内自定覆盖全局 timeout——小请求正常返回毫秒级-秒级，挂起/严重延迟快速失败：超时即 FAIL 留痕，仅本用例生效不影响他例） | P1  |
| K33 | top_logprobs=5 放行核验（未开 logprobs 也接受，chat+msg 双协议） | chat 协议 top_logprobs=5 单独出现（未开 logprobs）应 HTTP 200 接受；msg 协议对未知字段行为统一（全 400 指明字段或全 200） | 双协议覆盖（K31 起双协议要求，用户指定"覆盖两种协议"）：chat 协议——A-04 三发复现（top_logprobs=5 单独出现、content="只回复:好"、max_tokens=32，请求体工单原样字段序 model/messages/max_tokens/top_logprobs、无 stream 字段）→ 200+choices 非空（正文/finish_reason/logprobs 结构留观察——小配额+默认思考计入易 length，K31 域形态非判据，与 K32/K35 断言收缩同理）；msg 协议（/anthropic/v1/messages）无 logprobs 参数语义——A-04 镜像 3 发（top_logprobs 单独出现、content 工单原样字符串、max_tokens=512 套件必需字段值——工单 32 为 chat 小配额口径，取 512 避免 200 分支空正文误判）断言统一行为：全部 400 且错误体指明字段（含 'logprobs'，top_logprobs 子串覆盖，能力缺失口径）或全部 200（正文为空不判定失败——用户口径：top_logprobs=5 不拒绝、官方 200 即可，空正文留观察，用户指定 2026-11-06），混现即 FAIL——额外拒绝与行为不统一在两协议均不得复现；A-04 工单三发采集间隔 1s（节奏非判据），复现按套件相邻 3s；max_tokens/thinking/采样参数未指定不传不注入，msg max_tokens 协议必需 | P2  |
| K34 | 多模态媒体块该拒未拒（msg 侧静默丢弃返回 200）应 400 明确拒绝（chat+msg 双协议） | 非多模态模型收到文档/视频媒体块应 400 明确拒绝并指明类型；audio 轮按官方实测基线对齐（msg 200/400 均 PASS、chat 400），响应 message 暂不断言 | 双协议各 5 发共 10 发（用户指定：message 协议和 chat 协议都要 5 轮请求）：msg 5 发按工单 A-01 原始记录依序复现（缺陷复现轮）——document×base64（代码生成最小 PDF）+『文档中的文字是什么?简答。』、text+audio×base64（代码生成最小 WAV，文本块在前——工单原序）、video×base64（代码生成最小 MP4）+『简要描述视频内容。』、video×url（沿用本仓现有 MDN flower.mp4——用户指定）+『简要描述视频内容。』、video×base64+工单第 5 采集提问原样；chat 5 发为同素材/同提示词/同块序镜像（整改『chat 协议也应相同处理』一致性核验轮；part 映射：document→file part（file_data data URL）、audio→input_audio、video→video_url（base64 发用 data URL））；max_tokens=1024 工单原值（10 发同值镜像豁免注入）、请求体不含 stream 字段（工单原始格式，两协议默认非流式）；官方实测基线（2026-11-16 双端 curl 比对，用户确认）：官方 msg audio×base64 → 200（媒体块剥离纯文本作答，input_tokens=21）、chat input_audio → 400（通用 1210 文案），渠道同形态——audio 轮基线由「必须 400」修正为对齐官方实测；硬断言：document/video 8 发 HTTP 400（200=静默丢弃缺陷复现——A-01 形态留证）+ 错误体含对应媒体类型关键词（中英任一命中：document/文档/pdf、video/视频——20261104 实测整改错误体为中文，双语匹配（用户指定）；排除通用『模型服务调用失败』缺陷形态）；audio 2 发——msg 200/400 均 PASS（200=对齐官方实测、400=达客户整改要求）、chat 应 400，响应 message 先不进行断言（用户指定 2026-11-16）body 留观察日志；'text' 痕迹留观察；媒体数据代码生成（内存生成不落临时文件，拒绝校验在类型层不依赖可解码内容；双协议第 3/5 发共用同一生成 MP4）；thinking/采样参数未含不注入；相邻间隔 3s | P2  |
| K35 | 关闭思考应按原厂 400 拒绝（enable_thinking=false 与 thinking.type=disabled 双路径，chat+msg 双协议） | chat 侧 enable_thinking=false 与 msg 侧 thinking.type=disabled 两条路径均应 HTTP 400 拒绝，不得一条拒一条放 | 按工单 A-02 原始请求 2 发依序复现（双协议两路径——用户指定：两条路径都要按官方行为返回 400，覆盖两种协议）：路径1 chat（/v1/chat/completions 非流式直发）enable_thinking=false（工单原样：content="23+19 等于多少？" 字符串、max_tokens=512、请求体不含 stream 字段）；路径2 msg（/anthropic/v1/messages，x-api-key + anthropic-version 头——K3 先例）thinking={"type": "disabled"}（工单原样：content="23+19=?" 字符串、max_tokens=512、stream=false 显式携带）；硬断言每路径：HTTP 400（200=放行缺陷复现——A-02 形态：200 且正常出文（思考仍开启）；500 等=非合规拒绝）；错误体参数名痕迹（路径1 enable_thinking/路径2 thinking）留观察不计判据；max_tokens=512 工单 2 发同值（豁免注入）；采样参数未含不注入；相邻间隔 3s | P1  |
| K36 | finish_reason 判定对齐官方（stop 语义——流式/多段/结构化 × 双协议） | finish_reason 判定对齐官方 stop 语义：流式/多段/结构化 × 双协议下，正常结束不得被误判为 length 截断 | 流式（chat SSE 收集 choices[].finish_reason 与 delta.content——K24 先例；msg SSE 收集 message_delta.delta.stop_reason 与 content_block_delta 正文——K3 先例）、多段（单条 user 消息 content 数组多段文本）、结构化（chat response_format=json_object；msg 无该参数按 K31 先例 prompt 引导）三种请求形态 × chat+msg 双协议各 1 发（共 6 发，相邻间隔 3s）；硬断言每形态 × 每协议：终止语义对齐官方——chat finish_reason=='stop' / msg stop_reason=='end_turn'（Anthropic 自然结束语义——msg 侧 stop 等价；length/max_tokens=缺陷复现：思考 token 计入判定把正常结束的请求误判截断）+ 正文非空（正常结束的佐证；正文空+length 为 K31 思考耗光形态，非本例口径）；max_tokens=512（工单未附原始 payload——适中值：正文远低于配额而计入思考的实现易触顶误判，对判定语义敏感且不致正文真实截断）；thinking/采样参数未指定不传不注入 | P0  |
| K37 | n=2 请求应 400 拒绝且不挂死（返回提示信息） | n=2 请求应在 30s 内返回 HTTP 400 且错误信息指明 n 参数限制（不得挂死或无提示） | chat 单协议 2 发对齐工单口径（055/056 两次独立采集非重试；n 为 OpenAI 参数、msg 无 n 语义——msg 未知参数行为由 K33/K35 覆盖）；单发直发不重试（重试掩盖挂死证据且超时等待翻倍），requests timeout=30s 硬超时；硬断言每发：30s 内返回（超时即 FAIL 挂死复现——纠正『无效不计失败』漏报形态）+ HTTP 400（200 放行=未按客户契约拒绝；500 等=非合规拒绝）+ 提示信息指明 n 参数限制（响应体合法 JSON、message 非空且含 "n=1"/"n=2" 子串，大小写不敏感——客户示例：参数有误：glm-5.3 仅支持 n=1，收到 n=2）；工单原值原样保留（说一句话。/max_tokens=16/n=2——豁免注入）；错误码 code（如 1210——平台错误码口径不硬绑）/request id/elapsed 留观察（字节缓流形态人工分派）；thinking/采样参数未含不注入；相邻间隔 3s | P0  |
| K38 | max_completion_tokens 别名单 token 请求不挂起（与 tokens 主路径同延迟水平）（暂挂 SKIP：官方复测亦超时——判定基线失效待口径澄清，用户指定 2026-11-06） | max_completion_tokens 别名单 token 请求应与 tokens 主路径同延迟水平，不得触发长时间挂起 | chat 单协议 2 发（别名轮工单原样 1 发对齐工单口径 + 主路径轮同 prompt max_tokens=1 对照基线 1 发；max_completion_tokens 为 OpenAI 别名字段、Anthropic /v1/messages 无该字段——msg 未知参数行为由 K33/K35 覆盖）；别名轮请求体工单原样（单 user "Write a long essay about turbines."、max_completion_tokens=1、字段序 model/messages/max_completion_tokens、无 stream 字段），模型名由环境注入，采样参数原始未指定——保持不注入；单发直发不重试（重试掩盖挂起证据且超时等待翻倍），requests timeout=30s 硬超时；硬断言：别名轮 30s 内返回（超时即 FAIL 挂起复现——工单 180s 无响应形态）+ HTTP 200（官方判定通过）+ 响应体合法 + usage.completion_tokens<=2（别名生效——单 token 截断；字段被丢弃则长文数百 token，usage 未携带时判据降级为延迟判据留观察）；主路径轮 30s 内返回 + 200；同延迟水平判据：别名 elapsed <= 主路径 elapsed×3+10s（容网络抖动）；finish_reason/正文留观察（1 配额默认思考计入易空正文+length——K31 域形态非本例判据）；字节缓流形态留观察人工分派（K37 口径）；相邻间隔 3s | P0  |
| K39 | 历史 assistant 消息 reasoning/reasoning_content 双字段共存兼容接受（同值/异值 × 两字段序） | 同一历史 assistant 消息同时携带 reasoning 与 reasoning_content 双字段时（同值/异值 × 两字段序 4 组合）均应 HTTP 200 正常响应 | chat 单协议 4 发（相邻间隔 3s；用户指定：只测双字段共存场景——单字段/无字段场景不测；调整两字段顺序 × 覆盖同值/异值），同一三消息结构（AGDC2-47 官方验证请求原样：user "What is 1 + 1? Reply with only the number." / assistant content="2"+双思考字段 / user "Add 1 to the previous answer. Reply with only the number."），请求体官方验证原样（字段序 model/stream/max_tokens=512/messages，stream=false，thinking 默认模式不传），模型名由环境注入，采样参数未含——不注入；场景：同值/reasoning 在前、同值/reasoning_content 在前（两字段均 "1 + 1 = 2."）、异值/reasoning 在前、异值/reasoning_content 在前（reasoning="Compute the sum."、reasoning_content="The answer is two."）；硬断言每发：HTTP 200（400 json_parse_error/duplicate field reasoning_content=缺陷复现——同条消息两思考字段被解析层视为同字段别名而拒绝）+ 响应体合法 + choices 非空 + 正文非空（空正文+finish=length 留观察——512 预算默认思考计入耗尽属 K31 域形态；空正文且 finish≠length 即 FAIL）；finish_reason/回答含 3（官方验证回答为 3——生成质量非本例判据）留观察；关闭思考模式不测（官方双模式均 200 证明字段兼容性与模式正交；K35 已确立关闭思考 400 拒绝口径——另一缺陷域）；chat 单协议（Anthropic /v1/messages 无 reasoning 字段形态——思考经 thinking content block 承载，msg 未知参数行为由 K33/K35 覆盖） | P0  |
| K40 | 跨协议 thinking 链路核验（msg 端点思考 block 稳定+OpenAI 体混用留证，msg 单协议） | Anthropic 端点对合法 thinking 请求应稳定返回 thinking+text 双 block（3 发硬断言）；OpenAI 体混用形态行为一致性留证（2 发弱断言） | 三轮（用户确认：全部三轮）：正向稳定轮 ×3 硬断言（Anthropic 原生体——自拟消息「计算 37×23，并简要给出步骤。」+max_tokens=2048+thinking={"type": "enabled", "budget_tokens": 1024}（budget 取官方最小合法值且须小于 max_tokens）→ /anthropic/v1/messages（x-api-key+anthropic-version: 2023-06-01 头，K3/K35 先例）；断言每发：HTTP 200+含 thinking block 且文本非空+含 text block 且文本非空+stop_reason=="end_turn"（任发缺 thinking block=客户现象在 alayanew msg 链路复现））；混用留证轮 ×2 弱断言（OpenAI 体——thinking={"type": "enabled"} 无 budget_tokens（K40 工单形态混用签名）打 msg 端点；弱断言两发行为一致（状态码一致+200 时 thinking block 存在性一致）；全量留证）；默认档观察轮 ×1 纯观察（同消息不带 thinking——thinking block 有无留痕，对账客户第 4 点请求侧读法）；非流式（客户信息未指明 stream——不注入）；模型名由环境注入；相邻间隔 3s；超时沿用全局 | P0  |
| K41 | stop 空数组应正常响应核验（400 拒绝缺陷，chat 单协议） | stop=[]（空数组）请求应正常响应：HTTP 200、finish_reason=stop、正文非空，不得触发 400 或 128k 输出上限 | 单发 stop=[] 请求（参数处理确定性，K6/K23 先例），请求体最小构造（stop=[] 工单唯一原样参数+自拟最小 user 消息——工单未携带消息内容；max_tokens 不传——用户确认 2026-11-09：工单未提供不注入，且缺省填充上限缺陷路径恰好由不传覆盖；stream/thinking/采样参数未含——不传不注入；模型名由环境注入——工单无模型线索）；断言1 HTTP 200（400=缺陷复现——两种工单错误文案归类留证）；断言2 合法 JSON+choices 非空；断言3 finish_reason=="stop"（正常结束——工单原话；length=触发输出上限 128k 形态）；断言4 正文非空；观察（不计判据）：400 时错误体归类（Stop sequences array cannot be empty→上游校验错形态/max_tokens 超出范围+code 1210→平台参数错形态）；200 时 usage.completion_tokens 异常大（撞 128k 上限痕迹）留痕；超时沿用全局（工单未涉及挂死/超时语义）；chat 单协议（错误体为 chat 形态响应；msg 未知参数行为由 K33/K35 覆盖）；GLM-5.3 专用（工单无模型线索，缺陷为平台/引擎层 stop 校验与 max_tokens 上限路径，无模型分支） | P1  |
| K42 | Kimi-K3 工具调用长参数流式停流核验（间隔<30s+正常终止，chat 单协议） | 工具调用长参数流式输出场景，增量间隔应 <30s 且流正常终止，不得中途停流 | 单发原样回放抓包请求 tests/data/k42_request_original.json（231,432 字节，sha256 371b1753...；78 messages/25 tools/31 历史工具调用，agentic 工作流场景——报告方法 C 口径：单并发、读空闲 180s、总时限 600s）；请求构造：messages/tools/temperature=1/max_completion_tokens=131072/stream=true/stream_options={"include_usage": true}/reasoning_effort="high" 全部原样（抓包原样参数）；stop/tool_choice/seed/采样参数未含——不注入；model 由环境注入（用户确认 2026-11-09——与既有 K 用例一致，运行环境指向 Kimi-K3 实例）；断言1 HTTP 200 + SSE 事件流；断言2 正常终止——收到非空 finish_reason 且收到 [DONE]（缺陷形态=两者皆无直至客户端断开）；断言3 全程任意相邻 SSE 事件间隔 < 30s（客户取消阈值；缺陷实测 71.7-116.7s 空窗；TTFT 不计入——首 token 问题报告声明另行排查）；断言4 finish=tool_calls 时逐 tool index 拼接 arguments 为完整 JSON 且工具名非空（报告修复验证标准 4）；观察（不计判据）：TTFT（历史实测 22.6/44.2s）、事件数、最大事件间隔及位置、工具参数增量事件数（修复标准 2 证据——长参数阶段应有多段 delta 而非整包）、参数字符数、usage、请求文件 sha256 留痕；超时：读空闲上限 180s（requests 读超时按字节间隔计——K37/K38 先例；永久停流触发 ReadTimeout=缺陷形态 FAIL）；总时限 600s 墙钟检查；chat 单协议（工单为 chat SSE 流式）；仅 KimiK3（工单模型 Kimi-K3，缺陷为 SGLang K3 工具解析器层，无其他模型分支） | P0  |
| K43 | responses 端点空 input 400 拒绝核验（对齐官方，responses 单协议） | responses 端点空 input 请求应对齐官方返回 400 invalid_request（输入不能为空），不得 200 放行 | 单发非流式原样请求（请求体全部工单原样，仅 model 环境注入；responses 端点 staging 网关已有——报文实证）；断言1 HTTP 400（200=缺陷复现——空输入被接受，响应结构 status/incomplete_details/output/usage 留证）；断言2 错误体 code=="invalid_request"；断言3 message 含「输入不能为空」（对齐官方原文）；观察（不计判据）：400 时错误体全文；200 时缺陷响应结构留证；超时沿用全局（工单未涉及挂死/超时语义）；responses 单协议（缺陷为 responses 端点空输入校验缺失；chat 端点无关）；GLM-5.3 专用（工单模型 glm-5.3）；无新增数据文件（请求短小完整内联） | P1  |
| K44 | reasoning_effort="none" 应被 400 拒绝核验（code 1210 硬断言；message 按官方文案对齐为警告观察，chat 单协议） | reasoning_effort="none" 应返回 400 拒绝且错误码 1210（2026-11-11 复测两侧实测均 400——工单原记录官方 200 有误），message 文案与官方对齐情况仅警告观察不计判据 | 单发非流式：请求体 = 工单确认参数 max_completion_tokens=128 + reasoning_effort="none" 原样 + 自拟最小 user 消息（工单消息不可得且不影响校验路径）；模型名由环境注入；两侧实测响应均非流式形态——stream 不传（不注入）；断言1 HTTP 400（200=none 被接受——与两侧实测预期不符，留证 FAIL；500 等其他状态同样 FAIL）；断言2 错误体合法 JSON 且 code==1210（顶层 code 与嵌套 error.code 兼容解析，int/字符串兼容——两侧实测均为 1210）；观察（警告不计判据）：message 对齐官方文案「该模型始终思考，不支持关闭思考；请使用 low、high 或 max。」——一致时 info 留痕，不一致（alayanew「reasoning_effort 取值非法: none（glm-5.3 仅支持 low / high / max）」形态即不一致）时 warning 留证不致失败；超时沿用全局；chat 单协议（校验为 chat 参数校验层）；GLM-5.3 专用（工单模型 glm-5.3）；无新增数据文件 | P1  |
| K45 | responses 端点思考计数核验（reasoning_tokens 恒 0 缺陷，responses 单协议） | responses 端点思考已下发时 usage.output_tokens_details.reasoning_tokens 必须如实上报（不得恒 0 或缺失） | 原样回放 ×3（「恒 0」稳定性复现口径；每发独立断言，相邻 3s）：请求体五字段工单原样，仅 model 环境注入（K43 先例）；断言1 HTTP 200+合法 JSON+output 数组存在；断言2 有思考内容（type=="reasoning" 块 summary 文本非空——思考暴露缺失即 FAIL）；断言3 有正文（type=="message" 块 output_text 非空——数值正误不定留证）；断言4 reasoning_tokens>0（恒 0/缺失=缺陷复现——工单形态）且 ≤output_tokens（K30 断言4 下界口径）；观察（不计判据）：正文全文、output_tokens 与可见正文差值（思考量旁证）、summary 长度、顶层 reasoning 回显、id 形态、error 字段；工单密钥不入库（鉴权走环境配置）；thinking/采样参数未带——不注入；非流式（stream=false 原样）；超时沿用全局；GLM-5.3 专用（工单模型 glm-5.3，缺陷为 usage 计数口径，无模型分支）；无新增数据文件 | P0  |
| K46 | 用户正文与多轮历史含聊天模版控制词转义核验（＜think＞ 字面量截断缺陷+多轮/思考历史场景，chat 单协议，AGDC2-58） | 用户正文、多轮历史及思考历史消息含聊天模板特殊标记时应被正确转义处理，历史含标记时下一轮应能正确复述不受影响，思考历史中标记应作为文本保留不被丢弃 | 5 请求非流式（用户确认 2026-11-25 两批增强，S1→S4 相邻 3s）：S1 工单原样单发回放（编码链路确定性——K41 先例）；S2 构造历史单请求（user 工单原句+assistant 构造回复 "A＜think＞B＜/think＞C" 历史轮均含控制词字面量+assistant 历史带空 reasoning_content 字段——用户确认 2026-11-26 替换原无字段形态，复测差分证据定位触发条件+user 干净复述指令——历史内容确定，隔离历史转义面）；S3 真实两连发（第 1 发真实回复原样作 assistant 历史、第 2 发复述指令——贴近客户客户端实况；第 1 发响应含 reasoning_content 时思考一并随历史回填字段原样重放——无思考字段则该变体路径空转不构造）；S4 构造思考历史（assistant 历史 content=构造回复+reasoning_content=含控制词字面量思考文本（工单口径构造，字面量出现 2 次）+user 复述指令——确定性；思考历史中控制词字面量是思考内容本身的文本，须作为正文保留不得被识别为模版思考标签而丢弃——用户核心语义）；请求体工单原样（max_tokens=2000+消息原文——控制词字面量精确复现），model 环境注入；seed/temperature（Wiki 复现带 seed=123/temperature=0.7）为开发侧复现辅助参数——客户原始请求未含，不注入；stream/thinking/采样参数未含——不注入；超时沿用全局；每请求断言1-4 软收集（用户确认 2026-11-26：任一场景失败记录后不中止后续场景，5 请求全部执行后末尾汇总断言，任一断言失败即 FAIL——判定口径不变）：断言1 HTTP 200+合法 JSON+choices 非空；断言2 finish_reason 非空；断言3 正文非空；断言4（核心）正文 strip 后包含完整控制词字面量 ＜think＞B＜/think＞（S1 缺陷形态仅 "A"——B/C 被吞即截断；S2/S3/S4 第二轮历史被吞则模型无从复述——多轮变体缺陷形态）；观察：与期望行 A＜think＞B＜/think＞C 严格相等对照、reasoning_content 存在性与长度（输出侧解析器是否二次吞标签/历史被吞进思考留证）；仅 GLM53FLASH（工单模型 glm-5.3-flash，缺陷实证于 flash 编码链路） | P0  |
| K47 | Kimi-K3 思考开关参数对齐官方核验（不传/enabled 应思考、disabled/effort+disabled 不思考、effort 四档应思考，chat 单协议） | 思考开关五种参数形态应与 Kimi-K3 官方行为一致：不传与 thinking={"type": "enabled"} 应回思考，thinking={"type": "disabled"} 与 effort+disabled 不应思考，reasoning_effort（low/medium/high/max）应思考 | 自拟请求体 8 发非流式（工单仅含参数形态不含报文）：短算术 prompt，思考场景 max_tokens=512、不思考场景 64；断言1（全部）HTTP 200+合法 JSON+choices 非空；断言2（思考场景 S1/S2/S4×4）reasoning 信号存在（message.reasoning_content/reasoning 非空 或 usage.reasoning_tokens>0——不思考即缺陷复现）；断言3（不思考场景 S3/S5）reasoning 空+reasoning_tokens==0+content 非空+finish 非空；相邻 3s；超时沿用全局；model 环境注入；仅 KimiK3 | P0  |
| K48 | chunk_include_usage 中间帧累计 usage 核验（chat 单协议） | 流式请求设置 stream_options.chunk_include_usage=true 后，SSE 各数据帧应携带累计 usage（prompt/completion/total tokens 及 details），中间帧缺失 usage 即未支持该智谱官方参数 | 单发 chat 流式（工单原样请求体仅 model 环境注入；max_tokens 未含不注入；temperature/top_p 原样保留豁免注入）：断言1 HTTP 200+SSE 数据帧非空+[DONE]；断言2（核心）含 delta 内容的每帧必带 usage——缺失即缺陷复现；断言3 usage 三项 tokens 非负整数且 completion_tokens 单调不减（累计语义）；断言4 finish_reason 非空；finish 帧 usage 留观察；超时沿用全局；GLM-5.3 专用 | P0  |
| K49 | kimi 视频 base64 流式提交应 400 而非 5xx（chat 单协议） | 以 base64 方式提交视频并走流式，不支持的输入类型应前置返回 400 明确错误（而非 5xx 内部异常——接入层模态校验缺失致客户端无效重试） | 单发 chat 流式（自拟请求体：text+video_url 块 data:video/mp4;base64 内置最小合法 MP4 头；model 环境注入；max_tokens/thinking 未指定不注入；直接 session.post 直发观察首响）：断言1（核心）HTTP 400——5xx=缺陷复现、200/其他=未按预期拒绝，均 FAIL；断言2 400 错误体含明确错误信息（error.code 记录观察不硬断）；超时沿用全局；KimiK3+KimiK31 | P0  |
| K50 | Kimi-K3 消息级动态工具声明核验（chat 单协议） | 消息级动态工具声明的官方合法挂点（system 消息不携带 content 挂 tools）应可正常调用（finish_reason=tool_calls）；user 挂点等非官方形态应显式 400 拒绝而非静默忽略 | 6 组对照（同提示词同工具定义；客户挂点未知，请求体自拟）：S1 官方合法挂点（system 无 content 挂 tools，核心——200+tool_calls，静默忽略=缺陷复现）、S2 顶层（对照前置，对照失败则判定不可归因）、S3 合法挂点流式、S4 4096 英文词+合法挂点（还原客户缓存场景，prompt_tokens 留观）、S5 user 挂点（应显式 400 且错误信息明确，200 静默忽略=入口一致性缺陷，200+tool_calls=提升支持）、S6 system 带非空 content 挂 tools（官方 400 守护）；model 环境注入；仅 KimiK3 | P0  |
| K51 | PDF base64 与文本混合 content 应支持（chat 单协议） | user 消息 content 数组同时携带 text 块与 file 块（PDF base64）应被接口支持（200 正常应答），400 schema 校验失败即接口不支持缺陷 | 单发 chat 非流式（自拟请求体：text 块文档提问+file 块 data:application/pdf;base64 内置最小合法 PDF 含 xref 表；model 环境注入；max_tokens/stream 未指定不注入）：断言1（核心）HTTP 200——400 校验错误=缺陷复现；断言2 choices 非空+content 非空；GLM53（用户指定 2026-11-30 按 GLM-5.3 模型域归组） | P0  |
| K52 | image_url 缺 url/空 url 应 400 而非 5xx（对照缺整个对象同分支，chat 单协议，3 发） | image_url 缺 url 字段或 url 为空值（声明图片输入但无图片数据）应与缺整个 image_url 对象同前置返回 400 invalid_request 明确错误（而非透传上游 5xx——接入层字段级校验缺失致客户端无效重试） | 3 发 chat 非流式软收集（用户确认 2026-11-30）：S1 对照锚点 {"type":"image_url"} 缺整个对象（当前已 0.6s 400——取错误类型为同族基准）；S2 image_url.url="" 空字符串；S3 image_url={} url 字段缺失（实测挂 32s 后 502 upstream_error 形态——校验只看 image_url 键存在、不看对象内 url 字段，空对象透传上游）；每发断言 HTTP 400（5xx=缺陷复现、200/其他=未按预期拒绝）+400 错误体含明确错误信息+错误类型与 S1 参照一致（invalid_request 同族、非 upstream_error；参照缺失降级）；末尾汇总断言任一失败即 FAIL；video_url/input_audio 本单未采样不纳入；请求体自拟（text 块+image_url 块三形态）；model 环境注入；max_tokens/stream 未指定不注入；KimiK3（用户指定 2026-11-23） | P0  |
| K53 | max_completion_tokens 边界值应 400 而非 5xx（chat 单协议，覆盖流式与非流式） | max_completion_tokens 边界值 1048576/1048575/1048577（输入+输出预算超模型上下文窗口）应前置返回 400 明确错误（而非 5xx 内部异常），覆盖流式与非流式 | 三组值（用户确认 2026-11-23 调整；自拟请求体：短 user 消息；model 环境注入；temperature 未指定不注入）：S1 max_completion_tokens=1048576 上限边界值（原 1048577 调整）、S2 max_completion_tokens=1048575（同样需要响应 400）、S3 max_completion_tokens=1048577 超上限值（仅非流式，断言与 S1 相同）——非空输入下输入+输出预算均超 1M 窗口；同口径断言 HTTP 400——5xx=缺陷复现、200=官方自动调低口径差异、其他=未按预期；断言2 400 错误体含明确错误信息；S1/S2 覆盖非流式与流式、S3 仅非流式（共 5 请求）；KimiK31（用户指定） | P0  |
| K54 | 5m 长文本冷写入响应头写入量核验（chat+anthropic 双协议×非流式/流式四组，AGDC2-68） | 5m 长文本冷写入响应应携带写入量响应头（Msh-Usage-Cache-Write-Tokens-5m，存在且为正整数），响应体有写入计量时应与响应头一致，相同请求回读命中扣除前置命中后应等于写入量 | 双协议×非流式/流式四组（用户确认 2026-11-30）：cache_control={"type":"ephemeral","ttl":"5m"} 挂长文本块（双协议同构）；随机 10 大写字母前缀（每组独立）+约 27k 字符中文填充（≈15.9k tokens 对齐 probe≈15710，远超 1024 最小可缓存）；每组：写入→HTTP 200+响应头存在且正整数（缺失/非正整数=写入检查失败跳过回读——缺陷复现）+响应体可选计量（存在须正整数且与响应头一致）→等 10s→相同端点/鉴权/请求体回读→命中（chat=prompt_tokens_details.cached_tokens、anthropic=cache_read_input_tokens——2026-11-30 复测实测口径）−写入侧前置命中==写入量（响应头基准，开发实测语义——回读命中含前置公共前缀命中）；不请求/不校验 1h；写入失败不回读；验证短时可读性不验证完整 TTL；Chat 字段按复测实测取原生 prompt_tokens_details（初版镜像字段实测不存在，用户确认 2026-11-30 调整）；max_tokens=512（自拟，K3 口径）；流式 Chat 附 stream_options.include_usage（协议必需）；模型名环境注入（kimi-k3）；超时沿用全局；四组软收集末尾汇总断言（任一失败即 FAIL）；预期当前 FAIL（响应头缺失），修复部署后转 PASS；仅 KimiK3 | P0  |
| K55 | Messages 协议不支持附件块应 400 而非静默剥离（chat 腿对照+图片对照，12 发，AGDC2-80 D1） | Messages 协议对视频/音频/文档/视频 URL 等不支持附件块应立即返回 400（不得静默剥离后按纯文本继续推理），图片等可支持块应正常转发且 input_tokens 随附件体积增长 | 12 发非流式软收集（用户确认 2026-11-30；报文结构照客户原文——含真值件单列 S1b（文档 023.json 原文 text，素材自拟最小 mp4），base64 自拟最小合法素材——块类型语义不依赖素材内容，图片 PIL 合成）：G0 Messages 纯文本基线（同题去附件，捕获 input_tokens 基线）；G1 图片 b64（应 200+正文非空+input_tokens>基线——整改①验收）；G2 图片 URL（观察发降级不判——beidiaoniu 文档 400；token-bj11 下载路径差异留证，用户确认 2026-11-30）；S1/S1b-S4 视频 b64/真值件视频 b64/音频 b64/视频 URL/PDF 文档 b64（主判据应 400+错误体可解析含错误信息+错误类型 invalid_request 族——与 chat 腿同款；200=缺陷复现：静默剥离，记录正文自述未收到+input_tokens 与基线同量级证据）；C1-C4 chat 腿 video_url dataURL/file pdf/input_audio/video_url http（对照应 400+错误体可解析——chat 错误结构留观察，invalid_request 族校验仅 Messages 主判据，2026-11-30 复测口径放宽）；末尾汇总断言任一失败即 FAIL；max_tokens=1024（客户原值）；model 环境注入；stream 未含不注入；预期 S1/S1b-S4 当前 FAIL（静默剥离），整改后转 PASS；仅 KimiK3 | P0  |
| K56 | 非流式 /v1/messages 应返回思考块与 thinking_tokens（流式对照，3 发，AGDC2-80 D2） | 非流式 /v1/messages 响应应将模型思考内容以 thinking 块返回，并在 usage 中给出 thinking_tokens 计数（与流式同构，不得静默丢弃思考块） | 3 发软收集（用户确认 2026-11-30；客户原报文形态）：S1 非流式递归题（max_tokens=1024）、S2 非流式 say hi（256）——断言 HTTP 200+content 数组含 type=="thinking" 块+usage.output_tokens_details.thinking_tokens 存在且正整数（当前缺失=缺陷复现）；S3 流式太阳系题（512，stream=true 按流式语义补注）——断言 HTTP 200+聚合 content 含 thinking 块（当前已正确，缺失则流式通路回归）；末尾汇总断言任一失败即 FAIL；model 环境注入；其余未含不注入；预期 S1/S2 当前 FAIL（content=[text] 且无 thinking_tokens），渲染层补齐后转 PASS；仅 KimiK3 | P1  |
| K57 | Messages 协议 usage 思考 Token 计数上报核验（thinking 块存在但 thinking_tokens 缺失缺陷，四场景，AGDC2-88 失败项 1） | Messages 协议在思考实际发生时 usage 必须上报思考 Token 计数（output_tokens_details.thinking_tokens 为整数，正常>0、关闭=0、截断不超 output_tokens、流式最终帧不缺） | 4 场景软收集（用户确认 2026-11-30；2026-12-14 按当前设计移除指定工具+思考同开场景——客户原始文档无此要求）：S1 工单原样非流式（max_tokens=2048+「只回复：协议兼容测试通过」——缺陷复现点，断言 200+thinking 块存在+thinking_tokens 存在为整数>0+≤output_tokens）；S2 关闭思考（thinking disabled——约定 4 断言字段存在且==0 且 content 无 thinking 块）；S3 输出长度截断（max_tokens=256——约定 3 断言 0≤thinking_tokens≤output_tokens）；S4 流式正常思考（断言最终 usage 帧 thinking_tokens>0——约定 2 同构「不能仅中间帧有值、最终帧丢失」）；软收集末尾汇总断言任一失败即 FAIL；model 环境注入；seed/temperature 未指定不注入；2026-12-14 复测：S1-S3 与流式场景均通过（原指定工具+思考同开场景已移除——当前设计应 400，不计思考计数缺陷）；计数缺失仍按缺陷判 FAIL；仅 KimiK3.1 | P0  |
| K58 | /v1/responses 流式 TTL 缓存写入响应头核验（响应头缺失 Msh-Usage-Cache-Write-Tokens-5m/1h 缺陷，AGDC2-88 失败项 2） | /v1/responses 流式响应应携带 Msh-Usage-Cache-Write-Tokens-5m（正整数）与 Msh-Usage-Cache-Write-Tokens-1h（非负整数）响应头，缓存写入量从头可读 | 单发流式（用户确认 2026-11-30）：payload 照报告原文——320 条同构记录按报告格式程序化生成（记录 NNNN：流式缓存验证专用语料，编号核对与运输检查均已完成。——原样结构+程序填充）+max_output_tokens=256+stream=true+store=false+instructions="请简洁回答。"+prompt_cache_options={"mode":"implicit","ttl":"5m"}；断言 HTTP 200+响应头 5m 存在且正整数（缺失=缺陷复现——router 未透传形态）+1h 存在且非负整数（≥0——5m 请求只写 5m 档）；旁证流末 response.completed usage.input_tokens_details.cache_write_tokens 留证（头缺失但体有值）；model 环境注入；预期当前 FAIL（响应头缺失），修复后转 PASS；仅 KimiK3.1 | P0  |
| K59 | 非流式与流式响应正文泄漏 ＜|assistant|＞ 控制标记且未停止生成（严格等于 "6397" 判定，4 发（3 非流式+1 流式），AGDC2-89） | 非流式与流式响应正文应严格等于用户要求的整数答案（不得含 ＜|assistant|＞/＜|system|＞ 角色标记或任何额外文本），且应在答案处正常停止（finish_reason=stop 而非生成到上限） | 4 发软收集（用户确认 2026-11-30）：S1-S3 非流式请求体工单原样——max_tokens=1024、stream=false、thinking enabled、reasoning_effort=high（工单原参保留；seed/temperature 未含不注入；相邻 3s）；S4 流式（同请求体+stream=true——文档实测流式同样泄漏，模型重开一轮 assistant 回合完整思考复读）；每发断言 HTTP 200+正文非空（流式为 SSE 合并正文）+正文 strip 后严格等于 "6397"（核心——含 ＜|assistant|＞ 或额外文本即缺陷复现）+正文不含 ＜|assistant|＞/＜|system|＞ 角色标记（独立标注——修复方案仅将 154828 加入停止集，154826 未覆盖的漏洞面，用户确认 2026-11-30 扩展）+finish_reason == "stop"（用户确认硬判——到 1024 上限=未停止缺陷形态）；期望答案 6397 程序化硬编码（974×7-421=6818-421）；预期当前 FAIL（标记泄漏/到上限——缺陷复现），修复后转 PASS；仅 GLM53 | P0  |
| K60 | presence_penalty 拒绝错误文案模型名应输出请求模型自身（kimi-k3.1 误写为 kimi-k3 缺陷，单发，AGDC2-90） | presence_penalty 非法值被拒（400）时错误文案应输出请求模型自身的正确名称（kimi-k3.1 不得误写为 kimi-k3），拒绝行为本身正确（allowed: 0） | 单发非流式（用户确认 2026-11-30）：自拟最小请求体（presence_penalty=-2+最小 user 消息「请回复：收到。」；model 环境注入；max_tokens/stream 未指定不注入）；断言 HTTP 400（拒绝行为正确——前置判据）+错误体可解析含错误信息+错误信息含请求模型自身正确名（核心——k3.1 校验文案应输出自身模型名）+不含独立模型名 "kimi-k3"（核心——移除请求模型名后仍出现即误写，精确匹配避免 kimi-k3.1 子串误判）；预期当前 FAIL（错误文案误写 kimi-k3——缺陷复现），文案更新后转 PASS；仅 KimiK31 | P1  |
| K61 | /v1/chat/completions 思考 Token 计数上报核验（流式最终 usage 帧与非流式 reasoning_tokens 明细缺失缺陷，四场景，AGDC2-88 失败项 1 chat 腿） | 验证 /v1/chat/completions 流式与非流式响应的思考 token 计数上报：非流式 usage 明细字段与流式 [DONE] 前最终 usage 帧均应返回累计思考 token 数（子集关系成立、关闭思考返回整数 0） | 4 场景软收集（用户确认 2026-12-02；与 K57 场景框架同构、按 chat 参数面映射；2026-12-14 按当前设计移除指定工具+思考同开场景——客户原始文档无此要求）：S1 非流式正常思考（max_tokens=2048+「只回复：协议兼容测试通过」——不传思考参数官方默认思考；约定 1 断言 completion_tokens_details.reasoning_tokens 存在为整数>0 且 ≤completion_tokens）；S2 关闭思考（thinking disabled+temperature=0.6 关思考档唯一合法温度——K5/K47 契约；约定 4 断言字段存在且==0 且无思考文本）；S3 输出长度截断（max_tokens=256——约定 3 断言 0≤rt≤completion_tokens，任意 finish 形态）；S4 流式（stream=true+stream_options.include_usage=true——约定 2 断言 [DONE] 前最终 usage 帧含字段>0 且 ≤completion_tokens，仅中间帧有值最终帧丢失即 FAIL）；断言仅认约定点名字段（其他拼写仅观察留证）；软收集末尾汇总断言任一失败即 FAIL；model 环境注入；seed 未指定不注入；2026-12-14 复测：S1-S3 与流式场景均通过（原指定工具+思考同开场景已移除——当前设计应 400，不计思考计数缺陷）；计数缺失仍按缺陷判 FAIL；KimiK3+KimiK31 双标记 | P0  |
| K62 | stop 空数组应被接受核验（三协议 chat/messages/responses，400 拒绝缺陷，AGDC2-121） | 验证 stop 空数组被接受（不应 400 拒绝）：chat "stop": []、Messages "stop_sequences": []、Responses "stop": [] 三协议均应 HTTP 200 正常响应且正文非空 | 3 轮软收集（用户确认 2026-12-03；stop 写法按各协议通用写法，其余参数通用最小请求——user「只回复OK。」，model 环境注入，未提供参数不注入）：S1 chat stop=[]、S2 messages stop_sequences=[]（Anthropic max_tokens=4096 必填——提高预算降低思考耗尽概率）、S3 responses stop=[]（字段被接受——cxkj #44 先例）；断言1（核心唯一硬断言）HTTP 200（400=缺陷复现，错误体含 "Stop sequences array cannot be empty" 时失败信息点名缺陷形态）；正文非空仅观察（思考耗尽预算致空属预期，不计判据——用户确认 2026-12-03）；finish/stop_reason/status 与 usage 仅观察留证；预期当前 FAIL（空数组被拒——缺陷复现），修复后转 PASS；KimiK31 | P0  |
| K63 | tool_choice allowed_tools 子集限定核验（供应商反序列化失败缺陷，AGDC2-138） | 验证 tool_choice allowed_tools 形态被接受：HTTP 200 且仅调用给定工具子集内的工具（finish=tool_calls） | 单发非流式（用户 curl 原样——tools 单工具 get_weather（parameters city:string 必填，无 description 字段——工单原样保留）、user「北京今天天气怎么样？请使用工具查询。」、tool_choice allowed_tools 子集 get_weather、max_tokens=4096；model 环境注入，其余未提供参数不注入）；断言1 HTTP 200（供应商 400「data did not match any variant of untagged enum ChatCompletionToolChoiceOption」=缺陷复现）；断言2 tool_calls 存在且非空；断言3（核心）全部 tool_calls 的 function.name ∈ {get_weather}（仅允许在给定工具子集内选择）；断言4 finish_reason=="tool_calls"；软收集末尾汇总断言任一失败即 FAIL；预期当前 FAIL（反序列化失败——缺陷复现），修复后转 PASS；KimiK31 | P0  |
| K64 | response_consistency 输入 Token 官基比对核验（渠道计数漂移缺陷，100 次串行，AGDC2-124） | 验证输入 Token 计数与官号基准一致：prompt="Hi"（max_tokens=2048 非流式）100 次请求的 usage.prompt_tokens 均应在基准 86 的 ±1% 容差内 | 100 次串行非流式单发（用户确认 2026-12-04 串行；请求体与准入证据一致：user「Hi」、max_tokens=2048、stream=false，model 环境注入，未提供参数不注入）；逐次读 usage.prompt_tokens 判官基 86 的 ±1% 容差（整数有效域即 ==86），HTTP 非 200 或 prompt_tokens 缺失/非正整数同计失败；超差次数、分布、最值与最大偏差写入失败信息；软收集末尾汇总断言任一失败即 FAIL；跨客户复现（数据宝 AGDC2-87/界云 AGDC2-122 同 86→89 签名——恒定 +3，疑似渠道模板前缀多计）；预期当前 FAIL（计数漂移——缺陷复现），对齐后转 PASS；KimiK31 | P1  |
| K65 | 短请求输入 Token 逐条官基比对核验（渠道计数漂移缺陷，12 条，AGDC2-124） | 验证短请求输入 Token 逐条与官号基准一致：12 条短请求（生僻字/会议安排/对话标点/繁体中文官基 180/127/134/170 硬断言，另 8 条自拟观察）的 usage.prompt_tokens 均应在对应基准 ±1% 容差内 | 12 条短请求各单发非流式（max_tokens=2048、stream=false，model 环境注入，未提供参数不注入；用户确认 2026-12-04「4 原样本硬断言+8 新造观察」）：样本 1-4 准入原样本（官基 180/127/134/170 取自北京九章官号报告 20261125-102117）硬断言 ±1%（缺陷必复现：渠道实测 183/130=+1.67%/+2.36% 超差）；样本 5-12 自拟（中英混文/长数字/JSON/英文/代码片段/多标点/排期混文/极短——官基缺失，仅判 prompt_tokens 正整数+实测值观察留证，待官基后升级硬断言）；HTTP 非 200 或 usage 异常计失败；软收集末尾汇总断言任一失败即 FAIL；预期当前 FAIL（样本 1/2 超差——缺陷复现），对齐后转 PASS；KimiK31 | P1  |
| K66 | 700K/1M 级超长上下文输入支持与实测标定核验（AGDC2-144） | 验证 700K 与 1M 级长上下文请求被支持：实测 prompt_tokens 达到目标 ±2% 且不超 1,048,576，响应 200 且正文非空 | 原上下文验证仅到 526,311 tokens，700K/1M 请求超时；目标 700,000 与 1,000,000 prompt_tokens 两档（1M 低于声明上限 48,576）。初始以目标一半字符量的安全长度发送混合正文，读取 usage.prompt_tokens 后按比例缩放，每档最多 3 次标定，最终实测落在目标 ±2% 且不超过 1,048,576，同时 HTTP 200+正文非空；stream=false、max_tokens=512 控制输出，单发 900s 硬超时；model 环境注入，其余参数不注入；超时/非 200/usage 缺失均 FAIL；标定历史写入失败信息；KimiK31 | P1  |
| K67 | 未知模型/错误 Content-Type/畸形 JSON 错误契约核验（AGDC2-144） | 按官号行为验证负向请求契约：未知模型 404、错误 Content-Type 200 且 choices 非空、畸形 JSON 400 unexpected end of JSON input | 客户原报告 PARTIAL：未知模型 403、错误 Content-Type 403、畸形 JSON 400；产品经理按官 key 实测修订——未知模型应 404（image2）、错误 Content-Type 应 200（image3）、畸形 JSON 应 400 unexpected end of JSON input（image4）。三场景软收集：未知模型名 this-model-does-not-exist-xyz+max_tokens=8 应 404；合法 JSON 以 Content-Type: text/plain 发送（temperature=1、max_tokens=8、stream=false）应 200+choices 非空；截断 JSON 以 application/json 发送应 400 且错误含 unexpected end of JSON input。model 仅错误 Content-Type 场景环境注入，错误文案全文留证；KimiK31 | P2  |
| K68 | Responses developer 角色不支持应返回 400 参数错误（AGDC2-142） | Responses 首条 developer 消息应按 400 参数错误明确拒绝（不得返回 500），错误体为可解析 JSON 且信息非空 | /v1/responses 转上游 chat 后首条 role=developer 在 encoding_k3.py:689 抛 Unknown message role 'developer' at index 0，预处理未归类为参数错误，最终 HTTP 500 并重试。本阶段按用户指定先按 400 验收：input[0]={type:"message",role:"developer",content:[{type:"input_text",text:"只回复：OK"}]}，max_output_tokens=64，model 环境注入，其余参数不注入；断言 HTTP 400 且为可解析 JSON 错误体、错误信息非空；developer/role/角色关键词仅告警观察。若未来 developer→system 兼容 200，应另行评审调整预期；KimiK31 | P1  |
| K69 | 非法 tool_choice.type 与指定函数思考开关矩阵核验（AGDC2-147） | 覆盖 A 非法类型 400、B 指定开启 400、C chat/messages 200 无思考、C Responses 400：指定 get_weather 的思考开关协议矩阵 | 场景 A：Messages bogus_type+enabled 应 400（test_k 原先未覆盖）；场景 B：Chat/Messages/Responses 指定 get_weather+enabled 均应 400 且错误含 "tool_choice 'specified' is incompatible with thinking enabled"；场景 C：Chat/Messages 指定函数+disabled 应 200 且调用 get_weather、无思考输出，Responses 按纠正后 image6 应 400 同文案。请求按协议映射 function/tool、max_tokens/max_output_tokens=512、非流式；tools 仅 get_weather（city 必填），user「北京今天天气如何？」；model 环境注入，其余参数不注入；软收集末尾汇总断言；KimiK31 | P1  |
| K70 | Responses 达到输出上限时终态必须为 response.incomplete（AGDC2-159） | 验证 max_output_tokens 截断时 response.status=incomplete、incomplete_details.reason=max_output_tokens，且终态事件为 response.incomplete；response.completed 只有在正常写完时才允许出现 | 原始长文请求实测 incomplete_details.reason=max_output_tokens，已证明输出预算截断。请求体按客户原文：input 单条 user 消息「请为社区图书馆写一份完整的志愿者培训手册，分为二十章，每章至少两百个汉字，详细介绍接待读者、整理书籍、借阅服务、活动安排和日常交接。使用自然、友好的语言，直接从第一章正文开始，不要用提纲或简短摘要代替全文。」；stream=true、reasoning.effort=low、store=false、max_output_tokens=1024；model 环境注入，其余参数不注入；断言 HTTP 200、最后一个终态事件为 response.incomplete、response.status=incomplete、incomplete_details.reason=max_output_tokens；出现 response.completed 即失败；GLM-5.3 专用 | P0  |
| K71 | Messages 非流式 JSON Schema 嵌套整数与额外字段约束（AGDC2-150） | 非流式输出应严格为 {"nested":{"n":42}}，n 为整数 42，根对象与 nested 均无额外字段 | 按随附脚本请求 /v1/messages：max_tokens=1024、stream=false、output_config.effort=low、format=json_schema，n integer+enum[42]，两层 required+additionalProperties=false；model 环境注入，其余参数不注入；断言 HTTP 200、json.loads 后精确对象相等、type(n) 严格为 int；KimiK31；仅登记 P1，不加优先级 marker | P1  |
| K72 | Messages 流式 JSON Schema 嵌套整数与额外字段约束（AGDC2-150） | 流式聚合输出应与非流式一致，严格为 {"nested":{"n":42}}，n 为整数且无额外字段 | 与 K71 同原始请求，仅 stream=true、Accept=text/event-stream；按 text_delta 聚合，断言 HTTP 200、SSE Content-Type、message_stop、精确对象与整数类型；KimiK31；仅登记 P1，不加优先级 marker | P1  |
| K73 | Responses apply_patch 应返回 custom_tool_call 而非普通正文（AGDC2-150） | apply_patch 应以 custom_tool_call 返回指定 call_id 和完整补丁 input，补丁不得出现在普通 output_text | 按随附脚本流式请求 /v1/responses：store=false、max_output_tokens=1536、reasoning.effort=low、apply_patch custom grammar；断言 HTTP 200、response.completed，同一项 type=custom_tool_call、name=apply_patch、call_id=apply_patch_0_c1aa7ce1、input.strip()==完整 PATCH，普通正文无补丁；补丁不执行；KimiK31；仅登记 P1，不加优先级 marker | P1  |
| K74 | Responses input_audio 内容块应按官 key 返回 400（AGDC2-168） | Responses 携带完整 WAV input_audio 应返回 400，错误类型为 invalid_request_error，错误信息包含 unknown content part type: "input_audio"，不得按 200 静默剥离音频块 | 非流式原报告请求：input_text 原提示词 + input_audio(data=<WAV>, format=wav)、max_output_tokens=2048；内存生成 0.6 秒 16kHz 单声道 16-bit PCM WAV（19,244 字节、Base64 25,660 字符），不落文件；断言 HTTP 400、invalid_request_error 和官方内容块类型文案，200+NO_MEDIA 为缺陷复现；原始 request id=202612110813587296275528268d9d66g7sheur；KimiK31；仅登记 P1，不加优先级 marker | P1  |
| K75 | Chat 流式 JSON Schema 与 chunk id 一致性（AGDC2-164 / HS1E-FMT-005） | Chat 流式 JSON Schema 输出应严格符合字段与嵌套约束，且同一 SSE 流的 chunk id 唯一一致 | Chat 流式 response_format.json_schema person+strict=true、reasoning_effort=low、include_usage=true；断言 HTTP 200、裸 JSON 五键、name 含张三、age=28、level∈gold/silver、address.city 含北京、zip 为字符串、tags 为字符串数组，全部非空 chunk id 唯一，[DONE] 与 error_events/state_errors 为空；KimiK31；仅登记 P1，不加优先级 marker | P1  |
| K76 | Messages 非流式 output_config.format JSON Schema（AGDC2-164 / HS1E-FMT-008） | Messages 非流式 output_config.format 应真正执行 JSON Schema，输出裸 JSON 且五键及 address 嵌套完全符合约束 | /v1/messages 非流式原 person schema、output_config.effort=low、max_tokens=4096；断言 HTTP 200、裸 JSON 五键及嵌套 address 完整，name 含张三、age=28、level∈gold/silver、address.city 含北京、zip 为字符串、tags 为字符串数组，禁止额外或平铺字段；KimiK31；仅登记 P1，不加优先级 marker | P1  |
| K77 | Messages 流式 output_config.format JSON Schema（AGDC2-164 / HS1E-FMT-009） | Messages 流式聚合输出应与非流式严格 Schema 一致，收到 message_stop 且无 error_events 或状态机回退 | 与 K76 同 person schema，stream=true、Accept=text/event-stream；断言 HTTP 200、message_stop、无 markdown 包裹，聚合正文严格五键且 address 仅含 city/zip，name 含张三、age=28、level∈gold/silver、address.city 含北京、zip 为字符串、tags 为字符串数组，error_events 与块索引回退为空；KimiK31；仅登记 P1，不加优先级 marker | P1  |
| K78 | clear_thinking/preserve_thinking 低频参数拦截概率放大验证（200 次） | 200 次 clear/preserve thinking 请求均应 HTTP 200，任一不支持参数错误或其他非 200 响应即判失败 | 两组各 100 次：A 组 clear_thinking=true、preserve_thinking=false（清除历史而不保留），B 组 clear_thinking=false、preserve_thinking=true（保留历史且不清除），仅传「请只回复 OK」和 model；合计循环 200 次、相邻间隔 500ms，任一同类不支持参数错误或其他非 200 即 FAIL，记录命中轮次、request id、error.type 和原始错误；原始 request id=2026121014222817964085163001085；KimiK31；P0、slow 概率放大场景 | P0  |
| K79 | 命中 cached_tokens 对齐及扩展字段清理（AGDC2-181） | 命中时流式独立 usage 帧、finish/choice usage 及非流式响应顶层 cached_tokens 必须为整数且等于 prompt_tokens_details.cached_tokens（命中值>0）；未命中时顶层与嵌套 cached_tokens 均移除；template_cached_tokens、所有流式 chunk 的 logprobs 及独立 usage 帧 usage 对象内的 prompt_cache_options 均不得出现 | 原请求 temperature=1、reasoning_effort=low、隐式 5m、include_usage、约 3200 字长前缀及「用一句话介绍你自己」；按运行与协议使用唯一前缀，流式/非流式各冷写（cache_write_tokens 仅观察、不阻断命中）与命中一轮；命中时独立 usage 帧、finish/choice usage 及非流式 usage 顶层值必须等于嵌套值且命中>0；原始写入 request id=2026121513384664202899811102350、命中=2026121513385035689005897497127；KimiK31；P0 | P0  |
| K80 | 流式工具闭环 F1、Schema 与最终 receipt 全等（AGDC2-110） | 唯一 P0 工具闭环/流式场景：恰好一次 record_probe，F1=1.0、参数 Schema=100%，最终 receipt 与静态样例原文全等 | 原始 max_completion_tokens=16384、reasoning_effort=low、stream+include_usage、required；record_probe 参数严格 count=0（JSON integer）、enabled=false（JSON boolean）、location.city=Beijing（JSON string），无额外字段；第二步 tool_choice=none，回传实际 assistant 正文/思考/调用 ID 和静态 receipt=09e437328538a15baa685b88，要求 stop、无新调用、最终正文不 Trim 全等；原始 request id=2026113010131251384101967946088 / 2026113010131416577926582356692；KimiK31；P0 | P0  |
| K81 | 工具异常提前结束的缓存 usage 回执兜底（AGDC2-189） | required 工具调用提前终止为 Decode 500、无 finish_reason 或以 length 结束的 200 SSE 时，仍须返回预填充缓存写入响应头和最终 usage，头体均为正整数且一致 | 唯一 16 段长前缀、多轮工具历史、required、隐式 5m、动态 prompt_cache_key、max_completion_tokens=16、stream+include_usage；500 核验 server_error/decode_worker_failed_to_start，200 SSE 核验 [DONE]，finish_reason 仅允许缺失或 length，且无完整工具调用；两种形态均要求 Msh-Usage-Cache-Write-Tokens-5m>0、usage.prompt_tokens>0、usage.prompt_tokens_details.cache_write_tokens>0 且与响应头一致；当前 200 SSE 有头无 usage、500 探针头与 usage 均缺失即 FAIL；超时不重试掩盖；内部计费日志告警不属于黑盒接口可验证范围；KimiK31；P0 | P0  |
| K82 | Schema 工具异常 server_interrupted 与完整用量（AGDC2-189） | maxLength=1 触发工具参数不完整时必须明确 server_interrupted，并返回完整输入、输出、总量和缓存写入计量 | 唯一 16 段长前缀、隐式 5m、动态 prompt_cache_key、required、max_completion_tokens=32、stream+include_usage；500 的 error.code 或 200 的 finish_reason/error.code 必须为 server_interrupted；prompt_tokens>0、completion_tokens>=0、total_tokens=输入+输出、cache_write_tokens>0 且与响应头一致；旧 Decode/无终态、正常 stop/tool_calls 或完整调用均 FAIL；KimiK31；P0 | P0  |
| K83 | Responses input_file(PDF) 不支持应 400 拒绝（AGDC2-119） | Kimi 官方当前实测 HTTP 400 且 error.type/code=invalid_request_error；渠道 200 静默丢弃附件不得通过；error.message 仅留证不判，允许不同模型服务文案不同 | 内存构造带 AGDC2-119 标记的最小合法 PDF，input_file+input_text，model 环境注入，不注入 max_output_tokens/stream/采样参数；断言 HTTP 400 及 error.type/code=invalid_request_error，错误文案不作硬断言，200 一律 FAIL；KimiK31；P0 | P0 |
| K84 | Chat n=0 与 n=1 均按官方返回 200 和正常字符串正文（AGDC2-119） | 图片要求 n=0 应拒绝，但官方当前实测 n=0/n=1 均 200，均返回 1 个 choice、非空字符串 content 和 stop，故按官方验收 | 两种取值分别单发，仅保留 model、messages 与 n；断言 HTTP 200、合法 Chat JSON、choices 长度 1、content 为字符串且非空、finish=stop；缺失/null/空串/数组/非 200 均 FAIL；KimiK31；P0 | P0 |
| K85 | Chat 入口真实 token 计数与窗内请求受理（AGDC2-206） | 真实 999,989 tokens 的窗内请求不得被入口粗估为 1,714,085 后以 1,000,000 阈值误拒，且 usage.prompt_tokens 必须使用真实 tokenize 值 | hello world 重复 499,935 次（保留末尾空格）+max_completion_tokens=1024；断言 HTTP 200、非空 choices、无 context_length_exceeded、usage.prompt_tokens=999,989，400 或虚高计数均 FAIL；KimiK3；P0 | P0 |
| K86 | stop 数组最多 5 个停止序列（AGDC2-215） | 旧上限 4 将合法 5 个停止序列误拒；官方允许 5 个、6 个才拒绝，按官方数量上限验收 | stop-a 至 stop-e 返回 HTTP 200 且 choices 非空；追加 stop-f 返回 HTTP 400 且 error.message 包含 maximum length 5，文案为 maximum length 4 或其他值均 FAIL；KimiK3；P0 | P0 |
| K87 | Chat max_completion_tokens=1048577 超上限放行（AGDC2-215） | Chat 端口超 1M 输出预算被 400 拒绝，Responses 与官方均放行；按官方行为验证正常生成 | 单条 user「你好」+max_completion_tokens=1048577；断言 HTTP 200、非空 choices、无参数错误，正文或思考内容非空，usage.completion_tokens 仅记录；KimiK3；P0 | P0 |


---

## 三、测试执行优先级建议

### P0（上线必测，84 项）

```
A1-A5, A8        基础推理 6 项
B1, B4           高级功能 2 项（B1 思考模式、B4 单工具调用）
B8, B9           结构化输出 2 项
                     多模态 0 项（C 类已降为 P1/P2，仅视觉模型按需评估）
D1, D4, D5, D12  上下文处理 4 项（D4 超长上下文升至 P0，D2/D3/D11 降为 P1）
E1, E4           稳定性 2 项（E1 空输入、E4 特殊字符注入；E2/E3/E5 降为 P1/P2）
F1, F3, F4, F6, F7   API 兼容 5 项（F3 模型列表升至 P0，F7 Responses API 新增）
G1, G4, G5, G6, G7, G8, G9, G12  Chat Completions API 质量评估 8 项（G2 降为 P1，G8 升至 P0）
                     clear_thinking 参数行为 0 项（H 类全部降为 P1/P2，仅做选测）
K1-K3, K5-K7, K10-K14, K16, K18, K20, K22-K25, K27-K29, K36-K40, K42, K45-K55, K57-K59, K61-K63, K70, K78, K79, K80, K81, K82, K83, K84, K85, K86, K87  反馈问题验证 55 项（均 P0，客户报障必测；经使用重要性重划，2026-11-11 用户确认；K49/K50/K51/K52/K53 于 2026-11-20/23 追加；K54/K55/K57-K59 于 2026-11-30 追加；K61 于 2026-12-02 追加；K62 于 2026-12-03 追加；K63 于 2026-12-04 追加；K70 于 2026-12-09 追加；K78 于 2026-12-14 追加，为 slow 概率放大场景；K79 于 2026-12-15 追加；K80 于 2026-12-15 追加；K81 于 2026-12-17 追加；K82 于 2026-12-17 追加；K83/K84 于 2026-12-18 追加；K85 于 2026-12-24 追加，覆盖真实 token 计数与窗内受理；K86 于 2026-12-24 追加，覆盖 stop 数组最多 5 个停止序列；K87 于 2026-12-24 追加，覆盖 Chat 超 1M 输出预算放行）
```

总计 6 + 2 + 2 + 0 + 4 + 2 + 5 + 8 + 0 + 55 = 84 项。

K46（AGDC2-58 · 杭州永沐科技，P0，仅 GLM53FLASH）用户正文与多
轮历史含聊天模版控制词转义核验——消息正文含 ＜think＞B＜/think＞ 字
面量（期望输出 A＜think＞B＜/think＞C）仅输出 "A"：模版渲染未转义
控制词被编码成控制 token 致 ＜think＞B... 提前截断（输入侧编码链
路；修复=sanitize_control_tokens）。5 请求（用户确认 2026-11-25
两批增强）：S1 原样回放单发+S2 构造历史+S3 真实两连发（第 1 发真
实回复作历史，响应含 reasoning_content 时思考一并随历史回放）+S4
构造思考历史（reasoning_content 含控制词字面量思考文本回填——思
考中标签是思考内容本身的文本须作为正文保留，不得被识别为模版思
考标签而丢弃——用户核心语义）——每请求 200+finish 非空+正文非
空+正文包含完整 ＜think＞B＜/think＞ 字面量（S1 仅 "A"=缺陷复现；
S2/S3/S4 历史被吞无从复述=多轮变体缺陷复现）；严格相等与
reasoning_content 留观察。

### P1（选测，71 项）

```
A6, A7, A9-A12              基础推理 6 项
B2, B3, B5, B7, B11         高级功能 5 项
C1, C2, C4, C8, C9, C11     多模态 6 项
D2, D3, D6-D11              上下文处理 8 项
E2, E5-E8                   稳定性 5 项
F2, F5                      API 兼容 2 项
G2, G3, G10, G11            Chat Completions API 质量评估 4 项
H1, H2, H4, H5, H6, H7      clear_thinking 参数行为 6 项
K4, K8, K9, K15, K17, K19, K21, K26, K30, K31, K32, K35, K41, K43, K44, K56, K60, K64, K65, K66, K68, K69, K71, K72, K73, K74, K75, K76, K77   反馈问题验证 29 项（frequency_penalty=-2 防御性钳制/required 工具调用/required 强制调用工具对齐官方/短输入缓存阈值/推理换行停止符生效/图片数超限拒绝/system 消息内嵌 tools 非标结构接受/工具 schema 负向前瞻正则兼容放行/responses 端点校验码输出与 token 计数核验/json_object 嵌套结构完整输出与预算回退核验/temperature 区间校验/关闭思考双路径拒绝/stop 空数组应正常响应（400 拒绝缺陷，chat 单协议）/responses 端点空 input 400 拒绝（对齐官方）/reasoning_effort="none" 应 400 拒绝（code 1210，message 对齐情况警告观察）/response_consistency 输入 Token 官基比对（渠道计数漂移，100 次串行）/短请求输入 Token 逐条官基比对（渠道计数漂移，12 条）/700K/1M 级超长上下文输入支持与实测标定/Responses developer 角色不支持返回 400 参数错误/非法 tool_choice.type 与指定函数思考开关矩阵/Messages JSON Schema 嵌套整数（非流式+流式）/Responses apply_patch custom_tool_call，按客户工单/经重要性重划 P1；K64/K65 于 2026-12-04 追加，K66 于 2026-12-07 追加，K68 于 2026-12-08 追加，K69 于 2026-12-08 追加，K71-K73 于 2026-12-10 追加（仅登记 P1，不添加 pytest 优先级 marker）；K74 于 2026-12-14 追加并沿用该登记方式；K75-K77 于 2026-12-14 追加并沿用该登记方式）
```

### P2（低优，18 项）

```
B6, B10                     高级功能 2 项
C3, C5-C7, C10, C12         多模态 6 项
E3                          稳定性 1 项
                            API 兼容 0 项（早期移除的 response_format/stream 项分别见 B8/B9、A4；F7 为新增 /v1/responses 接口兼容，P0）
G13                         Chat Completions API 质量评估 1 项
H3, H8, H9, H10, H11        clear_thinking 参数行为 5 项
K33, K34, K67               反馈问题验证 3 项（top_logprobs 放行核验/多模态拒绝核验（document/video 应 400 指明类型；audio 对齐官方实测 200/400，chat+msg 双协议）/未知模型、错误 Content-Type 与畸形 JSON 错误契约（未知模型 404、text/plain 200、unexpected end of JSON input 400），按客户工单 P2；K67 于 2026-12-07 追加）
```