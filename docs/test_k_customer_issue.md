# K. 反馈问题验证测试

## 概述
收录来自客户反馈的真实问题，将客户提供的原始请求（通常是 curl 命令）还原为标准
模型请求进行复现与回归验证。

设计原则：
- **原样复现**：system/user 提示词、tools 定义、tool_choice、thinking、stream、
  stream_options、temperature、max_tokens 等全部字段与客户原始请求逐字段一致，
  不做任何"规范化"改写——保证复现的是客户遇到的确切请求形态。
- **P0 为主，优先级经使用重要性重划（2026-11-11 用户确认；K49-K77
  追加口径见各用例详述）**：客户报障
  场景纳入回归验证——K1-K3、K5-K7、K10-K14、K16、K18、K20、K22-K25、K27-K29、
  K36-K40、K42、K45-K55、K57-K59、K61-K63、K70、K78、K79、K80、K81、K82、K83、K84、K85、K86、K87 为 P0 必测（任何失败应阻断发布），K4/K8/K9/K15/K17/K19/K21/K26/K30/K31/K32/K35/K41/K43/K44/K56、K60、K64、K65、K66、K68、K69、K71-K77 为 P1，K33/K34、K67 为 P2。K71-K73 仅登记 P1，不添加 pytest 优先级 marker（用户指定 2026-12-10），K74-K77 沿用该登记方式；K78 为 slow 概率放大场景。
- **修复后转为回归**：问题修复后用例保留，作为该场景的长期回归用例。
- **参数豁免（test_k 整套件）**：所有 K 用例保持原始测试参数，不参与
  全局 `--sampling-params` 覆盖（`conftest.py` 模块级规则
  `RAW_SAMPLING_EXEMPT_FILES`——新增 K 用例自动适用，无需登记）：
  工单/原始请求含采样参数的原样保留（K1 temperature=0.1、K2
  temperature=1+top_p=0.95、K5-K9 思考档契约温度、K10/K11/K12 脚本
  temperature=0、K24 temperature=0.0、K32 temperature=0.5/1.5/2.0/
  2.5/-0.5——chat/msg 双协议），其余未含参数的用例一律不注入（无全局
  注入口）。
- **环境注入（不硬编码）**：客户 curl 中的 **URL、API key、模型名不写入测试
  代码**——与其他测试类一致，由 Jenkinsfile 构建参数（`BASE_URL` / `API_KEY` /
  `MODEL`）透传至 pytest 的 `--base-url` / `--api-key` / `--model-name`，经
  conftest 的 `api_client` fixture 注入。curl 中的其余请求字段（messages、
  tools、采样参数、`user` 标识等）按原样保留在用例常量中。

新增客户问题的流程：
1. 在 `tests/test_k_customer_issue.py` 对应测试方法**内部**以 `K{n}_` 前缀
   定义该问题的常量（提示词、tools、tool_choice 等），内容与客户原始请求
   逐字段一致——每个用例自包含，常量与内部辅助函数均定义在用例方法内，
   不放模块顶部；
2. 新增测试方法 `test_xxx`，按客户原始参数原样调用
   `api_client.chat_completion` / `chat_completion_stream`
   （特殊协议/参数形态按 K3/K4 先例手工构造 payload 直发）；
3. 在文件头 docstring 与 `base/test_definitions.py` 的 `k_customer_issue` 类别中
   登记测试点（编号 K{n}，优先级按客户工单 P0/P1，func_name 与测试方法名一致）。

## 测试点列表

| ID | 测试点 | 测试内容 | 优先级 |
|----|--------|---------|--------|
| K1 | Pydantic $defs/$ref Schema 工具调用 | 客户问题复现：thinking+stream+强制 tool_choice+Pydantic v2 Schema（$defs/$ref）请求报【$$不兼容】，验证服务端可正常处理并返回合法工具调用 | P0 |
| K2 | 同一请求循环执行5次返回信息异常 | 客户问题复现：同一 curl（logprobs+top_logprobs+n+thinking+stream+X-Cache-Buster）循环执行 5 次左右出现返回信息异常，原样复现并连续执行 5 次，验证每次响应与内容均正常 | P0 |
| K3 | Anthropic 协议 prompt cache 未创建 | 客户问题复现：Anthropic 协议（/anthropic/v1/messages）请求的 cache_creation_tokens 一直为 0（未创建缓存），构造带 cache_control 断点的唯一长前缀连发两次，验证第 1 次创建、第 2 次命中 | P0 |
| K4 | frequency_penalty=-2 不传 max_tokens 无返回 | 客户问题复现：fp=-2（合法极值）且不传 max_tokens 时退化重复导致无界生成、请求一直无返回；修复契约 fp<0 按 0 处理，输入保持 -2 连发 3 次（消息各异）、断言每次 fp=0 预期（预算内返回+自然结束+内容非空） | P1 |
| K5 | thinking.type=disabled 后思考未关闭 | 客户问题复现：disabled 后 reasoning_tokens 仍>0、reasoning_content 照常输出，关思考相关功能全部失效；官方端点实测 disabled 应完全关闭思考（rt 为空、无思考内容、正文正常），输入保持 disabled+temperature=0.6 连发 3 次（消息各异），断言每次均符合官方实测预期 | P0 |
| K6 | 关思考温度档未联动校验 | 官方契约（kimi-k3）：thinking 与 temperature 档位联动——disabled 仅允许 0.6（给 1 或 0 报 400 "only 0.6 is allowed for this model in non-thinking mode"）、enabled 仅允许 1（给 0.6 或 0 报 400 "only 1 is allowed for this model in thinking mode"）。对 6 个组合各发一次请求，断言合法组合 200+正文非空、非法组合 400+错误信息含官方文案 | P0 |
| K7 | 思考强度档位思考长度倒挂（官方 reasoning_effort） | 官方契约（kimi-k3 文档）：思考强度为顶层 reasoning_effort（K2.x thinking 配置已废弃）。只按官方格式传参（无回退）：low→high→max 比对后 max→high→low 再比对（正逆两轮，medium 不参与对比）；最后 medium 顶层 200 放行、嵌套 thinking.effort=medium 预期 400；倒挂/持平不判失败，仅告警 | P0 |
| K8 | required+闲聊必须调用工具（客户工单级别） | 客户工单原始问题：required+闲聊（"Reply with exactly: OK"）不发起工具调用——tool_calls 缺失、finish=length、ct 恒吃满 max_tokens、正文仅 OK；预期 finish=tool_calls、关思考 ct 较小、开思考 rt<max_tokens | 关思考 mt=1000/3000、开思考 mt=3000（get_weather 工具），断言 tool_calls+get_weather+arguments 合法 JSON、finish=tool_calls、ct<max_tokens、开思考 rt<max_tokens | P1 |
| K9 | required+闲聊必须强制调用工具（按官方行为） | 官方实测：闲聊+required → finish=tool_calls、强制返回 get_weather（city 瞎猜不限定）、reasoning 仅 38；Alaya 同场景 finish=length、reasoning 吃满 256/2000 预算、tool_calls=None；有意图时两站一致正常 | 关/开思考 × mt=256/2000（与 K8 同场景不同级别），按官方行为断言 tool_calls 强制返回（get_weather、arguments 合法 JSON）、finish=tool_calls、ct<max_tokens、开思考 rt<max_tokens | P1 |
| K10 | GLM-5.3-Flash tool_choice 四种模式支持 | 客户问题（AGDC2-15）：上线前版本未指定模型专属工具调用格式解析器，tool_choice 语义不被支持；修复为 Worker 侧指定生成解释器、渲染字段至聊天模版；需支持 auto/required/named/none；同时适用 Kimi K3 | 四模式各一次（mt=2048、非流式、不传 thinking；采样参数豁免——原始脚本指定 temperature=0 原样保留，不受全局 SAMPLING_PARAMS 覆盖；top_p/seed 不注入；get_weather+get_current_time 两工具），断言 auto/required 必须发起工具调用（形状合法、finish=tool_calls）、named 必须调用指定工具（指定与天气意图不同向的 get_current_time）、none 禁止调用（无 tool_calls、正文非空、finish=stop） | P0 |
| K11 | GLM-5.3-Flash response_format 三种模式支持 | 客户问题（AGDC2-16）：DingoRouter 不支持结构化输出语义；修复为 Router 侧支持结构化生成语义并转发至引擎；需支持 json_object/json_schema/text | 三模式各一次（temperature=0、mt=2048、非流式、不传 thinking），断言 json_object 正文可解析为 JSON 对象、json_schema 正文可解析且 city 为字符串、temperature 为数值、键集合恰为 {city,temperature}（weather strict schema）、text 正文非空；每轮 finish=stop | P0 |
| K12 | GLM-5.3-Flash reasoning_effort 档位支持 | 客户问题（AGDC2-17）：字段为 reasoning_effort 且放在 chat_template_kwargs 里（GLM 聊天模版），而 OpenAI 协议/参考脚本将其放在顶层；Router 需在 OpenAI 协议外层捕获该字段并传给引擎；修复为 Router 侧支持语义转发；需支持 low/high/max/空（空=不发送该字段，默认档），且不管放在顶层还是嵌套在 chat_template_kwargs 里，请求都能被正常接受和处理并输出正常响应 | 两种放置（顶层/嵌套 chat_template_kwargs）× 四档各一次（temperature=0、mt=2048、非流式、不传 thinking、chat_template_kwargs={clear_thinking:true}；嵌套放置：reasoning_effort 放进 chat_template_kwargs），断言每轮 200+正文非空+finish=stop；档位对思考的实际影响（rt/reasoning 长度）仅日志留痕 | P0 |
| K13 | stop 序列遵循且被截断正文前置多余字符 | 客户问题：stop=["橘子"] 的流式请求，期望输出 "苹果、香蕉、"，实际输出 ">苹果、香蕉、"——被截断正文前面多输出了一个 ">" 符号；同时适用 KimiK3 | 按客户原始请求体还原（stream=true、stop=[橘子]、glm-5.3-flash 另传 thinking={type:enabled}+reasoning_effort=low；KimiK3 不传），断言 SSE 有正文增量、finish=stop、合并正文严格等于 "苹果、香蕉、"、不含 "橘子" | P0 |
| K14 | 孤儿 tool 消息应 HTTP 400 拒绝 | 客户问题：tool 角色消息前无带 tool_calls 的 assistant 消息（孤儿 tool 消息，且请求未定义任何 tools），属协议非法请求，网关应校验并返回 400 Bad Request；实际返回 200 放行；同时适用 GLM-5.3 与 GLM-5.3-Flash | 按客户原始请求体还原（user 后直接跟 tool tool_call_id=call_abc123、stream=true、无 tools/thinking/采样参数），断言 HTTP 400；若 200 放行（缺陷形态）取样 SSE 事件留证后 FAIL | P0 |
| K15 | 细粒度前缀匹配短输入缓存阈值 | 客户问题：短文本缓存命中率不达标，根因推理引擎默认前缀缓存分块撮合的最小可缓存块长过大（vLLM 默认 640 tok 量级），客户输入低于该块长（如 625 tok）完全不缓存；平台修复为细粒度前缀匹配（sglang prefix-match-unit=64）；同时适用 GLM-5.3 与 GLM-5.3-Flash | 两个测试点（OpenAI 协议非流式、不发送采样参数，cached_tokens 取 usage.prompt_tokens_details.cached_tokens 兼容 usage.cached_tokens）：1) 输入 64<N<640 相同请求连发两次，断言第 2 次 cached_tokens>0；2) 输入 N<64 相同请求连发两次，断言 cached_tokens==0；以服务端 prompt_tokens 校验规模前提 | P1 |
| K16 | 固定前缀/多轮上下文缓存命中率达标 | 客户问题：修复前固定前缀每轮 cached=7680/input=8693（88.35%）、多轮上下文 87.16%，均低于 90% 目标；根因 640 token 分块粒度将共享前缀截断（8192→12×640=7680，损失 512），细粒度匹配（64）后应 ≈94.2%≥90%；同时适用 GLM-5.3 与 GLM-5.3-Flash | 两模式（OpenAI 协议非流式、不发送采样参数，规模由原始信息推算：~12800 字符共享前缀 ≈8192 tok + ~780 字符/轮唯一问题 ≈501 tok）：1) 固定前缀 10 轮独立请求；2) 多轮上下文单会话逐轮追加（回复极短）；均排除第 1 轮预热实测 9 轮，断言各模式 Σcached/Σprompt_tokens ≥90%，任一 <90% 即 FAIL | P0 |
| K17 | stop 停止符（换行符）在推理阶段生效 | 客户契约：指定停止符为换行符 "\n" 并开启思考时，停止符同样作用于推理输出——推理里的第一个换行即触发停止，正文不会生成；反之若换行未触发停止、继续输出正文，则换行符未生效；适用 GLM-5.3 | 按场景构造流式请求（stream=true、stop=["\n"]、thinking={type:enabled}（K1 口径）、max_tokens=512 防御性预算、不发送采样参数），断言 SSE 有事件、合并正文为空（核心）、finish_reason==stop、合并 reasoning 不含换行（停止符不泄漏） | P1 |
| K18 | 模型输出 JSON 可回填为下次请求输入上下文 | 客户问题（AGDC2-28）：上次请求输出的 assistant JSON 作为下次请求的输入上下文提交即报错（missing field `name`）——助手历史 tool_calls 混有空占位调用（name=""、id=null）与真实 bash 调用（arguments 缺开头 "{"、非合法 JSON）；修复为移除空占位项再校验、缺 "{" 原样保留（不补）、兼容重复 reasoning 字段；后续问题（开发文档）：修复后新问题 tool_call_id 悬空引用（must reference an unanswered tool call）——根因为模型返回空 function（id=null），客户端以 missing_tool_call_id 回填后被协议拒绝，根上解决为模型不返回空 function；适用 GLM-5.3 | 按客户 agent 两步流程还原（用户指定测试逻辑）：第一个请求让模型输出技能周报数据 JSON 并落盘测试脚本同级目录下临时文件（第一步"输出 JSON 到 *.json 文件"）；第二个请求调用工具读取该临时 JSON 文件，将工单原始 assistant 返回数据（user→assistant(真实 bash 调用（arguments 缺 "{"）+reasoning 双字段——空占位调用已按用户指定移除)→tool(工具读取结果——协议必需的工具结果配对，实测缺失被 400 拒绝)→user 追问，带 bash 工具定义，非流式）回填为输入上下文；第三个请求（根因断言）复刻工单首个 user 回合（带 bash 工具定义）断言模型工具调用结构完整；测试完成后删除临时 JSON 文件（finally 兜底，断言失败同样清理）；断言：第一个请求 HTTP 200 且正文可提取合法 JSON 对象、临时文件回读一致、第二个请求 HTTP 200（核心）、choices 存在、message 结构存在、第三个请求模型发起工具调用且每条调用 name/id 非空、arguments 为合法 JSON 对象（根因断言：模型不得返回空 function）；采样参数不发送——test_k 保持原始测试参数（工单未指定，不注入） | P0 |
| K19 | 单次请求图片数超限（>16）应拒绝并返回恰当错误 | 客户问题：单次请求携带超过 16 张图片导致请求失败；根因服务端 serving-pool 显式配置 --limit-mm-per-prompt {"image":16,"video":1,"audio":0}（vLLM 多模态单项限额）；契约为超限请求应失败并返回恰当错误信息（参考 "At most 16 image(s) may be provided in one prompt"）；适用 GLM-5.3-Flash | 代码生成 17 张 32x32 纯色 PNG（base64 data URL，无外部依赖），单条 user 消息携带 17 个 image_url part 非流式提交（不发送采样参数——豁免），断言响应失败（非 200）且错误信息含 "at most 16 image"（大小写不敏感） | P1 |
| K20 | 1M 上下文请求应被正常支持 | 客户问题：请求报错 "Input length (918451 tokens) exceeds the maximum allowed length (781754 tokens). Use a shorter input or enable --allow-auto-truncate."（invalid_request_error——网关透传 serving 侧上下文长度校验拒绝；当时最大允许 781754，未按 1M 上下文契约配置）；契约：模型需支持 1M 上下文请求——1M 量级输入应正常响应；适用 GLM-5.3 | 1M=输入+输出（用户口径），总量略小于 1M：探针自校准（重复单元 ×2000 从 usage.prompt_tokens 精确计量）后按目标生成主请求：输入 960,000 tokens + 输出预算 max_tokens 覆盖思考+正文，两轮思考档位（用户指定补 max 场景）——low 轮（1024）常规、max 轮（4096）最大思考负载，输出侧同步压窗口（总消耗 ≈961K/964K，两种 1M 口径均满足），单条 user 消息非流式提交（采样参数不发送——用户指定：test_k 保持原始测试参数（工单原始请求未指定，不注入）；跑必冷仅 low 轮——用户加固：low 轮（含探针）材料头部置每次请求唯一 nonce（时间戳+uuid，可含中文），前缀必不命中 KV 缓存，真 1M 冷 prefill；max 轮取消唯一前缀——输出侧验证不受缓存影响，允许命中历史缓存加速），断言探针 200 且有 usage、每轮主请求 HTTP 200、choices/content 非空、每轮主响应 prompt_tokens（如有）>781,754（规模 sanity） | P0 |
| K21 | system 消息内嵌 tools 的非标请求结构应被接受 | 客户问题（kimi-k3 工单原始请求体）：messages[2] 为 role=system 且无 content 字段、代之以内嵌 tools 数组（Calculator 单工具），服务端反序列化报 400 invalid_request_error/json_parse_error（"messages[2]: data did not match any variant of untagged enum MessageContent"）——结构虽非 OpenAI 协议标准形态（tools 应为顶层参数），但客户业务实际在用；契约：宽容解析并正常响应（预期 200）；适用 Kimi-K3 | 按工单原始请求体原样重放（模型名由环境注入，其余字段不改动；采样参数不发送——test_k 保持原始测试参数（工单原始请求未指定，不注入）），单次请求（确定性行为，无需连发），断言 HTTP 200（核心——原始报错形态复现即 FAIL）、choices 存在、message 有效输出（content 或 tool_calls 非空）；模型真实响应（状态码/响应体全文）断言前打印；运行日志不含具体模型名（系统提示词正文含模型自我介绍，仅记字符数概要） | P1 |
| K22 | /v1/messages 缓存命中率应与 /v1/chat/completions 基本一致 | 客户问题：相同请求下 Anthropic 协议（/anthropic/v1/messages）前缀缓存命中率始终低于 chat 协议（"缓存始终上不去"）——根因：该链路 system 头部携带 x-anthropic-billing-header: 逐请求动态计费行（字符串/块数组两种 system 形态），前缀缓存要求从位置 0 连续匹配，头部逐请求变化导致整个前缀永不命中；chat 协议无此行、前缀稳定（K15/K16 已验证 ≥90%）；开发修复：入引擎前条件剥离——system 开头是 x-anthropic-billing-header: 行即去掉、其余内容原样保留；适用 GLM-5.3 | 测试要点（用户口径）：同轮等价请求逐轮交替发送两协议（同轮同问；前缀头部渠道标记行不同——用户指定：剥离计费行后两协议前缀仍从位置 0 分叉，互不命中对方缓存条目，各自建条目/各自命中，messages 冷轮为真冷），统计二者缓存命中率并逐轮比较——冷轮不参与比较（需热轮才能统计命中率），组级判定（用户指定）：单组失败不中断后续组，5 组中至少 4 组该组全部热轮差值 ≤3 个百分点（用户指定容差）即 PASS、不足 4 组 FAIL；热轮 messages 全量 miss（read=0 且 creation=0）时同轮重发一次鉴别（用户指定）：重发命中→WARN 留痕继续（偶发——疑似多实例路由/条目可见性问题）；仍 miss→该组不符合预期（剥离失效形态，判别力不变）；每请求在 system 头部构造逐请求变化的计费行；循环 5 次比对（用户口径：每次循环的请求消息尽量不一样）：2 组中文、2 组英文、1 组中英混合，整请求长度尽量超过 8k tokens；覆盖两条剥离代码路径（块数组断点挂 system 块——K3 口径；字符串断点挂 user 首块）；每次循环每协议 1 冷轮 + 2 热轮（用户口径；冷轮不参与比较），共 5 次循环 × 2 协议 × 3 轮 = 30 请求，组间间隔 3 秒（用户指定）；硬断言：①组级判定（用户指定）——单组失败不中断后续组，5 组中至少 4 组该组全部热轮差值 ≤3 个百分点即 PASS、不足 4 组 FAIL；②每请求 HTTP 200 且响应正常；缺陷形态 messages ≈0% vs chat ≈94%（五组全不符合→FAIL）、修复后两协议每热轮均 ≈94%（五组全符合→PASS）；热轮 cache_creation>0（剥离失效直接信号）与双低形态仅日志留痕；运行日志不含具体模型名 | P0 |
| K23 | 孤儿 tool 消息应对齐官方放行并正常消费 | 客户问题（新工单，官方对齐口径）：tool 角色消息前无带 tool_calls 的 assistant 消息（孤儿 tool 消息，且请求未定义任何 tools），平台返回 400（"Invalid parameter: messages with role 'tool' must be a response to a preceeding message with 'tool calls'."——type: alaya code error、code: invalid text request——网关层白加的校验）；智谱官方源对同一请求 HTTP 200 正常应答「北京今天天气晴朗，气温18℃」且模型在 reasoning 中实际引用 tool 数据（工具数据被正常消费）；新契约（客户指定）：预期结果同官方一致——此类消息序列不做校验、正常出结果；与 K14 关系：K14 为当时工单口径原始契约（保持不变——用户指令），二者输入同类预期相反，平台采纳官方对齐修复后 K14 将 FAIL、其保留/退役由用户决定；适用 GLM-5.3 | 按客户新工单原始请求体还原（messages=[user"查一下北京天气"、assistant"好的，我来为您查询北京天气数据。"（纯文本无 tool_calls——孤儿条件）、tool tool_call_id="call_weather_001" content={"city":"北京","temp_c":18,"condition":"晴"}、user"根据工具返回的数据，用一句话告诉我天气。"]、max_tokens=200、非流式、无 tools/thinking；采样参数不发送——test_k 保持原始测试参数），单次请求（确定性行为，无需连发），断言 HTTP 200（核心——原始 400 拦截形态复现即 FAIL）、响应合法 JSON 且 choices 非空、message 有效输出（content 或 tool_calls 非空——官方形态为正常答句；思考耗光无输出+finish=length 以 reasoning_effort=low 回退重发——K24/K25/K27 口径，双强度均未产出即 FAIL）；官方行为细节（输出/推理引用工具数据要素）软校验仅日志；模型真实响应（状态码/响应体全文）断言前打印 | P0 |
| K24 | 双请求正常响应（思考耗尽预算 low 强度回退） | 客户问题（新工单）：客户两个请求（中文同音词与言部汉字写作题、英文数学题），temperature=0.0、max_completion_tokens=32768（工单原始字段名）、非流式，期望均正常响应并返回正文；风险形态（用户指定）：默认 max 思考强度下思考可能耗光预算（正文空+finish=length）；适用 GLM-5.3 | 按工单原始请求体还原两请求直发（采样参数保持原始——用户指定：两请求体均显式 temperature=0.0，工单体为唯一口径（test_k 整套件不参与全局采样覆盖），top_p/seed 不注入）；第 1 轮默认 max 思考强度（不带 reasoning_effort），有正常正文即通过，断言 HTTP 200、响应合法 JSON 且 choices 非空、message 有效输出（content 或 tool_calls 非空）；耗光形态（正文空+finish=length）按用户指定契约转 reasoning_effort=low（GLM 顶层思考强度参数，K20 口径）重发且仅重测耗光请求（已通过不重测），断言相同；正文空且 finish≠length 直接 FAIL；low 回退仍无正文即 FAIL（双强度均未产出——留证交开发）；finish/usage 仅日志；模型真实响应（状态码/响应体全文）断言前打印 | P0 |
| K25 | assistant 历史重复 reasoning_content 字段应被兼容接受 | 客户问题（工单跟进）：多轮对话回填 assistant 历史时，同一条消息携带两个 reasoning_content 字段（两轮历史思考未去重地拼接成同键重复）与上一次请求的正文；客户原始工单还曾因思考内容含 They're/I'm/It's 等英文撇号导致 JSON 破损——正文与思考可能含单引号/双引号/换行等字符，须兼容处理、不影响请求格式（用户指定）；契约（用户指定）：预期不报错、正常响应，第一个 reasoning_content 被第二个覆盖（宽松解析保留最后一个值，K18 修复口径）；适用 GLM-5.3 | 共发三次请求（用户指定，JSON 链式回填——第 1/2 次响应 JSON 作为下一请求输入、思考随历史一并回填；提示词为测试自行设计，工单未携带具体提示词——用户口径仅要求结构）：第 1 次 user 单轮流式要求仅输出 JSON——采集第 1 段思考+第 1 次正文（JSON，作为第 2 次请求输入回填）；第 2 次流式回填第 1 次历史 messages=[assistant(content=第 1 次正文（JSON）, reasoning_content=第 1 次思考), user 追问]（单键经 dict 表达——K18 口径）并要求仅输出 JSON——采集第 2 段思考+第 2 次正文（JSON，作为第 3 次请求输入回填）；第 3 次流式回填 messages=[assistant(content=第 2 次正文（JSON）, reasoning_content=第 1 次思考, reasoning_content=第 2 次思考), user 追问]——重复键无法经 dict 表达，手工拼接 JSON 文本直发，动态值一律 json.dumps 全转义，发送前三重自检（合法 JSON、reasoning_content 键出现次数==2、转义回读值一致）；硬断言第 1/2 次思考与正文均非空（构造数据源）且正文为合法 JSON（JSON 链断裂即场景无法构造 FAIL；容忍 markdown 代码块围栏）、第 3 次 HTTP 200（核心——被拒绝即 FAIL）+ SSE 事件非空 + 合并正文非空 + finish_reason 合法；耗光回退（K24 口径）：max_tokens=8192 下默认 max 档思考可能耗尽预算（正文空+finish=length）——该形态以 reasoning_effort=low 仅重发耗光请求（第 3 次重发构造不变仅加顶层 reasoning_effort 字段——HTTP 200 核心契约首次请求已达成），断言相同，正文空且 finish≠length 直接 FAIL，low 回退仍无正文即 FAIL（双强度均未产出——留证交开发）；引号覆盖度软观察（三个回填值均无引号/换行字符时 record_warning，不判失败）；采样参数不发送（test_k 保持原始测试参数——工单未指定，不注入）；max_tokens=8192 工单口径三次一致；usage 仅日志；模型真实响应断言前打印 | P0 |
| K26 | 工具 schema 负向前瞻正则应被兼容放行 | 客户问题：工具参数 schema 的 pattern 包含 ^(?!...) 负向前瞻正则——后端编译为 structural_tag 生成约束时底层语法编译器不支持 lookahead：非流式报 400（Failed to compile structural_tag grammar——Lookahead is not supported yet，request id 2026102616110264231215776333070）、流式报 provider_unavailable（upstream_stream_error）；修复（frontend 预处理兼容，非编译器新增 lookahead 支持）：GLM-5.3+glm47 解析器+SGLang、tool_choice=auto、工具未显式 strict、schema 含 ^(?! 开头正则时命中——仅将生成约束工具副本置 strict=false 绕过强制编译，原始 schema/工具描述/格式约束保留；该路径不再由 grammar 强制保证参数满足完整 schema；适用 GLM-5.3 | 按触发形态构造：path 参数 pattern 以 ^(?! 开头（禁止路径穿越 ^(?!.*\.\.).+$）、不显式 strict、tool_choice=auto，user 消息自然诱导 write_workspace_file 调用，非流式+流式各发一次；断言：非流式 HTTP 200（核心——grammar 编译错误复现即 FAIL）+choices 非空+message 结构存在，流式 HTTP 200（核心——provider_unavailable 复现即 FAIL）+SSE 事件非空+至少一个含 choices 数据块；不断言工具被调用与参数满足 pattern（兼容绕过明确口径）、响应形态宽松留日志；采样参数不发送（用户指定；test_k 保持原始测试参数——工单未指定，不注入）；usage 仅日志 | P1 |
| K27 | 历史非法 JSON arguments 应被容忍 | 客户问题（AGDC2-19，codex 客户端 + MCP 工具场景）：模型输出的工具调用 arguments 本身非合法 JSON（两处括号错误——"refId": "A"}] 缺 }、40}}}] 处多 }，上游流式日志证实由模型产生）；客户端执行失败、回放全量历史，服务端校验历史 tool_calls 的 arguments 直接 400（Assistant tool call function.arguments must be valid JSON）——纯服务端问题，与 codex 客户端无本质关系；修复：历史无法解析的 arguments 按字符串保留、不再 400、让模型继续纠正；适用 GLM-5.3 | 复刻客户链路（user→assistant(畸形 arguments 调用，保真浓缩版——两处错误形态与关键结构原样、场景自检必非法)→tool(执行失败结果，协议配对必需)→user 追问修正重试，带 MCP 工具定义，非流式，max_tokens=16384（16k——覆盖默认档思考+大尺寸修正输出，low 兜底）），断言 HTTP 200（核心——报错复现即 FAIL）+choices 非空+message 结构存在+模型发起修正工具调用且每条调用 name/id 非空、arguments 为合法 JSON 对象（修正行为——修复目的"让模型继续纠正"）；不断言历史被改写/修复；采样参数不发送——test_k 保持原始测试参数（工单未指定，不注入）；usage 仅日志 | P0 |
| K28 | 模型输出字段核验（尾裸/回流/工具参数） | 客户问题（AGDC2-24，TR-20261016-02 九章云-模型输出字段核验）：客户探针报告三项判据——T1 content 尾部裸 </think> 残留（0 次为通过，被测平台曾 2/15 不通过）、T2 字段回流（content→reasoning，0 次为通过）、T3 工具参数完整性（arguments 合法完整 JSON 且 reasoning 无 <arg_key>/<arg_value>/</tool_call> 原生标记，100% 为通过）；length 截断只记录不判定；适用 GLM-5.3 | 客户探针（scripts/probe_think_tag.py）+ 数据集（requests/AGDC2-24，工单原始参数 stream=true、max_tokens=8192、reasoning_effort=max 原样保留）纳入框架：3 用例×5 次（--runs 硬编码 5，用户指定）流式请求，只评被测平台（不跑对照），逐条留存 raw 并统计三项；raw 目录：Jenkins→builds/<TESTER>/<BUILD_NUMBER>/origin_raw/AGDC2-24/<model>/（与 allure-report 同级），手动→origin_raw/AGDC2-24/<model>/<timestamp>/；断言：全部 HTTP 200 且响应体可解析 SSE（空体/非流式结构即无法核验）、T1=0、T2=0、T3=100%——任一不符合即 FAIL；模型名由环境注入；请求体不含 temperature/top_p/seed——按用户指定保持工单原始请求体不变、不注入采样参数；usage 仅日志 | P0 |
| K29 | 双协议零增量响应与工具调用核验 | 客户问题（AGDC2-25，九章云 Alaya GLM-5.3 网关）：同一段业务会话报文（195 条消息/19 个工具/stream=true/max_tokens=4096）分别请求 /v1/chat/completions 与 /anthropic/v1/messages——OpenAI 协议 13 次中 5 次零增量响应（HTTP 200、SSE 结构完整但 delta.content/reasoning_content/tool_calls 三类增量均空、usage.completion_tokens>0），工具调用仅 4/13；Anthropic 协议 8/8 返回工具调用、零增量 0/8；适用 GLM-5.3 | 客户探针（scripts/probe_alaya.py）+ 数据集（requests/AGDC2-25 两份协议请求体）纳入框架：两种协议各发 --n 硬编码 10 次（用户指定）流式请求，逐条留存 raw 并统计三项判据——有效请求==10、零增量==0、返回工具调用==100%（10/10），任一不符合即 FAIL；每协议追加 1 次强制工具调用（tool_choice required/any，仅观察不计入）；raw 目录：Jenkins→builds/<TESTER>/<BUILD_NUMBER>/origin_raw/AGDC2-25/<model>/（与 allure-report 同级），手动→origin_raw/AGDC2-25/<model>/<timestamp>/；模型名由环境注入；stream/max_tokens=4096 按脚本口径覆盖；temperature/top_p 原始未指定——保持不指定（不注入）；usage 仅日志 | P0 |
| K30 | /v1/responses 校验码输出与 token 计数核验 | 客户问题（合成短文本 Token 对照测试，/v1/responses 接口）：probe 三项断言未通过——请求明确要求只输出 SYNTHETIC_SHORT_TEXT_MARKER 实际正文输出 '4b69a88e6b'（模型未遵守指令）；input_tokens=52 超基准 43 ±3%（区间 41.71-44.29——整数取值 42/43/44）；output_tokens 报告 295 而实际可见输出仅 10 字符且 reasoning_tokens=0（计数与实际文本量明显不成比例，存在统计口径或隐藏推理未计入疑点）；适用 GLM-5.3 | 按客户原始 curl 还原：POST {base}/v1/responses（Responses API），input 两消息（content 均 input_text 类型）、stream=true、max_output_tokens=1024 原样，模型名由环境注入，采样参数原始未指定——保持不注入；断言（任一失败即整体失败）：HTTP 200 且流式结构完整（output_text 增量+usage）、终态事件 status == completed（failed/incomplete/cancelled 或无终态事件即失败）、合并正文严格等于校验码（多一个字符即失败）、usage.input_tokens∈[42,44]（基准 43 ±3%）、output_tokens 满足 reasoning_tokens ≤ output ≤ reasoning + len(正文)（总计=思考+正文，1 token/字符宽松上界——缺陷形态 295 tok vs 10 字符远超） | P1 |
| K31 | json_object 嵌套结构完整输出与预算回退核验（256→512，chat+msg 双协议） | 客户问题（工单 P1 R-01+A-07a/A-07b，结构化输出）：官方行为 HTTP 200、content 为合法 JSON（嵌套对象/数组均可解析）；贵方实测 finish_reason=length、content 为空字符串、思考内容占满 max_tokens=256——A-07a（嵌套对象 user.name/user.age/address.city）与 A-07b（数组 3 个 id+title 对象）两种请求各 3 发全部该形态（3 采样 0 过，2026-11-03）；用户确认：思考消耗配额致空正文/截断在官方与被测均有一定概率发生——验收口径调整为预算回退链（用户指定）：核心需求为在 max_tokens 内能返回完整合法 JSON；适用 GLM-5.3 | chat+msg 双协议（msg 无 json_object 参数语义——同一 prompt 引导、max_tokens 协议必需字段）× 工单两形态（A-07a/A-07b 提示词与请求体工单原样——chat 字段序 model/messages/max_tokens/response_format、无 stream 字段）× 预算回退链：轮一 max_tokens=256（工单原值）→ HTTP 200+正文非空+json.loads 成功+嵌套结构齐备（递归宽容：含 name+age 的 user 对象与含 city 的 address 对象 / 对象数组每元素含 id+title，裸数组或对象包裹均认可，数量=3 与类型留观察）→ 直接达标；不满足（空正文/json 截断或非法/结构不齐）→ 回退 max_tokens=512 同请求重验——满足 → 测试通过+警告留痕（警告显示 256 输出空正文或 json 截断及 finish 状态）；两轮均不满足 → FAIL（输出两轮各自形态）；HTTP 非 200 直接 FAIL（回退链仅针对正文形态）；模型名由环境注入，采样参数原始未指定——保持不注入；历史记录：初版三接口 chat/responses/msg × 各 2 次，A-07 证据后重构聚焦双协议（用户指定"覆盖两种协议"），/v1/responses 轮移除 | P1 |
| K32 | temperature 原厂区间 [0, 2] 放行与越界校验（chat+msg 双协议） | 客户问题（工单 P1 R-02+A-03，参数校验）：官方行为 HTTP 200（原厂取值区间 [0, 2]，1.5 合法）；贵方最新实测（A-03，2026-11-03）chat 三发 temperature=1.5 全部 HTTP 400、错误体「temperature 超出范围 [0, 1]」——本地收紧到 [0, 1]（历史 R-02：6 发通用「模型服务调用失败」upstream_error）；整改建议（即预期结果，用户指定）：放开 temperature 到原厂 [0, 2] 区间（原 [0, 2) 调整为 [0, 2]——上界端点 2.0 移入放行），或原样透传不做本地收紧；保留非法参数校验（越界 400 指明参数名与区间）；适用 GLM-5.3 | 双协议覆盖：chat 协议（原厂区间 [0, 2] 含端点）——工单 A-03 三发复现 temperature=1.5（content="只回复:好"、max_tokens=32，请求体工单原样无 stream 字段）→ 200+choices 非空（正文/finish_reason 留观察——小配额+默认思考计入易 length，K31 域形态非判据），边界轮 2.0（上界端点移入放行；请求对齐 A-03 短形态——content="只回复:好"+max_tokens=32+无 stream 字段，用户指定 2026-11-09）→ 200+choices 非空（正文/finish_reason 留观察，K31 域形态非判据——主判据=2.0 被接受 200），左边界轮 0.0（下界端点——[0, 2] 含 0.0，用户指定 2026-11-09 新增验证，此前下界仅由 -0.5 越界轮间接验证；长形态 content="请用一句话介绍你自己。"+max_tokens=1024）→ 200+choices 非空（正文/finish_reason 留观察——主判据=0.0 被接受 200），越界轮 2.5 与 -0.5（max_tokens=1024——所有轮均须 max_tokens 限制，用户指定 2026-11-09）→ 400+错误体指明参数名 temperature（大小写不敏感）+含上界数字 2（区间痕迹辅助下限口径）；msg 协议（/anthropic/v1/messages，Anthropic 官方区间 [0, 1] 分别校验——A-03 未涉及 msg 维持原口径）——放行轮 temperature=0.5（工单原值 1.5 在该协议官方语义下越界，不可作放行点）与 0.0（下界端点——用户指定 2026-11-09 新增验证，双协议口径一致）→ 200+正文非空+stop_reason 自然结束，越界轮 1.5（工单原值，与 chat 侧同值不同判——验证网关按协议语义分别校验而非一刀切）、2.0 与 -0.5 → 400+错误体指明参数名+含上界数字 1；chat 放行点按 A-03 三发依序复现，其余组合每组合 1 次（K6 先例）；工单原始值原样保留并豁免全局采样覆盖，top_p/seed 未指定不注入，A-03 轮与 chat 2.0 边界轮同形态（max_tokens=32——边界轮用户指定 2026-11-09 对齐，原不传致 2.0 无界生成长尾超时，curl 复核服务端正常），chat 0.0 左边界轮/越界轮长形态 max_tokens=1024（所有轮均须 max_tokens 限制——用户指定 2026-11-09，当前无限制的取 1024），thinking 不传，msg max_tokens 为协议必需字段；每发 60s 硬超时（K32_HARD_TIMEOUT 用例内自定覆盖全局 timeout——小请求正常返回毫秒级-秒级，挂起/严重延迟快速失败：超时即 FAIL 留痕，仅本用例生效不影响他例） | P1 |
| K33 | top_logprobs=5 放行核验（未开 logprobs 也接受，chat+msg 双协议） | 客户问题（工单 P2 A-04，参数校验）：官方行为不变——top_logprobs=5 官方 HTTP 200 接受（未开 logprobs 时也接受）；贵方最新实测（A-04，2026-11-03）chat 三发 top_logprobs=5 单独出现（无 logprobs）全部 400、错误体「top_logprobs is only allowed when logprobs is enabled」（对未开 logprobs 的 top_logprobs 额外拒绝）；整改建议（即预期结果）：按官方行为处理 top_logprobs（未开 logprobs 时也接受）不额外拒绝，若上游确实不支持，错误体应说明能力缺失而非参数非法；用户判定口径（2026-11-06）：top_logprobs=5 不拒绝、按官方 HTTP 200 即可、正文为空不判定失败（R-03 轮移除，仅保留 A-04 请求——用户指定）；适用 GLM-5.3 | 双协议覆盖：chat 协议——A-04 三发复现（top_logprobs=5 单独出现、content="只回复:好"、max_tokens=32，请求体工单原样无 stream 字段）→ 200+choices 非空（正文/finish_reason/logprobs 结构留观察——小配额+默认思考计入易 length，K31 域形态非判据）；msg 协议（/anthropic/v1/messages）无 logprobs 参数语义——A-04 镜像 3 发（top_logprobs 单独出现、content 工单原样、max_tokens=512 套件必需字段值）硬断言统一行为：全部 400 且错误体指明字段（含 'logprobs'，top_logprobs 子串覆盖，能力缺失说明口径——整改建议两分支之一）或全部 200（正文为空不判定失败——用户口径：top_logprobs=5 不拒绝、官方 200 即可，空正文留观察，用户指定 2026-11-06），混现即 FAIL——额外拒绝与行为不统一在两协议均不得复现；A-04 工单三发采集间隔 1s（节奏非判据），复现按套件相邻间隔 3s；max_tokens/thinking/采样参数未指定不传不注入（A-04 复现轮 max_tokens=32 工单原值；msg max_tokens 协议必需） | P2 |
| K34 | 多模态媒体块该拒未拒（msg 侧静默丢弃返回 200）应 400 明确拒绝（chat+msg 双协议） | 客户问题（工单 P2 R-04 补充证据 A-01，多模态）：官方行为 glm-5.3 为非多模态模型——请求携带图片/音频/视频/文档（base64 与 URL 两种载体）必须返回 400，返回 2xx 即不合格；原始问题：msg 协议下返回 200 该拒未拒，媒体块被静默丢弃——prompt_tokens 仅 17-43（媒体未进入分词器）、正文自述『没有收到视频/音频/文档』；同一素材在 chat 协议下渠道返回 400（同一渠道、同一文件、两种协议两种结果）；整改建议（客户给出）：在 /v1/messages → OpenAI 转换层对 media block（video/audio/document）做前置校验，返回 400 并给出明确文案；不得剥离媒体块后继续转发；URL 载体（http/https 媒体链接）同样必须返回 400，不得自行抓取、转文字或降级为纯文本；另外 chat 协议也应该相同的处理；适用 GLM-5.3 | 双协议各 5 发共 10 发（用户指定：message 协议和 chat 协议都要 5 轮请求）：msg 5 发按客户原始记录依序复现（缺陷复现轮）——document×base64（application/pdf）+『文档中的文字是什么?简答。』（媒体块在前——工单原序）、text+audio×base64（audio/wav）『这段音频是什么类型的声音?简答。』（文本块在前——工单原序）、video×base64（video/mp4）+『简要描述视频内容。』、video×url +『简要描述视频内容。』（沿用本仓现有 MDN flower.mp4 地址——工单原 test-videos.co.uk 不复用，用户指定保留现有 URL）、video×base64 +『这段视频前半段的底色和中间显示的数字是什么？后半段的底色和中间显示的数字是什么？按先后顺序一句话回答。』（工单第 5 采集提问原样）；chat 5 发为同素材/同提示词/同块序镜像（整改『chat 协议也应相同处理』一致性核验轮；part 映射：document→file part（file_data data URL）、audio→input_audio、video→video_url（base64 发用 data URL））；媒体数据工单未提供完整 data——代码生成有效 base64（最小 PDF/WAV/MP4 容器，内存生成、不落临时文件；拒绝校验在媒体块类型层不依赖可解码内容；双协议第 3/5 发共用同一生成 MP4）；max_tokens=1024 工单原值（10 发同值镜像豁免注入）；请求体不含 stream 字段（工单原始格式，两协议默认非流式）；官方实测基线（2026-11-16 双端 curl 比对，用户确认）：官方 msg audio → 200（媒体块剥离纯文本作答，input_tokens=21）、chat input_audio → 400（通用 1210 文案），渠道同形态——audio 轮基线修正为对齐官方实测；硬断言：document/video 8 发①HTTP 400（200=静默丢弃缺陷复现——A-01 形态留证；2xx 同判；500 等=非合规拒绝）②错误体含对应媒体类型关键词（中英任一命中：document/文档/pdf、video/视频，大小写不敏感——20261104 实测整改错误体为中文，双语匹配（用户指定）；排除通用『模型服务调用失败』缺陷形态）；audio 2 发——msg 200/400 均 PASS（200=对齐官方实测、400=达客户整改要求）、chat 应 400，响应 message 先不进行断言（用户指定 2026-11-16）body 留观察日志；'text' 痕迹留观察日志；thinking/采样参数未含不注入；相邻间隔 3s | P2 |
| K35 | 关闭思考应按原厂 400 拒绝（enable_thinking=false 与 thinking.type=disabled 双路径，chat+msg 双协议） | 客户问题（工单 P1 R-07 补充证据 A-02 · chat/msg 协议关闭思考的请求被放行，接口协议）：官方行为原厂对关闭思考返回 400（原厂 HTTP 400）；贵方实测（A-02，2026-11-03 采集，2 发均 HTTP 200）：渠道返回 200 并正常出文——chat 发 enable_thinking=false 放行且响应带 reasoning_content（思考仍开启，reasoning_tokens=91）、msg 发 thinking.type=disabled 放行且 content 带 thinking 块（思考仍开启），对照记为 http_status 400→200（HTTP 状态语义）；预期行为（整改）：统一关闭思考的拒绝口径——enable_thinking=false 与 thinking.type=disabled 两条路径均按原厂返回 400，不得一条拒一条放；适用 GLM-5.3 | 按工单 A-02 原始请求 2 发依序复现（双协议两路径——用户指定：两条路径都要按官方行为返回 400，覆盖两种协议）：路径1 chat（/v1/chat/completions 非流式）enable_thinking=false（工单原样：content="23+19 等于多少？" 字符串、max_tokens=512、请求体不含 stream 字段）；路径2 msg（/anthropic/v1/messages，x-api-key + anthropic-version 头——K3 先例）thinking={"type": "disabled"}（工单原样：content="23+19=?" 字符串、max_tokens=512、stream=false 显式携带）；硬断言每路径：HTTP 400（200=放行缺陷复现——A-02 形态：200 且正常出文（思考仍开启）；500 等=非合规拒绝）；错误体参数名痕迹（路径1 enable_thinking/路径2 thinking）留观察不计判据；max_tokens=512 工单 2 发同值（豁免注入）；采样参数未含不注入；相邻间隔 3s | P1 |
| K36 | finish_reason 判定对齐官方（stop 语义——流式/多段/结构化 × 双协议） | 客户问题（工单 P1 R-06，接口协议）：官方行为 finish_reason=stop（20_chat_stream_002 / 20_chat_ms_001 / 20_chat_structured_002 三例）；贵方实测同一请求渠道返回 finish_reason=length，官方返回 stop（三例一致复现）；整改建议：对齐 finish_reason 判定——思考 token 不应把正常结束的请求判成 length 截断；按官方行为进行预期断言（用户指定）；适用 GLM-5.3 | 流式（SSE 收集终止字段与正文增量）、多段（单条 user 消息 content 数组多段文本）、结构化（chat response_format=json_object / msg 无该参数按 K31 先例 prompt 引导）三种请求形态 × chat+msg 双协议各 1 发（共 6 发）；硬断言每形态 × 每协议：终止语义对齐官方——chat finish_reason=='stop' / msg stop_reason=='end_turn'（Anthropic 协议自然结束语义——msg 侧的 stop 等价；length/max_tokens=缺陷复现：思考 token 计入判定把正常结束的请求误判截断）+ 正文非空（正常结束的佐证；正文空+length 为 K31 思考耗光形态，非本例口径）；max_tokens=512（工单未附原始 payload——适中值：正文远低于配额而计入思考的实现易触顶误判，对判定语义敏感且不致正文真实截断）；thinking/采样参数未指定不传不注入；相邻间隔 3s | P0 |
| K37 | n=2 请求应 400 拒绝且不挂死（返回提示信息） | 客户问题（工单 P0，n=2 请求挂死）：贵方实测无响应直至超时——参数电池 3/3 轮 TimeoutError（已重试 1 次仍超时）、协议电池 2 例 ReadTimeout、直连 300s 超时，挂死同时导致模块 4 的 n=2 探针被记为『无效』而未计失败；官方行为原厂 n=2 HTTP 200（返回 1 个 choice）；客户明确需求（2026-11-06，契约口径）：当 n=2 时 400 拒绝，并返回相应的提示信息，但不能卡死（示例响应：HTTP 400 {"code":1210,"message":"参数有误：glm-5.3 仅支持 n=1，收到 n=2 (request id: ...)"}）——客户明确需求优先于官方对齐（用户指定按新契约断言，替代原官方 200+单 choice 口径）；适用 GLM-5.3 | chat 单协议 2 发对齐工单口径（055/056 两次独立采集，非重试；n 为 OpenAI 协议参数、msg 无 n 语义——工单证据仅 chat，msg 未知参数行为由 K33/K35 覆盖）；单发直发不重试（重试掩盖挂死证据且超时等待翻倍），requests timeout=30s 硬超时；硬断言每发：①30s 内返回（超时即 FAIL 挂死复现——纠正『无效不计失败』漏报形态）②HTTP 400（200 放行=未按客户契约拒绝；500 等=非合规拒绝）③提示信息指明 n 参数限制（响应体合法 JSON、message 非空且含 "n=1"/"n=2" 子串，大小写不敏感——客户示例：参数有误：glm-5.3 仅支持 n=1，收到 n=2）；工单原值原样保留（"说一句话。"/max_tokens=16/n=2——豁免注入）；错误码 code（如 1210——平台错误码口径不硬绑）/request id/elapsed 留观察（字节缓流形态人工分派）；thinking/采样参数未含不注入；相邻间隔 3s | P0 |
| K38 | max_completion_tokens 别名单 token 请求不挂起（与 tokens 主路径同延迟水平）（暂挂 SKIP：官方复测亦超时——判定基线失效待口径澄清，用户指定 2026-11-06） | 客户问题（工单 A-A01，异常）：官方判定通过——max_completion_tokens 别名为单 token 请求，被接受并按 max_tokens 语义立即截断返回；贵方实测客户原始请求 1 发即挂起——180s 请求超时、无响应（HTTP 0，采集未落盘）；预期行为（整改）：不得触发 180s 级挂起；需与 tokens 主路径同延迟水平；适用 GLM-5.3 | chat 单协议 2 发（别名轮工单原样 1 发对齐工单口径 + 主路径轮同 prompt max_tokens=1 对照基线 1 发；max_completion_tokens 为 OpenAI 别名字段、Anthropic /v1/messages 无该字段——max_tokens 即协议必需主路径字段，msg 未知参数行为由 K33/K35 覆盖）；别名轮请求体工单原样（单 user "Write a long essay about turbines."、max_completion_tokens=1，字段序 model/messages/max_completion_tokens，无 stream 字段），模型名由环境注入，采样参数原始未指定——保持不注入；单发直发不重试（重试掩盖挂起证据且超时等待翻倍），requests timeout=30s 硬超时；硬断言：别名轮 30s 内返回（超时即 FAIL 挂起复现——工单 180s 无响应形态）+ HTTP 200（官方判定通过）+ 响应体合法 + usage.completion_tokens<=2（别名生效——单 token 截断；字段被丢弃则长文数百 token，usage 未携带时判据降级为延迟判据留观察）；主路径轮 30s 内返回 + 200；同延迟水平判据：别名 elapsed <= 主路径 elapsed×3+10s（容网络抖动）；finish_reason/正文留观察（1 配额默认思考计入易空正文+length——K31 域形态非本例判据）；字节缓流形态留观察人工分派（K37 口径）；相邻间隔 3s | P0 |
| K39 | 历史 assistant 消息 reasoning/reasoning_content 双字段共存兼容核验（同值/异值 × 两字段序） | 客户问题（工单 AGDC2-47，接口协议）：官方行为（AGDC2-47 测试资料·官方 API 验证结论，2026-11-05 Kimi K3 官方端点）——同一历史 assistant 消息同时包含 reasoning 与 reasoning_content，无论内容相同或不同、哪个字段在前均接受，14 组合（字段变体 × 默认/关闭思考）全部 HTTP 200、finish_reason=stop、回答 3；贵方实测：双字段共存即 HTTP 400、错误码 json_parse_error、提示 duplicate field reasoning_content——两字段值相同或不同均报错，单字段（仅 reasoning 或仅 reasoning_content）调用成功，客户生产调用产生较多报错；预期行为（整改）：双字段共存无论值相同或不同、字段顺序如何均不得 400，应正常请求成功；适用 GLM-5.3 与 Kimi K3（双 marker GLM53+KimiK3，用户指定双模型覆盖） | chat 单协议 4 发（相邻间隔 3s；用户指定：只测双字段共存场景——单字段/无字段场景不测；调整两字段顺序 × 覆盖同值/异值），同一三消息结构（AGDC2-47 官方验证请求原样：user "What is 1 + 1? Reply with only the number." / assistant content="2"+双思考字段 / user "Add 1 to the previous answer. Reply with only the number."），请求体官方验证原样（字段序 model/stream/max_tokens=512/messages，stream=false，thinking 默认模式不传），模型名由环境注入，采样参数官方验证请求未含——保持不注入；场景：同值/reasoning 在前、同值/reasoning_content 在前（两字段均 "1 + 1 = 2."）、异值/reasoning 在前、异值/reasoning_content 在前（reasoning="Compute the sum."、reasoning_content="The answer is two."）；硬断言每发（任一失败即 FAIL 报告场景序）：HTTP 200（400 json_parse_error/duplicate field reasoning_content=缺陷复现——同条消息两思考字段被解析层视为同字段别名而拒绝）+ 响应体合法 JSON + choices 非空 + 正文非空（空正文+finish=length 留观察——512 预算默认思考计入耗尽属 K31 域形态；空正文且 finish≠length 即 FAIL）；finish_reason/回答含 3（官方验证回答为 3——生成质量非本例判据）/正文长度留观察；关闭思考模式不测（官方双模式均 200 证明字段兼容性与模式正交；K35 已确立网关对关闭思考 400 拒绝口径——另一缺陷域）；chat 单协议（Anthropic /v1/messages 无 reasoning 字段形态——思考经 thinking content block 承载，msg 未知参数行为由 K33/K35 覆盖） | P0 |

| K40 | 跨协议 thinking 链路核验（msg 端点思考 block 稳定+OpenAI 体混用留证，msg 单协议） | 客户问题（K40 工单补充信息，2026-11-10）：客户链路为最终客户 Anthropic 协议 → 乐信网关（协议转换）→ OpenAI 协议 → 本平台；客户反馈 4 点——存在协议转换/已开启透传/客户用例疑似「OpenAI 协议请求体调 Anthropic 协议接口」/部分乐信重现请求看不到 thinking 数据。本例在 alayanew 侧回答：Anthropic 端点对合法 thinking 请求是否稳定返回 thinking content block（「看不到 type:thinking」的正向判据——msg 链路响应映射完整性，工单「统一携带」预期在 msg 侧的口径）；混用形态行为确定性留证（无官方基线，不定 200/400 正误） | 三轮（用户确认：全部三轮）：正向稳定轮 ×3 硬断言（Anthropic 原生体——自拟消息「计算 37×23，并简要给出步骤。」+max_tokens=2048+thinking={"type": "enabled", "budget_tokens": 1024} → /anthropic/v1/messages（x-api-key+anthropic-version: 2023-06-01 头，K3/K35 先例）；断言每发：HTTP 200+含 thinking block 且文本非空+含 text block 且文本非空+stop_reason=="end_turn"）；混用留证轮 ×2 弱断言（OpenAI 体——thinking={"type": "enabled"} 无 budget_tokens（K40 工单形态混用签名）打 msg 端点；弱断言两发行为一致——状态码一致+200 时 thinking 存在性一致；全量留证）；默认档观察轮 ×1 纯观察（同消息不带 thinking——thinking block 有无留痕）；非流式（客户信息未指明 stream——不注入）；模型名由环境注入；相邻间隔 3s；超时沿用全局 | P0 |

| K41 | stop 空数组应正常响应核验（400 拒绝缺陷，chat 单协议） | 客户问题（新工单，参数校验）：请求带 stop=[]（空数组）时平台 400 拒绝，两种错误形态（两个 request id）——上游校验错透传 {"error": {"message": "Validation: Stop sequences array cannot be empty (...)", "type": "upstream_error", "param": "400", "code": "bad_response_status_code"}} 与平台参数错 {"code": 1210, "message": "max_tokens 超出范围 [1, 131072] (...)"}；预期行为（整改）：正常响应、正常结束（finish=stop），不应触发模型服务的最大输出上限 128k | 单发 stop=[] 请求（参数处理确定性，K6/K23 先例），请求体最小构造（stop=[] 工单唯一原样参数+自拟最小 user 消息——工单未携带消息内容；max_tokens 不传——用户确认 2026-11-09：工单未提供不注入，且缺省填充上限缺陷路径恰好由不传覆盖；stream/thinking/采样参数未含——不传不注入；模型名由环境注入——工单无模型线索）；断言1 HTTP 200（400=缺陷复现——两种工单错误文案归类留证）；断言2 合法 JSON+choices 非空；断言3 finish_reason=="stop"（正常结束——工单原话；length=触发输出上限 128k 形态）；断言4 正文非空；观察（不计判据）：400 时错误体归类（Stop sequences array cannot be empty→上游校验错形态/max_tokens 超出范围+code 1210→平台参数错形态）；200 时 usage.completion_tokens 异常大（撞 128k 上限痕迹）留痕；超时沿用全局（工单未涉及挂死/超时语义）；chat 单协议（错误体为 chat 形态响应；msg 未知参数行为由 K33/K35 覆盖）；GLM-5.3 专用（工单无模型线索，缺陷为平台/引擎层 stop 校验与 max_tokens 上限路径，无模型分支） | P1 |

| K42 | Kimi-K3 工具调用长参数流式停流核验（间隔<30s+正常终止，chat 单协议） | 客户问题（工单 AGDC2-45 · Kimi-K3 流式中途停流）：kimi-k3 流式请求正常出流（~70 chunk/s、已出 1480 tokens）后正文结束，连续 30s 无任何字节——无 finish_reason/tool_calls/[DONE]，连接未断，客户端按 30s 无数据取消策略断开（网关日志「客户端已断开，已中断渠道 #20 上游请求」）；多条历史请求同形态（中断、finish_reason 为空）。根因（排障报告确认）：SGLang 0.5.21 kimik3_detector 工具调用解析器按完整 call 整包输出、不增量发工具参数——长参数生成阶段参数全部缓存在解析器内，SSE 无新数据无心跳（serving_chat.py 空时不 yield）；线上抓包 3 样本空窗 71.697/89.010/116.724s（恢复时一次性返回 7952/12831/12044 字符参数），均超客户 30s 取消阈值 | 单发原样回放抓包请求 tests/data/k42_request_original.json（231,432 字节，sha256 371b1753...；78 messages/25 tools/31 历史工具调用，agentic 工作流场景——报告方法 C 口径：单并发、读空闲 180s、总时限 600s）；请求构造：messages/tools/temperature=1/max_completion_tokens=131072/stream=true/stream_options={"include_usage": true}/reasoning_effort="high" 全部原样（抓包原样参数）；stop/tool_choice/seed/采样参数未含——不注入；model 由环境注入（用户确认 2026-11-09——与既有 K 用例一致，运行环境指向 Kimi-K3 实例）；断言1 HTTP 200 + SSE 事件流；断言2 正常终止——收到非空 finish_reason 且收到 [DONE]（缺陷形态=两者皆无直至客户端断开）；断言3 全程任意相邻 SSE 事件间隔 < 30s（客户取消阈值；缺陷实测 71.7-116.7s 空窗；TTFT 不计入——首 token 问题报告声明另行排查）；断言4 finish=tool_calls 时逐 tool index 拼接 arguments 为完整 JSON 且工具名非空（报告修复验证标准 4）；观察（不计判据）：TTFT（历史实测 22.6/44.2s）、事件数、最大事件间隔及位置、工具参数增量事件数（修复标准 2 证据——长参数阶段应有多段 delta 而非整包）、参数字符数、usage、请求文件 sha256 留痕；超时：读空闲上限 180s（requests 读超时按字节间隔计——K37/K38 先例；永久停流触发 ReadTimeout=缺陷形态 FAIL）；总时限 600s 墙钟检查；chat 单协议（工单为 chat SSE 流式）；仅 KimiK3（工单模型 Kimi-K3，缺陷为 SGLang K3 工具解析器层，无其他模型分支） | P0 |

| K43 | responses 端点空 input 400 拒绝核验（对齐官方，responses 单协议） | 客户问题（工单 AGDC2-55 · alayanew vs 智谱官方未对齐 #48）：相同请求 POST /v1/responses {"model": "glm-5.3", "input": [{"role": "user", "content": [{"type": "input_text", "text": ""}]}], "max_output_tokens": 32}，alayanew 返回 200（错误——空 input 文本被接受并生成 reasoning 内容，status=incomplete/incomplete_details.reason=max_output_tokens，usage output_tokens=32），智谱官方返回 400 {"error": {"code": "invalid_request", "message": "输入不能为空", "type": "invalid_request"}} | 单发非流式原样请求（请求体全部工单原样，仅 model 环境注入；responses 端点 staging 网关已有——报文实证）；断言1 HTTP 400（200=缺陷复现——空输入被接受，响应结构 status/incomplete_details/output/usage 留证）；断言2 错误体 code=="invalid_request"；断言3 message 含「输入不能为空」（对齐官方原文）；观察（不计判据）：400 时错误体全文；200 时缺陷响应结构留证；超时沿用全局（工单未涉及挂死/超时语义）；responses 单协议（缺陷为 responses 端点空输入校验缺失；chat 端点无关）；GLM-5.3 专用（工单模型 glm-5.3）；无新增数据文件（请求短小完整内联） | P1 |

  | K44 | reasoning_effort="none" 应被 400 拒绝核验（code 1210 硬断言；message 按官方文案对齐为警告观察，chat 单协议） | 客户问题（工单 AGDC2-55 · alayanew vs 智谱官方未对齐 #10，2026-11-11 复测修正）：相同请求 POST /v1/chat/completions（确认参数 max_completion_tokens=128 + reasoning_effort="none"——标题与 alayanew 错误文案双重佐证；原始消息 349,732 字符被截断不可得，校验为参数校验层与消息内容无关），实测两侧均 400（工单原记录「官方 200 接受」有误）：alayanew 返回 400 {"code": 1210, "message": "reasoning_effort 取值非法: none（glm-5.3 仅支持 low / high / max）"}（顶层 code/message 形态），智谱官方返回 400 {"error": {"code": "1210", "message": "该模型始终思考，不支持关闭思考；请使用 low、high 或 max。"}}（嵌套 error 形态）——两侧同拒，仅文案与结构不同 | 单发非流式：请求体 = 工单确认参数 max_completion_tokens=128 + reasoning_effort="none" 原样 + 自拟最小 user 消息（工单消息不可得且不影响校验路径）；模型名由环境注入；两侧实测响应均非流式形态——stream 不传（不注入）；断言1 HTTP 400（200=none 被接受——与两侧实测预期不符，留证 FAIL；500 等其他状态同样 FAIL）；断言2 错误体合法 JSON 且 code==1210（顶层 code 与嵌套 error.code 兼容解析，int/字符串兼容——两侧实测均为 1210）；观察（警告不计判据）：message 对齐官方文案「该模型始终思考，不支持关闭思考；请使用 low、high 或 max。」——一致时 info 留痕，不一致（alayanew「reasoning_effort 取值非法: none（glm-5.3 仅支持 low / high / max）」形态即不一致）时 warning 留证不致失败；超时沿用全局；chat 单协议（校验为 chat 参数校验层）；GLM-5.3 专用（工单模型 glm-5.3）；无新增数据文件 | P1 |
| K45 | responses 端点思考计数核验（reasoning_tokens 恒 0 缺陷，responses 单协议） | 客户问题（工单实证，2026-11-10）：POST /v1/responses 原样请求（glm-5.3、instructions="Answer concisely."、input 单 user 消息「Compute 47*89 step by step, then reply with just the number.」、max_output_tokens=1024、stream=false）响应 200 completed——思考已下发（output 含 type=="reasoning" 块，summary 为完整思考过程 ~3000 字符）、思考已计入 output_tokens（545 vs 可见正文 "4183" 仅 ~2 token——差值全为思考消耗），但 usage.output_tokens_details.reasoning_tokens=0——明细恒 0 与总量自相矛盾=缺陷（客户最初另报「content 无思考块」，报文实证块在——缺陷收敛到计数口径） | 原样回放 ×3（「恒 0」稳定性复现口径；每发独立断言，相邻 3s）：请求体五字段工单原样，仅 model 环境注入（K43 先例）；断言1 HTTP 200+合法 JSON+output 数组存在；断言2 有思考内容（type=="reasoning" 块 summary 文本非空——思考暴露缺失即 FAIL）；断言3 有正文（type=="message" 块 output_text 非空——数值正误不定留证）；断言4 reasoning_tokens>0（恒 0/缺失=缺陷复现——工单形态）且 ≤output_tokens（K30 断言4 下界口径）；观察（不计判据）：正文全文、output_tokens 与可见正文差值（思考量旁证）、summary 长度、顶层 reasoning 回显、id 形态、error 字段；工单密钥不入库（鉴权走环境配置）；thinking/采样参数未带——不注入；非流式（stream=false 原样）；超时沿用全局；GLM-5.3 专用（工单模型 glm-5.3，缺陷为 usage 计数口径，无模型分支）；无新增数据文件 | P0 |
| K46 | 用户正文与多轮历史含聊天模版控制词转义核验（＜think＞ 字面量截断缺陷+多轮历史场景，chat 单协议，AGDC2-58） | 客户问题（工单 AGDC2-58 · 杭州永沐科技，2026-11-10，状态修复中）：POST /v1/chat/completions（glm-5.3-flash、max_tokens=2000、单 user 消息 "Reply with exactly this line and nothing else: A＜think＞B＜/think＞C"）——模型仅输出 "A"，加大推理程度无效；期望输出 A＜think＞B＜/think＞C。开发分析确证根因（输入侧编码链路，非推理解析器）：用户提示词正文含聊天模版控制词 ＜think＞/＜/think＞ 字面量，transformers 应用聊天模版时未对用户输入关键字做转义——渲染时被编码成模版控制 token 与模版自身思考标签碰撞，令牌器无法区分用户正文与模版控制词——＜think＞B... 部分被提前截断。修复=transformers≥5.20.2 chat_template_kwargs {"sanitize_control_tokens": true}（vLLM main-1106+transformers v5.21.0 支持，部署默认开启 --default-chat-template-kwargs）或改造 Dynamo 自制编码器（dynamo-renderer==6.0.0/dynamo-tokenizers==2.0.0） | 5 请求非流式（用户确认 2026-11-25 两批增强，S1→S4 相邻 3s）：S1 工单原样单发回放；S2 构造历史单请求（user/assistant 历史均含控制词字面量，assistant 历史带空 reasoning_content 字段——用户确认 2026-11-26 替换原无字段形态，复测差分证据（S2 无字段失败/S3b/S4 带思考字段通过）定位触发条件+user 复述指令——正文干净不含标签）；S3 真实两连发（第 1 发工单原句真实回复原样作 assistant 历史、第 2 发复述指令——贴近客户客户端实况；第 1 发响应含 reasoning_content 时思考一并随 assistant 历史回填字段原样重放——真实客户端形态，无思考字段则该变体路径空转不构造）；S4 构造思考历史（assistant 历史 content=构造回复+reasoning_content=含控制词字面量思考文本（工单口径构造，字面量出现 2 次）+user 复述指令——确定性，不依赖真实输出；思考历史中控制词字面量是思考内容本身的文本，须作为正文保留不得被识别为模版思考标签而丢弃——用户核心语义）；请求体工单原样（max_tokens=2000+消息原文——控制词字面量精确复现），model 环境注入；seed/temperature（Wiki 复现带 seed=123/temperature=0.7）为开发侧复现辅助参数——客户原始请求未含，不注入；stream/thinking/采样参数未含——不注入；超时沿用全局；每请求断言1-4 软收集（用户确认 2026-11-26：任一场景失败记录后不中止后续场景，5 请求全部执行后末尾汇总断言，任一断言失败即 FAIL——判定口径不变）：断言1 HTTP 200+合法 JSON+choices 非空；断言2 finish_reason 非空；断言3 正文非空；断言4（核心）正文 strip 后包含完整控制词字面量 ＜think＞B＜/think＞（S1 缺陷形态仅 "A"——B/C 被吞即截断；S2/S3/S4 历史被吞则模型无从复述——多轮变体缺陷形态） | P0 |
| K47 | Kimi-K3 思考开关参数对齐官方核验（不传/enabled 应思考、disabled/effort+disabled 不思考、effort 四档应思考，chat 单协议） | 客户问题（工单比对文档，2026-11-11）：渠道与 Kimi-K3 官方思考开关参数行为不一致——不传与 thinking={"type": "enabled"} 官方思考而渠道不思考（缺陷）；thinking={"type": "disabled"} 与 reasoning_effort+disabled 双方不思考；reasoning_effort（low/medium/high/max）双方思考（渠道唯一开思考通路）——预期全按官方行为断言 | 自拟请求体 8 发非流式（工单仅含参数形态不含报文）：短算术 prompt，思考场景 max_tokens=512、不思考 64；断言1（全部）HTTP 200+合法 JSON+choices 非空；断言2（思考场景）reasoning 信号存在（message.reasoning_content/reasoning 非空 或 usage.reasoning_tokens>0——不思考即缺陷复现）；断言3（不思考场景）reasoning 空+reasoning_tokens==0+content 非空+finish_reason 非空；相邻 3s；超时沿用全局；model 环境注入；仅 Kimi-K3；无新增数据文件 | P0 |
| K48 | chunk_include_usage 中间帧累计 usage 核验（chat 单协议） | 客户问题（工单 AGDC2-63，广西智算）：chat 流式请求设置 stream_options.chunk_include_usage=true 后 SSE 中间帧无累计 usage——渠道未支持智谱官方参数（官方：每帧返回当前累计用量，prompt_tokens 恒定、completion/reasoning 逐帧累计；区别于 OpenAI include_usage 仅末帧 usage）——预期按官方行为断言 | 单发 chat 流式（工单原样请求体仅 model 环境注入；max_tokens 未含不注入；temperature/top_p 原样保留豁免注入）：断言1 HTTP 200+SSE 数据帧非空+[DONE]；断言2（核心）含 delta 内容的每帧必带 usage（缺失即缺陷复现）；断言3 usage 三项 tokens 非负整数且 completion_tokens 单调不减；断言4 finish_reason 非空；finish 帧 usage 留观察；超时沿用全局；GLM-5.3 专用；无新增数据文件 | P0 |
| K49 | kimi 视频 base64 流式提交应 400 而非 5xx（chat 单协议） | 客户问题（2026-11-20 反馈）：以 base64 方式向 kimi 模型提交视频并走流式，渠道返回 500（接入点未开放视频通路，请求未被前置拒绝，在消息解析层抛出内部异常），客户端按瞬时故障多次重试无果——预期不支持的输入类型前置 4xx 拒绝（400 明确错误），调用方可区分调用方式问题与服务故障 | 单发 chat 流式（自拟请求体：text 询问+video_url 块 data:video/mp4;base64 内置最小合法 MP4 头；model 环境注入；max_tokens/thinking 未指定不注入）：断言1（核心）HTTP 400（5xx=缺陷复现、200/其他=未按预期拒绝，均 FAIL）；断言2 400 错误体含明确错误信息（error.code 记录观察，整改目标 code 落地前不硬断）；直接 session.post 直发观察首响；超时沿用全局；KimiK3+KimiK31；无新增数据文件 | P0 |
| K50 | Kimi-K3 消息级动态工具声明核验（chat 单协议） | 客户问题（工单 AGDC2-71，2026-11-20）：同一提示词同一工具定义（read_probe_code），仅 messages[].tools 声明时返回 stop 无 tool_calls，顶层 tools 则正常调用——官方口径（Kimi《动态加载工具》文档）：system 消息（不携带 content）挂 tools 为合法形态，kimi-k3 在支持列表；user 挂点官方未支持（Router 显式 400，公网入口 200 静默忽略=入口一致性差异） | 6 组对照（同提示词同工具定义；客户挂点未知，请求体自拟）：S1 官方合法挂点（system 无 content 挂 tools，核心——200+tool_calls，静默忽略=缺陷复现）、S2 顶层（对照前置）、S3 合法挂点流式、S4 4096 英文词+合法挂点（还原客户缓存场景，prompt_tokens 留观）、S5 user 挂点（应显式 400 且错误信息明确，200 静默忽略=入口一致性缺陷）、S6 system 带非空 content 挂 tools（官方 400 守护）；model 环境注入；仅 KimiK3；无新增数据文件 | P0 |
| K51 | PDF base64 与文本混合 content 应支持（chat 单协议） | 客户问题（2026-11-20 反馈）：user 消息 content 数组同时携带 text 块与 file 块（PDF base64 Data URL），渠道返回 400——消息被 schema 校验错配到 generic 分支（role 枚举不含 'user'、content 必须字符串），报 decode_worker_failed_to_start——预期接口应支持 PDF base64 与文本混合输入 | 单发 chat 非流式（自拟请求体：text 块文档提问+file 块 data:application/pdf;base64 内置最小合法 PDF 含 xref 表；model 环境注入；max_tokens/stream 未指定不注入）：断言1（核心）HTTP 200（400 校验错误=缺陷复现——接口不支持 text+file 混合输入）；断言2 choices 非空+content 非空；无模型分组标记（模型无关接口 schema 能力，K3 先例）；无新增数据文件 | P0 |
| K52 | image_url 缺 url/空 url 应 400 而非 5xx（对照缺整个对象同分支，chat 单协议，3 发） | 客户问题（工单 AGDC2-77，2026-11-23；补充实测 2026-11-30）：image_url 缺 url 字段（image_url={}）挂 32 秒后 502 upstream_error（带 request_id）；同族「缺整个对象」（{"type":"image_url"}）0.6 秒 400 invalid_request——校验只看 image_url 键存在、不看对象内 url 字段，空对象透传上游 32 秒后 5xx。客户期望：url 缺失/为空与缺整个对象属同一类参数错误，都应网关侧立即 400 invalid_request_error（同分支）；video_url/input_audio 本单未采样不纳入 | 3 发 chat 非流式软收集（用户确认 2026-11-30）：S1 对照锚点缺整个 image_url 对象（当前已 400——取错误类型为同族基准）、S2 image_url.url="" 空字符串、S3 image_url={} url 字段缺失（实测 502 形态）；每发断言 HTTP 400（5xx=缺陷复现、200/其他=未按预期拒绝）+400 错误体含明确错误信息+错误类型与 S1 参照一致（invalid_request 同族、非 upstream_error；参照缺失降级）；末尾汇总断言任一失败即 FAIL；请求体自拟（text 块+image_url 块三形态）；model 环境注入；max_tokens/stream 未指定不注入；KimiK3（用户指定 2026-11-23）；无新增数据文件 | P0 |
| K53 | max_completion_tokens 边界值应 400 而非 5xx（chat 单协议，覆盖流式与非流式） | 客户问题（工单 AGDC2-78，2026-11-23）：kimi-k3.1 请求 max_completion_tokens 超上限返回 HTTP 500——预期输入+输出预算超过模型上下文窗口的请求返回 HTTP 400（kimi-k3.1 窗口 1M，输出预算上限即窗口本身） | 三组值（用户确认 2026-11-23 调整；自拟请求体：短 user 消息；model 环境注入；temperature 未指定不注入）：S1 max_completion_tokens=1048576 上限边界值（原 1048577 调整）、S2 max_completion_tokens=1048575（同样需要响应 400）、S3 max_completion_tokens=1048577 超上限值（仅非流式，断言与 S1 相同）——非空输入下输入+输出预算均超 1M 窗口；同口径断言 HTTP 400（5xx=缺陷复现、200=官方自动调低口径差异、其他=未按预期）+400 错误体含明确错误信息；S1/S2 覆盖非流式与流式、S3 仅非流式（共 5 请求）；KimiK31（用户指定）；无新增数据文件 | P0 |
| K55 | Messages 协议不支持附件块应 400 而非静默剥离（chat 腿对照+图片对照，12 发，AGDC2-80 D1） | 客户问题（工单 AGDC2-80 · 百度智能云，2026-11-20 采集，纯文本 k3 整改交接单 D1 项 P0）：视频/音频/文档/视频 URL 四类不支持附件块 Messages 腿共 5 发全 200、全剥离、正文全自述「没有收到」，input_tokens 与纯文本同量级（附件 0 token 进上下文）；同站点 chat 腿同载荷四发一律 400；Messages 腿图片类非法形态能正确 400。整改：能落地的块正常转发且 input_tokens 随附件体积增长（带附件与不带附件不得相同）；不支持块立即 400 与 chat 腿同款状态码与错误结构 | 12 发非流式软收集（用户确认 2026-11-30；报文结构照客户原文——含真值件单列 S1b，base64 自拟最小合法素材，图片 PIL 合成）：G0 纯文本基线、G1 图片 b64（应 200 且 input_tokens>基线——整改①验收）、G2 图片 URL（应 400）、S1/S1b-S4 视频 b64/真值件视频 b64/音频 b64/视频 URL/PDF 文档 b64（主判据应 400+错误类型 invalid_request 族；200=缺陷复现——记录自述未收到+tokens 同量级证据）、C1-C4 chat 腿 video_url dataURL/file pdf/input_audio/video_url http（对照应 400）；末尾汇总断言任一失败即 FAIL；max_tokens=1024（客户原值）；model 环境注入；stream 未含不注入；KimiK3 | P0 |
| K56 | 非流式 /v1/messages 应返回思考块与 thinking_tokens（流式对照，3 发，AGDC2-80 D2） | 客户问题（工单 AGDC2-80 D2 项 P1）：非流式 /v1/messages 响应丢掉思考块——20 例采样仅 1 例带 thinking（流式），其余 19 例 content=[text]；usage 无 output_tokens_details.thinking_tokens；流式同题 content=[thinking, text] 正常（模型确实在思考）。期望流式非流式同构：thinking 块入 content 数组且 usage 带 thinking_tokens 正整数 | 3 发软收集（用户确认 2026-11-30；客户原报文形态）：S1 非流式递归题（max_tokens=1024）、S2 非流式 say hi（256）——断言 HTTP 200+content 含 thinking 块+usage.output_tokens_details.thinking_tokens 存在且正整数（当前缺失=缺陷复现）；S3 流式太阳系题（512，stream=true 按流式语义补注）——断言聚合 content 含 thinking 块（当前已正确，缺失则流式回归）；末尾汇总断言任一失败即 FAIL；model 环境注入；其余未含不注入；KimiK3 | P1 |
| K57 | Messages 协议 usage 思考 Token 计数上报核验（thinking 块存在但 thinking_tokens 缺失缺陷，四场景，AGDC2-88 失败项 1） | 客户问题（工单 AGDC2-88 · 共济科技，2026-11-24 复测）：Messages 非流式请求思考实际发生（响应含 thinking 块），但 usage 无任何思考 Token 统计字段（缺 output_tokens_details.thinking_tokens）。判定标准：未明确关闭思考时 usage 思考 Token 必须 > 0；字段缺失也判不通过。开发约定（nexus 已通/router 未通）：非流式最终 JSON 须返回累计思考 token；流式最终 usage 帧同；reasoning 为 completion 子集；无思考返回整数 0 不得假 0/不得按文本估算 | 4 场景软收集（用户确认 2026-11-30；2026-12-14 按当前设计移除指定工具+思考同开场景——客户原始文档无此要求）：S1 工单原样非流式（max_tokens=2048+「只回复：协议兼容测试通过」——缺陷复现点）；S2 关闭思考（thinking disabled——约定 4 应返回整数 0 且 content 无 thinking 块）；S3 输出长度截断（max_tokens=256——约定 3 子集 0≤thinking_tokens≤output_tokens）；S4 流式正常思考（最终 usage 帧 thinking_tokens > 0——约定 2 同构「不能仅中间帧有值、最终帧丢失」）；断言 HTTP 200+thinking_tokens 存在为整数+语义分场景；软收集末尾汇总断言任一失败即 FAIL；model 环境注入；seed/temperature 未指定不注入；KimiK31（kimi-k3.1） | P0 |
| K58 | /v1/responses 流式 TTL 缓存写入响应头核验（响应头缺失 Msh-Usage-Cache-Write-Tokens-5m/1h 缺陷，AGDC2-88 失败项 2） | 客户问题（工单 AGDC2-88 · 共济科技，2026-11-24 复测）：/v1/responses 流式 TTL 写入实际成功（流末 response.completed usage.input_tokens_details.cache_write_tokens=6720+ttl_5m_tokens 明细），但响应头未输出 Msh-Usage-Cache-Write-Tokens-5m/1h——判定标准要求从头读取，按标准判不通过（router 未透传形态） | 单发流式（用户确认 2026-11-30）：payload 照报告原文——320 条同构记录按报告格式程序化生成（记录 NNNN：流式缓存验证专用语料，编号核对与运输检查均已完成。）+max_output_tokens=256+stream=true+store=false+instructions="请简洁回答。"+prompt_cache_options={"mode":"implicit","ttl":"5m"}；断言 HTTP 200+响应头 5m 存在且正整数+1h 存在且非负整数（≥0——5m 请求只写 5m 档）；旁证流末 usage cache_write_tokens 留证（头缺失但体有值即 router 未透传形态）；model 环境注入；KimiK31（kimi-k3.1） | P0 |
| K59 | 非流式与流式响应正文泄漏 ＜|assistant|＞ 控制标记且未停止生成（严格等于 "6397" 判定，4 发（3 非流式+1 流式），AGDC2-89） | 客户问题（工单 AGDC2-89，2026-11-25）：请求只输出整数 6397（计算 (13 × 37 + 17 × 29) × 7 - 421），结果正确但非流式 message.content 以 "6397＜|assistant|＞" 开头且有额外文本；复测 3 次均复现（全 200：1 次 stop、2 次到 1024 上限）。影响：下游整数/精确匹配失败、控制标记露出、尾部持续生成增加用量与等待。客户预期（修复后）：message.content 严格等于 "6397" | 4 发软收集（用户确认 2026-11-30）：S1-S3 非流式请求体工单原样（max_tokens=1024、stream=false、thinking enabled、reasoning_effort=high；seed/temperature 未含不注入；相邻 3s）；S4 流式（同请求体+stream=true——文档实测流式同样泄漏，模型重开一轮 assistant 回合完整思考复读）；每发断言 HTTP 200+正文非空（流式为 SSE 合并正文）+正文 strip 后严格等于 "6397"（核心——含 ＜|assistant|＞ 或额外文本即缺陷复现）+正文不含 ＜|assistant|＞/＜|system|＞ 角色标记（独立标注——修复方案仅将 154828 加入停止集，154826 未覆盖的漏洞面，用户确认 2026-11-30 扩展）+finish_reason == "stop"（用户确认硬判——到 1024 上限=未停止缺陷形态）；期望答案 6397 程序化硬编码；GLM53（glm-5.3） | P0 |
| K60 | presence_penalty 拒绝错误文案模型名应输出请求模型自身（kimi-k3.1 误写为 kimi-k3 缺陷，单发，AGDC2-90） | presence_penalty 非法值被拒（400）时错误文案应输出请求模型自身的正确名称（kimi-k3.1 不得误写为 kimi-k3），拒绝行为本身正确（allowed: 0） | 单发非流式（用户确认 2026-11-30）：自拟最小请求体（presence_penalty=-2+最小 user 消息「请回复：收到。」；model 环境注入；max_tokens/stream 未指定不注入）；断言 HTTP 400（拒绝行为正确——前置判据）+错误体可解析含错误信息+错误信息含请求模型自身正确名（核心——k3.1 校验文案应输出自身模型名）+不含独立模型名 "kimi-k3"（核心——移除请求模型名后仍出现即误写，精确匹配避免 kimi-k3.1 子串误判）；预期当前 FAIL（错误文案误写 kimi-k3——缺陷复现），文案更新后转 PASS；仅 KimiK31 | P1  |
| K54 | 5m 长文本冷写入响应头写入量核验（chat+anthropic 双协议×非流式/流式四组，AGDC2-68） | 客户问题（工单 AGDC2-68）：「5m 长文本冷写入」用例 HTTP 200 但响应头缺失 Msh-Usage-Cache-Write-Tokens-5m，判定「写入检查失败，已跳过回读」，连续两次一致非偶发。开发方案（修复中）：SGLang 推理侧 usage 返回 cache_write_tokens/cache_write_ttl_s（PD 分离 decode 侧带回）；nexus 新增 Msh-Usage-Cache-Write-Tokens-5m/1h 响应头（Chat/Messages 两端点）。按客户设计意图（用户确认 2026-11-30）：仅测 5m——cache_control={"type":"ephemeral","ttl":"5m"} 挂长文本块（双协议同构），随机 10 大写字母前缀（每组独立）+约 27k 字符中文填充（≈15.9k tokens 对齐 probe≈15710）；写入断言 HTTP 200+响应头存在且正整数（缺失/非正整数=写入检查失败跳过该组回读——缺陷复现）；响应体 usage.cache_creation.ephemeral_5m_input_tokens 可选（存在须正整数且与响应头一致）；不请求不校验 1h；写入后等 10s 相同请求体回读——命中 cache_read_input_tokens==写入量；写入失败不回读；验证短时可读性不验证完整 TTL；Chat 字段镜像 Messages 同名；max_tokens=512（自拟）；流式 Chat 附 include_usage（协议必需）；四组软收集末尾汇总断言（任一失败即 FAIL）；预期当前 FAIL，修复后转 PASS | P0 |
| K61 | /v1/chat/completions 思考 Token 计数上报核验（流式最终 usage 帧与非流式 reasoning_tokens 明细缺失缺陷，四场景，AGDC2-88 失败项 1 chat 腿） | 验证 /v1/chat/completions 流式与非流式响应的思考 token 计数上报：非流式 usage 明细字段与流式 [DONE] 前最终 usage 帧均应返回累计思考 token 数（子集关系成立、关闭思考返回整数 0） | 4 场景软收集（用户确认 2026-12-02；与 K57 场景框架同构、按 chat 参数面映射；2026-12-14 按当前设计移除指定工具+思考同开场景——客户原始文档无此要求）：S1 非流式正常思考（max_tokens=2048+「只回复：协议兼容测试通过」——不传思考参数官方默认思考；约定 1 断言字段存在为整数>0 且≤completion_tokens）；S2 关闭思考（thinking disabled+temperature=0.6 关思考档唯一合法温度——K5/K47 契约；约定 4 断言字段存在且==0 且无思考文本）；S3 输出长度截断（max_tokens=256——约定 3 断言 0≤reasoning_tokens≤completion_tokens，任意 finish 形态）；S4 流式（stream=true+stream_options.include_usage=true——约定 2 断言 [DONE] 前最终 usage 帧含字段>0 且≤completion_tokens，仅中间帧有值最终帧丢失即 FAIL）；断言仅认约定点名字段 completion_tokens_details.reasoning_tokens（其他拼写仅观察留证）；软收集末尾汇总断言任一失败即 FAIL；model 环境注入；seed 未指定不注入；2026-12-14 复测：S1-S3 与流式场景均通过（原指定工具+思考同开场景已移除——当前设计应 400，不计思考计数缺陷）；计数缺失仍按缺陷判 FAIL；KimiK3+KimiK31 双标记 | P0 |
| K62 | stop 空数组应被接受核验（三协议 chat/messages/responses，400 拒绝缺陷，AGDC2-121） | 验证 stop 空数组被接受（不应 400 拒绝）：chat "stop": []、Messages "stop_sequences": []、Responses "stop": [] 三协议均应 HTTP 200 正常响应且正文非空 | 3 轮软收集（用户确认 2026-12-03；stop 写法按各协议通用写法，其余参数通用最小请求——user「只回复OK。」，model 环境注入，未提供参数不注入）：S1 chat stop=[]、S2 messages stop_sequences=[]（Anthropic max_tokens=4096 必填——提高预算降低思考耗尽概率）、S3 responses stop=[]（字段被接受——cxkj #44 先例）；断言1（核心唯一硬断言）HTTP 200（400=缺陷复现，错误体含 "Stop sequences array cannot be empty" 时失败信息点名缺陷形态）；正文非空仅观察（思考耗尽预算致空属预期，不计判据——用户确认 2026-12-03）；软收集末尾汇总断言任一失败即 FAIL；finish/stop_reason/status 与 usage 仅观察留证；预期当前 FAIL（空数组被拒——缺陷复现），修复后转 PASS；KimiK31（用户指定）；无新增数据文件；（不进 smoke 集：新用例首跑观察期；3 请求） | P0 |
| K63 | tool_choice allowed_tools 子集限定核验（供应商反序列化失败缺陷，AGDC2-138） | 验证 tool_choice allowed_tools 形态被接受：HTTP 200 且仅调用给定工具子集内的工具（finish=tool_calls） | 单发非流式（用户 curl 原样——tools 单工具 get_weather（parameters city:string 必填，无 description 字段——工单原样保留）、user「北京今天天气怎么样？请使用工具查询。」、tool_choice {"type": "allowed_tools", "allowed_tools": {"mode": "auto", "tools": [{...get_weather}]}}、max_tokens=4096；model 环境注入，其余未提供参数不注入）；断言1 HTTP 200（供应商 400「data did not match any variant of untagged enum ChatCompletionToolChoiceOption」=缺陷复现）；断言2 tool_calls 存在且非空（官方应调用工具）；断言3（核心）全部 tool_calls 的 function.name ∈ {get_weather}——仅允许在给定工具子集内选择（出现子集外工具名即 FAIL）；断言4 finish_reason=="tool_calls"；软收集末尾汇总断言任一失败即 FAIL；arguments/reasoning_content/usage/错误文案仅观察留证（不判文案）；预期当前 FAIL（反序列化失败——缺陷复现），修复后转 PASS；KimiK31（用户指定）；无新增数据文件；（不进 smoke 集：新用例首跑观察期；1 请求） | P0 |
| K64 | response_consistency 输入 Token 官基比对核验（渠道计数漂移缺陷，100 次串行，AGDC2-124） | 验证输入 Token 计数与官号基准一致：prompt="Hi"（max_tokens=2048 非流式）100 次请求的 usage.prompt_tokens 均应在基准 86 的 ±1% 容差内 | 100 次串行非流式单发（用户确认 2026-12-04 串行；请求体与准入证据一致：user「Hi」、max_tokens=2048、stream=false，model 环境注入，未提供参数不注入）；逐次读 usage.prompt_tokens 判官基 86 的 ±1% 容差（整数有效域即 ==86），HTTP 非 200 或 prompt_tokens 缺失/非正整数同计失败；超差次数、分布、最值与最大偏差写入失败信息；软收集末尾汇总断言任一失败即 FAIL；跨客户复现（数据宝 AGDC2-87/界云 AGDC2-122 同 86→89 签名——恒定 +3，疑似渠道模板前缀多计）；预期当前 FAIL（计数漂移——缺陷复现），对齐后转 PASS；KimiK31（用户指定）；无新增数据文件；（不进 smoke 集：新用例首跑观察期；100 请求） | P1 |
| K65 | 短请求输入 Token 逐条官基比对核验（渠道计数漂移缺陷，12 条，AGDC2-124） | 验证短请求输入 Token 逐条与官号基准一致：12 条短请求（生僻字/会议安排/对话标点/繁体中文官基 180/127/134/170 硬断言，另 8 条自拟观察）的 usage.prompt_tokens 均应在对应基准 ±1% 容差内 | 12 条短请求各单发非流式（max_tokens=2048、stream=false，model 环境注入，未提供参数不注入；用户确认 2026-12-04「4 原样本硬断言+8 新造观察」）：样本 1-4 准入原样本（官基 180/127/134/170 取自北京九章官号报告 20261125-102117）硬断言 ±1%（缺陷必复现：渠道实测 183/130=+1.67%/+2.36% 超差）；样本 5-12 自拟（中英混文/长数字/JSON/英文/代码片段/多标点/排期混文/极短——官基缺失，仅判 prompt_tokens 正整数+实测值观察留证，待官基后升级硬断言）；HTTP 非 200 或 usage 异常计失败；软收集末尾汇总断言任一失败即 FAIL；预期当前 FAIL（样本 1/2 超差——缺陷复现），对齐后转 PASS；KimiK31（用户指定）；无新增数据文件；（不进 smoke 集：新用例首跑观察期；12 请求） | P1 |
| K66 | 700K/1M 级超长上下文输入支持与实测标定核验（AGDC2-144） | 验证 700K 与 1M 级长上下文请求被支持：实测 prompt_tokens 达到目标 ±2% 且不超 1,048,576，响应 200 且正文非空 | 原上下文验证仅到 526,311 tokens，700K/1M 请求超时；目标 700,000 与 1,000,000 prompt_tokens 两档（1M 低于声明上限 48,576）。初始以目标一半字符量的安全长度发送混合正文，读取 usage.prompt_tokens 后按比例缩放，每档最多 3 次标定，最终实测落在目标 ±2% 且不超过 1,048,576，同时 HTTP 200+正文非空；stream=false、max_tokens=512 控制输出，单发 900s 硬超时；model 环境注入，其余参数不注入；超时/非 200/usage 缺失均 FAIL；标定历史写入失败信息；KimiK31 | P1 |
| K67 | 未知模型/错误 Content-Type/畸形 JSON 错误契约核验（AGDC2-144） | 按官号行为验证负向请求契约：未知模型 404、错误 Content-Type 200 且 choices 非空、畸形 JSON 400 unexpected end of JSON input | 客户原报告 PARTIAL：未知模型 403、错误 Content-Type 403、畸形 JSON 400；产品经理按官 key 实测修订——未知模型应 404（image2）、错误 Content-Type 应 200（image3）、畸形 JSON 应 400 unexpected end of JSON input（image4）。三场景软收集：未知模型名 this-model-does-not-exist-xyz+max_tokens=8 应 404；合法 JSON 以 Content-Type: text/plain 发送（temperature=1、max_tokens=8、stream=false）应 200+choices 非空；截断 JSON 以 application/json 发送应 400 且错误含 unexpected end of JSON input。model 仅错误 Content-Type 场景环境注入，错误文案全文留证；KimiK31 | P2 |
| K68 | Responses developer 角色不支持应返回 400 参数错误（AGDC2-142） | Responses 首条 developer 消息应按 400 参数错误明确拒绝（不得返回 500），错误体为可解析 JSON 且信息非空 | /v1/responses 转上游 chat 后首条 role=developer 在 encoding_k3.py:689 抛 Unknown message role 'developer' at index 0，预处理未归类为参数错误，最终 HTTP 500 并重试。本阶段按用户指定先按 400 验收：input[0]={type:"message",role:"developer",content:[{type:"input_text",text:"只回复：OK"}]}，max_output_tokens=64，model 环境注入，其余参数不注入；断言 HTTP 400 且为可解析 JSON 错误体、错误信息非空；developer/role/角色关键词仅告警观察。若未来 developer→system 兼容 200，应另行评审调整预期；KimiK31 | P1 |
| K69 | 非法 tool_choice.type 与指定函数思考开关矩阵核验（AGDC2-147） | 覆盖 A 非法类型 400、B 指定开启 400、C chat/messages 200 无思考、C Responses 400：指定 get_weather 的思考开关协议矩阵 | 场景 A：Messages bogus_type+enabled 应 400（test_k 原先未覆盖）；场景 B：Chat/Messages/Responses 指定 get_weather+enabled 均应 400 且错误含 "tool_choice 'specified' is incompatible with thinking enabled"；场景 C：Chat/Messages 指定函数+disabled 应 200 且调用 get_weather、无思考输出，Responses 按纠正后 image6 应 400 同文案。请求按协议映射 function/tool、max_tokens/max_output_tokens=512、非流式；tools 仅 get_weather（city 必填），user「北京今天天气如何？」；model 环境注入，其余参数不注入；软收集末尾汇总断言；KimiK31 | P1 |
| K70 | Responses 达到输出上限时终态必须为 response.incomplete（AGDC2-159） | 验证 max_output_tokens 截断时 response.status=incomplete、incomplete_details.reason=max_output_tokens，且终态事件为 response.incomplete；response.completed 只有在正常写完时才允许出现 | 原始长文请求实测 incomplete_details.reason=max_output_tokens，已证明输出预算截断。请求体按客户原文：input 单条 user 消息「请为社区图书馆写一份完整的志愿者培训手册，分为二十章，每章至少两百个汉字，详细介绍接待读者、整理书籍、借阅服务、活动安排和日常交接。使用自然、友好的语言，直接从第一章正文开始，不要用提纲或简短摘要代替全文。」；stream=true、reasoning.effort=low、store=false、max_output_tokens=1024；model 环境注入，其余参数不注入；断言 HTTP 200、最后一个终态事件为 response.incomplete、response.status=incomplete、incomplete_details.reason=max_output_tokens；出现 response.completed 即失败；GLM-5.3 专用 | P0 |
| K71 | Messages 非流式 JSON Schema 嵌套整数与额外字段约束（AGDC2-150） | Schema 要求 nested.n 为整数 42 且禁止额外字段，实际却返回字符串 wrong 和 extra；按随附脚本验证非流式严格结构化输出 | /v1/messages 原始请求：max_tokens=1024、stream=false、output_config.effort=low、format=json_schema，nested.n integer+enum[42]，根/nested 均 required+additionalProperties=false；断言 HTTP 200、正文严格等于 {"nested":{"n":42}}、n 类型严格为 int、无任何额外字段；KimiK31；仅登记 P1，不加优先级 marker | P1 |
| K72 | Messages 流式 JSON Schema 嵌套整数与额外字段约束（AGDC2-150） | 同一结构化输出问题在流式同样复现，聚合内容应与非流式一致 | 与 K71 同请求，仅 stream=true、Accept=text/event-stream；按 text_delta 聚合正文，断言 HTTP 200、SSE Content-Type、message_stop，以及严格 {"nested":{"n":42}}、n 为 int、无额外字段；KimiK31；仅登记 P1，不加优先级 marker | P1 |
| K73 | Responses apply_patch 应返回 custom_tool_call 而非普通正文（AGDC2-150） | 官 key 返回 custom_tool_call，渠道却把补丁放入普通正文且没有工具调用事件；需对齐协议形态 | /v1/responses 流式原始请求：store=false、max_output_tokens=1536、reasoning.effort=low、apply_patch custom grammar；断言 HTTP 200、response.completed，同一调用项 type=custom_tool_call、name=apply_patch、call_id=apply_patch_0_c1aa7ce1、input 为完整 PATCH，普通 output_text 不含补丁；补丁不执行；KimiK31；仅登记 P1，不加优先级 marker | P1 |
| K74 | Responses input_audio 内容块应按官 key 返回 400（AGDC2-168） | 直连复现：Responses 携带完整 WAV input_audio 当前 200 静默剥离音频，官 key 为 400 unknown content part type: "input_audio"；按产品经理要求对齐拒绝行为 | 非流式 /v1/responses：input_text 原提示词 + input_audio(data=<0.6 秒 16kHz 单声道 16-bit PCM WAV>, format=wav)、max_output_tokens=2048；音频内存生成 19,244 字节、Base64 25,660 字符，不落文件；断言 HTTP 400、invalid_request_error 和官方内容块类型文案，200+NO_MEDIA 为缺陷；KimiK31；仅登记 P1，不加优先级 marker | P1 |
| K75 | Chat 流式 JSON Schema 与 chunk id 一致性（AGDC2-164 / HS1E-FMT-005） | 原始不通过：流式 JSON Schema 输出不合规且 chunk id 不一致；按官方最近行为验证结构化约束与流式 id 一致 | Chat 流式 response_format.json_schema person+strict=true、reasoning_effort=low、include_usage=true；断言 HTTP 200、裸 JSON 五键、name 含张三、age=28、level∈gold/silver、address.city 含北京、zip 为字符串、tags 为字符串数组，全部非空 chunk id 唯一，[DONE] 与 error_events/state_errors 为空；KimiK31；仅登记 P1，不加优先级 marker | P1 |
| K76 | Messages 非流式 output_config.format JSON Schema（AGDC2-164 / HS1E-FMT-008） | 非流式 output_config.format 被静默剥离，level/zip 漂移且带 markdown 围栏；按开发映射整改为 Chat response_format.json_schema | /v1/messages 非流式原 person schema、output_config.effort=low、max_tokens=4096；断言 HTTP 200、裸 JSON 五键及嵌套 address 完整，name 含张三、age=28、level∈gold/silver、address.city 含北京、zip 为字符串、tags 为字符串数组，禁止额外或平铺字段；KimiK31；仅登记 P1，不加优先级 marker | P1 |
| K77 | Messages 流式 output_config.format JSON Schema（AGDC2-164 / HS1E-FMT-009） | 流式 level 三种写法漂移、address 丢失并平铺为 city/postal_code；按开发与整改建议验证 Schema 约束真正生效 | 与 K76 同 person schema，stream=true、Accept=text/event-stream；断言 HTTP 200、message_stop、无 markdown 包裹，聚合正文严格五键且 address 仅含 city/zip，name 含张三、age=28、level∈gold/silver、address.city 含北京、zip 为字符串、tags 为字符串数组，error_events 与块索引回退为空；KimiK31；仅登记 P1，不加优先级 marker | P1 |
| K78 | clear_thinking/preserve_thinking 低频参数拦截概率放大验证 | 非必现的 unsupported parameter(s) 拦截，复测 10 发可 200，但约 1% 概率出现，量大后拦截增加；按指定 200 次串行循环覆盖 | 两组各 100 次：A 组 clear_thinking=true、preserve_thinking=false（清除历史而不保留），B 组 clear_thinking=false、preserve_thinking=true（保留历史且不清除），仅传「请只回复 OK」和 model；合计循环 200 次、相邻间隔 500ms，逐次要求 HTTP 200，任一同类错误或其他非 200 即 FAIL，记录命中轮次、request id、error.type 和原始错误；KimiK31；P0、slow | P0 |
| K79 | 命中 cached_tokens 对齐及扩展字段清理（AGDC2-181） | 命中时顶层 cached_tokens 与嵌套值一致；未命中时两处 cached_tokens 移除；去除 template_cached_tokens、所有流式 chunk 的 logprobs 及独立 usage 帧 prompt_cache_options | temperature=1、reasoning_effort=low、隐式 5m、include_usage、约 3200 字企业资料长前缀及「用一句话介绍你自己」；按运行与协议使用唯一前缀，流式/非流式各冷写（cache_write_tokens 仅观察、不阻断命中）与命中一轮；命中时独立 usage 帧、finish/choice usage 及非流式 usage 顶层 cached_tokens 必须等于嵌套值且>0；KimiK31；P0 | P0 |
| K80 | 流式工具闭环 F1、Schema 与最终 receipt 全等（AGDC2-110） | PDF 唯一 P0：工具调用闭环/流式，最终回答与确定性样例不符；按原始动态工具触发与历史回传验证 | max_completion_tokens=16384、reasoning_effort=low、stream+include_usage、required；record_probe 恰好一次且 F1=1.0，arguments 严格 count=0（JSON integer）、enabled=false（JSON boolean）、city=Beijing（JSON string），无额外字段；第二步 tool_choice=none，回传实际历史，要求 stop、无新调用、最终正文不 Trim 全等 09e437328538a15baa685b88；KimiK31；P0 | P0 |

| K81 | 工具异常提前结束的缓存 usage 回执兜底（AGDC2-189） | required 工具调用提前终止为 Decode 500、无 finish_reason 或以 length 结束的 200 SSE 时，已完成的预填充缓存计量不得随异常丢失 | 唯一 16 段长前缀、多轮工具历史、required、隐式 5m、动态 prompt_cache_key、max_completion_tokens=16、stream+include_usage；500 核验 Decode 错误，200 SSE 核验 [DONE]，finish_reason 仅允许缺失或 length，且无完整工具调用；两种形态均要求 Msh-Usage-Cache-Write-Tokens-5m 与最终 usage.prompt_tokens_details.cache_write_tokens 为正整数且一致，prompt_tokens>0；当前 200 SSE 有头无 usage 即 FAIL；KimiK31；P0 | P0 |

| K82 | Schema 工具异常 server_interrupted 与完整用量（AGDC2-189） | maxLength=1 触发工具参数不完整，必须明确 server_interrupted，且输入、输出、总量和缓存写入计量完整 | 唯一 16 段长前缀、隐式 5m、动态 prompt_cache_key、required、max_completion_tokens=32、stream+include_usage；500 的 error.code 或 200 的 finish_reason/error.code 必须为 server_interrupted；prompt_tokens>0、completion_tokens>=0、total_tokens=输入+输出、cache_write_tokens>0 且与响应头一致；旧 Decode/无终态、正常 stop/tool_calls 或完整调用均 FAIL；KimiK31；P0 | P0 |
| K83 | Responses input_file(PDF) 不支持应 400 拒绝（AGDC2-119） | Kimi 官方当前实测返回 400 invalid_request_error；渠道 200 静默丢弃附件不得通过 | 内存构造带 AGDC2-119 标记的最小合法 PDF，input_file+input_text，model 环境注入；断言 HTTP 400 及 error.type/code=invalid_request_error，error.message 仅留证不判；KimiK31；P0 | P0 |
| K84 | Chat n=0 与 n=1 均按官方返回 200 和正常字符串正文（AGDC2-119） | 图片要求 n=0 应拒绝，但官方当前实测 n=0/n=1 均 200、均返回 1 个 choice 和 OK 字符串，故按官方验收 | 两种取值分别单发，仅保留 model、messages 与 n；断言 HTTP 200、合法 JSON、choices 长度 1、content 为非空字符串、finish=stop；KimiK31；P0 | P0 |
| K85 | Chat 入口真实 token 计数与窗内请求受理（AGDC2-206） | 入口粗估将真实 999,989 tokens 虚高为 1,714,085 并以 1,000,000 阈值误拒；按原请求验证窗内正常受理及真实 token 计数 | hello world 重复 499,935 次+max_completion_tokens=1024；断言 HTTP 200、非空 choices、无 context_length_exceeded、usage.prompt_tokens=999,989；KimiK3；P0 | P0 |
| K86 | stop 数组最多 5 个停止序列（AGDC2-215） | 旧上限 4 将合法 5 个停止序列误拒；官方允许 5 个、6 个才拒绝，按官方上限验收 | stop-a 至 stop-e 返回 HTTP 200 且 choices 非空；追加 stop-f 返回 HTTP 400 且 error.message 含 maximum length 5；KimiK3；P0 | P0 |
| K87 | Chat max_completion_tokens=1048577 超上限放行（AGDC2-215） | Chat 端口超 1M 输出预算被 400 拒绝，Responses 与官方均放行；按官方行为验证正常生成 | 单条 user「你好」+max_completion_tokens=1048577；断言 HTTP 200、非空 choices、无参数错误，正文或思考内容非空；usage.completion_tokens 仅记录；KimiK3；P0 | P0 |


## 运行方式

```bash
# 运行所有客户问题复现测试
pytest tests/test_k_customer_issue.py -v

# 使用 marker 运行
pytest -m k_customer_issue -v

# 运行特定测试
pytest tests/test_k_customer_issue.py::TestCustomerIssue::test_pydantic_schema_tool_call_stream_agdc2_2 -v

# 运行 P0 优先级测试
pytest tests/test_k_customer_issue.py -m p0 -v
```

## 测试用例说明

### test_pydantic_schema_tool_call_stream_agdc2_2 (K1)

**客户问题**：glm-5.3 通过 `/v1/chat/completions` 发起流式请求报错【$$不兼容】。

**请求特征**（全部来自客户原始 curl）：
- `thinking={"type": "enabled"}`：开启思考模式
- `stream=true` + `stream_options={"include_usage": true}`：流式并要求 usage
- `tool_choice` 强制指定 `submit_d2_product` 函数
- `tools` 使用 Pydantic v2 自动生成的 JSON Schema，`parameters` 中含
  `$defs` 定义与 `$ref` 引用（【$$不兼容】问题的核心对象）
- `temperature=0.1`、`max_tokens=4096`
- 通话内容分析场景：从坐席-客户对话中提取产品与工作分类信息

**验证链**（对应客户问题修复后的预期行为）：
1. 服务端正常处理该请求并返回流式 chunks（原始报错【$$不兼容】时，
   HTTP 非 200 直接抛异常，用例失败）
2. `finish_reason` 合法（工具调用场景应为 `tool_calls`；思考模型 reasoning
   耗尽 max_tokens 时可能为 `length`，也接受 `stop`/`eos`/`ended`）
3. 强制 `tool_choice` 下必须返回指定的 `submit_d2_product` 工具调用（含 id）
4. 流式增量 `tool_calls` 片段按 index 聚合后，`function.arguments` 为合法 JSON
5. 工具参数满足 schema 必填项：`core_work_type` 非空字符串
6. `stream_options.include_usage` 的 usage 返回（软校验：缺失仅告警，
   部分部署不实现该参数）

**实现要点**：
- `collect_stream_tool_calls`（用例内嵌套函数）：OpenAI 流式协议中
  tool_calls 以增量片段下发（按 index 分片，`function.arguments` 逐段
  追加），需按 index 聚合成完整调用后才能做 JSON 合法性与必填项校验
- 工单原始请求含 `temperature=0.1`——原样保留（test_k 整套件保持
  原始测试参数，不参与全局采样覆盖；top_p/seed 工单未指定，
  不注入）
- 不进 smoke 集（K 类用例均不进——用户指定）

### test_repeated_request_stability_agdc2_3 (K2)

**客户问题**：同一 curl 命令循环执行 5 次左右出现返回信息异常。

**请求特征**（全部来自客户原始 curl）：
- `thinking={"type": "enabled"}`：开启思考模式
- `stream=true` + `stream_options={"include_usage": true}`：流式并要求 usage
- `logprobs=true` + `top_logprobs=4`：返回 token 对数概率
- `n=1`、`frequency_penalty=0`、`presence_penalty=0`、`top_p=0.95`、`temperature=1`
- `user`：终端用户标识（32 位以上哈希串）
- `X-Cache-Buster` 请求头：`$(date +%s)` 防缓存，每次执行生成新值——
  用例在每次迭代前更新 `api_client.session.headers["X-Cache-Buster"]`
  （追加迭代序号保证快速执行间取值也唯一）
- system prompt 要求每次回答以"很高兴为您服务"开头

**断言策略**（按客户要求：五次响应和内容都正常即 PASS）：
每次迭代断言三项——
1. 流式 chunks 非空（HTTP 非 200 时 `chat_completion_stream` 直接抛异常）
2. `finish_reason` 合法（`stop`/`tool_calls`/`eos`/`ended`/`length`）
3. 正式回答内容非空

5 次全部正常才判定通过；任一次异常即失败，并报告**第几次**及异常详情
（客户反馈为"5 次左右"出现异常，定位到具体迭代次数有助于问题复现）。

**软观察**（记 warning 不判失败）：
- 回答未以"很高兴为您服务"开头（system prompt 要求，偏离供问题定位）
- `stream_options.include_usage` 未返回 usage（部分部署不实现）

**实现要点**：
- 相邻请求间隔 3s（`K2_REQUEST_INTERVAL_SECONDS`，末次后不等待），
  模拟客户循环执行 curl 的节奏，用例总时长增加约 12s
- 工单原始请求含 `temperature=1`、`top_p=0.95`——原样保留
  （test_k 整套件保持原始测试参数，不参与全局采样覆盖；
  seed 工单未指定，不注入）
- 不进 smoke 集（K 类用例均不进——用户指定）

**关于 `user` 字段**（`"user": "a74685ef..."`）：
OpenAI Chat Completions 协议的标准可选字段——**终端用户唯一标识符**，供
服务端做监控、滥用检测与计量归属；**不参与模型生成，对输出内容无影响**。
客户传的是哈希串（不传明文身份是官方推荐做法）。

硬编码风险评估：
- vLLM/SGLang 等 OpenAI 兼容实现对该字段**接受但通常忽略**（或仅记日志），
  传任意字符串、甚至不传，请求都不会因此失败
- 该值不是凭证（非 API key），无泄露风险
- 极少数网关若对 `user` 做白名单/绑定校验，保留客户原值反而能如实暴露该
  部署行为——符合 K 类"原样复现"定位

结论：用例保留客户原始值（`K2_USER_ID`）是安全且忠实的做法。

### test_anthropic_prompt_cache_creation_agdc2_4 (K3)

**客户问题**：通过 Anthropic 协议发送带 prompt cache 的流式请求，服务端日志
`anthropic cache stats` 中 `cache_creation_tokens` 一直为 0（同时
`cache_read_tokens` 有值），说明 `cache_control` 断点未被落实、未创建缓存。

**请求构造**（客户提供的证据为服务端日志而非 curl，请求为按协议构造的
代表性复现）：
- 端点：`{base_url}/anthropic/v1/messages`（与客户网关布局一致，`base_url`
  由 Jenkins 参数透传，不硬编码）
- 头：`x-api-key`（透传 API_KEY）+ `anthropic-version: 2023-06-01`
  （长期 GA 版本，第三方兼容网关的事实标准；官方 SDK v2.1.0+ 虽已升级到
  `2026-10-21`，但对兼容网关而言旧版本兼容面最广且不会失效。prompt caching
  在 `2023-06-01` 上即为 GA，无需 `anthropic-beta` 头）
- `system` 为块列表，末块标记 `cache_control: {"type": "ephemeral"}`；
  前缀填充至约 19 万字符（约 11 万+ tokens）——**对齐客户场景规模**
  （客户 prompt_tokens=111283；若缺陷为规模相关，过短前缀无法复现），
  同时远超协议最小可缓存长度 1024 tokens
- 前缀最前方带**每次运行唯一的批次号**（时间戳+随机串），保证第 1 次请求
  不会命中历史运行遗留的缓存，避免跨运行误判
- `stream=true`（与客户场景一致），`max_tokens=512`（缓存断言只关心
  input 侧 usage）
- 超时保护：超长前缀 prefill 耗时显著，请求超时下限 1200s（参考 D 类
  用例模式，配置已大于该值时为 no-op）

**验证逻辑（两次请求法）**：
| 请求 | 前缀 | 断言 |
|------|------|------|
| 第 1 次 | 唯一新前缀（带 cache_control） | `cache_creation_input_tokens > 0`（创建缓存） |
| 第 2 次 | 相同前缀 | `cache_read_input_tokens > 0`（命中缓存） |

**字段名兼容**：Anthropic 协议 API 返回 `cache_creation_input_tokens` /
`cache_read_input_tokens`，客户日志的网关内部名为 `cache_creation_tokens` /
`cache_read_tokens`——断言两种拼写均兼容。

**判定**：
- 两个断言全过 → PASS（缓存创建与命中均正常，问题已修复）
- 第 1 次 `creation` 为 0 → FAIL（客户症状：cache_creation 一直为 0，
  未创建缓存；若部署仅实现隐式前缀缓存而无 cache_control 落实，也会在此暴露）
- 第 1 次创建成功但第 2 次 `read` 为 0 → FAIL（缓存创建后不可命中）

**注意事项**：
- 该用例依赖同一 `base_url` 下同时存在 OpenAI（`/v1/chat/completions`，
  conftest 连通性检查用）与 Anthropic（`/anthropic/v1/messages`）两套路径
  ——与客户网关部署布局一致
- `input_tokens < 1024` 时告警（前缀过短时 creation 为 0 属协议预期，
  需加大 `K3_PREFIX_TARGET_CHARS`）；`< 100000` 时提示低于客户场景规模
- 前缀规模与实际 tokens 的换算依赖部署的 tokenizer（中文约 1.3~1.7
  字符/token），实际值以响应的 `input_tokens` 为准
- 不进 smoke 集（K 类用例均不进——用户指定）

### test_negative_frequency_penalty_treated_as_zero_agdc2_13 (K4)

**客户问题**：`frequency_penalty=-2` 且不传 `max_tokens` 时，请求一直没有返回。

**机理**：`frequency_penalty` 取值范围 [-2, 2]（OpenAI 规范），-2 为合法极值。
fp<0 按出现次数**奖励**已出现 token，形成无饱和正反馈：循环 token 的 logit
随出现次数持续增长、压制 EOS，自然终止失效；不传 `max_tokens` 时输出上限
= 剩余上下文（可能十余万 tokens），生成耗时远超网关/客户端超时，观感即
"一直没有返回"（引擎层最终会以 finish_reason=length 停止，但远超任何合理
超时）。附带可用性风险：此类请求长时间占用调度槽与 KV cache。

**平台修复契约**：`frequency_penalty<0` 时按 0 处理（防御性钳制）。
因此用例设计为：**输入保持客户原值 -2、不传 max_tokens，断言按 fp=0 的
预期结果**。

**请求构造**：
- 仅 `model` / `messages` / `frequency_penalty=-2` / `stream=false`，不传
  `max_tokens`（客户原始请求形态）
- **连发 3 次，消息各异**（`K4_USER_PROMPTS` 三条不同开放问题）——仅一次
  调用可能无法严谨验证：钳制若未生效，单次请求也可能侥幸自然结束；
  不同消息降低偶然性，未钳制的退化重复更难在不同 prompt 下全部侥幸通过
- `chat_completion` 封装会固定附带默认 `max_tokens=2048`（无法省略），
  破坏"不传 max_tokens"的前提——故按 K3 先例手工构造 payload 直发
- 客户原始 prompt 未提供，选用常规开放问题，验证正常生成即可

**断言**（fp=0 预期结果，每次请求独立断言）：
1. 响应时间预算内返回——专用预算客户端（E8 先例：`timeout=120` +
   `retry_times=0`，最坏耗时 = 单次预算而非预算×(重试+1)），超预算
   无响应即客户问题复现（FAIL）
2. `finish_reason` 为自然结束（`stop`/`eos`/`ended`）——未传 max_tokens
   时 `length` 表示生成跑满输出上限（=剩余上下文），即退化重复未被
   钳制的特征
3. 回答内容非空

3 次全部正常结束才判定通过；任一次异常即失败，并报告**第几次**及该次
消息（用例内嵌套函数 `run_request` 承载单次请求逻辑，失败归因到具体
迭代）。相邻请求
间隔 3s（`K4_REQUEST_INTERVAL_SECONDS`，末次后不等待），总时长额外
约 6s。

**软观察**：单次耗时超过预算一半（60s）时告警——修复后正常应在数秒内返回。

**设计决策记录**：
- 连发 3 次（消息各异）：单次调用可能无法严谨验证问题，3 次全部正常
  结束才 PASS，任一次失败报告第几次
- 不进 smoke 集：未修复时最坏耗时约 3×`K4_RESPONSE_BUDGET_SECONDS`
  （360s），避免拖慢冒烟套件（K 类用例均不进 smoke 集——用户指
  定）
- 对照场景（fp=0 不传 max_tokens）按决策跳过：修复契约明确后无需对照隔离，
  单一场景即可判定
- 若平台未来将契约改为 400 拒绝（而非钳制），本用例会在"请求失败
  HTTP 400"处 FAIL，需同步调整

**注意事项**：
- 修复方式为静默钳制（非 OpenAI 官方语义——官方允许 -2 并会放大重复），
  本用例编码的是平台契约；F 类 API 兼容性如需覆盖该语义差异另行评估
- fp=-2 的退化重复具有模型依赖性（若 EOS 始终占优则不退化）——但 K 类
  对同一部署回归，客户已在其模型上复现，风险可接受

### test_thinking_disabled_suppresses_reasoning_agdc2_7 (K5)

**客户问题**：`thinking.type=disabled` 后 `reasoning_tokens` 仍=100/75、
`reasoning_content` 照常输出——客户无法关闭思考，关思考相关功能（低延迟
模式、关思考温度档）全部失效。

**官方契约（以端点实测为准）**：官方 FAQ 与端点实际行为不符，以实测为准
——`thinking.type=disabled` 后思考完全关闭：
- `reasoning_tokens` 为空（0/缺失）
- 无 `reasoning_content`（思考内容不输出）
- 正文正常返回

客户网关对 `disabled` 不响应（rt 仍>0），与官方实测不一致。用例即按
官方实测预期断言。

**请求构造**：
- 仅 `model` / `messages` / `thinking={"type": "disabled"}` /
  `temperature=0.6`（官方关思考档唯一合法温度，契约见 K6——disabled 下
  给 1 或 0 会被 400 拒绝）/ `stream=false`，不传 `max_tokens`（手工构造
  payload 直发，K3/K4 先例，保持客户原始参数面）
- 连发 3 次（消息各异）+ 相邻间隔 3s（K4 模式，末次后不等待），
  任一次不符合即失败并报告**第几次**及该次消息
- 客户原始 prompt 未提供，选用常规开放问题

**断言**（官方实测预期，每次请求独立断言）：
1. 无思考内容——`reasoning_content` / `reasoning` 字段均为空
2. `reasoning_tokens` 为空（0/缺失）——兼容 `usage.reasoning_tokens`
   （Kimi/Zhipu 风格）与 `usage.completion_tokens_details.reasoning_tokens`
   （OpenAI 风格）两种拼写
3. 正文非空（官方实测正文正常返回）
4. `finish_reason` 自然结束（`stop`/`eos`/`ended`，未传 max_tokens）

**软观察**：响应未携带 usage 时告警（无法观测 reasoning_tokens，缺失视为
"为空"——与官方实测"rt 为空"一致）。

**实现要点**：
- 与 K1 的 `thinking={"type": "enabled"}` 为同一参数面（客户网关的
  thinking 对象）；与本框架 B2 类的 `enable_thinking` /
  `chat_template_kwargs` 参数面不同——B2 在后端直连部署上通过不代表网关
  此路径正确，故需独立复现
- 不进 smoke 集（K 类用例均不进——用户指定；单次数秒内返回，
  无 K4 的长预算风险）

**注意事项**：
- 修复方向应为网关将 `thinking.type=disabled` 落实到后端思考开关；
  翻译层只实现 enabled 分支的不对称实现是常见根因（与 K1 的翻译层
  遗漏可能同源）
- 若后端仅支持其他关闭思考的参数面（如 `enable_thinking=false`），网关
  应做翻译；客户按 thinking 对象关闭的用法不应失效

### test_thinking_temperature_tier_agdc2_8 (K6)

**背景**：客户问题中"关思考相关功能（低延迟模式、**关思考温度档**）全部
失效"——K5 验证关思考本身，本用例验证温度档联动校验。

**官方契约**（kimi-k3 官方说明，thinking 模式 × temperature 档位联动）：

| thinking | temperature | 官方行为 |
|---|---|---|
| disabled | 0.6 | 合法：200 正常返回 |
| disabled | 1 | 400 拒绝，报 `only 0.6 is allowed for this model in non-thinking mode` |
| disabled | 0 | 400 拒绝，报 `only 0.6 is allowed for this model in non-thinking mode` |
| enabled | 1 | 合法：200 正常返回 |
| enabled | 0.6 | 400 拒绝，报 `only 1 is allowed for this model in thinking mode` |
| enabled | 0 | 400 拒绝，报 `only 1 is allowed for this model in thinking mode` |

**请求构造**：
- 6 个场景复用同一提示词（`K6_USER_PROMPT`），仅 `thinking` 与
  `temperature` 变化——被测参数是场景唯一变量
- payload 仅 `model` / `messages` / `thinking` / `temperature` /
  `stream=false`，不传 `max_tokens`（手工构造 payload 直发，K3-K5 先例）

**断言**：
1. 合法组合：HTTP 200 + `choices[0].message.content` 非空（enabled 场景
   可能含 `reasoning_content`，属正常思考输出，**不在本用例断言范围**
   ——关思考本身由 K5 验证，本用例专注温度档联动契约）
2. 非法组合：HTTP 400 + 错误信息包含官方文案（**忽略大小写的子串匹配**，
   对错误体 JSON 结构不敏感——官方文案可能嵌在 `error.message` 等不同
   位置）

**判定矩阵**：
- 网关未实现联动校验（非法组合也 200）→ FAIL（客户症状：关思考温度档
  失效）
- 校验过严（合法组合也 400）→ FAIL（过度修复）
- 400 但错误文案与官方不一致 → FAIL（对客户的错误提示偏离官方）
- 六组合全部符合官方契约 → PASS

**设计决策记录**：
- **每场景单次请求**：与 K4/K5 的多次连发不同——参数合法性校验是
  确定性行为（要么 400 要么不 400），不存在"时好时坏"的偶然性，无需
  重复验证；K4/K5 的多次连发针对的是非确定性的生成行为
- **错误文案采用子串匹配而非全等**：官方文案可能随版本微调前后缀，
  核心语义（`only 0.6 is allowed` / `only 1 is allowed`）稳定；忽略
  大小写避免大小写风格差异误报
- **不进 smoke 集**（K 类用例均不进——用户指定；4 次请求均为数
  秒级（2 次生成 + 2 次快速 400），无 K4 的长预算风险）

### test_thinking_effort_reasoning_length_agdc2_8 (K7)

**背景**：kimi-k3 官方思考强度参数为顶层 `reasoning_effort`（官方文档
use-reasoning-effort / kimi-k3-quickstart），K3 恒开思考；K2.x 的
`thinking` 配置在 K3 已废弃（官方迁移指引：移除 thinking 改用
reasoning_effort）。官方预期思考长度（reasoning_tokens）随档位递增。
若档位倒挂，说明网关对思考强度的翻译/映射存在缺陷（如各档映射到
同一后端参数）。

**请求构造**：
- **只按官方格式传参（无回退）**：顶层 `reasoning_effort`，不带
  thinking 对象（官方迁移指引：K2.x thinking 配置在 K3 废弃）
- **请求顺序（客户指定）**：升序轮 low → high → max 发送后比对
  思考长度，降序轮 max → high → low 逆向重发后再比对——正逆两轮
  排除请求顺序相关干扰（缓存/预热），两轮各自按 low < high < max
  三档软对比（medium 不参与对比）
- 最后依次验证：medium 顶层（合法档位，按官方预期 200 放行，
  不参与对比）→ medium 嵌套 `thinking={"type": "enabled",
  "effort": "medium"}` 预期 400——废弃的 K2.x thinking 配置下
  medium 为非法档位（客户指定契约）
- 各档请求内容与 `temperature=1` 完全相同（开思考档契约温度，
  见 K6），相邻间隔 3s，不传 `max_tokens`（观察思考自然长度，
  K4/K5 先例；手工构造 payload 直发）
- 提示词选用需要逐步推理的问题（鸡兔同笼），使档位间思考长度差异
  可观测

**断言**（硬——请求基本健康，否则长度对比无意义）：
1. 每次官方档请求（升序轮 3 + 降序轮 3 + medium 顶层 1）HTTP 200 +
   正文非空 + `finish_reason` 自然结束（`stop`/`eos`/`ended`，
   未传 max_tokens）
2. 嵌套 thinking.effort=medium 预期 HTTP 400

**对比**（软——**倒挂不判失败，仅告警**，按客户要求）：
- 升序轮与降序轮各自独立比对 low < high < max（round 前缀区分
  "升序轮/降序轮"）；low 与 high、high 与 max 的
  `reasoning_tokens` 应严格递增；任一对倒挂/持平（低档 ≥ 高档）→
  `test_logger` 警告 + `record_warning` 记入报告，用例**仍通过**
- 任一轮对比三档均为 0 → 告警思考强度参数可能未生效或服务端未
  上报思考 tokens，跳过该轮档位对比
- `reasoning_tokens` 兼容 `usage.reasoning_tokens`（Kimi/Zhipu 风格）
  与 `usage.completion_tokens_details.reasoning_tokens`（OpenAI 风格）
  两种拼写（K5 先例）；单次响应缺 usage 时软告警（K5 先例）

**判定矩阵**：
- 任一官方档请求失败（非 200/空正文/非自然结束）→ FAIL（对比前提
  被破坏）
- 嵌套 thinking.effort=medium 未按预期 400 → FAIL（废弃配置下非法
  档位校验缺失）
- 两轮均递增（low < high < max）→ PASS（无警告）
- 任一轮档位倒挂/持平 → **PASS + 警告**（行为质量偏离而非服务
  故障，按约定不判失败，报告留痕供定位档位映射问题）

**设计决策记录**：
- **纯官方格式（无回退）**：按客户要求只按官方顶层 reasoning_effort
  传参，不做 thinking.effort 回退——官方迁移指引明确"移除 K2.x
  thinking 配置"，网关应支持官方参数面
- **medium 档顶层 200 放行、嵌套 400**：按客户契约，顶层
  reasoning_effort=medium 为合法档位（200 放行，但不参与思考长度
  对比）；嵌套 thinking.effort=medium 在废弃的 K2.x 配置下为非法
  档位，预期 400
- **temperature=1 显式传递**：官方文档说明 K3 temperature 固定 1.0
  （建议省略）；本网关按 K6 契约显式传 1（开思考档唯一合法温度），
  test_k 整套件保持原始测试参数——全局 `--sampling-params` 温度
  覆盖对 K 用例不生效，档位对比前提不受影响
- **正逆两轮请求顺序**：按客户指定顺序 low→high→max 比对后
  max→high→low 再比对——逆向重发可排除请求顺序相关干扰（前缀
  缓存命中/推理预热使后发请求思考变长等），两轮独立软对比，任一
  轮倒挂均告警留痕
- **倒挂为软判定**：档位倒挂属思考预算映射的行为质量偏离，服务
   本身仍正常响应——按客户要求不判失败，`record_warning`（报告
   可见）+ `test_logger` 警告（日志可见）双通道留痕
- **不进 smoke 集**：max 档思考生成为长耗时请求（数十秒级），
  避免拖慢冒烟套件（同 K4 理由）

**注意事项**：
- 修复方向应为网关完整支持官方顶层 `reasoning_effort` 参数
  （含 medium 档放行）并对废弃 thinking 配置的非法档位做校验
- 思考长度本身有随机性（temperature=1 采样），轻微倒挂可能偶发
  ——警告定位用；若稳定倒挂则为档位映射缺陷（如各档映射到同一
  后端思考预算参数）

### test_required_chitchat_calls_tool_agdc2_9 (K8)

**背景**：客户工单原始问题：`tool_choice=required` + 闲聊
"Reply with exactly: OK"（无工具意图）下不发起工具调用——
tool_calls 键缺失、finish=length、completion_tokens 恒被吃满
max_tokens（关思考 1000/3000 级别均如此）、正文仅 "OK"、耗时
~15.6s（正常 ~1.5s，双峰）；开思考下 reasoning 消耗远小于预算
但整体仍被吃满（mt=3000 仍不调）。预期（工单）：finish 应为
tool_calls 而非 length、关思考 ct 应较小、开思考 rt 应 <
max_tokens、正文应正常收到调用工具的响应信息。

**请求构造**：
- tools=[get_weather(city)]（获取北京天气的工具）+
  `tool_choice="required"`，user 提示词 "Reply with exactly: OK"
  （客户原始口径，无工具意图——缺陷触发条件）
- 轮次（客户实测级别）：关思考 mt=1000、关思考 mt=3000、开思
  考 mt=3000
- temperature 按网关档位联动约束：disabled→0.6、enabled→1（非
  该值被 400 拒绝，无法构建场景）
- 非流式手工 payload 直发（需 tools/tool_choice/max_tokens/档位
  温度——精确控制请求字段集，wrapper 会固定附带 max_tokens/stream
  等默认字段）

**断言**（硬）：
1. 每轮 HTTP 200 + choices + usage 存在（ct 判定数据源）
2. tool_calls 存在且为 get_weather 函数调用（type=function、
   name=get_weather）、arguments 为合法 JSON（city 值不限定）
3. `finish_reason == "tool_calls"`（而非 length——length 即 token
   预算被消耗殆尽的缺陷形态，关/开思考均不允许）
4. `ct < max_tokens`（关思考下应较小；缺陷形态为 ct 恒吃满预算）
5. 开思考：`rt < max_tokens`（思考不吃完预算；rt 双拼写兼容）

**判定矩阵**：
- 任一轮非 200 / 缺 choices / 缺 usage / 缺 completion_tokens →
  FAIL（判定数据源被破坏）
- 任一轮 tool_calls 缺失 / finish≠tool_calls / ct≥max_tokens /
  （开思考）rt≥max_tokens 或 rt 未上报 → FAIL（缺陷形态）
- 全部轮满足 → PASS

**设计决策记录**：
- **P1（按客户工单）**
- **mt 级别**：关思考 1000/3000、开思考 3000——客户工单实测
  级别（官方行为对照级别 256/2000 由 K9 验证，两用例同场景不
  同级别）
- **耗时不断言**：缺陷轮 15.6s 级 vs 正常 1.5s 级双峰仅日志留
  痕——finish 断言已覆盖其缺陷形态，绝对耗时受网络抖动影响易
  误报
- **不进 smoke 集**：缺陷轮 15.6s 级长耗时 + 缺陷概率性

**注意事项**：
- 修复方向为上游 required 强制调用；K8/K9 同场景不同级别互补，
  上游只修部分级别时另一用例仍可拦截

### test_required_chitchat_official_behavior_agdc2_11 (K9)

**背景**：官方 api.moonshot.cn/kimi-k3 实测：闲聊 "Reply with
exactly: OK" + required → finish=tool_calls、强制返回 get_weather
调用（city 瞎猜 London/UNKNOWN——值不限定）、reasoning 仅 38
token——符合 [OI] required「必须发起至少一次工具调用」规范。
Alaya 同场景缺陷：finish=length、reasoning 吃满 256/2000 预算、
tool_calls=None；有工具意图时（北京天气）两站一致正常。

**请求构造**：
- tools=[get_weather(city)]、`tool_choice="required"`、user 提示
  词 "Reply with exactly: OK"（客户原始口径，无工具意图）
- 轮次（镜像 Alaya 缺陷实测级别）：关思考 mt=256、关思考
  mt=2000、开思考 mt=256、开思考 mt=2000
- temperature 按网关档位联动约束：disabled→0.6、enabled→1
- 非流式手工 payload 直发（同 K8）

**断言**（硬）：
1. 每轮 HTTP 200 + choices + usage 存在
2. tool_calls 强制返回且为 get_weather 函数调用、arguments 为合
   法 JSON（city 值不限定——官方亦瞎猜）
3. `finish_reason == "tool_calls"`（官方行为；而非 length）
4. `ct < max_tokens`（预算不被吃满）
5. 开思考：`rt < max_tokens`（官方同场景 reasoning 仅 38；缺陷
   形态为吃满预算；rt 双拼写兼容）

**判定矩阵**：
- 任一轮 tool_calls 缺失 / finish≠tool_calls / ct≥max_tokens /
  （开思考）rt≥max_tokens 或 rt 未上报 → FAIL（Alaya 缺陷形态：
  finish=length、reasoning 吃满预算、tool_calls=None）
- 全部轮满足 → PASS（对齐官方行为）

**设计决策记录**：
- **P1（按客户工单）**
- **以官方行为为预期**：required「必须发起至少一次工具调用」，
  官方闲聊场景亦强制返回 get_weather（city 瞎猜不限定）
- **mt 级别 256/2000**：镜像 Alaya 缺陷实测级别（与 K8 客户工单
  级别 1000/3000 同场景互补——上游只修部分级别时另一用例仍可
  拦截）
- **耗时不断言**：同 K8 理由（finish 断言已覆盖缺陷形态）
- **不进 smoke 集**：缺陷轮 15.6s 级长耗时 + 缺陷概率性

### test_tool_choice_four_modes_support_agdc2_15 (K10)

**背景**：客户问题（AGDC2-15）：OpenAI 协议 tool_choice 让模型
在准备工具调用时按请求指定的类型/模式生成调用（Agent 自定义
工具场景）；上线前版本未指定模型专属的工具调用格式解析器，
GLM-5.3-Flash 不支持该语义。修复：Worker 侧指定生成解释器，
支持渲染字段至模型聊天模版（zai-org/GLM-5.3-Flash 的
chat_template.jinja）。需支持四种模式：auto（模型自主决定）、
required（必须调用工具）、named（必须调用指定工具）、none
（禁止调用工具）。

**请求构造**：
- 原始验证脚本口径（glm53_flash_suite 的 tool_auto/tool_
  required/tool_named/tool_none.sh）：max_tokens=2048、非流式、
  不传 thinking（GLM-5.3-Flash 默认思考，参考结果含
  reasoning_content，不做思考断言）
- 采样参数豁免（用户口径）——原始脚本指定 temperature=0，原样
  保留，不受全局 SAMPLING_PARAMS（Jenkinsfile，经
  `--sampling-params`）覆盖；top_p/seed 脚本未指定，不注入；
  reasoning_effort 不在此列，保持原始口径不传
- 工具两个：get_weather(city) + get_current_time(timezone)
  （两个工具使 named 模式可判定）
- 轮次：auto/required/none 用工具意图提示词 "Call get_weather
  for Beijing and report the temperature."；named 指定 get_
  current_time 且提示词保持原始口径的天气意图 "Look up Beijing
  weather."——named 与提示词自然意图不同向，若 named 语义未
  生效（被忽略按 auto 处理）模型会按意图调 get_weather，从而
  检出「指定工具未被强制」

**断言**（硬）：
1. 每轮 HTTP 200 + choices 存在（该模式不被支持即非 200）
2. auto/required：tool_calls 存在且形状合法（type=function、
   arguments 合法 JSON）、finish_reason=="tool_calls"
3. named：tool_calls 存在且 function.name==指定工具
   （get_current_time）、finish_reason=="tool_calls"
4. none：tool_calls 缺失、content 非空、finish_reason=="stop"

**判定矩阵**：
- 任一轮非 200 / 缺 choices → FAIL（该模式不被支持）
- auto/required/named 轮 tool_calls 缺失 / 形状异常 / finish≠
  tool_calls → FAIL（模式语义未生效）
- named 轮调用的不是指定工具 → FAIL（named 强制语义未生效）
- none 轮出现 tool_calls / 正文为空 / finish≠stop → FAIL（none
  语义未生效）
- 全部轮满足 → PASS

**设计决策记录**：
- **P0（按客户工单，AGDC2-15）**
- **采样参数豁免（用户口径）**：test_k 整套件保持原始测试参数
  （`conftest.py` 模块级规则 `RAW_SAMPLING_EXEMPT_FILES`）——
  原始脚本指定 temperature=0，原样保留，不受全局
  SAMPLING_PARAMS 覆盖；top_p/seed 脚本未指定，不注入；
  reasoning_effort 不在 SAMPLING_PARAMS 内，保持原始口径不传
- **named 判定设计**：指定与提示词意图不同的工具（提示词为天
  气意图、named 指定 get_current_time）——原始脚本 named 与意
  图同向（named=get_weather+天气提示词），无法区分「named 生
  效」与「named 被忽略后按意图调用」；不同向设计使 named 未
  生效时直接被检出
- **auto 断言依据**：提示词为明确的工具意图（原始脚本同款），
  auto 下模型应发起调用；参考结果（results/tool_auto.json）
  亦为 tool_calls
- **usage 仅日志**：原始脚本未做预算断言，本用例测模式支持，
  不引入无关断言
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 修复方向为 Worker 侧生成解释器；四模式任一不支持即 FAIL
- Kimi K3 基线：2026-10-26 staging（nvidia-B300）实测 required 轮
  HTTP 500 `prefill_internal_error`（"Kimi K3 required tool call
  is missing or incomplete"）——该 FAIL 为 kimi-k3 待修复基线；
  auto 轮通过（默认思考、响应含 reasoning_content，不做思考断
  言）
- marker：`GLM53FLASH` + `KimiK3`（K 套件按模型分组标记）

### test_response_format_three_modes_support_agdc2_16 (K11)

**背景**：客户问题（AGDC2-16）：OpenAI 协议 response_format 让
模型按指定格式输出（Agent 场景）；DingoRouter 不支持该结构化输
出语义。修复：Router 侧支持结构化生成语义并实现语义转发至引
擎。需支持三种模式：json_object（输出为合法 JSON 对象）、
json_schema（输出符合指定 JSON Schema）、text（纯文本，协议默
认）。

**请求构造**：
- 原始验证脚本口径（glm53_flash_suite 的 response_json_object/
  response_json_schema.sh）：temperature=0、max_tokens=2048、
  非流式、不传 thinking；采样参数豁免——原始脚本指定
  temperature=0 原样保留，top_p/seed 未指定不注入
- json_object 轮：`response_format={"type":"json_object"}`，提
  示词 "Output a JSON object with fields city=Beijing and
  value=17. No markdown."
- json_schema 轮：`response_format={"type":"json_schema",
  json_schema:{name:"weather", strict:true, schema:{city:
  string, temperature:number, required, additionalProperties:
  false}}}`，提示词 "Give estimated temperature for Beijing
  as a JSON object matching schema."
- text 轮：`response_format={"type":"text"}`（协议默认模式，
  原始脚本未单测，按需补齐）

**断言**（硬）：
1. 每轮 HTTP 200 + choices 存在（该模式不被支持即非 200）
2. 正文非空、finish_reason=="stop"（参考结果均自然结束）
3. json_object：json.loads(正文) 为 dict（对齐原始脚本 jq 校验
   `fromjson | type=="object"`）
4. json_schema：json.loads(正文) 为 dict 且 city 为字符串、
   temperature 为数值（非 bool）、键集合恰为 {city, temperature}
   （对齐原始脚本 jq 校验）
5. text：正文非空（纯文本语义，不强制 JSON）

**判定矩阵**：
- 任一轮非 200 / 缺 choices → FAIL（该模式不被支持）
- 任一轮正文为空 / finish≠stop → FAIL
- json_object/json_schema 轮正文不可解析为 JSON 对象 → FAIL
  （结构化输出语义未生效）
- json_schema 轮键集合/字段类型不符 schema → FAIL（schema 约束
  未生效）
- 全部轮满足 → PASS

**设计决策记录**：
- **P0（按客户工单，AGDC2-16）**
- **口径对齐原始脚本**：json_object/json_schema 轮的提示词、
  response_format、jq 校验逻辑均按 response_json_object.sh /
  response_json_schema.sh 原样还原
- **text 轮补齐**：原始脚本未单测 text（协议默认模式），按用户
  要求补齐支持验证——断言保持宽松（正文非空+自然结束），不强
  制「非 JSON」反向断言（模型输出什么纯文本均合法）
- **usage 仅日志**：原始脚本无预算断言，不引入无关断言
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 修复方向为 Router 侧结构化生成语义转发；三模式任一不支持即
  FAIL
- marker：`GLM53FLASH`（K 套件按模型分组标记）

### test_reasoning_effort_levels_support_agdc2_17 (K12)

**背景**：客户问题（AGDC2-17）：GLM-5.3-Flash 使用 GLM 自己的聊
天模版，字段为 reasoning_effort 且放在 chat_template_kwargs 里；
而 OpenAI 协议/参考脚本将其放在顶层。Router 需要在 OpenAI 协议
外层捕获该字段并传给引擎。修复：Router 侧支持语义转发。需支持：
low/high/max/空（空=不发送该字段，默认档），且不管
reasoning_effort 放在顶层还是嵌套在 chat_template_kwargs 里，
请求都能被正常接受和处理并输出正常响应，否则用例失败。

**请求构造**：
- 原始验证脚本口径（glm53_flash_suite 的 reasoning_low/
  reasoning_high/reasoning_max.sh）：temperature=0、
  max_tokens=2048、非流式、不传 thinking、顶层
  `reasoning_effort`、`chat_template_kwargs={"clear_thinking":
  true}`（原始脚本原样保留）；采样参数豁免——原始脚本指定
  temperature=0 原样保留，top_p/seed 未指定不注入
- 嵌套放置（GLM 聊天模版原生口径）：`reasoning_effort` 放进
  `chat_template_kwargs`（与 clear_thinking 并列），不发送顶层
  reasoning_effort
- 提示词 "Explain why 17*19=323 with intermediate reasoning if
  available."（原始脚本口径，各轮相同——放置与档位为唯一变量）
- 空档：不发送 reasoning_effort 字段（原始脚本无对应档，按需补
  齐；两种放置口径下同构）

**轮次矩阵**（2 放置 × 4 档 = 8 轮）：

| # | 放置 | reasoning_effort |
|---|------|------------------|
| 1-4 | 顶层 | low / high / max / 空 |
| 5-8 | 嵌套 chat_template_kwargs | low / high / max / 空 |

**断言**（硬）：
1. 每轮 HTTP 200 + choices 存在（该放置/档位不被支持即非 200）
2. 正文非空、finish_reason=="stop"（参考结果均自然结束）

**判定矩阵**：
- 任一轮非 200 / 缺 choices → FAIL（该放置/档位不被支持）
- 任一轮正文为空 / finish≠stop → FAIL
- 全部轮满足 → PASS

**设计决策记录**：
- **P0（按客户工单，AGDC2-17）**
- **双放置覆盖**：原始问题即"GLM 模版将 reasoning_effort 放在
  chat_template_kwargs 里，而参考脚本放在顶层"——两种口径都需
  被正常接受和处理，缺一即 FAIL
- **档位效果仅观测**：档位对思考的实际影响（rt/reasoning 长度）
  仅日志留痕——参考脚本未做档位间断言，思考长度为模型行为质量
  （非确定性行为），不做硬断言
- **空档补齐**：原始脚本仅覆盖 low/high/max，空档（不发送该字
  段，默认行为）按用户要求补齐
- **usage 仅日志**：原始脚本无预算断言，不引入无关断言
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 修复方向为 Router 侧语义转发；任一放置/档位不支持（400/500）
  即 FAIL
- Router 若静默剥离该字段（请求仍 200），响应侧不可观测区分——
  各轮 rt/reasoning 长度日志可作人工核查线索
- marker：`GLM53FLASH`（K 套件按模型分组标记）

### test_stop_sequence_prefix_leak_agdc2_21 (K13)

**背景**：客户问题：stop=["橘子"] 的流式请求，期望输出 "苹果、香
蕉、"（正文在停止词处截断、不含停止词），实际输出 ">苹果、香蕉、"
——被截断正文前面多输出了一个 ">" 符号（stop 截断逻辑把停止词
的某个字符/片段泄漏到了正文开头）。缺陷为通用 stop 截断逻辑，
同时适用于 GLM-5.3-Flash 与 KimiK3。

**请求构造**（按客户原始请求体还原）：
- 提示词 "请依次说出：苹果、香蕉、橘子、西瓜、葡萄。每个水果之
  间用顿号分隔，不要省略。"
- `stop=["橘子"]`、`stream=true`
- glm-5.3-flash（模型名含 flash）：另传 `thinking={"type":
  "enabled"}`、`reasoning_effort="low"`（客户原始请求体口径）
- KimiK3：不传 thinking/reasoning_effort（按 K5 口径：网关对
  thinking 参数兼容性未知，缺陷本身与其无关）
- 其余采样参数（temperature/top_p/seed）不发送（客户原始请求体
  即如此；test_k 整套件保持原始测试参数——无全局注入口；
  手工 payload 直发）

**断言**（硬）：
1. SSE 解析成功且有正文增量（收到 content delta）
2. finish_reason == "stop"（stop 序列触发，非 length）
3. 合并正文严格等于 "苹果、香蕉、"（多余前缀如 ">"、停止词泄
   漏、未截断均 FAIL）
4. 正文不含停止词 "橘子"（遵循 stop 语义）

**判定矩阵**：
- 无 SSE 事件 / 无正文增量 → FAIL
- finish ≠ stop → FAIL（stop 序列未触发）
- content ≠ "苹果、香蕉、" → FAIL（核心缺陷检出：多余前缀/停
  止词泄漏/未截断）
- content 含 "橘子" → FAIL
- 全部满足 → PASS（修复后预期）

**设计决策记录**：
- **P0**（客户报障，逐字符契约明确）
- **双标记**：`GLM53FLASH` + `KimiK3`（缺陷为通用 stop 截断逻
  辑，两个环境均需回归）
- **严格相等断言**：客户期望输出完全确定（">苹果、香蕉、" 对
  "苹果、香蕉、"），逐字符比对最敏感；温度未固定（客户原始请
  请求体不发送采样参数），水果列表+顿号结构在正常采样下稳定
  截断于停止词前
- **thinking 参数差异化**：glm-5.3-flash 按客户原始请求体传
  thinking+reasoning_effort；KimiK3 按既有 K5 口径不传
- **usage 仅日志**：客户问题与预算无关
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 若 FAIL 形态为 "苹果、香蕉、橘子、..."（未截断）说明 stop 未
  生效（另一种缺陷形态，同样 FAIL）
- 若 FAIL 形态为多余前缀（如 ">"），即客户原始缺陷
- marker：`GLM53FLASH` + `KimiK3`（K 套件按模型分组标记）

### test_orphan_tool_message_rejected_agdc2_21 (K14)

**背景**：客户问题：messages 中 tool 角色消息前无带 tool_calls 的
assistant 消息（孤儿 tool 消息，且请求未定义任何 tools），属协议
非法请求，网关应做校验并返回 400 Bad Request；实际返回 200 放行，
模型把孤儿 tool 消息当普通上下文推理（流式输出 reasoning_content/
正文）。

**请求构造**（按客户原始请求体还原）：
- messages：user "今天天气怎么样？" 后直接跟 tool 消息
  （`tool_call_id="call_abc123"`、`content="{\"weather\":\"晴\"}"`），
  中间无 assistant tool_calls
- `stream=true`；不定义 `tools`；不传 thinking/采样参数（客户原
  始请求体即如此；test_k 整套件保持原始测试参数——无全局注入
  口；手工 payload 直发）
- GLM-5.3 与 GLM-5.3-Flash 请求完全一致（原始请求体无模型专属字
  段，仅 model 名不同）

**断言**（硬）：
1. HTTP 400（Bad Request——协议非法请求必须被拒绝）

**判定矩阵**：
- HTTP 400 → PASS（修复后预期）
- HTTP 200（放行并生成）→ FAIL（核心缺陷检出；测试取样至多 8 个
  SSE 事件留证 reasoning/正文预览后失败）
- 其他状态码 → FAIL（非预期拒绝形态）

**设计决策记录**：
- **P0**（协议校验缺失，客户报障）
- **双标记**：`GLM53FLASH` + `GLM53`（缺陷为通用消息校验逻辑，
  两个环境均需回归）
- **严格 400**：客户口径 "期望 HTTP 400"；422 等其他 4xx 属不同
  修复实现，如网关改用其他状态码需同步调整本断言
- **取证设计**：缺陷形态（200 放行）下先取样 SSE 事件再 FAIL，
  失败信息中直接携带模型"把孤儿 tool 消息当上下文推理"的证据
  （对齐客户原始日志中 reasoning_content 逐段推理的现象）
- **usage 仅日志**：客户问题与预算无关
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 修复方向为网关/引擎侧消息协议校验（tool 消息必须跟随带
  tool_calls 的 assistant 消息）
- marker：`GLM53FLASH` + `GLM53`（K 套件按模型分组标记）

### test_short_input_prefix_cache_threshold_agdc2_21 (K15)

**背景**：客户问题（平台原始验证信息）：短文本缓存命中率不达标，根
因推理引擎默认前缀缓存分块撮合的最小可缓存块长过大（vLLM 默认 640
token 量级），客户输入低于该块长（如 625 token）时完全不缓存，命中
率远低于目标；平台修复为细粒度前缀匹配（sglang `--prefix-match-
unit 64` / vLLM 对应参数调小，单一缓存块内补充更细粒度的缓存点）。

**请求构造**（OpenAI 协议 `/v1/chat/completions`，非流式）：
- 测试点1 内容：K15_MID_UNIT（"本知识库涵盖产品规格、接口说明与
  常见问题处理流程。"）× 20 ≈ 480 中文字符（≈280-320 tok，落于
  64 < N < 640 区间中部，两侧留裕量）
- 测试点2 内容：K15_SHORT_CONTENT（"请简要介绍北京的历史文化背景
  与著名景点。"）≈ 21 字符（含对话模板开销 < 64 tok）
- `max_tokens=16`；不发送采样参数（test_k 整套件保持原始测试参
  数——无全局注入口；手工 payload 直发）
- 每个测试点相同请求连发两次（第 1 次建缓存、第 2 次测命中）

**断言**（硬）：
1. 前提自检：服务端 `usage.prompt_tokens` 落在对应区间（64 < pt1 <
   640、pt2 < 64）——内容长度估算漂移导致前提失效时 FAIL 并提示
   调整常量
2. 测试点1：第 2 次请求 `cached_tokens > 0`（修复后应正常缓存；
   修复前 640 粒度下为 0——即客户 625 tok 不缓存场景）
3. 测试点2：第 2 次请求 `cached_tokens == 0`（低于最细匹配粒度
   64 tok 不可缓存）

**取值约定**：cached_tokens 取 `usage.prompt_tokens_details.
cached_tokens`（OpenAI 标准位置），兼容 `usage.cached_tokens` 拼
写；GLM-5.3 与 GLM-5.3-Flash 请求完全一致（仅 model 名不同）。

**设计决策记录**：
- **P0**（缓存核心功能失效，客户报障）
- **双标记**：`GLM53` + `GLM53FLASH`（前缀缓存为引擎/推理平台通
  用能力，两个环境均需回归）
- **协议选择**：原始验证信息来自 /v1/messages 与 /v1/responses
  协议的 usage 统计，本用例统一走 OpenAI /v1/chat/completions 并
  取 prompt_tokens_details.cached_tokens（框架主协议，便于 CI 全
  量回归）
- **双向断言**：既验证修复（短输入应缓存）也验证粒度下限（<64 不
  缓存），避免"全部 cached=pt"的过拟合假实现
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 修复前 640 粒度下测试点1 即 FAIL（cached=0），测试点2 恒 PASS
- 若实际 prompt_tokens 接近区间边界（640 或 64），优先调整内容
  常量而非放宽断言
- marker：`GLM53` + `GLM53FLASH`（K 套件按模型分组标记）

### test_prefix_cache_hit_rate_threshold_agdc2_39 (K16)

**背景**：客户问题（平台原始验证信息）：短文本缓存命中率不达标——
修复前固定前缀每轮 cached=7680/input=8693（88.35%）、多轮上下文
87.16%，均低于 90% 目标；根因 640 token 分块粒度将共享前缀截断
（8192 → 12×640=7680，损失 512），细粒度匹配（64）后固定前缀命中
率应 ≈8192/8693≈94.2% ≥ 90%。

**请求规模推算**（由原始信息反推，对齐客户场景）：
- 共享前缀 ≈8192 tok → K16_PREFIX_TEXT ≈12800 中文字符
  （K16_PREFIX_FILLER_UNIT 41 字符 × 313 = 12833 字符，中文 ~1.55 字符/tok）
- 每轮新增问题 ≈501 tok（input 8693 − 前缀 8192）→ 每轮
  ~780 字符（问题开头 ~60 字符 + K16_QUESTION_FILLER 64 字符 × 11）
- 轮次：10 轮，排除第 1 轮预热，实测 9 轮（对齐原始验证口径）

**请求构造**（OpenAI 协议 `/v1/chat/completions`，非流式）：
- 模式1 固定前缀：10 轮独立请求 `[system K16_PREFIX_TEXT,
  user question_for(k)]`——每轮问题以轮次号开头保证前缀在问题
  开头处分叉，user 内容每轮唯一
- 模式2 多轮上下文：单会话 history 逐轮追加（system 前缀 + 历史
  问答 + 新问题），问题带 "本轮请仅回复：收到。"（控制 assistant
  回复极短、不放大每轮新增 token），assistant 回复取实际响应
  content
- `max_tokens=16`；不发送采样参数（test_k 整套件保持原始测试参
  数——无全局注入口；手工 payload 直发）

**断言**（硬）：
1. 固定前缀模式：Σcached_tokens / Σprompt_tokens（实测 9 轮）
   ≥ 90%，FAIL 信息携带对照原始验证 88.35%<90%
2. 多轮上下文模式：Σcached_tokens / Σprompt_tokens（实测 9 轮）
   ≥ 90%，FAIL 信息携带对照原始验证 87.16%<90%

**取值约定**：同 K15——`usage.prompt_tokens_details.cached_tokens`
优先，兼容 `usage.cached_tokens`；zero_cache_rounds（零命中轮次）
仅日志留痕；usage 其余字段仅日志。

**设计决策记录**：
- **P0**（缓存命中率低于承诺目标，客户报障）
- **双标记**：`GLM53` + `GLM53FLASH`（同 K15，两个环境均需回归）
- **推算口径**：640 粒度下每轮命中 7680 = 12×640 反推前缀为
  8192 tok（截断损失 512）——由此构造 ~12800 字符前缀，使修复
  前后命中率分别落在 90% 阈值两侧（88.35% vs 94.2%），确保断言
  有检出力
- **两种模式**：固定前缀（Agent 场景：同一 system prompt 反复使
  用）与多轮上下文（对话场景：会话内历史增长），对齐原始验证的
  两个维度
- **预热排除**：第 1 轮为首建缓存（cached 必为 0），排除后实测
  9 轮，与原始验证口径一致
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 模式2 多轮上下文修复前 ≈92-93%（7680 截断 + 历史追加稀释），
  固定前缀模式（≈87-88%）为主要检出点
- 实际模型回复若超短（"收到。"）以外内容过多，会稀释命中率——
  问题已带 "本轮请仅回复：收到。" 约束
- marker：`GLM53` + `GLM53FLASH`（K 套件按模型分组标记）

### test_stop_newline_in_reasoning_agdc2_12 (K17)

**背景**：客户契约：指定停止符为换行符 `"\n"` 并开启思考时，停止
符同样作用于推理（reasoning）输出——推理里出现的第一个换行即触
发停止，正文（content）不会生成；反之若换行未触发停止、继续输
出正文，则换行符未生效。

**请求构造**（按场景构造，OpenAI 协议 `/v1/chat/completions` 流式）：
- messages：单条 user "请简要介绍量子计算的基本概念与应用前景。"
  （思考开启下推理输出自然含换行——第一个换行即应触发停止）
- `stop=["\n"]`、`stream=true`
- `thinking={"type":"enabled"}` 显式开启思考（K1 口径）
- `max_tokens=512` 防御性预算（正常应在推理早期几十个 token 内触
  发停止，仅防缺陷形态下无界生成）
- 不发送采样参数（test_k 整套件保持原始测试参数——无全局注入
  口；手工 payload 直发）

**断言**（硬）：
1. SSE 解析成功（收到事件）
2. 合并正文为空（核心——stop 在推理阶段触发，正文未生成；收到
   正文即换行符未生效）
3. `finish_reason == "stop"`（停止符触发，非 length）
4. 合并 reasoning 不含 `"\n"`（stop 语义：输出在停止符前截断、
   停止符不泄漏到输出）

**判定矩阵**：
- 推理中第一个换行触发停止、无正文、finish=stop、reasoning 无
  换行 → PASS（契约行为）
- 换行未触发停止、推理带换行继续并输出正文 → FAIL（核心缺陷检
  出：正文断言/换行泄漏断言任一命中）
- 思考被忽略直接输出正文 → FAIL（正文非空，同样命中核心断言）
- finish=length 且正文为空（换行未生效且思考吃满预算）→ FAIL
  （finish 断言命中）

**设计决策记录**：
- **P0**（stop 核心语义在推理阶段失效，客户报障）
- **单标记**：仅 `GLM53`（用户指定，本用例仅在 GLM-5.3 环境回
  归，不进 GLM53FLASH 集）
- **测试技术**："将 stop 用到推理上"——思考输出几乎必然在早期出
  现换行，因此无需构造特殊提示词即可确定性验证停止符是否作用于
  推理阶段；正文是否生成即判定分水岭
- **max_tokens=512 防御性预算**：无客户原始 curl，设预算仅防缺陷
  形态下无界生成；契约行为下远用不到
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 若引擎将 stop 仅作用于正文（不作用于推理）：推理完整输出（含
  换行）、正文在第一个正文换行处截断——正文非空 + reasoning 含
  换行，断言 2/4 双重检出
- **模型真实响应打印**（用户要求）：合并正文/思考全文、finish、
  usage 在断言前打印到日志——失败时日志中同样可见，便于诊断
- usage 仅日志（流式下客户场景未带 stream_options.include_usage，
  usage 可能为空）
- marker：仅 `GLM53`（K 套件按模型分组标记；用户指定不含
  GLM53FLASH）

### test_output_json_as_input_context_agdc2_28 (K18)

**背景**：客户问题（AGDC2-28）：上次请求输出的 assistant JSON
作为下次请求的输入上下文提交即报错——`Failed to deserialize
the JSON body into the target type: missing field 'name'`。触发
形态：助手历史 tool_calls 列表混有
1. 空占位调用：`function.name=""`、`id=null`、`arguments="{}"`
   （报错 missing field `name` 即指向它）——模型侧修复已明确
   任何情况下不返回空 function，本用例按用户指定不再保留该空
   function 场景（回放数据中已移除）；
2. 真实 bash 调用：`name="bash"`、`id="call_8af1ab36a4154c25"`，
   arguments 为 `'"command":"cd ... ", "description": "..."}'`
   ——缺开头 `{`、非合法 JSON（内部 `data,json`、`SKlLL` 等怪
   字符均为工单原文，原样保留）。
（按客户 agent 两步流程解读：第一个 tool 调用即第一步"输出
JSON 到 *.json 文件"——其 name/id 在返回数据中丢失；bash 调
用即第二步，读取/复制第一步输出的 skill_weekly.json）
修复逻辑（开发回复）：
1. 先按原有逻辑解析、校验请求，正常请求直接通过；
2. 解析失败后，识别 assistant 历史中的空占位调用；同一列表还有
   其他真实调用时，移除空占位项、保留真实调用，再重新校验（只有
   空占位项时不直接删除）；
3. 真实 bash 调用的 arguments 即使缺少开头 `{`，仍作为字符串保
   留，不补 `{`（请求能通过 router 不代表该字符串成为合法工具
   参数 JSON）；
4. 兼容 assistant 历史里重复的 reasoning_content /
   reasoning_context，保留最后一个值。

注：模型侧根上解决（任何情况下不返回空 function）生效后，空
占位场景不再产生——本用例按用户指定不再保留空 function 场
景，回放历史仅保留真实 bash 调用（缺 `{` arguments 原样）+
reasoning 双字段，验证剩余契约：含真实工具调用的上次输出可回
填为下次请求输入上下文。

后续问题（开发文档：glm5.3 返回 messages[141].tool_call_id
must reference an unanswered tool call 问题——SMG 1.13.0 修复
上线后引出）：不再报 missing field `name`，但出现新问题——
`messages[141].tool_call_id must reference an unanswered tool
call in the preceding assistant message`。完整根因链（开发确
认）：
1. 模型返回了一个空的 function（id=null）——根本原因；
2. 客户端工具执行后回填错误结果：真实调用因 arguments 缺 `{`
   无法执行（`[Tool call could not be executed because its
   arguments were invalid.]`，以其真实 id 回填）；空 function
   因 id=null，客户端构造 ToolMessage 校验失败
   （ValidationError: tool_call_id Input should be valid
   string, input_value=None），遂以
   `tool_call_id="missing_tool_call_id"` 回填错误说明；
3. 再次请求时该悬空 tool_call_id 不指向任何未应答调用，被协
   议校验拒绝（messages[141] 报错）。
根上解决（开发建议）：模型不要返回空的 function——不同客户端
工具处理结果的方式不同。

**请求构造**（按客户 agent 两步流程还原+根因断言请求，OpenAI
协议 `/v1/chat/completions` 非流式，手工 payload 直发）：
- **第一个请求**（第一步"输出 JSON 到 *.json 文件"）：user 单轮
  要求直接输出技能周报数据 JSON 对象（3-5 条示例记录，明确无需
  真实数据——防御模型因"无工作区数据"拒绝虚构而输出 error
  JSON；不带工具定义——直接输出 JSON 才可确定性落盘）；
  max_tokens=2048（留足
  思考预算余量，防御正文被思考耗光）；测试代为执行"输出 JSON
  到 *.json 文件"——从正文提取最外层 `{...}`（容忍 markdown
  代码块围栏/前后杂文）、json.loads 校验后写入测试脚本同级目录
  下临时文件 `tests/k18_temp_skill_weekly.json`（对应工单中的
  skill_weekly.json）
- **工具读取**：测试代为执行第二个请求上下文中 bash 工具调用的
  读取语义——读取第一个请求输出的临时 JSON 文件，回读 json 与
  第一个请求输出一致
- **第二个请求**（核心）：user（"请分析工作区数据并生成技能周
  报图表。"）→ assistant（content=null、reasoning_content +
  reasoning_context 双字段并存、tool_calls=[真实 bash 调用
  （arguments 缺 `{`、非合法 JSON，工单原样保留）]——空占位
  调用已按用户指定移除）→ tool（role=tool，
  tool_call_id=call_8af1ab36a4154c25，content=工具读取到的临
  时 JSON 文件内容，防御性截断上限 3000 字符——协议必需：
  assistant 带 tool_calls 后必须紧跟匹配工具结果消息，实测缺
  失被 400 拒绝 messages[2] missing tool results）→ user 追问
  （"请继续完成任务。"）；tools：bash 工具定义（agent 场景——
  模型输出调用了 bash，请求必然定义了该工具）；max_tokens=512
  （工单口径）
- **第三个请求**（根因断言）：复刻工单首个 user 回合——user
  单轮 "请分析工作区数据并生成技能周报图表。"（与第二个请求
  历史第 0 条同一消息，常量 K18_CHART_PROMPT 单一来源复用），
  带 bash 工具定义，max_tokens=2048（同第一个请求防御口径——
  留足思考预算余量）；工单中模型在该回合输出了空占位调用与畸
  形 bash arguments（根因行为），本请求断言本次输出结构完整
- 采样参数不发送（用户指令）——三个请求一致：test_k 保持原始
  测试参数（工单原始请求未指定，不注入）
- **测试完成后删除生成的临时 JSON 文件**（finally 兜底，断言失
  败同样清理）

**断言**（硬）：
1. 第一个请求 HTTP 200 且正文可提取合法 JSON 对象（第一步契约：
   输出 JSON 到文件）
2. 工具读取临时 JSON 文件成功（回读 json 与输出一致）
3. 第二个请求 HTTP 200（核心——上次输出 JSON 必须可作为下次请
   求的输入上下文，报错复现即 FAIL）
4. 第二个请求 choices 存在且非空 + message 结构存在（响应可正
   常生成）
5. 第三个请求 HTTP 200 且模型发起工具调用（生成图表必须执行
   绘图脚本——工单场景中模型对该消息即发起 bash 调用；纯文本
   回答无法覆盖根因），每条调用 name 非空、id 非空、arguments
   为合法 JSON 对象（根因断言：模型不得返回空 function；同时
   覆盖工单同款畸形 arguments 缺 `{` 的模型输出缺陷）

**判定矩阵**：
- 第一个请求未输出合法 JSON 对象（正文空/无 `{...}`/解析失败）
  → FAIL（第一步"输出 JSON 到文件"契约未达成）
- 临时 JSON 文件回读失败或与第一个请求输出不一致 → FAIL（工具
  读取链路破损）
- 第二个请求被接受（200）且正常生成 → PASS（上下文回填成功）
- 第二个请求非 200 → FAIL（含真实工具调用（缺 `{` arguments）
  +reasoning 双字段的上次输出未被接受为输入上下文）
- 200 但无 choices / 无 message 结构 → FAIL（上下文被接受但未
  正常生成）
- 第三个请求模型未发起工具调用 → FAIL（无法验证根因断言——
  工单场景中该回合必然发起工具调用）
- 第三个请求任一工具调用 name 为空 / id 为空 → FAIL（根因复
  现：模型返回空 function——客户端将以 missing_tool_call_id
  回填，后续请求被协议校验拒绝）
- 第三个请求任一工具调用 arguments 非合法 JSON 对象 → FAIL
  （工单同款畸形 arguments 模型输出缺陷复现）

**设计决策记录**：
- **P0**（按客户工单，AGDC2-28）
- **明确不断言**：arguments 被补 `{`（修复明确不补——通过
  router 不代表该字符串成为合法参数 JSON）
- **空 function 场景移除（用户指定）**：模型侧修复已明确任何
  情况下不返回空 function——回放历史不再保留空占位调用；
  K18 聚焦剩余契约（真实工具调用缺 `{` arguments 原样+
  reasoning 双字段+回填接受），空 function 的模型侧保证由本
  用例第三个请求（根因断言）验证（原 K27 已按用户决定合并回
  K18）
- **响应形态宽松**：只测"上下文被接受"——正文或继续调用工具
  均可（历史是工具调用场景且提供了 bash 工具），content/
  tool_calls 仅日志
- **role 拼写**：docx 中为 `"assitant"`——报错与修复逻辑均不涉
  及 role，判定为文档笔误，按标准 `assistant` 还原
- **reasoning 重复字段覆盖方式**：dict 无法表达同键字面重复，
  以 reasoning_content + reasoning_context 两拼写并存覆盖兼容
  路径（"保留最后一个值"为 router 内部合并行为，响应不可见，
  不断言）
- **采样参数不发送（用户指令）**：对齐 K10 口径——test_k 保持
  原始测试参数（工单原始请求未指定，不注入）
- **两步流程还原（用户指定测试逻辑）**：第一个请求输出临时
  JSON 文件、第二个请求调用工具读取后回填——对应客户 agent
  场景中两个 tool 调用（输出 JSON 到文件 + bash 读取该文件）；
  临时文件落盘测试脚本同级目录（tests/），测试完成后 finally
  兜底删除（断言失败同样清理）
- **第一个请求不带工具定义**：直接输出 JSON 才可确定性落盘
  （带工具定义时模型可能改为发起工具调用，正文无 JSON 可写盘）
- **第一个请求明确生成示例记录**：测试无真实工作区数据，首跑
  曾因模型"无数据拒绝虚构"输出 error:no_workspace_data——
  提示词明确无需真实数据，保证第一步确定性产出数据记录
- **第三个请求复刻工单首个 user 回合**：根因行为（空占位调用
  +畸形 bash arguments）发生在模型对该消息的响应中——同一消
  息复现条件最贴近；与第二个请求历史第 0 条共用常量
  K18_CHART_PROMPT（单一来源）
- **tool_calls 非空硬断言**：生成图表必须执行绘图脚本，工单场
  景中模型对该消息即发起 bash 调用——纯文本回答时根因断言
  无从谈起（vacuous pass），故硬断言；行为假设失败时 FAIL 信
  息明确
- **arguments 合法 JSON 对象断言**：覆盖工单同款畸形
  arguments（缺 `{`）模型输出缺陷——根因文档仅点名空
  function，但畸形 arguments 同样源自模型输出，一并纳入结构
  完整性断言
- **不断言 missing_tool_call_id 悬空引用被放行**：该形态为客
  户端产物（协议上 tool 结果必须引用未应答调用，拒绝是正确行
  为），根因修复在模型侧——不做服务端放行断言
- **工具结果配对为协议必需（实测修正）**：第二个请求
  user→assistant(工单输出)→tool(工具读取结果)→user 追问——
  assistant 带 tool_calls 后必须紧跟匹配 tool_call_id 的
  role=tool 结果消息：原"user 追问携带文件内容"方案被服务端
  400 拒绝（messages[2]: missing tool results for preceding
  assistant tool_calls，prefill_bad_request）；文件内容改经
  tool 消息携带（协议原生位置）；该 400 亦证空 name 反序列化
  层已通过（空占位移除生效——缺陷触发源消除后暴露下一层校
  验）
- **临时文件内容截断上限 3000 字符**：防御模型输出超长 JSON
  撑大第二个请求上下文
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 空占位相关 router 兼容分支（移除空占位项、仅有空占位项时不
  直接删除）不在本用例覆盖范围——模型侧修复后空 function 不
  再产生，回放场景已按用户指定移除空占位调用
- 临时 JSON 文件（`tests/k18_temp_skill_weekly.json`）为运行期
  产物，测试结束（无论成败）即被 finally 删除，不入库
- usage 仅日志
- marker：仅 `GLM53`（用户指定）

### test_over_image_limit_rejected_agdc2_35 (K19)

**背景**：客户问题：单次请求携带超过 16 张图片导致请求失败。
根因：服务端 serving-pool 启动参数显式配置
`--limit-mm-per-prompt {"image":16,"video":1,"audio":0}`（vLLM
多模态单项限额）。契约：超限请求应失败并返回恰当的错误信息
（参考 `"At most 16 image(s) may be provided in one prompt"`）。

**请求构造**（GLM-5.3-Flash 专用，OpenAI 协议
`/v1/chat/completions` 非流式，手工 payload 直发）：
- 代码生成 17 张 32x32 纯色 PNG（IHDR+IDAT+IEND 手工构造，
  base64 data URL，各图颜色不同，无外部依赖）
- 单条 user 消息 content 数组：1 个 text part + 17 个
  `image_url` part（单次请求/单次会话超过 16 图）
- `max_tokens=32` 防御性预算（应在生成前被拒绝）
- 不发送采样参数（test_k 整套件保持原始测试参数——无全局注入
  口；手工 payload 直发）

**断言**（硬）：
1. 响应失败（HTTP 非 200——超限应被拒绝；200 放行即限额未生
   效）
2. 错误信息含 `"at most 16 image"`（大小写不敏感——覆盖
   "At most 16 image(s) may be provided in one prompt" 及网关
   等价表述；信息不恰当即 FAIL）

**判定矩阵**：
- 非 200 且信息含该模式 → PASS（超限被正确拒绝且信息恰当）
- HTTP 200 放行 → FAIL（限额未生效）
- 非 200 但信息不含该模式 → FAIL（失败信息不恰当——如裸
  500/internal error 无超限说明）

**设计决策记录**：
- **P0**（客户报障场景）
- **图片代码生成**：手工构造 PNG 字节（struct/zlib/base64），
  17 张各色不同——自包含、确定性、无外部 URL 依赖；32x32 尺寸
  兼顾视觉编码器的最小尺寸要求
- **恰好 16 张正向对照未纳入**：用户测试要点仅两条（17 张生成
  + 超限失败断言），且避免回归中重度视觉计算
- **断言口径**：原始失败详情截图未收到，以用户给定的参考信息
  "At most 16 image(s) may be provided in one prompt" 为准，
  匹配取大小写不敏感子串（网关可能等价改写措辞）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 若网关/引擎对超限返回 500 而非 400 但信息恰当，断言 1（非
  200）+ 断言 2（信息）均满足 → PASS（用户测试要点为"响应应
  该失败 + 恰当失败信息"，不限定具体状态码）
- **模型真实响应打印**（用户要求）：状态码与响应体全文在断言
  前打印到日志——失败时同样可见，便于诊断
- usage/响应体仅日志
- marker：`GLM53FLASH`（K 套件按模型分组标记；采样参数豁免）

### test_1m_context_request_supported (K20)

**背景**：客户问题：请求报错 `"Input length (918451 tokens)
exceeds the maximum allowed length (781754 tokens). Use a shorter
input or enable --allow-auto-truncate."`（type:
invalid_request_error、code: invalid_request、
metadata.provider_code: bad_response_status_code——网关透传
serving 侧上下文长度校验拒绝）。根因：serving 侧未按 1M 上下文
契约配置（当时最大允许 781754）。契约：模型需支持 1M 上下文请
求——1M 量级输入应正常响应。

**请求构造**（GLM-5.3 适用，OpenAI 协议
`/v1/chat/completions` 非流式，手工 payload 直发）：
- **两阶段：探针自校准 + 主请求**（1M = 输入+输出，总量略小于
  1M——用户口径，余量留给推理框架额外补充的长度）
- **阶段1 探针自校准**：英文重复单元（"Long context
  verification material. ..."）× 2000（约 276K 字符），max_tokens=1，
  从响应 usage.prompt_tokens 精确得出每单元 token 数——客户端
  无分词器，chars/token 启发式误差大（真实环境实测该单元 6.28
  字符/token，chars/4 高估 57%——估算偏低会造成实际输入低于
  旧限 781,754 → 假阳性），规模必须可靠计量
- **阶段2 主请求（两轮）**：按自校准结果重复至输入目标
  960,000 tokens + 尾部简短指令（"以上为背景材料。请直接回复一
  句话，确认已完整收到全部材料。"）；输出预算 max_tokens 覆盖思
  考+正文（计入总量），两轮思考档位（**GLM-5.3 不支持禁用思考、
  仅支持 reasoning_effort 档位**——用户口径；用户指定补 max 场
  景）：
  - ①low 轮 `reasoning_effort="low"` + `max_tokens=1024`——常
    规（真实环境实测默认档思考耗尽 32 预算：reasoning_tokens==
    max_tokens、finish_reason=length、content 为空——预算必须
    覆盖思考+正文的教训）
  - ②max 轮 `reasoning_effort="max"` + `max_tokens=4096`——
    最大思考负载，输出侧同步压窗口（max 档思考显著更长，预算
    放大至 4096）
  → 总消耗 ≈961K/964K tokens
- 单条 user 消息（超长单字符串 content）
- **采样参数不发送**（用户指定）：test_k 保持原始测试参数——工单
  原始请求未指定，不注入（探针与两轮主请求共用同一构造）
- **跑必冷——nonce 前缀绕过 KV 缓存（仅 low 轮，用户加固）**：
  材料头部置每次请求唯一 nonce（时间戳+uuid，可含中文，几十字
  符；探针与 low 轮各自唯一）——前缀必不命中 KV 缓存，真 1M
  冷 prefill。缓存命中只省 prefill 重算，**不绕过准入长度校
  验、不省 KV 内存驻留与 decode 全窗注意力——核心契约验证本
  不受缓存影响**，此为 prefill 侧压测加固；nonce 为常数级几
  十 tokens，对探针计量/1M 总量口径影响可忽略。
  **max 轮取消唯一前缀**（用户口径：输出侧验证——最大思考负
  载 + 非空正文 + 1M 窗口总消耗——不受缓存影响，允许命中历
  史缓存加速）
- **超时处理**：1M token prefill 耗时长，临时将客户端超时上
  调至 900s（finally 恢复；ReadTimeout 不重试——框架约定）

**断言**（硬，每轮）：
1. 探针 200 且返回 usage.prompt_tokens（计量前提）
2. 每轮主请求 HTTP 200（未被拒绝——1M 量级输入应被接受）
3. 每轮 choices 非空且 content 非空（可正常响应）
4. 每轮主响应 usage.prompt_tokens（如有）> 781,754——规模
   sanity（确保真正压过原始故障点，防计量偏差）

**判定矩阵**：
- 探针 200 + 两轮主请求均 200 + content 非空 + prompt_tokens
  > 781,754 → PASS（1M 量级输入在两种思考负载下均正常响应）
- 探针失败/缺 usage → FAIL（断言 1——无法计量规模）
- 任一轮主请求非 200（如原始报错形态 Input length...exceeds...
  ）→ FAIL（断言 2——上下文未按 1M 契约支持）
- 任一轮主请求 200 但 content 为空 → FAIL（断言 3——未正常
  响应）
- 任一轮 prompt_tokens ≤ 781,754 → FAIL（断言 4——用例未真正
  压过故障点）

**设计决策记录**：
- **P0**（客户报障场景）
- **1M = 输入+输出，总量略小于 1M**（用户口径）：输入目标
  960,000 + 输出预算（low 轮 1024 / max 轮 4096）→ 总消耗
  ≈961K/964K——两种 1M 口径（1,000,000 / 1,048,576）下均略
  小于 1M（余量 36K/84K tokens 留给推理框架额外补充的长度；
  prompt_tokens 本身已含聊天模板等框架开销）
- **探针自校准**：客户端无分词器、估算不可靠——先小规模实测
  每单元 token 数再精确生成主请求（真实环境实测：6.28 字符/
  token，探针自动适配任意比率）；高于原始故障上限 781,754 约
  178K（缺陷可复现）
- **禁用思考改为 reasoning_effort 档位 + 预算覆盖思考**：
  GLM-5.3 不支持禁用思考、仅支持 reasoning_effort 档位（用户
  口径）——low 轮（1024）常规；max 轮（4096）最大思考负载、输
  出侧同步压窗口（用户指定补 max 场景；真实环境首轮实测默认
  档思考对该指令约 40 tokens 即将收尾，max 档显著更长故预算
  放大）；探针用 low 档（计量不受生成影响）
- **采样参数不发送**（用户指定）：test_k 保持原始测试参数——
  工单原始请求未指定，不注入
- **跑必冷——nonce 前缀绕过 KV 缓存（仅 low 轮）**（用户加
  固）：真实环境实测同内容重跑会命中 KV 缓存（cached_tokens
  959,744/959,758 ≈ 全量，elapsed 3.0s vs 冷跑 155.1s）——
  low 轮（含探针）材料头部置每次请求唯一 nonce 后真 1M 冷
  prefill；缓存不绕过准入长度校验（原始缺陷形态），核心契约
  验证本不受影响。**max 轮取消唯一前缀**（用户口径：输出侧
  验证不受缓存影响，允许命中历史缓存加速）
- **超时 900s 临时上调**：1M prefill 耗时长于默认 120s（真实
  环境 585K tokens 实测 73.2s、916K 冷 prefill 155.1s；low
  轮必冷 ~2.5-3 分钟，max 轮视缓存命中秒级至 ~3 分钟）；finally
  恢复不影响其他用例
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 真实环境耗时：探针 ~1s + low 轮 1M 冷 prefill ~2.5-3 分钟
  （实测 916K 冷 prefill 155.1s；nonce 保证必冷）+ max 轮视缓
  存命中秒级至 ~3 分钟（无唯一前缀，允许命中历史缓存）——总
  耗时预期 3-6 分钟
- **模型真实响应打印**（用户要求）：状态码与响应体全文在断言
  前每轮打印到日志——失败时同样可见，便于诊断
- usage 仅日志（主响应 prompt_tokens 为实际输入 token 数）
- marker：`GLM53`（K 套件按模型分组标记）

### test_system_message_embedded_tools_accepted_agdc2_20 (K21)

**背景**：客户问题（kimi-k3 工单原始请求体）：messages[2] 为
role=system 且无 content 字段、代之以内嵌 tools 数组（Calculator
单工具——"计算器，只支持单个算术表达式的求值"），服务端反序
列化直接报 400 invalid_request_error / json_parse_error：`"messages[2]:
data did not match any variant of untagged enum MessageContent"`。
该结构虽非 OpenAI 协议标准形态（tools 应为顶层参数），但客户业务
实际在用——契约：服务端应宽容解析该非标结构并正常响应（预期
200）。

**请求构造**（Kimi-K3 适用，OpenAI 协议
`/v1/chat/completions` 非流式，手工 payload 直发）：
- **工单原始请求体原样重放**：三条消息（①role=system 长系统提
  示词；②role=user "Calculate fuel consumption."；③role=system
  无 content 字段、tools 内嵌——缺陷触发点，不修复）+
  stream=false；模型名按框架约定由环境注入，其余字段不改动
- **采样参数不发送**：test_k 保持原始测试参数——工单原始请求
  未指定，不注入
- 单次请求（结构解析为确定性行为，无需多次连发）

**断言**（硬）：
1. HTTP 200（核心——原始报错形态 400 json_parse_error 复现即
   FAIL）
2. 响应为合法 JSON 且 choices 存在
3. message 有效输出：content 非空或 tool_calls 非空（宽容解析后
   无论按"忽略内嵌 tools 文本作答"或"按工具调用响应"均为有效
   成功形态；两者皆空即未正常响应）

**判定矩阵**：
- 200 + choices + 有效输出 → PASS（非标结构被宽容接受并正常响
  应）
- 400（原始报错形态）/其他非 200 → FAIL（断言 1——未宽容解析）
- 200 但 content 与 tool_calls 均为空 → FAIL（断言 3——未正常
  响应）

**设计决策记录**：
- **P0**（客户报障场景）
- **工单原始请求体唯一口径**：非标结构原样重放不修复（缺陷触发
  点），模型名由环境注入（框架约定——客户 curl 中的模型名仅用于
  当时定位，不写入测试）
- **有效输出断言取 content 或 tool_calls**：宽容解析的合理修复
  形态不止一种（忽略内嵌 tools 文本作答 / 按工具调用响应），两
  者均为成功形态——仅断言"200 + 有有效输出"，不为服务端选择
  的实现方式设限
- **单次请求**：结构解析为确定性行为（K6 先例——参数校验无概
  率性），无需连发
- **采样参数不发送**：test_k 保持原始测试参数——工单原始请求
  未指定，不注入
- **打印口径**（用户指令）：运行日志不出现具体模型名——系统提
  示词正文含模型自我介绍，日志仅记字符数概要（原文见用例常量/
  工单）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 模型真实响应打印（用户要求）：状态码与响应体全文在断言前打
  印到日志——失败时同样可见，便于诊断
- usage 仅日志
- marker：`KimiK3`（K 套件按模型分组标记）

### test_cross_protocol_prefix_cache_parity_agdc2_14 (K22)

**背景**：客户问题：相同请求下，Anthropic 协议
（/anthropic/v1/messages）的前缀缓存命中率始终低于
/v1/chat/completions（"缓存始终上不去"）。根因：该链路 system
头部携带 `x-anthropic-billing-header: <逐请求动态值>` 计费行
（字符串/块数组两种 system 形态均涉及），而前缀缓存要求从位置 0
连续匹配——头部逐请求变化导致整个前缀永不命中；chat 协议无此行、
前缀稳定，命中率正常（K15/K16 已验证 ≥90%）。

**修复**（开发）：入引擎前条件剥离——system（字符串或块数组）开头
是 `x-anthropic-billing-header:` 行即去掉，其余内容原样保留。

**测试要点**（用户口径）：
- **同轮等价请求双协议逐轮对比**：同轮同问逐轮交替发送
  /v1/chat/completions 与 /anthropic/v1/messages，前缀头部渠道标
  记行不同（用户指定：剥离计费行后两协议前缀仍从位置 0 分叉——
  互不命中对方缓存条目，各自建条目/各自命中，messages 冷轮为真
  冷；标记差异仅数字符，对命中率影响可忽略），统计二者缓存命中
  率并逐轮比较
- **冷轮不参与比较**：第一次请求为冷轮，两协议均无缓存可命中
  （用户口径：需热轮才能统计命中率）；热轮（第 2 轮起）逐轮比较
- **循环 5 次比对**（用户口径：每次循环的请求消息尽量不一样）：
  2 组中文、2 组英文、1 组中英混合；每组前缀 ~8400-12000 tok +
  每轮唯一问题 ~330-550 tok，整请求长度尽量超过 8k tokens；组间
  前缀内容互不相同，组内批次号防跨运行污染
- **每次循环每协议 1 冷轮 + 2 热轮**（用户口径），共 5 次循环 ×
  2 协议 × 3 轮 = 30 请求，组间间隔 3 秒（用户指定——降低组间背
  靠背请求的调度/缓存抖动）
- **热轮全量 miss 重发加固**（用户指定）：messages 热轮 read=0
  且 creation=0 时同轮重发一次（新计费行、同前缀同问）——重发
  命中→WARN 留痕并按重发结果继续比较（偶发 miss，疑似多实例路
  由/条目可见性问题，交开发排查）；重发仍全量 miss→该组不符合
  预期（剥离失效形态——剥离失效时重发同样 miss，判别力不变）
- **组级判定与 4/5 阈值**（用户指定）：单组失败不中断后续组（五
  组全部执行）；每组判定=该组全部热轮差值 ≤3 个百分点；最终 5
  组中至少 4 组符合预期即 PASS，不足 4 组 FAIL（报文汇总各组判
  定与失败轮细节）
- **计费行**：每请求在 system 头部构造逐请求变化的计费行
  （request_id + 时间戳）——值必须变化：静态值修复前前缀也相同、
  缺陷无法复现=假阴性
- **双 system 形态**：覆盖开发修复的两条剥离代码路径——块数组
  形态断点挂 system 块（K3 口径）、字符串形态断点挂 user 首块
  （内容固定断点前缀逐轮恒定，每轮唯一问题置于断点外）
- messages 请求按开发示例口径：非流式、x-api-key +
  anthropic-version: 2023-06-01 头
- 命中率口径：chat = cached_tokens/prompt_tokens（该轮，K16 字段
  口径）；messages = cache_read/分母（分母按 input_tokens 口径
  自适应——以同轮 chat prompt_tokens 为参照判别官方语义/总量
  语义）

**断言**（硬）：
1. 组级判定（用户指定）：每组判定=该组全部热轮差值 ≤3 个百分点
   （messages 热轮全量 miss 时先同轮重发一次鉴别——见测试要点
   重发加固）；单组失败不中断后续组；最终 5 组中至少 4 组符合预
   期即 PASS，不足 4 组 FAIL，报文汇总各组判定与失败组/轮两侧
   命中率与 usage 细节
2. 每请求 HTTP 200 且响应正常（chat：choices；messages：
   usage+content）

**判定矩阵**（组级判定，≥4/5 组符合预期才 PASS）：
- 修复前（计费行未剥离）：messages 热轮 ≈0% vs chat ≈94% → 差
  ≈90pp > 3pp → 五组全部不符合预期 → FAIL
- 修复后：两协议每热轮均 ≈94% → 差 <3pp → 五组全符合 → PASS
- 偶发单组 miss（重发仍 miss，疑似多实例路由/条目可见性）：该
  组不符合预期、其余组符合 → 4/5 → PASS（error/WARN 留证交开
  发）

**设计决策记录**：
- **P0**（客户报障场景）
- **测试自带计费行**（用户口径）：不区分计费行来自客户请求还是
  平台注入——测试尽量模拟带有 x-anthropic-billing-header 开头的
  请求，以验证开发修复确实正常处理了这样开头的请求消息
- **计费行值逐请求变化**：静态值修复前前缀也相同、缺陷无法复现
  （假阴性）——动态值才是缺陷的触发条件
- **容差 3 个百分点**（用户指定）："基本一致"的量化；缺陷形态差
  ≈90pp，判别度充足；修复后两协议前缀仅差渠道标记行、粒度效应
  相同，差异远小于 3pp
- **冷轮排除**（用户口径）：第一次请求为冷轮——渠道标记行隔离后
  两协议互不命中对方条目（真冷），不参与差值比较（需热轮才能统
  计命中率）
- **渠道标记行隔离**（用户指定）：引擎跨协议共享 KV 时，相同前缀
  会使 messages 冷轮直接命中 chat 刚建的条目（"冷轮即热"）——前
  缀头部渠道标记行（渠道 chat / 渠道 anthropic）使两协议前缀从
  位置 0 分叉，各自建条目/各自命中；标记差异仅数字符，对命中率
  影响可忽略；缺陷判别力不变（剥离失效时 messages 热轮仍全
  miss）
- **重发而非直接 FAIL**（用户指定）：真实环境三轮运行各出现一次
  anthropic 热轮全量 miss（chat 侧三轮零 miss、miss 跨运行游走、
  失败轮曾现 61.4s 长尾）——判定为平台多实例路由/条目可见性偶发
  问题而非剥离缺陷；测试聚焦剥离缺陷回归门禁，偶发 miss 以 WARN
  日志留证交开发，重发命中后继续全程（第 5 组因此恢复覆盖）
- **组级 4/5 阈值**（用户指定）：单组偶发 miss（重发仍 miss）不
  应拦截回归门禁——允许至多 1 组不符合预期；确定性缺陷必然不足
  4 组仍被拦截（剥离失效=五组全挂；单形态缺陷=该形态两组同挂）；
  失败组以 error 日志+最终断言报文留证
- **双 system 形态**：修复方案明确覆盖字符串/块数组两条剥离代码
  路径；字符串形态断点挂 user 首块（Anthropic 标准语义——断点
  前缀含 system）
- **采样参数不发送**（test_k 保持原始测试参数）：手工 payload
  不携带采样字段，缓存命中与采样无关
- **打印口径**（用户指令）：运行日志不出现具体模型名——前缀/问题
  均按字符数概要打印
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 热轮 cache_creation>0（前缀逐请求重建）= 剥离失效的直接信号，
  仅日志留痕（差值断言已覆盖该形态）
- 双低形态（两协议命中率均异常低——疑似全局缓存异常，chat 侧由
  K15/K16 覆盖）仅日志留痕——本用例按用户口径仅判定协议间差值
- usage 全量日志留痕（含 input_tokens/cache_read/cache_creation）
- marker：`GLM53`（K 套件按模型分组标记）

### test_orphan_tool_message_accepted_agdc2_43 (K23)

**背景**：客户问题（新工单，官方对齐口径）：messages 中 tool 角色
消息前无带 tool_calls 的 assistant 消息（孤儿 tool 消息，且请求未
定义任何 tools），平台返回 400
（`"Invalid parameter: messages with role 'tool' must be a
response to a preceeding message with 'tool calls'."`——type:
alaya code error、code: invalid text request——客户定位为网关层
白加的校验）；而智谱官方源对同一请求 HTTP 200 正常应答
「北京今天天气晴朗，气温18℃」，且模型在 reasoning 中实际引用了
tool 消息里的数据（工具数据被模型正常消费）。

**新契约**（客户指定）：预期结果同官方一致——此类消息序列不做
校验、正常出结果。

**与 K14 的关系**：K14（test_orphan_tool_message_rejected_agdc2_21）为当
时工单口径的原始契约（网关校验拒绝 400），按用户指令保持不变；
本用例记录新客户需求（官方对齐契约：接受并正常消费）。二者输入
同类、预期相反——平台采纳官方对齐修复后 K14 将 FAIL，其保留/退
役由用户决定（本用例不改动 K14）。

**请求**（客户新工单原始请求体原样还原）：
- messages：
  1. `{"role": "user", "content": "查一下北京天气"}`
  2. `{"role": "assistant", "content": "好的，我来为您查询北京天
     气数据。"}`（纯文本、无 tool_calls——孤儿条件）
  3. `{"role": "tool", "tool_call_id": "call_weather_001",
     "content": "{\"city\": \"北京\", \"temp_c\": 18,
     \"condition\": \"晴\"}"}`
  4. `{"role": "user", "content": "根据工具返回的数据，用一句话告
     诉我天气。"}`
- `max_tokens=200`（工单原始值；官方同参数下正常答句）；非流式；
  无 tools/thinking
- 采样参数不发送（test_k 保持原始测试参数——工单原始请求未指
  定，不注入）
- 单次请求（确定性行为，无需连发）

**断言**（硬）：
1. HTTP 200（核心——原始 400 拦截形态复现即 FAIL，报文引用原始
   报错文案）
2. 响应合法 JSON 且 choices 非空
3. message 有效输出（content 或 tool_calls 非空——官方形态为正
   常答句，工具调用响应亦为成功形态）

**耗光回退**（K24/K25/K27 口径）：无输出+finish=length 为
max_tokens=200 预算被思考耗尽形态（GLM-5.3 恒开思考）——非契
约违约（HTTP 200 已达成）；以 `reasoning_effort=low` 重发（构
造不变仅加顶层字段，首次请求预算保持工单值 200 不偏离），断
言相同；双强度均未产出即 FAIL（留证交开发）。

**判定矩阵**：
- 修复前（网关白加校验拦截）：400 → FAIL（断言 1，报文标注缺陷
  形态精确复现）
- 无输出+finish=length（思考耗光）→ low 回退重发，断言相同；
  回退后仍无产出 → FAIL（双强度均未产出——留证交开发）
- 修复后（官方对齐）：200 + 有效输出 → PASS

**设计决策记录**：
- **P0**（客户报障场景）
- **K14 保持不变**（用户指令）：K14 为当时工单口径的原始契约，
  不因新需求改动；二者预期相反，平台采纳官方对齐修复后 K14 将
  FAIL——其保留/退役由用户决定
- **工单原始请求体原样重放**：assistant 纯文本消息 + tool 消息
  （无 tool_calls 关联）+ 未定义 tools——孤儿条件最小充分；模型
  名由环境注入
- **max_tokens=200 保持工单值**：官方同参数下正常答句；首次请
  求预算保持工单值不偏离，思考耗尽（finish=length 空正文）形
  态以 reasoning_effort=low 回退重发（K24/K25/K27 口径，构造不
  变仅加顶层字段）——与 400 拦截形态区分
- **官方行为细节软校验**：输出/推理引用工具数据要素（北京/18/
  晴）= 工具数据被模型正常消费的信号——生成措辞自由，仅日志，
  不作硬断言
- **采样参数不发送**（test_k 保持原始测试参数——工单未指定，不注入）
- **打印口径**：模型真实响应（状态码/响应体全文）断言前打印；
  运行日志不含具体模型名（请求侧）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- finish/usage 仅日志留痕
- marker：`GLM53`（K 套件按模型分组标记；工单模型 glm-5.3）

### test_dual_request_response_with_effort_fallback_agdc2_18 (K24)

**背景**：客户问题（新工单）：客户的两个请求（中文"同音词+言部汉
字"写作题、英文数学题），期望均能正常响应并返回正文。两个请求体
均为 glm-5.3、temperature=0.0、max_completion_tokens=32768（工单
原始字段名，非 max_tokens）、非流式。

**风险形态**（用户指定）：默认（max）思考强度下，思考内容可能耗
光 max_completion_tokens 预算——正文为空、finish=length。

**回退契约**（用户指定）：
- 第 1 轮按工单原始请求体直发（不带 reasoning_effort——默认强
  度即 max）；有正常正文即该请求通过并退出
- 思考耗光预算（正文空+finish=length）的请求以
  reasoning_effort="low"（GLM 顶层思考强度参数，K20 口径）重发，
  断言相同
- 第 2 轮只重测第 1 轮耗光的请求（已通过的不重测——用户指定）

**请求**（工单原始请求体原样还原）：
- 请求一：user 单轮中文写作题——文段中找读音相同的二字词语
  （≥4 个入文）、[言部]汉字（≥7 个入文）、800 字上下浮动 10%、
  关键词"月光""这""意义"各限用 ≤2 次（文段与要求按工单原文，
  要求条目间换行、关键词双引号包裹均为工单原文形态）
- 请求二：user 单轮英文数学题——三个正实数 k 使
  f(x)=((x-18)(x-72)(x-98)(x-k))/x 在正实数上恰于两点取最小，
  求 k 之和
- 公共：temperature=0.0（显式）、max_completion_tokens=32768、
  stream=false

**采样参数保持原始**（用户指定）：两个请求体均显式指定 temperature=
0.0——工单原始请求体为唯一口径（test_k 整套件不参与全局
`--sampling-params` 覆盖），top_p/seed 亦不注入。

**断言**（硬，每轮每请求）：
1. HTTP 200
2. 响应合法 JSON 且 choices 非空
3. message 有效输出（content 或 tool_calls 非空）

**判定矩阵**：
- 默认 max 强度两请求均有正文 → 无需回退轮 → PASS
- 一通过一耗光 → 回退轮仅测耗光者，low 有正文 → PASS
- low 回退仍无正文（双强度均未产出）→ FAIL（报文留证交开发）
- 正文空且 finish≠length（非耗光形态的异常空响应）→ FAIL

**设计决策记录**：
- **P0**（客户报障场景）
- **max_completion_tokens 保持工单字段名**（非 max_tokens）：工
  单原始请求体为唯一口径，原样重放
- **默认强度 = 不传 reasoning_effort**（工单体即如此——默认强度
  按 max 计，用户口径）；low 回退用 GLM 顶层 reasoning_effort
  （K20 口径）
- **只重测耗光请求**（用户指定）：已通过的不重测，减少长耗时请
  求重复
- **耗光形态转回退而非直接 FAIL**（用户指定）：耗光是强度×预
  算的组合结果而非响应异常，回退轮保底客户"正常出结果"的诉
  求；双强度均无产出才 FAIL 留证交开发
- **采样参数豁免**（用户指定：工单体显式 temperature=0.0——唯
  一口径，全局覆盖不得改写请求体）
- **打印口径**：模型真实响应（状态码/响应体全文）断言前打印；
  运行日志不含具体模型名（请求侧）
- **超时保护**：max 思考 + 32768 预算耗光耗时显著——单请求超时
  下限 1800s（配置已 ≥ 该值时 no-op）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- finish/usage 仅日志留痕
- marker：`GLM53`（K 套件按模型分组标记；工单模型 glm-5.3）

### test_duplicate_reasoning_content_history_accepted_agdc2_28 (K25)

**背景**：客户问题（工单跟进）：多轮对话回填 assistant 历史时，同一条
assistant 消息携带**两个 reasoning_content 字段**（两轮历史思考未去重
地拼接成同键重复）与上一次请求的正文，预期不报错、正常响应。客户原始
工单还曾因思考内容含 They're/I'm/It's 等英文撇号导致 JSON 破损——
**正文与思考内容可能含单引号/双引号/换行等字符，须兼容处理、不影响
正常的请求格式**（用户指定）。

**契约**（用户指定）：
- 预期不报错、正常响应
- 第一个 reasoning_content 被**第二个覆盖**（宽松解析保留最后一个值，
  K18 修复口径——兼容 assistant 历史重复的 reasoning 字段）

**请求构造**（共三次请求——JSON 链式回填，用户指定；提示词为测试
自行设计，工单未携带具体提示词——用户口径仅要求结构：JSON 链+
两个 reasoning_content）：

| 请求 | messages | 目的 |
|------|----------|------|
| 第 1 次 | [user: 问平方根，要求仅输出 JSON（格式 {"answer": "<你的回答>"}）] | 流式采集第 1 段思考 + 第 1 次正文（JSON——作为第 2 次请求输入回填） |
| 第 2 次 | [assistant(content=第 1 次正文 JSON, reasoning_content=第 1 次思考), user: "继续，2的平方等于几"+要求仅输出 JSON] | 回填第 1 次历史（单键经 dict 表达——K18 口径），流式采集第 2 段思考 + 第 2 次正文（JSON——作为第 3 次请求输入回填） |
| 第 3 次（核心） | [assistant(content=第 2 次正文 JSON, reasoning_content=第 1 次思考, reasoning_content=第 2 次思考), user: "继续，3的平方等于几"] | 重复键回填——预期 HTTP 200 正常响应 |

- `max_tokens=8192`（客户工单原始口径，三次请求一致）、`stream=true`
- 第 3 次请求形态与用户示例一致：messages 以 assistant 历史开头，
  content 为上一次的回复，两个 reasoning_content 分别为前两次请求的
  思考内容

**重复键的表达**（实现要点）：
- 同键字面重复**无法经 dict 表达**（Python dict 自动去重、requests 的
  `json=` 也会丢失重复键）——手工拼接 JSON 文本，以
  `session.post(data=raw)` 直发（Content-Type/Authorization 由
  session 既有头携带）
- **引号兼容（用户指定）**：所有动态值（正文/思考）一律经
  `json.dumps` 序列化后拼接——单/双引号、换行、反斜杠全转义，
  模型回复含任意字符时 JSON 格式均不破损

**发送前三重自检**：
1. raw body 可被 `json.loads` 解析（动态值含特殊字符时转义正确——
   客户原始 JSON 破损形态在此拦截）
2. `"reasoning_content"` 键在 raw body 中出现且仅出现 2 次（重复键
   真实上送，不被 dict 去重）
3. 转义回读一致：`json.loads` 保留最后一个重复键（与服务端宽松解析
   "第一个被第二个覆盖"契约一致），content 与第 2 次正文逐字一致

**断言**（硬）：
1. 第 1/2 次请求：思考与正文均非空（第 3 次请求的构造数据源——被测
   环境应开思考，GLM-5.3 默认开思考，无思考即环境异常 FAIL 留证）、
   正文为合法 JSON（JSON 链——作为下一请求输入回填，断裂即场景无法
   构造 FAIL；容忍 markdown 代码块围栏，如 json 围栏块）、
   finish_reason 合法
2. 第 3 次请求：HTTP 200（核心——报错/4xx 复现即 FAIL）、SSE 事件
   非空、合并正文非空、finish_reason 合法

**耗光回退（K24 口径）**：三次请求均 `max_tokens=8192`，默认 max 档
思考可能耗尽预算（正文空+`finish=length`，K24 实测 32768 预算亦可被
耗光）——该形态不判失败，以 `reasoning_effort=low`（GLM 顶层思考强
度参数，K20 口径）**仅重发耗光请求**（第 3 次重发构造不变，仅加顶层
`reasoning_effort` 字段——HTTP 200 核心契约首次请求已达成，重复键历
史被接受不以正文是否为空转移），断言相同；正文空且 finish≠length 直
接 FAIL；low 回退仍无正文即 FAIL（默认 max 与 low 双强度均未产出——
留证交开发）。

**软观察**：
- 引号覆盖度：三个回填值（第 2 次正文/两次思考）均不含引号/换行字符
  时 `record_warning` 留痕——引号兼容路径本次未被实际覆盖（构造本身
  已保证安全，不判失败）；含则 INFO 留痕路径被真实覆盖
- usage 仅日志（三次请求均未要求 include_usage）

**判定矩阵**：
- 第 3 次请求 200 且正文非空 → PASS（宽松解析契约生效）
- 第 3 次请求 4xx/5xx（严格解析拒绝重复键）→ FAIL（客户问题形态复现）
- raw body 自检失败（转义/重复键丢失）→ FAIL（测试构造缺陷，发送前
  拦截）
- 第 1/2 次请求无思考内容 → FAIL（环境未开思考，无法构造场景，留证）
- 第 1/2 次响应正文非合法 JSON → FAIL（JSON 链断裂——无法构造下一
  请求输入回填，留证）
- 任一请求正文空+finish=length（思考耗光预算）→ 以
  reasoning_effort=low 仅重发该请求（构造不变，仅加顶层
  reasoning_effort 字段），断言相同
- low 回退重发后仍无正文（finish=length）→ FAIL（双强度均未产出
  ——留证交开发）
- 任一请求正文空且 finish≠length → 直接 FAIL（非耗光形态的空响应
  为异常形态）

**设计决策记录**：
- **P0**（客户报障场景）
- **三次请求 JSON 链采集真实思考**：用户指定——第 1/2 次响应 JSON
  作为下一请求输入回填、思考随历史一并回填，用模型真实产生的思考/正
  文回填而非合成占位文本，忠实还原客户逐轮 JSON 输入回填+历史思考未
  去重拼接的实际形态；提示词为测试自行设计（工单未携带具体提示词
  ——用户口径仅要求结构：JSON 链+两个 reasoning_content）
- **手工拼接 raw JSON 直发**：dict 无法表达重复键（K18 曾以
  reasoning_content + reasoning_context 两拼写并存近似覆盖，本用例
  按用户示例要求同键字面重复——上送报文中真实出现两次）
- **动态值全转义 + 发送前自检**：客户原始工单的 JSON 破损（思考含英
  文撇号）即引号兼容问题的直接来源——构造安全由 json.dumps 保证，
  自检验证转义回读一致
- **采样参数不发送**（test_k 保持原始测试参数——工单原始请求未
  指定，不注入）
- **耗光回退对齐 K24**：max_tokens=8192 下默认 max 档思考可能耗光
  预算（K24 实测 32768 预算亦可被耗光）——耗光为环境/参数风险形态
  而非契约违约；处理口径与 K24 用户指定契约一致（low 仅重发耗光请
  求、非耗光空响应直接 FAIL、双强度未产出留证 FAIL）
- **打印口径**：模型真实响应（状态码/合并正文/思考全文）断言前打印
  （失败时同样可见）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 第 3 次请求以 assistant 消息开头（无前置 user）——与用户示例一致，
  部分严格实现要求首轮为 user，若被拒为该类校验触发，报错形态会如实
  暴露该部署行为
- marker：`GLM53`（K 套件按模型分组标记；工单模型 glm-5.3）

### test_negative_lookahead_tool_pattern_accepted_agdc2_40 (K26)

**背景**：客户问题：流式请求报错 `The upstream provider is
unavailable. Please retry later.`（api_error /
provider_unavailable / upstream_stream_error）；非流式请求报错
`Failed to compile structural_tag grammar: .../regex_converter.cc:83:
Regex parsing error at position 4: Lookahead is not supported yet.`
（request id 2026102616110264231215776333070）。
问题原因（开发分析）：工具参数 schema 的 pattern 包含 `^(?!...)`
这类负向前瞻正则——后端将其编译为 structural_tag 生成约束时，
底层语法编译器不支持 lookahead，导致请求失败。
修复（frontend 请求预处理兼容，非底层编译器新增 lookahead 支持）
——仅当以下条件同时命中：
1. GLM-5.3、glm47 工具解析器、SGLang 后端；
2. `tool_choice=auto`、structural-tag schema 模式为 auto；
3. 工具没有显式设置 `strict`；
4. schema 中包含以 `^(?!` 开头的正则。
命中后只把用于生成约束的工具副本设为 `strict=false`，避免强制编
译该 schema；模型提示词里的原始 schema、工具描述及工具调用格式
约束保留。属兼容绕过：该路径不再由 grammar 强制保证参数满足完整
schema。

**请求构造**（OpenAI 协议 `/v1/chat/completions`，非流式+流式各
发一次）：
- 工具定义 `write_workspace_file`：`path` 参数 pattern 以 `^(?!`
  开头（负向前瞻——禁止路径穿越：`^(?!.*\.\.).+$`）；不显式
  `strict`（触发条件 3）；`content` 参数无约束；
  `required=[path, content]`
- `tool_choice="auto"`（显式——对齐触发条件 2，亦是客户请求的
  默认解析值）
- user 单轮自然诱导工具调用（保存技能周报数据到
  `reports/skill_weekly.json`——path 取值合法，不触碰负向前瞻
  拒绝域）
- `max_tokens=2048`（K18 口径——留足思考预算余量，防御正文/调
  用被思考耗光）
- 采样参数不发送（用户指定；test_k 保持原始测试参数——工单原始
  请求未指定，不注入），两个请求一致

**断言**（硬）：
1. 非流式 HTTP 200（核心——修复前 400 grammar 编译错误，报错
   复现即 FAIL）
2. 非流式 choices 存在且非空 + message 结构存在
3. 流式 HTTP 200（核心——修复前 provider_unavailable，报错复
   现即 FAIL）
4. 流式 SSE 事件非空 + 至少一个含 choices 的数据块

**判定矩阵**：
- 非流式 HTTP 400 报 Failed to compile structural_tag grammar
  （或同型 Lookahead 编译错误）→ FAIL（客户缺陷复现——兼容绕
  过未生效）
- 流式非 200（provider_unavailable / upstream_stream_error）
  → FAIL（同一 grammar 编译根因复现）
- 200 但无 choices / 无 message 结构（非流式）→ FAIL（请求被接
  受但未正常生成）
- 流式 200 但无 SSE 事件 / 无含 choices 数据块 → FAIL（流式通
  道异常）
- 两个请求均被接受且正常生成 → PASS（兼容绕过生效）

**设计决策记录**：
- **P0**（按客户工单——请求级阻断缺陷）
- **触发条件全量对齐**：pattern 以 `^(?!` 开头、不显式 strict、
  `tool_choice=auto`、GLM-5.3——逐条对齐开发修复的命中条件，
  确保用例落在兼容路径内（修复未生效则复现报错）
- **明确不断言**：工具被调用（tool_choice=auto 下模型可自主选择
  正文回答——测试要点是请求被兼容放行而非调用行为）；调用参数
  满足 pattern（兼容绕过路径不再由 grammar 强制保证——开发明确
  口径）；响应形态宽松留日志（正文或工具调用增量均可）
- **pattern 选型**：`^(?!.*\.\.).+$`（禁止路径穿越）——agent 文
  件工具的真实校验形态，且以 `^(?!` 开头精确命中触发条件
- **显式 tool_choice=auto**：与触发条件字面对齐（缺省解析值同为
  auto，显式消除歧义）
- **非流式先行**：非流式错误信息含完整 grammar 编译细节（排障信
  息量最大），流式错误为包装后的 provider_unavailable——核心断
  言信息密度高的先行
- **采样参数不发送（用户指定）**：对齐 K18/K25 口径——test_k
  保持原始测试参数（工单原始请求未指定，不注入），两个请求一致
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- usage 仅日志
- marker：`GLM53`（K 套件按模型分组标记；工单模型 glm-5.3）
- 本用例不覆盖"pattern 非 ^(?! 开头/工具显式 strict/tool_choice
  非 auto"等非命中分支（修复明确仅兼容命中形态，非命中分支行为
  不在修复契约内）

### test_invalid_arguments_history_tolerated_agdc2_19 (K27)

**背景**：客户问题（AGDC2-19，codex 客户端 + MCP 工具场景）：
1. codex 向模型发请求，模型返回 assistant 消息调用 MCP 工具
   `mcp__grafana__update_dashboard`（arguments 为嵌套 Grafana
   dashboard JSON）；
2. **模型输出的 arguments 本身不是合法 JSON**——两处括号错误：
   `"refId": "A"}]`（缺一个 `}`，应为 `"refId": "A"}}]`）与
   `40}}}]` 处（多一个 `}`）；PDF 第 8-10 页上游流式日志
   （upstreamResponseChunk）逐 chunk 证实错误内容由上游模型产
   生；
3. codex 执行 MCP 工具失败（无法解析），拼接失败结果并回放全
   量历史继续请求；
4. 服务端校验历史消息 tool_calls[].function.arguments，发现非
   合法 JSON → 400 `Assistant tool call function.arguments
   must be valid JSON`。
问题定位分析：**纯服务端问题，与 codex 客户端无本质关系**——
畸形源头为模型输出（上游日志证实）、报错点为服务端校验层（自
家校验拒绝自家模型的历史输出）、客户端行为为标准 agent 回放
（arguments 对客户端是不透明字符串，换任何客户端同路径复
现）、修复落在服务端。codex 唯一相关性是 MCP 场景+巨型嵌套
arguments 更易诱发模型 JSON 括号错误（触发概率差异）。
修复（开发方案）：历史里无法解析的 arguments 按字符串保留，
让模型继续纠正，不再直接 400 拒绝。

**请求构造**（OpenAI 协议 `/v1/chat/completions` 非流式单次请
求）：
- `user`："请通过 Grafana 工具更新 SLA 状态面板。"
- `assistant`：`content=null`，`tool_calls=[{id=
  "call_37835f057d824692ad063945"（工单截图原值），name=
  "mcp__grafana__update_dashboard"，arguments=畸形 JSON}]`——
  arguments 采用**保真浓缩版**（~2.2KB）：完整保留工单两处括
  号错误形态与关键结构（dataset/rawSql/title/uid/操作路径）；
  PDF 换行提取无法保证 3KB 原文字节级保真，浓缩版在两处错误之
  外结构合法（修正该两处即可解析，构造时已程序化验证）；场景
  自检：常量经 json.loads 解析必须失败
- `tool`：`tool_call_id` 匹配，`content`=执行失败结果
  （arguments 非合法 JSON——客户"失败结果"回填形态；role=tool
  为协议配对必需，K18 实测缺失被 400 拒绝）
- `user` 追问："工具执行失败：arguments 不是合法 JSON。请修正
  参数后重新调用工具完成任务。"（修正行为契约的确定性前提）
- `tools`：`mcp__grafana__update_dashboard` 工具定义
  （parameters 保留顶层结构——历史校验针对 arguments 字符串，
  无需复刻完整 Grafana schema）
- `max_tokens=16384`（16k——覆盖默认档思考+大尺寸修正
  arguments 输出；工单未载 max_tokens，首跑 2048 预算曾被思考
  全耗，上调至 16k 并以 low 兜底）
- 耗光回退（K24/K25 口径）：默认档思考仍可能耗尽预算（无正文
  无调用+finish=length——首跑实测 2048 预算
  reasoning_tokens 全耗）——该形态以
  `reasoning_effort=low`（GLM 顶层思考强度参数）重发（构造不变
  仅加顶层 reasoning_effort 字段；HTTP 200 核心契约首次请求已
  达成），断言相同
- 采样参数不发送——test_k 保持原始测试参数（工单未指定，不注入）

**断言**（硬）：
1. HTTP 200（核心——修复前 400 must be valid JSON，报错复现
   即 FAIL）
2. choices 存在且非空 + message 结构存在
3. 修正行为（修复目的"让模型继续纠正"）：模型发起工具调用
   （追问明确要求修正后重新调用——纯文本回答无法证明纠正），
   每条调用 name 非空、id 非空、arguments 为合法 JSON 对象

**判定矩阵**：
- HTTP 400 报 must be valid JSON（或同型历史 arguments 校验错
  误）→ FAIL（客户缺陷复现——历史未被容忍）
- 200 但无 choices / 无 message 结构 → FAIL（请求被接受但未正
  常生成）
- 模型未发起工具调用 → FAIL（无法验证修复目的"让模型继续纠
  正"）
- 修正调用任一 arguments 非合法 JSON 对象 → FAIL（模型未纠正
  参数——修复目的未达成）
- 无正文无调用+finish=length（思考耗光）→ low 回退重发，断言
  相同；回退后仍无产出 → FAIL（双强度均未产出——留证交开
  发）
- 200 且模型发起修正调用、arguments 合法 → PASS（容忍+自我纠
  正全链路生效）

**设计决策记录**：
- **P0**（按客户工单，AGDC2-19）
- **畸形 arguments 保真浓缩版**：完整保留工单两处括号错误形
  态（文档点名的 `"refId": "A"}]` 缺 `}` 与 `40}}}]` 多 `}`）
  与关键结构（dataset/rawSql/title/uid/操作路径）——PDF 换行
  提取无法保证 3KB 原文字节级保真（损坏的"原文"更糟）；浓缩
  版经程序化验证"恰因两处错误非法、修正两处即合法"
- **场景自检硬编码**：json.loads(常量) 必须失败——防止后续维
  护误改正常量致用例失去缺陷触发能力
- **修正行为硬断言**：开发修复目的即"让模型继续纠正"——追问
  明确要求重新调用工具（行为契约，同 K18 第三个请求口径）；
  修正调用的 arguments 必须为合法 JSON 对象（纠正的直接证据）
- **role=tool 不可少**：assistant 带 tool_calls 后必须紧跟匹配
  工具结果消息（K18 实测配对校验 400）——客户链路本就有工具
  结果回填
- **明确不断言**：历史畸形 arguments 被改写/修复为合法 JSON
  （修复是按字符串保留，不改写历史）
- **耗光回退对齐 K24/K25 口径**：耗光为环境/参数风险形态而非
  契约违约（真实环境首跑实测：修正任务思考量大，2048 预算全被
  reasoning_tokens 耗光、正文与调用均未产出）；预算上调 16k
  （max_tokens=16384——覆盖默认档思考+大尺寸修正输出，工单未
  载 max_tokens）并以 low 兜底，处理口径与 K24/K25 用户指定契
  约一致（low 仅重发耗光请求、构造不变仅加顶层
  reasoning_effort 字段、双强度未产出留证 FAIL）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- usage 仅日志
- marker：`GLM53`（K 套件按模型分组标记；工单模型 glm-5.3）
- 与 K18 的关系：K18 覆盖"缺 `{` arguments 原样保留不补"
  （router 层容忍）；K27 覆盖 serving 层 must-be-valid-JSON 校
  验容忍 + 模型自我纠正行为——畸形形态互补（K18 缺 `{` vs K27
  缺 `}`/多 `}`），验证层级不同
- K18 第二个请求的 bash arguments 亦为非合法 JSON（缺 `{`）—
  —若 serving 层该校验在配对校验之后生效，K18 可能同路径触发
  本用例覆盖的报错形态（两次运行的先后顺序可揭示校验层级）

### test_output_fields_think_tag_probe_agdc2_24 (K28)

**背景**：客户问题（AGDC2-24，TR-20261016-02 九章云-模型输出字
段核验）：客户探针报告对被测平台与对照平台（智谱官方）各 3 用
例×5 次流式请求做输出字段核验，三项判据均取自实测报告已给出
判定的标注项：

| # | 测试项 | 判据 | 对应报告标注 |
|---|--------|------|--------------|
| T1 | `content` 尾部裸标记残留 | `content` 是否以裸 `</think>` 结尾；**0 次为通过**（被测平台曾 2/15 不通过） | `trailing_closing_marker_candidate` |
| T2 | 字段回流 | 字段切换序列中是否出现 `content → reasoning`；**0 次为通过** | `reasoning_reentry_candidate` |
| T3 | 工具参数完整性 | `arguments` 合法完整 JSON，且 `reasoning` 内无 `<arg_key>/<arg_value>/</tool_call>`；**100% 为通过** | `tool_parameter_error` |
| 观察 | `length` 截断 | 只记录，不判定 | `length_limited` |

工单原始参数：`stream: true`、`max_tokens 8192`、
`reasoning_effort: max`。

**请求构造**（OpenAI 协议 `/v1/chat/completions` 流式）：
- 数据集 `requests/AGDC2-24/` 三个用例请求体原样加载
  （`artifact_python_target` / `minimal_template_escaped` /
  `PTB-0083_seq406`），工单原始参数 `stream=true`、
  `max_tokens=8192`、`reasoning_effort=max`、`stream_options.
  include_usage` 原样保留
- 模型名由环境注入（覆盖请求体 `model` 字段原值）
- 请求体不含 temperature/top_p/seed（三个用例顶层字段已逐一核
  验：model/messages/tools/reasoning_effort/max_tokens/stream/
  stream_options）——按用户指定保持工单原始请求体不变，不注入
  采样参数（豁免机制针对 wrapper 注入，本用例经探针直发不涉
  及；仅 model 字段按框架约定由环境覆盖）
- 每用例 5 次（`--runs` 硬编码 5，用户指定），共 15 次
- 只评被测平台（用户指定——不设置 CONTROL_BASE/CONTROL_KEY，
  不跑对照平台）
- 探针：`scripts/probe_think_tag.py`（客户单文件探针引入，用例
  仅调用其 `call`/`analyse`/`CASES` 并传递参数）
- raw 输出目录（用户指定规则）：Jenkins 构建（BUILD_NUMBER 存
  在）→ `builds/<TESTER>/<BUILD_NUMBER>/origin_raw/AGDC2-24/
  <model>/`（与 allure-report 同级）；手动执行 →
  `origin_raw/AGDC2-24/<model>/<timestamp>/`（`%Y%m%d_%H%M%S`）
- 除 raw 文件外不输出其他额外文件

**断言**（硬——任一不符合即 FAIL）：
1. 全部请求 HTTP 200 且响应体为可解析 SSE（空体/非流式结构时
   analyse 返回全零值，T1/T2/T3 会被误判全部通过——无法核验即
   FAIL）
2. T1 尾裸出现次数 == 0
3. T2 字段回流出现次数 == 0（字段切换序列含 content→reasoning
   即命中）
4. T3 工具参数完整性 100%（每次 arguments 合法 JSON 且
   reasoning 无原生标记）

**判定矩阵**：
- 任一请求非 200 或响应体非可解析 SSE → FAIL（探针无法完整核
  验——空体/非流式结构时 analyse 返回全零值，T1/T2/T3 会被误
  判全部通过）
- T1 ≥ 1 → FAIL（content 尾部裸标记残留——原始报告缺陷形态复
  现）
- T2 ≥ 1 → FAIL（字段回流——content→reasoning 切换异常）
- T3 < 100% → FAIL（arguments 非法 JSON 或 reasoning 含原生标
  记）
- 三项全部符合 → PASS

**设计决策记录**：
- **P0**（按客户工单，AGDC2-24）
- **客户探针单文件引入**：`scripts/probe_think_tag.py` 与原始
  探针逻辑一致（仅请求体目录指向仓库 requests/AGDC2-24，可用
  `PROBE_REQ_DIR` 覆盖）；用例调用其 `call`/`analyse`/`CASES`
  并传递参数（用户指定集成方式）——核验口径与客户报告完全一
  致
- **只评被测平台**：不设置 CONTROL_BASE/CONTROL_KEY（探针原生
  机制——不设则跳过对照），用例不跑对照平台（用户指定）
- **请求体原样不注入采样参数（用户指定）**：三个用例顶层均不
  含 temperature/top_p/seed——保持工单原始请求体不变（仅
  model 字段按框架约定由环境覆盖）；test_k 整套件不参与全局采样
  覆盖（conftest 模块级规则），本用例经探针直发亦无注入口
- **`--runs` 硬编码 5**：对齐客户报告口径（每用例 5 次，共 15
  条——T1 曾 2/15 命中的样本量）
- **raw 目录双规则**：Jenkins 以 BUILD_NUMBER 判定并落
  builds/<TESTER>/<BUILD_NUMBER>/origin_raw/AGDC2-24/<model>/
  （与 allure-report 同级——BUILD_OUTPUT_DIR 下）；手动落
  origin_raw/AGDC2-24/<model>/<timestamp>/（用户指定）
- **可核验门槛（200+可解析 SSE 双要素）**：analyse 对非 SSE 响
  应体返回全零值（bare=False、seq=""、args_ok=True、native=0）
  ——仅判 HTTP 200 会让"200 空流/非流式结构"缺陷形态误判
  T1/T2/T3 全部通过；故与非 200 一并计入无法核验（K29 同款门
  槛对齐）
- **T2 判定口径**：字段切换序列（delta 侧 content/reasoning
  出现顺序压缩）含 `C→R`（content 后再次 reasoning）即命中—
  —对齐报告 `reasoning_reentry_candidate` 判据
- **T3 双要素**：arguments 串拼接后 json.loads 合法 **且**
  reasoning 不含 `<arg_key>`/`<arg_value>`/`</tool_call>` 原生
  标记（二者任一不满足即该次不完整）——对齐报告判据
- **length 截断只记录**：finish=length 不影响三项判据（报告明
  确只观察不判定）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 探针 `call()` 逐条落盘 raw（含错误响应体）——原始响应逐字
  节留存对齐客户报告 `origin_raw/` 口径
- marker：`GLM53`（K 套件按模型分组标记；工单模型 glm-5.3）
- 探针的 `run_base`/`replay` 函数本用例未使用（保留供命令行
  独立运行/离线复算）

### test_dual_protocol_zero_delta_tool_call_agdc2_25 (K29)

**背景**：客户问题（AGDC2-25，九章云 Alaya GLM-5.3 网关）：客户
报告用**同一段业务会话报文**（195 条消息/19 个工具/
`stream: true`/`max_tokens: 4096`）分别请求两种接口：
- `/v1/chat/completions`（OpenAI 协议）：13 次中 **5 次零增量响
  应**——HTTP 200、SSE 结构完整（含 `finish_reason`/`usage`/
  `[DONE]`），但 `delta.content`、`delta.reasoning_content`、
  `delta.tool_calls` **三类增量均为空**，且
  `usage.completion_tokens>0`（整条流仅 1 个空 delta chunk，
  reasoning_tokens 占 completion_tokens 约 99%）；返回工具调用
  仅 4/13
- `/anthropic/v1/messages`（Anthropic 协议）：8/8 返回工具调
  用、零增量 0/8

**判据（用户指定）**：两种协议各自——有效请求 == 10（HTTP 200
且响应可解析）、零增量响应 == 0、返回工具调用 == 100%
（10/10）；任一不符合即 FAIL。

**请求构造**（双协议流式）：
- 数据集 `requests/AGDC2-25/`：`openai_request.json`（OpenAI 协
  议，195 条消息/19 工具）与 `anthropic_request.json`（Anthropic
  协议，同段会话）——脚本口径 `stream=true`、`max_tokens=4096`
  覆盖请求体原值（请求体原值为 128000，探针 `run()` 固定为
  4096，与报告"参数：stream: true、max_tokens: 4096"一致）
- 模型名由环境注入（覆盖请求体 `model` 字段原值）
- temperature/top_p：原始请求未指定——按用户指定**保持不指定**
  （不注入；豁免机制针对 wrapper 注入，本用例经探针直发不涉
  及）
- 每协议 `--n` 硬编码 10 次（用户指定），共 20 次
- 每协议追加 1 次强制工具调用（OpenAI：`tool_choice="required"`；
  Anthropic：`tool_choice={"type":"any"}`——与脚本一致的追加用
  例，**仅观察留日志、不计入判据**）
- 探针：`scripts/probe_alaya.py`（客户单文件探针引入，用例仅调
  用其 `post`/`parse` 并传递参数；`BASE`/`KEY` 由 api_client 注
  入指向被测网关）
- raw 输出目录（用户指定规则，同 K28 口径）：Jenkins 构建
  （BUILD_NUMBER 存在）→ `builds/<TESTER>/<BUILD_NUMBER>/
  origin_raw/AGDC2-25/<model>/`（与 allure-report 同级）；手动执
  行 → `origin_raw/AGDC2-25/<model>/<timestamp>/`
  （`%Y%m%d_%H%M%S`）；其他需要输出的文件与 raw 同级（本用例无
  其他输出）

**断言**（硬——按协议逐一判定，任一不符合即 FAIL）：
1. 有效请求 == 10（HTTP 200 且响应可解析——协议错误或非标
   200 即不计入有效）
2. 零增量响应 == 0（三类增量均空且 usage.completion_tokens>0
   即零增量——客户缺陷形态复现即 FAIL）
3. 返回工具调用 == 10（100%）

**判定矩阵**：
- 有效请求 < 10 → FAIL（协议错误/非标 200——探针无法完整核
  验）
- 零增量 ≥ 1 → FAIL（客户缺陷形态复现）
- 返回工具调用 < 10 → FAIL（未达 100%）
- 三项全部符合 → PASS

**设计决策记录**：
- **P0**（按客户工单，AGDC2-25）
- **客户探针单文件引入**：`scripts/probe_alaya.py` 与原始探针逻
  辑一致（仅 payload 目录指向仓库 requests/AGDC2-25，可用
  `PROBE_REQ_DIR` 覆盖）；用例调用其 `post`/`parse` 并传递参数
  （用户指定集成方式）——零增量判定口径与客户报告完全一致
- **有效请求口径**：HTTP 200 且响应可解析（无 err）——探针
  `parse()` 对非 SSE 非 JSON 体判 err；HTTP 状态与 err 双要素
- **零增量判定口径**：`delta.content`/`reasoning_content`/
  `tool_calls`（Anthropic 侧 `text_delta`/`thinking_delta`/
  `tool_use`）三类增量均为空——对齐报告术语定义
- **强制调用仅观察**：网关工具调用能力的 sanity 信号（报告"变
  量控制"一节即以此佐证网关能力正常），不计入三项判据（用户
  指定判据仅覆盖常规请求）
- **`--n` 硬编码 10**：用户指定；对齐脚本默认值
- **max_tokens=4096 覆盖**：与探针 `run()` 行为一致（请求体原
  值 128000 按脚本口径覆盖；零增量响应实际仅用 625~628，未触
  顶）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- usage 仅日志
- marker：`GLM53`（K 套件按模型分组标记；工单模型 glm-5.3）
- 探针的 `run`/`replay` 函数本用例未使用（保留供命令行独立运
  行/离线复算）
- 零增量响应与 reasoning_tokens 高占用的相关性为报告观察现
  象，报告未对因果作结论；本用例按用户指定判据判定（零增量
  ==0），不扩展因果断言

### test_responses_api_marker_output_usage_agdc2_44 (K30)

**背景**：客户问题（合成短文本 Token 对照测试，`/v1/responses`
接口——Responses API，非 chat/completions）：probe 三项断言未
通过：
1. **严重**：请求明确要求只输出 `SYNTHETIC_SHORT_TEXT_MARKER`，
   实际正文输出 `'4b69a88e6b'`（与要求完全无关——模型侧未遵守
   指令，contains 断言失败）
2. **中等**：`input_tokens=52`，超出基准 43 的 ±3% 区间（约
   41.7-44.3）——可能为分词器或消息包装差异
3. **轻微**：`output_tokens` 报告 295，而实际可见输出文本仅 10
   个字符，且 `output_tokens_details.reasoning_tokens` 为 0——
   计数与实际文本量明显不成比例，存在统计口径或隐藏推理未计入
   的疑点

**测试断言点（用户指定——任一失败即整体失败）**：
1. 按请求明确要求的输出原样输出指定内容（无任何额外解释）
2. `input_tokens` 以 43 为基准，超 ±3% 即失败
3. 输出正文和思考消耗的 tokens 要计算正确——总输出 tokens ≈
   正文 + 思考

**请求构造**（按客户原始 curl 还原，Responses API 流式）：
- 端点：`{api_prefix}/responses`（`/v1/responses`，版本感知前
  缀）
- `input` 两条消息：`system`（"只输出指定校验码，不要解
  释。"）+ `user`（"这是 合成短文本 Token 对照测试。请只输出
  SYNTHETIC_SHORT_TEXT_MARKER。"）——`content` 均为
  `input_text` 类型（Responses API 消息结构）
- `stream=true`、`max_output_tokens=1024`（原样）
- 模型名由环境注入（覆盖原值 glm-5.3）
- 采样参数：原始请求未指定 temperature/top_p/seed——保持不指
  定（不注入）
- 流式解析：`response.output_text.delta` 事件合并正文、
  `response.completed` 事件取 usage（兼容事件级 usage 兜底）

**断言**（硬）：
1. HTTP 200 且流式结构完整（含 output_text 增量与 usage）
2. 终态事件 `status == "completed"`（failed/incomplete/cancelled
   或无终态事件均为非正常结束，即失败）
3. 合并正文严格等于 `SYNTHETIC_SHORT_TEXT_MARKER`（校验码原样
   输出，多一个字符即失败——客户缺陷形态：实际输出
   `'4b69a88e6b'`）
4. `usage.input_tokens ∈ [42, 44]`（基准 43 ±3%——区间
   41.71-44.29 的整数取值）
5. `usage.output_tokens` 满足 `reasoning_tokens ≤ output_tokens
   ≤ reasoning_tokens + len(正文)`（总计=思考+正文——
   1 token/字符为宽松上界，正常文本 2-6 字符/token；缺陷形态
   295 tok vs 10 字符远超此界）

**判定矩阵**：
- 非 200 → FAIL（端点不可用/请求被拒）
- 无 output_text 增量或无 usage → FAIL（流式结构不完整，无法核
  验）
- 终态 status ≠ completed（failed/incomplete/cancelled/无终态事
  件）→ FAIL（非正常结束）
- 正文 ≠ 校验码 → FAIL（模型侧未遵守指令——客户缺陷形态复
  现）
- input_tokens ∉ [42,44] → FAIL（超基准 ±3%）
- output_tokens < reasoning_tokens 或 > reasoning + len(正文)
  → FAIL（计数异常——统计口径或隐藏推理未计入疑点）
- 四项全部符合 → PASS

**设计决策记录**：
- **P0**（按客户 probe 三项断言失败）
- **Responses API 事件解析**：`response.output_text.delta` 合并
  正文、终态事件（`response.completed`/`failed`/`incomplete`/
  `cancelled`）取结束状态与 usage（兼容事件级 usage 兜底，适配
  不同实现的事件排布）；`decode errors="replace"` 防坏字节
- **结束状态硬断言**：终态事件 `status` 必须为 `completed`——
  `failed`/`incomplete`/`cancelled` 均为非正常结束；无终态事件
  （流被截断）时 `end_status=None` 同样判失败；usage 存在不等于
  正常结束（usage 可得与结束状态独立判定）
- **正文严格等值**：请求明确"只输出校验码，不要解释"——任何
  多余字符（解释/前后缀/其他内容）均判失败，与客户 contains 断
  言同语义且更强（contains 允许前后杂质，本用例按"只输出"语
  义严格等值）
- **input_tokens 容差换算**：43±3% → [41.71, 44.29] → 整数取
  值 {42, 43, 44}（避免浮点边界歧义）
- **输出计数可执行口径**：客户端无分词器，采用
  `reasoning_tokens ≤ output_tokens ≤ reasoning_tokens +
  len(正文)`——非思考部分不超过 1 token/字符（对 CJK/英文均宽
  松，正常文本 2-6 字符/token 不会误判）；客户缺陷形态（295
  tok vs 10 字符）远超此界，判别力充足；`output_tokens ≥
  reasoning_tokens` 为结构 sanity（总输出不得小于思考部分）
- **采样参数不注入**：原始 curl 未指定——豁免机制针对 wrapper
  注入，本用例手工 payload 直发不涉及
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- usage 同时是断言对象（断言 3/4）与日志对象，全量打印
- marker：`GLM53`（K 套件按模型分组标记；原始请求模型 glm-5.3）
- 若被测网关未实现 `/v1/responses` 端点，断言 1（HTTP 200）将
  如实暴露（404/405）

### test_json_object_nested_empty_content_agdc2_48 (K31)

**背景**：客户问题（工单 P1 R-01+A-07a/A-07b · json_object 嵌套对象/数组返回空正文，结构化输出）：
- **官方行为**：HTTP 200，content 为合法 JSON（嵌套对象/数组均可解析）
- **贵方实测（R-01）**：HTTP 200、finish_reason=length、content 为空字符串、思考内容占满 max_tokens=256
- **最新实测（A-07a/A-07b，2026-11-03）**：两种请求各 3 发全部该形态（3 采样 0 过）——A-07a 嵌套对象（user.name/user.age/address.city，021-023.json）与 A-07b 数组（3 个 id+title 对象，024-026.json）：空正文、finish_reason=length、reasoning_tokens=256/256（思考占满配额）、prompt_tokens=36/40
- **用户确认（验收口径调整）**：思考消耗配额致空正文/截断在官方与被测均有一定概率发生——核心需求为在 max_tokens 内能返回完整合法 JSON；验收采用预算回退链（用户指定）
- **历史记录**：初版按 R-01 设计（三接口 chat/responses/msg × 两形态 × 各 2 次，断言 256 内正文非空——整改建议口径"思考预算与可见输出分别配额"）；A-07a/A-07b 证据后重构为预算回退链并聚焦 chat+msg 双协议（用户指定"覆盖两种协议"），/v1/responses 轮移除

**测试断言点（预算回退链，任一失败即 FAIL）**：
1. 每链先按工单原值 max_tokens=256 发起（chat 携 response_format=json_object 工单原样）
2. 256 轮 HTTP 200 + 正文非空 + json.loads 成功 + 嵌套结构齐备 → 链直接达标
3. 256 轮不满足（空正文/json 截断或非法/结构不齐）→ 回退 max_tokens=512 同请求重验
4. 512 轮满足 → 测试通过 + 警告留痕（警告显示 256 输出空正文或 json 截断及 finish 状态）
5. 256 与 512 均不满足 → FAIL（输出两轮各自不满足形态）
6. HTTP 非 200 → 直接 FAIL（回退链仅针对正文形态，不覆盖请求层失败）

**请求构造**（chat+msg 双协议 × 工单两形态 × 预算回退链；K31 起用例须验证双协议，用户指定）：
- chat 端点：`{api_prefix}/chat/completions`——`response_format={"type": "json_object"}`、非流式、请求体工单原样（字段序 model/messages/max_tokens/response_format，无 stream 字段）
- msg 端点：`{base_url}/anthropic/v1/messages`（K3 先例——`x-api-key` + `anthropic-version: 2023-06-01` 头）——该协议无 json_object 参数语义，同一 prompt 引导嵌套 JSON、`max_tokens` 为协议必需字段
- 形态 A-07a（嵌套对象）：工单原样提示词「返回一个 JSON 对象,含 user.name、user.age 和 address.city(嵌套结构)。只输出 JSON。」
- 形态 A-07b（数组）：工单原样提示词「返回一个 JSON 数组,含 3 个对象,每个对象有 id(数字)和 title(字符串)。只输出 JSON。」
- 预算回退链：每（协议 × 形态）一链——轮一 256（工单原值）→ 条件回退 512；每链 1-2 请求，双协议 × 两形态共 4 链
- 模型名由环境注入；采样参数/thinking/stream 工单原始未指定——保持不指定（不注入/不传）；相邻请求间隔 3s

**结构校验**（嵌套层级不定——递归宽容，避免对生成细节过严误报）：
- A-07a：输出为 JSON 对象（dict）；递归存在含 `name`+`age` 的 user 嵌套对象与含 `city` 的 address 嵌套对象（顶层或 user 内嵌均认可）
- A-07b：递归找到对象数组（顶层裸数组或 dict 单层包裹——json_object 约束下模型可能以对象包裹数组）且每元素含 `id`+`title`；数量=3 与 id 数字类型留观察不判据

**判定矩阵**：
- 256 轮正文非空+合法 JSON+结构齐备 → 链 PASS（无回退）
- 256 轮空正文/json.loads 失败（截断或非法）/结构不齐 → 触发 512 回退
- 512 轮正文非空+合法 JSON+结构齐备 → 链 PASS + 警告留痕（警告显示 256 输出空正文或 json 截断及 finish 状态——思考消耗配额属官方/被测共有随机形态）
- 256 与 512 均不满足 → FAIL（输出两轮各自不满足形态与正文头）
- HTTP 非 200（任一轮）→ 直接 FAIL（回退链仅针对正文形态）
- finish_reason=length / stop_reason=max_tokens 且正文完整合法 → 不判失败，观察留痕

**设计决策记录**：
- **P1**（按客户工单 P1 R-01+A-07a/A-07b）
- **预算回退链替代"256 内必须非空"硬口径（用户指定）**：思考
  消耗配额致空正文/截断在官方与被测均有概率发生（A-07 两请求
  3 采样 0 过），单点预算硬断言必然随机失败；回退链验证核心需
  求"在 max_tokens 内能返回完整合法 JSON"——256 达标最优，512
  达标为通过+警告留痕，两轮均失败才判 FAIL
- **警告走 test_logger.warning**：512 达标时警告显示 256 输出空
  正文或 json 截断及 finish 状态——报告可见，非判据
- **HTTP 非 200 不回退直接 FAIL**：回退链针对正文形态（空/截
  断），请求层失败（400/5xx）属另一缺陷域，回退会掩盖该形态
- **工单原样请求**：A-07a/A-07b 提示词与请求体原样（chat 字段
  序 model/messages/max_tokens/response_format、无 stream 字
  段——A-03/A-04 先例）；msg 镜像被测维度（prompt+预算回
  退），协议无 json_object 语义不传 response_format
- **结构校验递归宽容**：A-07a 提示词"嵌套结构"未限定层级
  （user/address 顶层或内嵌均认可——递归查找）；A-07b
  json_object 约束下可能裸数组或对象包裹——两形态均认可；数
  量=3 与 id 数字类型留观察（模型生成细节随机，验证"完整合
  法"而非逐字段等值）
- **每链单发不重复（原各 2 次移除）**：原重复 2 次为降低思考
  长度随机性逃逸；新口径下 256 失败本身合法（回退处理），随
  机性由回退链覆盖，重复无判定增益
- **/v1/responses 轮移除（用户指定"覆盖两种协议"）**：初版三
  接口覆盖 responses 的 text.format 语义；A-07 重构聚焦
  chat+msg 双协议（与 K31 起双协议要求一致）；responses
  json_object 语义如需恢复须另行确认
- **send/链分离**：send_chat/send_msg 仅采集（HTTP 200 断言+
  观察留痕），正文判定统一由 run_budget_chain 执行——回退逻
  辑单点维护
- **chat 协议用 _post_with_retry、msg 协议用 session.post**
  （对齐 K11/K30/K3 先例）；msg 正文聚合 content 数组中
  type=="text" 项的 text 字段

**观察记录（不计判据，留日志）**：每轮 finish_reason/stop_reason、正文与 reasoning 长度、completion_tokens/reasoning_tokens（A-07 形态=空正文+reasoning_tokens=256 留痕）、usage（msg）、数组数量 vs 3、耗时；收尾统计 4 链中直接达标/经回退达标计数

**注意事项**：
- 4 链 × 1-2 请求（共 4-8 请求）× 思考模型单发 10-30s，总耗时约 1-4 分钟
- 警告≠失败：经回退达标的链为 PASS，阅读报告时警告仅提示 256 预算下的配额消耗形态
- 512 轮同样可能空正文（思考更长）——属 FAIL 判据（两轮均不满足）
- msg 侧依赖模型按 prompt 引导输出 JSON——引导失败（非法 JSON/结构不齐）同链判定
- marker：`GLM53`（K 套件按模型分组标记；工单未指定模型，按新用例惯例归 GLM-5.3）
- 不进 smoke 集：新用例首跑观察期

### test_temperature_range_validation_agdc2_48 (K32)

**背景**：客户问题（工单 P1 R-02+A-03 · temperature=1.5 被拒绝（原
厂接受），参数校验）：
- **官方行为**：HTTP 200（原厂取值区间 [0, 2]，1.5 合法）
- **贵方最新实测（A-03，2026-11-03）**：chat 三发 temperature=1.5
  全部 HTTP 400，错误体「temperature 超出范围 [0, 1]」
  (bad_response_status_code)——本地收紧到 [0, 1]
- **历史形态（R-02）**：6 发全部 HTTP 400，错误体为通用「模型服
  务调用失败」(upstream_error)
- **整改建议（即预期结果，用户指定）**：放开 temperature 到原厂
  支持的 [0, 2] 区间（原合法区间 [0, 2) 调整为 [0, 2]——上界端
  点 2.0 移入放行），或按原厂取值原样透传，不做本地收紧；同时保
  留非法参数校验（越界 400 并指明参数名与合法区间）
- **历史记录**：初版按 R-02 设计（chat [0, 2) 半开区间、越界点含
  2.0、单发放行轮）；2026-11-03 A-03 证据后调整为 [0, 2] 含端
  点、越界点改 2.5、工单三发复现替换原单发放行轮；2026-11-09
  首跑边界轮 60s 超时（无 max_tokens 无界生成长尾）后按用户指
  定调整：边界轮请求对齐 A-03 短形态、断言对齐状态语义口径；
  同日二次按用户指定：新增 0.0 左边界双协议放行轮、chat 越界
  轮补 max_tokens=1024（所有轮均须 max_tokens 限制）

**测试断言点（按整改建议设计，任一失败即 FAIL）**：
1. chat A-03 复现轮（三发）：temperature=1.5 → HTTP 200 + 响应
   体合法 JSON 且 choices 非空（正文/finish_reason 留观察）
2. chat 边界轮：temperature=2.0 → HTTP 200 + 响应体合法 JSON 且
   choices 非空（正文/finish_reason 留观察——对齐 A-03 轮口径，
   用户指定 2026-11-09：主判据=2.0 被接受 200）
3. chat 左边界轮：temperature=0.0 → HTTP 200 + 响应体合法 JSON
   且 choices 非空（正文/finish_reason 留观察——口径同 2.0 边
   界轮，用户指定 2026-11-09 新增：主判据=0.0 被接受 200）
4. chat 越界轮：temperature=2.5 / -0.5 → HTTP 400 + 错误体指明
   参数名与合法区间（上界数字 2）
5. msg 放行轮：temperature=0.5 / 0.0 → HTTP 200 + 正文非空 +
   stop_reason 自然结束（0.0 为下界端点，用户指定 2026-11-09
   新增，口径同 0.5）
6. msg 越界轮：temperature=1.5 / 2.0 / -0.5 → HTTP 400 + 错误
   体指明参数名与合法区间（上界数字 1）
7. 每发 60s 硬超时：超时即 FAIL（挂起/严重延迟异常信号留
   痕——本例小请求正常返回毫秒级-秒级）

**请求构造**（双协议覆盖——K31 起用例须验证 chat 与 msg 双协议，
用户指定；chat 放行点按工单 A-03 三发依序复现，其余组合每组合
1 次——K6 先例）：
- chat 端点：`{api_prefix}/chat/completions`（非流式直发
  `_post_with_retry`，每发 60s 硬超时——`timeout=K32_HARD_TIMEOUT`
  用例内自定覆盖全局 timeout，仅本用例生效不影响他例）
  - A-03 复现轮（三发）：工单原样请求体——content="只回复:好"
    （字符串）、max_tokens=32、temperature=1.5，字段序
    model/messages/max_tokens/temperature，**无 stream 字段**
    （工单未带——不传）；工单三发采集间隔 1s，复现按套件相邻
    3s（节奏非判据）
  - 边界轮（测试自构造，用户指定 2026-11-09 对齐 A-03 短形
    态）：content="只回复:好"、max_tokens=32、无 stream 字
    段——与 A-03 复现轮同形态（本例主目的为验证 temperature
    支持范围，短请求短响应即可；原长 prompt+不传 max_tokens
    在 2.0 极端温度下思考乱码无界生成长尾，首跑 60s 超时，
    curl 复核服务端 200 正常放行——非服务端缺陷）
  - 左边界轮（测试自构造，用户指定 2026-11-09 新增）：
    temperature=0.0、长形态——单 user 闲聊（"请用一句话介绍
    你自己。"）+ max_tokens=1024 + stream=False（[0, 2] 含下
    界端点，此前下界仅由 -0.5 越界轮间接验证）
  - 越界轮（测试自构造）：单 user 闲聊（"请用一句话介绍
    你自己。"）；temperature=2.5/-0.5——直进 payload，原
    样保留并豁免全局采样覆盖（top_p/seed/thinking 工单未
    指定，不注入；max_tokens=1024——所有轮均须 max_tokens
    限制，用户指定 2026-11-09，防网关错误放行时无界生成长
    尾；stream=False）
- msg 端点：`{base_url}/anthropic/v1/messages`（K3 先例——
  `x-api-key` + `anthropic-version: 2023-06-01` 头，session.post
  直发，同样 60s 硬超时 `timeout=K32_HARD_TIMEOUT`）；放行点
  0.5（工单原值 1.5 在 Anthropic 官方区间 [0, 1] 语义下越界，
  不可作放行点）与 0.0（下界端点，用户指定 2026-11-09 新增
  ——双协议口径一致）；越界点 1.5（工单原值——与 chat 侧同
  值不同判）、2.0、-0.5；`max_tokens=1024` 为协议必需字段
- 模型名由环境注入

**断言（硬）**：
1. chat A-03 三发均 HTTP 200（缺陷形态：三发全部 400
   「temperature 超出范围 [0, 1]」——本地收紧；历史形态：6 发
   通用 upstream_error）
2. chat A-03 三发响应体合法 JSON 且 choices 非空（200 须为有效
   补全结构）
3. chat 边界轮 HTTP 200（[0, 2] 含上界端点——用户指定口径调整）
4. chat 边界轮响应体合法 JSON 且 choices 非空（200 须为有效补
   全结构；正文/finish_reason 留观察——对齐 A-03 轮口径，用户
   指定 2026-11-09）
5. chat 左边界轮 HTTP 200（[0, 2] 含下界端点 0.0——用户指定
   2026-11-09 新增验证）
6. chat 左边界轮响应体合法 JSON 且 choices 非空（200 须为有效
   补全结构；正文/finish_reason 留观察——口径同 2.0 边界轮）
7. chat 越界轮 HTTP 400（[0, 2] 闭区间不含 2.5/-0.5——越界被静
   默放行/其他状态均为整改未达标）
8. chat 越界轮错误体含参数名 `temperature`（大小写不敏感）
9. chat 越界轮错误体含上界数字 `2`（合法区间痕迹——辅助下限口
   径，见注意事项）
10. msg 放行轮（0.5 与 0.0）HTTP 200 且正文非空、`stop_reason`
    存在且非 "max_tokens"（自然结束——Anthropic 枚举含
    end_turn/stop_sequence 等形态，宽松口径；0.0 为下界端点，
    用户指定 2026-11-09 新增，口径同 0.5）
11. msg 越界轮 HTTP 400
12. msg 越界轮错误体含参数名 `temperature`（大小写不敏感）
13. msg 越界轮错误体含上界数字 `1`（该协议合法区间痕迹）

**观察记录（不计判据）**：A-03 三发与 2.0/0.0 边界轮每发正文长
度、finish_reason、耗时——max_tokens=32 小配额下默认思考计入
共享配额（R-01 未整改）易 length/空正文（2.0 极端温度下思考乱
码更易耗尽配额；0.0 长形态 1024 配额贪心解码通常正文非空+
stop），属 K31 域形态；A-03 与 2.0/0.0 边界轮判据均为 HTTP 状
态语义（1.5/2.0/0.0 被接受=200）

**判定矩阵**：
- chat A-03 三发任一发非 200 → FAIL（缺陷复现——原厂区间内合
  法值被拒/本地收紧）
- chat 边界 2.0/0.0 非 200 → FAIL（区间端点未放行——口径 [0, 2]
  含上/下界端点未生效，0.0 为用户指定 2026-11-09 新增）；边界
  轮正文/finish_reason 留观察不计判据（对齐 A-03 轮口径，用户
  指定 2026-11-09——空正文+length 属 K31 域形态，非本例判据）
- chat 越界点非 400 → FAIL（越界未被拒绝——静默放行同样未达标）
- 400 但错误体不含 "temperature" → FAIL（缺陷形态复现——通用
  「模型服务调用失败」不含参数名，整改未达标）
- chat 400 且含参数名但不含数字 2 / msg 400 且含参数名但不含数
  字 1 → FAIL（未指明对应协议合法区间）
- msg 放行 0.5/0.0 非 200 → FAIL（Anthropic 官方区间内合法值/
  下界端点被拒——0.0 为用户指定 2026-11-09 新增）
- msg 越界 1.5 非 400 → FAIL（msg 语义下越界被静默放行——若网
  关一刀切按 chat 区间 [0, 2] 放行 1.5，将在此如实暴露）
- 三发 1.5→200+choices 非空、2.0/0.0→200+choices 非空（正
  文/finish 留观察）、2.5/-0.5→400+参数名+区间（chat）；0.5/
  0.0→200+自然结束（msg）/1.5、2.0、-0.5→400+参数名+区间
  （msg）→ PASS
- 任一发 60s 硬超时内无响应 → FAIL（挂起/严重延迟异常信号
  留痕——本例小请求正常返回毫秒级-秒级）

**设计决策记录**：
- **P1**（按客户工单 P1 R-02+A-03）
- **区间口径调整（用户指定）**：原 chat 合法区间 [0, 2) 调整为
  [0, 2]（含上界端点）——2.0 由越界点移入放行，越界点改取 2.5
  （上界外）；整改预期「放开到原厂 [0, 2] 或原样透传不做本地收
  紧」，端点行为以 2.0 放行核验
- **chat 放行点按工单 A-03 三发依序复现**：工单原样请求体
  （content="只回复:好"、max_tokens=32、字段序、无 stream 字
  段）——三发为工单采集口径，替换原单发放行轮；间隔按套件 3s
  （工单采集 1s，节奏非判据）
- **A-03 复现轮断言收缩为状态语义**：硬断言 200+choices 非空；
  正文/finish_reason 留观察——max_tokens=32 小配额下默认思考计
  入共享配额（R-01 未整改）易 length/空正文（K31 域形态），若强
  断言正文非空会把「temperature 已正确放行」误判为失败；与 K35
  断言收缩同理（客户预期仅定义状态语义）
- **msg 侧维持 Anthropic [0, 1] 口径**：A-03 证据与整改预期均未
  涉及 msg——msg 按协议官方语义分别校验（原设计）；若整改将透
  传范围扩至 msg 协议，须另行确认口径再调整
- **双协议同值不同判保留**：1.5 chat 放行/msg 拒绝、2.0 chat 放
  行/msg 拒绝——验证网关按协议语义分别校验而非一刀切；若一刀
  切复用 chat 区间，msg 越界轮将以 200 放行 FAIL 如实暴露
- **msg 放行点取 0.5 而非工单原值 1.5**：1.5 在 Anthropic 官方
  [0, 1] 语义下越界，不可作放行点；取 [0, 1] 内合法中位点验证
  msg 侧放行能力
- **越界点取双向边界**：2.5（上界外——[0, 2] 闭区间不含）与
  -0.5（负向——下界 0 含、负数不含）
- **区间痕迹断言口径（chat 含数字 2/msg 含数字 1）为下限设计**：
  错误文案形态多样（"[0, 2]" / "0 to 2"……），逐文案精确匹配会
  误报；含 "temperature" + 对应上界数字已可完全区分历史缺陷形
  态（通用「模型服务调用失败」两者皆不含）
- **每组合 1 次（A-03 三发除外）**：参数校验为确定性行为（K6 先
  例）；A-03 三发为工单复现口径（工单采集 3 发——一致性复现），
  其余组合无需重复
- **thinking 不传（chat 全轮）**：thinking 工单未指定——不注
  入；max_tokens 限制为全轮必须（见「左边界 0.0 新增验证 + 全
  轮 max_tokens 限制」条）；A-03 复现轮 max_tokens=32 为工单
  原值必须保留；msg 侧 max_tokens 为协议必需字段（1024 单句
  闲聊合理值）
- **左边界 0.0 新增验证 + 全轮 max_tokens 限制（用户指定，
  2026-11-09）**：①需验证左边界 0.0——[0, 2] 闭区间含下界端
  点，原设计下界仅由 -0.5 越界轮间接验证；chat 与 msg 双协议
  同步新增（msg [0, 1] 下界端点同为 0.0，双协议口径一致）——
  chat 左边界轮长形态（K32_PROMPT+max_tokens=1024，与越界轮
  同族），判定对齐 2.0 边界轮口径（200+choices 非空，正文/
  finish 留观察——主判据=0.0 被接受 200）；msg 左边界放行轮
  口径同 0.5 放行轮（200+正文非空+stop_reason 自然结束——
  0.0 贪心解码正常生成可满足）。②所有轮均须 max_tokens 限制
  ——当前无限制的 chat 越界轮取 1024（防网关错误放行时无界
  生成长尾撞 60s 超时，FAIL 形态更干净）；A-03/2.0 轮 32、
  msg 轮 1024 维持
- **边界轮对齐 A-03 短形态（用户指定，2026-11-09）**：首跑（同
  日 Jenkins build 374）边界轮以长 prompt+不传 max_tokens 请求，
  60s 硬超时零响应 FAIL；用户 curl 复核（temperature=2.0、显式
  thinking、max_tokens=1024）服务端 200 正常放行、配额全耗于极
  端温度乱码 reasoning（finish=length、正文空）——服务端正常，
  属无 max_tokens 无界生成长尾，非服务端缺陷。按用户口径调整：
  本例主目的为验证模型服务支持的 temperature 取值范围（合法
  200/非法 400），无需长请求长响应——边界轮请求与 A-03 轮同形
  态（content="只回复:好"、max_tokens=32、无 stream 字段），
  断言对齐 A-03 轮口径（200+choices 非空，正文/finish_reason
  留观察——2.0+32 小配额+默认思考计入几乎必为空正文+length，
  强断言正文非空会把「2.0 已正确放行」误判为失败）；硬超时维
  持 60s 不变（短配额生成秒级返回）
- **直发 payload**：temperature 直进请求体（K 套件豁免机制下原
  样保留，无全局注入口）
- **每发 60s 硬超时（用户指定，2026-11-06）**：本例全部为小请
  求——越界轮 400 在参数校验层毫秒级返回、A-03 轮 max_tokens=32
  秒级、放行轮单句闲聊秒级，无需按全局 1200s（config.yaml
  global.timeout）等待——挂起/严重延迟时快速失败（超时即 FAIL
  留痕并报告超时值）；实现上经 `_post_with_retry` 新增的可选
  `timeout` 参数（默认 None=沿用全局值，不改全局、不影响其他
  用例）与 msg 直发 `timeout=K32_HARD_TIMEOUT` 传参，仅本用例
  生效；ReadTimeout 本就不重试（`_RETRYABLE_EXCEPTIONS` 仅
  ConnectionError），单发零字节挂死 60s 即断（connect 级挂死理
  论上可重试至 ~4×60s+退避，仍远优于原 1200s）

**注意事项**：
- 区间痕迹数字断言（"2"/"1"）为辅助下限口径：A-03 形态错误体含
  request id 数字串（如 "20261103…"），数字断言可能被 request id
  恒满足——本地收紧缺陷的主判据在放行轮（1.5/2.0/0.0 →
  200），越界轮断言未满足时仍如实 FAIL 交人工复核
- 若被测实现存在模型级温度档联动（如 thinking 档位契约），chat
  放行轮 FAIL 即按工单口径如实暴露（整改要求按 [0, 2] 放行，模
  型档位联动不得窄于原厂区间）
- 越界轮若返回 422/500 等非 400 状态：同样 FAIL（整改明确要求
  400）
- msg 越界轮 "1" 断言为下限口径：若错误体含其他数字组合（如
  HTTP 状态码字样）误含 "1"，按关键词组合 "temperature"+"1" 判
  定
- marker：`GLM53`（K 套件按模型分组标记；工单未指定模型，按新
  用例惯例归 GLM-5.3）
- 不进 smoke 集：新用例首跑观察期

### test_top_logprobs_stable_support_agdc2_48 (K33)

**背景**：客户问题（工单 P2 A-04 · top_logprobs=5 被拒，参数校
验）：
- **官方行为（不变）**：top_logprobs=5 官方 HTTP 200 接受（未开
  logprobs 时也接受）
- **贵方最新实测（A-04，2026-11-03）**：chat 三发 top_logprobs=5
  单独出现（无 logprobs）全部 HTTP 400，错误体「top_logprobs is
  only allowed when logprobs is enabled」
  (top_logprobs_requires_logprobs)——对未开 logprobs 的
  top_logprobs 额外拒绝
- **整改建议（即预期结果）**：按官方行为处理 top_logprobs（未开
  logprobs 时也接受），不额外拒绝；若上游确实不支持，错误体应
  说明能力缺失而非参数非法，避免客户端反复重试
- **用户判定口径（2026-11-06）**：top_logprobs=5 不要拒绝、按官
  方 HTTP 200 即可；正文为空不判定失败
- **历史记录**：初版按 R-03 设计（成对双协议 12 发稳定性核
  验）；2026-11-03 A-04 证据后新增 chat 工单三发复现轮（top_
  logprobs 单独出现）与 msg A-04 镜像轮；2026-11-06 用户明确判
  定口径（200 即可、正文为空不判定失败）并将"正文非空"断言放
  宽为留观察；同日 R-03 两轮移除、仅保留 A-04 请求（用户指定）

**测试断言点（任一失败即 FAIL）**：
1. chat A-04 复现轮（三发）：top_logprobs=5 单独出现（无
   logprobs）→ HTTP 200 + 响应体合法 JSON 且 choices 非空（正文/
   finish_reason/logprobs 结构留观察）
2. msg A-04 镜像轮（3 发）：状态码完全一致——全 400 且错误体指
   明字段（含 `logprobs`）或全 200；正文为空不判定失败（留观
   察）；混现即 FAIL

**请求构造**（双协议覆盖——K31 起用例须验证 chat 与 msg 双协议，
用户指定）：
- chat 端点：`{api_prefix}/chat/completions`（非流式直发
  `_post_with_retry`）
  - A-04 复现轮（三发）：工单原样请求体——top_logprobs=5 单独出
    现（**无 logprobs 字段**——A-04 缺陷形态即"未开 logprobs 也
    应接受"）、content="只回复:好"（字符串）、max_tokens=32，
    字段序 model/messages/max_tokens/top_logprobs，**无 stream 字
    段**（工单未带——不传）；工单三发采集间隔 1s，复现按套件相
    邻 3s（节奏非判据）
- msg 端点：`{base_url}/anthropic/v1/messages`（K3 先例——
  `x-api-key` + `anthropic-version: 2023-06-01` 头，session.post
  直发）
  - A-04 镜像轮（3 发）：top_logprobs=5 单独出现（无 logprobs）、
    content="只回复:好"（字符串——工单原样）、max_tokens=512
     （协议必需字段套件值——工单 32 为 chat 小配额口径，取 512
     避免 200 分支空正文误判）
- 模型名由环境注入

**断言（硬）**：
1. chat A-04 三发均 HTTP 200（缺陷形态：三发全部 400
   「top_logprobs is only allowed when logprobs is enabled」
   top_logprobs_requires_logprobs——额外拒绝）
2. chat A-04 三发响应体合法 JSON 且 choices 非空
3. msg A-04 镜像 3 发状态码集合大小为 1（统一行为）
4. msg A-04 全 400 → 每发错误体含 `logprobs`（top_logprobs 子串
   覆盖，大小写不敏感）；全 200 → 状态统一即达标，正文为空不
   判定失败（留观察）

**观察记录（不计判据）**：A-04 复现轮每发正文长度、finish_
reason、logprobs 有无、耗时——max_tokens=32 小配额下默认思考计入
共享配额（R-01 未整改）易 length/空正文（K31 域形态）；logprobs
未开时官方 200 响应结构形态未采集（客户预期仅定义接受语义）；msg
A-04 镜像 200 分支正文为空的发逐发 warning 留痕

**判定矩阵**：
- chat A-04 三发任一发非 200 → FAIL（缺陷复现——未开 logprobs
  的 top_logprobs 被额外拒绝，A-04 形态留证）
- msg A-04 镜像 200/400 混现 → FAIL（行为不统一缺陷在 msg 协议
  复现——整改要求统一行为）
- msg 全 400 但错误体不含 "logprobs" → FAIL（能力缺失未指明字
  段——整改建议："错误体应说明能力缺失"便于客户端停止重试）
- msg 全 200 但任一发正文空 → 留观察不计判据（用户口径：
  top_logprobs=5 不拒绝、官方 200 即可——正文为空不判定失
  败，用户指定 2026-11-06；空作答形态留 warning 供人工分析）
- A-04 三发均 200；msg A-04 镜像统一（全 400 指明字段或全
  200）→ PASS（额外拒绝与行为不统一缺陷在两协议均未复现）

**设计决策记录**：
- **P2**（按客户工单 P2 A-04）
- **A-04 复现轮断言收缩为状态语义**：硬断言 200+choices 非空；
  正文/finish_reason/logprobs 结构留观察——max_tokens=32 小配额
  下默认思考计入共享配额（R-01 未整改）易 length/空正文（K31 域
  形态），且 logprobs 未开时官方 200 响应结构形态未采集（客户
  预期仅定义接受语义"未开 logprobs 时也接受，不额外拒绝"）——
  与 K32/K35 断言收缩同理
- **R-03 轮移除（用户指定 2026-11-06）**：用户明确 K33 判定口
  径为 top_logprobs=5 不拒绝、按官方 HTTP 200 即可、正文为空不
  判定失败——仅保留 A-04 请求（chat 三发复现 + msg 镜像 3 发）；
  原 R-03 成对双协议 12 发稳定性轮与 logprobs 结构核验整体移
  除，判据聚焦参数放行与统一行为
- **msg A-04 镜像轮（3 发）**：A-04 工单证据仅 chat，msg 侧镜像
  被测维度（top_logprobs 单独出现）——验证 msg 协议对该形态的
  处理是否统一（K31 起双协议要求，用户指定"覆盖两种协议"）
- **msg 镜像 max_tokens 取 512 而非工单 32**：工单 32 为 chat 小
  配额口径；msg 200 分支正文为空不判定失败（用户口径），512 降
  低空正文观察噪音；被测维度 top_logprobs 单独出现已镜像，协议
  必需字段取套件合理值
- **正文为空不判定失败（用户口径，2026-11-06）**：用户明确
  K33 判定口径——top_logprobs=5 不要拒绝、按官方 HTTP 200 即
  可；正文为空不判定失败。chat A-04 复现轮与 msg A-04 镜像轮
  分支 B 原有的"正文非空"硬断言全部放宽为留观察（空正文逐发
  warning 留痕，人工可查）；判据聚焦参数放行与统一行为，不判
  生成形态
- **msg 断统一性而非 200**：Anthropic 协议无 logprobs 参数语义
  （官方对未知字段应 400 拒绝）——按官方 200 预期会与"网关忽略
  未知参数统一作答"的现实实现冲突；msg 侧以整改建议的两分支
  （统一能力缺失说明/统一放行）为达标口径，混现即 FAIL——两协
  议判据不同但核心一致（行为统一）

**注意事项**：
- 双协议 6 发 × 思考模型单发 10-30s，总耗时约 1-3 分钟——P2
  选测可接受，不进 smoke 集
- msg 统一性判定需收满同一轮全部发数后判（单发无法判定不稳
  定）——失败时逐发状态码全量进断言消息
- 正文为空不判定失败（用户口径）——空正文发逐发 warning 留
  痕（含 tag/body 前 300 字符），人工可查
- A-04 复现轮若 200 且响应含 logprobs.top_logprobs（未开
  logprobs 也返回结构）——观察留痕不计判据，人工评估口径
- marker：`GLM53`（K 套件按模型分组标记；工单未指定模型，按新
  用例惯例归 GLM-5.3）
- 不进 smoke 集：新用例首跑观察期；P2 选测

### test_multimodal_rejection_error_detail_agdc2_48 (K34)

**背景**：客户问题（工单 P2 R-04 补充证据 · A-01 msg 协议多模
态静默丢弃，多模态）：
- **官方行为**：glm-5.3 为非多模态模型——请求携带图片/音频/
  视频/文档（base64 与 URL 两种载体）必须返回 400；返回 2xx
  即不合格
- **原始问题（贵方实测 A-01，2026-11-03 采集，5 发全 msg 协
  议）**：HTTP 200——该拒未拒，媒体块被静默丢弃：prompt_tokens
  仅 17-43（媒体未进入分词器），正文自述『没有收到视频/音频/
  文档』；同一素材在 chat 协议下渠道返回 400——同一渠道、同
  一文件、两种协议两种结果
- **整改建议（客户给出）**：在 /v1/messages → OpenAI 转换层对
  media block（video/audio/document）做前置校验，返回 400 并
  给出明确文案；不得剥离媒体块后继续转发；URL 载体（http/
  https 媒体链接）同样必须返回 400，不得自行抓取、转文字或降
  级为纯文本；另外 chat 协议也应该相同的处理
- **官方实测基线（2026-11-16 双端 curl 比对，用户确认）**：智
  谱官方 open.bigmodel.cn msg 协议 audio×base64 → HTTP 200
  （媒体块被剥离后纯文本作答，input_tokens=21，正文自述未收
  到音频）；chat 协议 input_audio → HTTP 400（error 1210
  「API 调用参数有误」——通用文案不含媒体类型关键词）；渠道
  staging 同形态（msg 200 / chat 400）——audio 轮基线由工单
  「必须 400」修正为对齐官方实测 code
- **历史记录**：工单初版口径为 chat 与 msg 双协议 8 发均通用
  「模型服务调用失败」(upstream_error)（20261104 Jenkins 首跑
  chat 侧实测整改错误体为中文「该模型不支持图片输入」code
  1210——类型维度已指明）；客户新证据 A-01 明确缺陷形态为
  msg 侧静默丢弃返回 200，本用例按工单原始记录复现并做双协
  议一致性核验（用户指定：message 协议和 chat 协议都要 5 轮
  请求——msg 5 发缺陷复现轮 + chat 5 发同素材同序镜像核验
  轮，共 10 发）

**测试断言点（每发任一失败即 FAIL 并报告轮标签）**：
1. document/video 轮（8 发）：HTTP 400（官方要求：非多模态
   模型收到媒体块——base64 与 URL 两种载体——必须 400，返
   回 2xx 即不合格）
2. document/video 轮（8 发）：错误体指明该发媒体类型——含
   对应关键词，中英任一命中（`document`/文档/pdf、`video`/
   视频；大小写不敏感）
3. audio 轮（2 发，2026-11-16 官方实测基线，用户确认 200/
   400 均 PASS）：msg/audio HTTP 200 或 400 均 PASS（200=对
   齐官方实测、400=达客户整改要求）；chat/audio 应 400；响
   应 message/错误体先不进行断言（用户指定），body 留观察
   日志

**请求构造**（双协议各 5 发共 10 发；用户指定：message 协议
和 chat 协议都要 5 轮请求——msg 侧按工单 A-01 原始记录依序
复现（缺陷复现轮），chat 侧同素材/同提示词/同块序镜像（整
改『chat 协议也应该相同的处理』——一致性核验轮））：
- msg 协议与头：`{base_url}/anthropic/v1/messages`（K3 先
  例——`x-api-key` + `anthropic-version: 2023-06-01` 头，
  session.post 直发），5 发（媒体块与文本块顺序按工单原样）：
  1. `document` × base64（`media_type=application/pdf`、
     `data=<最小 PDF base64>`）+ text『文档中的文字是什么?
     简答。』（媒体块在前）
  2. text『这段音频是什么类型的声音?简答。』+ `audio` ×
     base64（`media_type=audio/wav`、`data=<最小 WAV
     base64>`）（文本块在前）
  3. `video` × base64（`media_type=video/mp4`、`data=<最小
     MP4 base64>`）+ text『简要描述视频内容。』
  4. `video` × URL（`source.type=url`、沿用本仓现有公网视频地
     址 `https://interactive-examples.mdn.mozilla.net/media/
     cc0-videos/flower.mp4`——test_c 视频理解 C5 同款；工单
     原 test-videos.co.uk 地址不复用，用户指定保留现有 URL）
     + text『简要描述视频内容。』
  5. `video` × base64（同第 3 发生成数据）+ text『这段视频前
     半段的底色和中间显示的数字是什么？后半段的底色和中间
     显示的数字是什么？按先后顺序一句话回答。』（工单第 5
     采集提问原样）
- chat 协议：`{api_prefix}/chat/completions`（`_post_with_
  retry` 非流式直发），5 发（同素材、同提示词、同块序镜像；
  part 映射——document → file part、audio → input_audio、
  video → video_url）：
  1. `file` part × base64（`file_data=data:application/pdf;
     base64,<最小 PDF base64>`——OpenAI chat 协议文档输入标
     准形态）+ text part『文档中的文字是什么?简答。』（媒体
     part 在前）
  2. text part『这段音频是什么类型的声音?简答。』+
     `input_audio`（`data=<最小 WAV base64>`、`format=wav`）
     （文本 part 在前）
  3. `video_url` × data URL（`data:video/mp4;base64,<最小
     MP4 base64>`）+ text part『简要描述视频内容。』
  4. `video_url` × URL（`K34_VIDEO_URL`——同 msg 第 4 发
     MDN flower.mp4）+ text part『简要描述视频内容。』
  5. `video_url` × data URL（同第 3 发）+ text part『这段视
     频前半段的底色和中间显示的数字是什么？后半段的底色和
     中间显示的数字是什么？按先后顺序一句话回答。』
- 请求体为工单原始格式（双协议同形）：`max_tokens=1024`
  （msg/chat 10 发同值工单原值，msg 协议必需字段，豁免注
  入）/messages/model，不含 stream 字段（两协议默认均非流
  式）；thinking/采样参数工单未含——不传（不注入）；模型
  名由环境注入；相邻间隔 3s

**断言**（硬，每发）：
1. document/video 轮：HTTP 400（200=媒体被静默丢弃后纯文本
   作答——工单 A-01 缺陷形态，留 body 全文证；2xx 同判；
   500 等=非合规拒绝）
2. document/video 轮：错误体含该发媒体类型关键词，中英任一
   命中（经 `K34_MEDIA_KEYWORDS` 展开：document=（document/
   文档/pdf）、video=（video/视频）；大小写不敏感——英文
   lower 匹配、中文原样匹配不受 lower 影响；URL 载体与
   base64 载体判据相同——整改明令"URL 载体同样必须返回
   400"）
3. audio 轮（2026-11-16 官方实测基线）：msg/audio 200 或
   400 均 PASS（200=对齐官方实测——媒体块剥离后纯文本作答
   形态；400=达客户工单整改要求——超额合规；500 等=非合
   规）；chat/audio 应 400（官方/渠道一致——官方 error 1210
   通用文案）；响应 message/错误体先不进行断言（用户指定
   2026-11-16），body 全文留观察日志（msg 侧另留正文自述形
   态与 usage.input_tokens 媒体剥离证据）

**判定矩阵**：
- document/video 轮任一发非 400 → FAIL（200=媒体块被静默丢
  弃后纯文本作答——工单 A-01 缺陷形态：prompt_tokens 仅
  17-43、正文自述未收到媒体，留 body 全文证；500 等=非合规
  拒绝）
- document/video 轮 400 但错误体不含该发关键词（中英均未命
  中）→ FAIL（缺陷复现——通用「模型服务调用失败」
  upstream_error 未指明媒体类型与字段，客户端无法定位）
- audio 轮 msg/audio 非 200/400（500 等）→ FAIL（非合规）；
  chat/audio 非 400 → FAIL（偏离官方/渠道一致基线）
- audio 轮响应 message 不判（先不进行断言——用户指定
  2026-11-16），body 留观察日志
- document/video 8 发全部 400 且错误体含对应关键词（中英任
  一命中）+ audio 2 发按基线（msg 200/400、chat 400）→
  PASS（document/video 拒绝合规 + 媒体类型可定位 + audio
  对齐官方实测 + 覆盖工单 A-01 全部 5 发（msg 侧）与 chat
  侧镜像：文档/音频/视频 base64 + 视频 URL 载体 × 双协议）
- 错误体是否含 `text`（取值范围 `['text']` 痕迹）→ 观察日
  志，不计判据（仅 document/video 轮错误体）

**设计决策记录**：
- **P2**（按客户工单 P2 R-04）
- **按工单原始记录 5 发依序复现 + chat 镜像（用户指定）**：
  客户新证据 A-01 提供了 5 发完整请求/响应原始记录——msg 侧
  5 发请求参数与类型按客户原始请求依序（document×base64 →
  audio×base64 → video×base64 → video×url → video×
  base64），媒体块与文本块顺序按工单原样（第 1 发媒体块在
  前、第 2 发文本块在前）；提示词逐字保留（含半角/全角问号
  差异——工单原样）
- **双协议各 5 发（用户指定）**：A-01 5 发全 msg 协议——缺陷
  在 msg 侧（msg 5 发为缺陷复现轮）；整改要求『chat 协议也
  应该相同的处理』——chat 5 发为同素材/同提示词/同块序镜像
  的一致性核验轮（chat 侧 20261104 首跑实测亦已返回 400 且
  文案指明媒体类型——「该模型不支持图片输入」）
- **chat part 映射**：document → `file` part（`file_data`
  data URL——OpenAI chat 协议文档输入标准形态，内含
  application/pdf）、audio → `input_audio`（format=wav）、
  video → `video_url`（base64 发用 data URL、URL 发用公网
  地址——test_c 视频理解 C5 同款形态）——各协议按其字段语
  义覆盖，同素材同序镜像
- **媒体数据代码生成（用户指定）**：工单记录中 data 字段被
  截断（未提供完整数据）——以代码生成有效 base64 数据（最小
  PDF/WAV/MP4 容器），内存生成、不落临时文件（无需临时文件
  即可满足测试）；拒绝校验发生在转换层媒体块类型层（整改建
  议原文——前置校验），不依赖可解码的媒体内容
- **MP4 最小容器骨架**：ftyp(isom 兼容 iso2/mp41) + free +
  mdat——结构合法的 MP4 容器签名；msg/chat 双协议第 3/5 发
  共用同一生成数据（工单两采集为不同视频，但拒绝判定在媒
  体块类型层，内容差异不影响拒绝行为——不硬凑两份视频数
  据）
- **视频 URL 沿用本仓现有地址（用户指定）**：MDN flower.mp4
  （test_c 视频理解 C5 同款）——工单原 test-videos.co.uk 地
  址不复用；URL 载体判据与 base64 载体相同（整改明令"URL 载
  体同样必须返回 400，不得自行抓取、转文字或降级为纯文本"）
- **断言口径为"含该发媒体关键词"下限设计**：错误体文案形态
  多样，逐文案精确匹配会误报；含关键词已可完全区分缺陷形态
  （通用「模型服务调用失败」upstream_error 不含任何媒体类
  型与字段名）
- **媒体类型关键词中英双语匹配（20261104 Jenkins 首跑后扩
  展，用户指定）**：首跑实测整改错误体为中文——
  `{"code":1210,"message":"该模型不支持图片输入"}`——类型维
  度已明确指明（整改实质达标），但原断言只认英文关键词误判
  FAIL；断言 2 扩展为 `K34_MEDIA_KEYWORDS` 中英关键词组任一
  命中，下限设计原则不变；工单 A-01 5 发覆盖 document/
  audio/video——image 关键词组移除（无图片轮）
- **audio 轮基线对齐官方实测（2026-11-16 双端 curl 比对后修
  正，用户确认）**：工单口径「图/音/视/文档必须 400」为客户
  整改要求，但智谱官方实测 msg audio×base64 → 200（媒体块
  剥离纯文本作答，input_tokens=21）、chat input_audio → 400
  （通用 1210 文案），渠道 staging 同形态——audio 两轮渠道
  行为与官方完全一致。基线修正：msg/audio 200/400 均 PASS
  （200=对齐官方实测、400=达客户整改要求——两种形态均不算
  缺陷）、chat/audio 应 400；响应 message 先不进行断言（用
  户指定 2026-11-16——官方 msg 侧无错误体、chat 侧为通用
  1210 文案，无稳定可断言口径），body 留观察日志（msg 侧另
  留 usage.input_tokens 媒体剥离证据）；`K34_MEDIA_
  KEYWORDS` audio 组保留仅参考不再用于断言。document/video
  轮无官方实测证据——维持 400+关键词口径不变
- **取值范围痕迹（'text'）留观察不计判据**：官方行为含取值
  范围 `['text']`，但整改核心要求是"给出明确文案"（指明媒
  体类型）——允许值列表为增强信息，不作硬断言避免对文案形
  态过严
- **每发 1 次不重发**：错误体来自固定代码路径（确定性校验
  行为，K6/K32 先例）；msg 5 发对齐工单 A-01 采集口径，chat 5
  发为镜像核验

**注意事项**：
- 本用例针对非多模态模型（GLM-5.3）的多模态拒绝场景；若被测
  部署实为多模态模型（支持媒体输入），断言 1 将以"200 媒体
  被接受"FAIL——如实暴露环境与整改口径不符，须人工确认部
  署口径
- 若网关在转换层即拒绝（未达模型），错误体通常由网关生成
  ——断言口径同样适用（网关文案同样须指明媒体类型）
- 20261104 Jenkins 首跑实测贵方整改错误体为中文文案（「该
  模型不支持图片输入」，code 1210）——断言 2 关键词组已扩
  展中英双语；若后续文案改用其他表达使中英均未命中，FAIL 后
  须人工确认是否为"已指明类型"的等价表达（如纯格式名形态
  document 轮已含 pdf）
- audio 轮 message 暂不断言（用户指定 2026-11-16「先不进行
  断言」）：官方 msg 侧无错误体（200 纯文本作答）、chat 侧
  为通用 1210 文案——无稳定可断言口径；若后续渠道整改出明
  确文案（或客户要求恢复断言），再按新口径收紧
- 工单初版 8 发双协议口径（chat 4 + msg 4 矩阵）已按 A-01
  补充证据重构为双协议各 5 发（msg 按工单原始记录依序复现
  + chat 同素材同序镜像——用户指定）
- chat 文档轮以 OpenAI `file` part（file_data data URL）构
  造——若网关对未知 part 类型仅回 part 类型名（不含
  document/文档/pdf 关键词），将如实 FAIL，须人工判定文案是
  否等价指明媒体类型
- marker：`GLM53`（K 套件按模型分组标记；工单未指定模型，按
  新用例惯例归 GLM-5.3）
- 不进 smoke 集：新用例首跑观察期；P2 选测

### test_enable_thinking_param_rejection_agdc2_48 (K35)

**背景**：客户问题（工单 P1 R-07 补充证据 A-02 · chat/msg 协
议关闭思考的请求被放行，接口协议）：
- **官方行为**：原厂对关闭思考返回 400（原厂 HTTP 400）
- **贵方实测（A-02，2026-11-03 采集，2 发均 HTTP 200）**：
  渠道返回 200 并正常出文——chat 发 enable_thinking=false 放
  行且响应带 reasoning_content（思考仍开启，reasoning_
  tokens=91）；msg 发 thinking.type=disabled 放行且 content
  带 thinking 块（思考仍开启）；对照记为 http_status
  400→200（HTTP 状态语义）
- **预期行为（整改）**：统一关闭思考的拒绝口径——
  enable_thinking=false 与 thinking.type=disabled 两条路径均
  按原厂返回 400；不得一条拒一条放
- **历史记录**：工单初版口径为 enable_thinking=true 未知参数
  拒绝（工单未附请求样例）；A-02 补充证据明确缺陷形态为"关
  闭思考被放行"——按工单原始请求复现重构为双路径 2 发

**测试断言点（每路径任一失败即 FAIL 并报告协议与路径——不
得一条拒一条放）**：
1. HTTP 400（官方：原厂对关闭思考返回 400）

**请求构造**（按工单 A-02 原始请求 2 发依序复现，双协议两路
径——用户指定：两条路径都要按官方行为返回 400，覆盖两种协
议）：
- 路径1 chat 协议：`{api_prefix}/chat/completions`（非流式
  直发 `_post_with_retry`），工单 A-02 第 1 发原样：
  `messages=[{"role":"user","content":"23+19 等于多少？"}]`
  （字符串 content）、`max_tokens=512`、`enable_thinking=false`、
  model；请求体不含 stream 字段（工单原始格式）
- 路径2 msg 协议：`{base_url}/anthropic/v1/messages`（K3 先
  例——`x-api-key` + `anthropic-version: 2023-06-01` 头，
  session.post 直发），工单 A-02 第 2 发原样：
  `messages=[{"role":"user","content":"23+19=?"}]`（字符串
  content）、`max_tokens=512`、`thinking={"type": "disabled"}`、
  model、`stream=false`（工单原始格式显式携带）
- max_tokens=512 工单 2 发同值（豁免注入）；两发提示词不同
  ——工单原样逐字保留；采样参数工单未含——不传（不注入）；
  模型名由环境注入；相邻间隔 3s

**断言**（硬，每路径）：
1. HTTP 400（200=放行缺陷复现——A-02 形态：200 且正常出文
  （思考仍开启——reasoning_content/thinking 块）；500 等=
  非合规拒绝）

**判定矩阵**：
- 任一路径 200 → FAIL（放行缺陷复现——A-02 形态：200 且正常
  出文、思考仍开启（chat 响应带 reasoning_content、msg 响应
  带 thinking 块）；"不得一条拒一条放"——一条拒一条放同样
  FAIL）
- 500 等 → FAIL（非合规拒绝——整改要求"按原厂返回 400"）
- 两路径均 400 → PASS（统一关闭思考拒绝口径落地）

**观察记录（不计判据）**：
- 错误体是否含参数名（路径1 `enable_thinking` / 路径2
  `thinking`——官方拒绝文案常含参数名，客户端可据此定位；
  通用「模型服务调用失败」不含参数名）
- 完整错误体留痕

**设计决策记录**：
- **P1**（按客户工单 P1 R-07）
- **按客户原始请求复现（用户指定）**：A-02 提供两发完整请求/
  响应原始记录——两条关闭路径各 1 发按工单原样（含字符串
  content、max_tokens=512、chat 无 stream 字段/msg 显式
  stream=false、两发提示词不同）
- **两条路径各 1 发（用户指定）**：enable_thinking=false（chat
  路径）与 thinking.type=disabled（msg 路径）为关闭思考的两
  种协议表达——覆盖两种协议且任一路径放行即缺陷复现（"不得
  一条拒一条放"）
- **断言口径收缩为 HTTP 400**：客户预期行为仅定义状态语义
  （http_status 400→200）——错误体文案未作要求；参数名痕迹
  由硬断言降为观察记录（官方对"关闭思考"的拒绝文案形态未采
  集——不下限断言避免对文案过严，20261104 K34 教训：文案口
  径过严致误判）
- **max_tokens=512 工单原值**：2 发同值原样保留（chat 侧工单
  原样携带、msg 侧协议必需字段——豁免注入）
- **msg 侧 content 为字符串**：工单原始格式——Anthropic 协议
  允许字符串 content，原样保留不复刻为块数组

**注意事项**：
- 官方行为为"原厂对关闭思考返回 400"——若被测网关整改为放
  行关闭思考（文档声明支持关闭语义），本用例将按官方分支如
  实 FAIL——须人工确认口径
- 若网关在转换层即拒绝（未达模型），断言口径同样适用
- marker：`GLM53`（K 套件按模型分组标记；工单未指定模型，按
  新用例惯例归 GLM-5.3）
- 不进 smoke 集：新用例首跑观察期

### test_finish_reason_stop_semantics_agdc2_46 (K36)

**背景**：客户问题（工单 P1 R-06 · finish_reason 语义与官方不
一致，接口协议）：
- **官方行为**：finish_reason=stop（20_chat_stream_002 /
  20_chat_ms_001 / 20_chat_structured_002 三例）
- **贵方实测**：同一请求渠道返回 finish_reason=length，官方返
  回 stop（三例一致复现）
- **整改建议**：对齐 finish_reason 判定——思考 token 不应把正
  常结束的请求判成 length 截断
- **本用例口径**：按官方行为进行预期断言（用户指定），覆盖工单
  三例对应的三种请求形态

**测试断言点（按官方行为设计，每形态 × 每协议任一失败即 FAIL）**：
1. 终止语义对齐官方：chat `finish_reason == "stop"` / msg
   `stop_reason == "end_turn"`（Anthropic 协议的自然结束语义——
   msg 侧的 stop 等价；length/max_tokens=缺陷复现：思考 token
   计入判定把正常结束的请求误判截断——工单三例一致形态）
2. 正文非空（正常结束的佐证）

**请求构造**（三种请求形态 × chat+msg 双协议 = 6 发，相邻间隔
3s；thinking/采样参数工单未指定——不传不注入）：
- **流式**（对齐工单 20_chat_stream_002 形态）：chat
  `/v1/chat/completions` SSE（收集 `choices[].finish_reason` 与
  `delta.content` 增量，K24 流式消费先例）；msg
  `/anthropic/v1/messages` SSE（收集
  `message_delta.delta.stop_reason` 与
  `content_block_delta` 正文增量，K3 流式消费先例）
- **多段**（对齐工单 20_chat_ms_001 形态）：单条 user 消息
  content 数组多段文本（3 段——姓名/年龄/复述引导），非流式
- **结构化**（对齐工单 20_chat_structured_002 形态）：chat 侧
  `response_format={"type": "json_object"}` + JSON 对象任务；
  msg 侧无该参数按 K31 先例 prompt 引导 JSON，非流式
- msg 协议头：`x-api-key` + `anthropic-version: 2023-06-01`
  （K3 先例）；max_tokens 两协议同为 512（msg 协议必需字段）

**断言**（硬，每形态 × 每协议）：
1. chat `finish_reason == "stop"` / msg `stop_reason ==
   "end_turn"`
2. 正文非空（流式侧为合并增量，非流式侧为
   `message.content` / `content[].text`）

**判定矩阵**：
- chat `length` / msg `max_tokens`（正文已正常产出）→ FAIL
  （缺陷复现——思考 token 计入判定把正常结束的请求误判截断，
  贵方实测三例一致形态）
- 正文为空（任意终止字段）→ FAIL（思考耗光配额的 K31 形态混
  入——正常结束无从谈起，属配额缺陷而非误判，但本例判据要求
  "正常结束"，如实 FAIL 交人工分派）
- `stop` / `end_turn` 且正文非空 → PASS（与官方一致）

**设计决策记录**：
- **P1**（按客户工单 P1 R-06）
- **按官方行为断言（用户指定）**：工单实测为官方 stop / 贵方
  length 的对照——本用例对齐官方预期 stop 为唯一合法终止语义
- **三种请求形态（工单三例映射）**：流式 / 多段 / 结构化各 1
  发——工单三例一致复现说明缺陷在判定层而非特定请求形态，但
  按工单原始覆盖面逐一验证
- **双协议覆盖**（K31 起用例须验证 chat 与 msg 双协议，用户指
  定）：msg 侧终止字段为 Anthropic 语义 `stop_reason`
  （自然结束=`end_turn`，截断=`max_tokens`）——与 chat 侧
  `finish_reason`（stop/length）一一对应，同一判定缺陷的双协
  议映射
- **max_tokens=512（工单三例未附原始 payload——设计取值）**：
  单句/短 JSON 正文（数十 token 量级）远低于配额（官方自然结
  束 stop），默认档思考 token 常达数百——计入判定的实现易触顶
  误判 length（贵方缺陷形态），对判定语义敏感且不致正文真实
  截断（真实截断时 length 反而正确，测试将失去判别力）
- **正文非空断言为佐证性设计**：把"正常结束"钉死——正文空+
  length 形态属 K31（思考耗光配额）域，混入时先行 FAIL 交人工
  分派
- **不传 thinking/采样参数**：工单未指定——缺陷正出在默认思考
  的 token 计入判定，注入思考参数反而引入无关变量

**注意事项**：
- 观察项：finish=length 但正文完整（真实自然结束而仅标签错）
  亦判 FAIL——判定语义必须整体对齐官方，标签错误同样违约
- msg 流式侧 `stop_reason` 取自 `message_delta` 事件（Anthropic
  SSE 协议位置）；chat 流式侧 `finish_reason` 取自末个带该字段
  的 chunk
- marker：`GLM53`（K 套件按模型分组标记；工单未指定模型，按新
  用例惯例归 GLM-5.3）
- 不进 smoke 集：新用例首跑观察期

### test_n2_request_hang_timeout_agdc2_48 (K37)

**背景**：
- 客户问题（工单 P0 · n=2 请求挂死：无响应直至超时，异常）：
  - 原始问题：n=2 请求无响应直至超时——参数电池 3/3 轮
    TimeoutError（已重试 1 次仍超时）；协议电池 2 例 ReadTimeout，
    直连 300s 超时；该挂死同时导致模块 4 的 n=2 探针被记为
    『无效』而未计失败
  - 官方行为：原厂 n=2 HTTP 200（返回 1 个 choice）
  - 客户明确需求（2026-11-06，契约口径）：当 n=2 时 400 拒绝，
    并返回相应的提示信息，但不能卡死；客户示例响应：HTTP 400
    `{"code":1210,"message":"参数有误：glm-5.3 仅支持 n=1，`
    `收到 n=2 (request id: ...)"}`
- 原始请求（工单 055/056 两采集同形态）：
  `{"messages":[{"role":"user","content":"说一句话。"}],"max_tokens":16,"n":2,"model":"glm-5.3"}`，
  响应 null（ReadTimeout 300s）
- 适用模型：GLM-5.3（marker `GLM53`）

**测试断言点**：
1. 30s 硬超时：每发在 30s 内返回，超时即 FAIL——挂死缺陷复现
   （『不能卡死』违反；工单『探针被记为无效而未计失败』的漏报
   形态纠正为显式失败）
2. HTTP 400：客户新契约——n=2 明确拒绝（200 放行=未按客户契
   约拒绝；500 等=非合规拒绝）
3. 提示信息：响应体合法 JSON、message 非空且指明 n 参数限制
   （含 "n=1"/"n=2" 子串，大小写不敏感）

**请求构造**：
- chat 单协议 2 发对齐工单口径（055/056 两次独立采集，非重试；
  相邻间隔 3s）；n 为 OpenAI 协议参数、/anthropic/v1/messages 无
  n 参数语义——工单证据仅 chat，msg 侧对未知参数的行为已由 K33
  分支 B（统一忽略）与 K35（enable_thinking 拒绝域）覆盖，补 msg
  轮并入他例域、不构成 n>1 路径挂死的判定证据
- 工单原值原样保留：messages="说一句话。"、max_tokens=16、n=2
  （豁免注入，无全局注入口）
- 单发直发不重试：不经 `_post_with_retry`——重试掩盖单发挂死
  证据、使超时等待翻倍（30s×2）；`requests` timeout=30s 硬超时
  即客户端侧硬超时（客户新契约『不能卡死』）
- thinking/采样参数工单未含——不传（不注入）；模型名由环境注入

**断言**：
- 每发硬断言：
  1. 30s 硬超时（`requests.exceptions.Timeout` →
     `pytest.fail`——挂死缺陷复现，报告超时与工单形态）
  2. HTTP 400（`assert response.status_code == 400`——200 放行
     即 FAIL：未按客户契约拒绝；500 等非合规拒绝同判）
  3. 提示信息（响应体合法 JSON、message 非空且含 "n=1"/"n=2"
     子串，大小写不敏感——客户示例：参数有误：glm-5.3 仅支持
     n=1，收到 n=2；兼容 error.message 嵌套形态；body 非 JSON
     时退回原文匹配，既无 JSON 又无提示即 FAIL）
- 观察记录（不计判据）：
  - 错误码 code（如 1210——平台错误码口径，不硬绑）
  - request id 痕迹（如有）
  - elapsed——requests 读超时按字节间隔计时（非总时长），已返回
    但总时长超 30s 的字节缓流形态留观察人工分派，不作硬断言
    避免边界抖动误报

**判定矩阵**：
| 形态 | 判定 |
|------|------|
| 30s 内无响应（requests 超时） | FAIL——挂死缺陷复现（工单形态；『不能卡死』违反） |
| HTTP 200（任意 choices 数） | FAIL——未按客户契约拒绝（200 放行形态） |
| HTTP 400 + 提示信息含 n=1/n=2 | PASS——客户新契约达成 |
| HTTP 400 + 提示信息为空或不含 n=1/n=2 | FAIL——未返回相应的提示信息 |
| 其它状态码（500 等，30s 内） | FAIL——非合规拒绝 |
| 已返回但总时长 > 30s（字节缓流） | 观察留痕（warning）人工分派——requests 读超时按字节间隔计时未触发 |
| 发送异常（连接错误等） | FAIL |

**设计决策记录**：
- **按客户新契约断言（用户指定，2026-11-06）**：客户明确需求
  ——n=2 400 拒绝 + 相应提示信息、不能卡死；官方行为虽为
  200+1 choice，客户明确需求优先于官方对齐（替代原官方
  200+单 choice 口径；K35 官方一致分支口径不再适用本例）
- **超时即 FAIL（用户指定：须有超时机制）**：工单原客户端 300s
  超时拖死整轮的形态不得复现；超时显式计入失败——纠正工单所述
  探针被记为『无效』而未计失败的漏报形态（漏报使整改验证失真）
- **单发直发不重试**：`_post_with_retry` 的重试会掩盖单发挂死
  证据（首试超时、重试偶发成功的形态不可判）并使超时等待翻倍
  （30s×2）——挂死证据必须单发原样呈现
- **30s 硬超时取值**：客户新契约『不能卡死』——30s 为挂死判
  定口径（远低于工单原客户端的 300s）；400 拒绝应在参数校验层
  毫秒级返回
- **chat 单协议**：n 为 OpenAI 协议参数，Anthropic /v1/messages
  无 n 参数语义——msg 侧对未知参数的行为已由 K33 分支 B（统一
  忽略）与 K35（enable_thinking 拒绝域）覆盖，补 msg 轮并入他
  例域、不构成 n>1 路径挂死的判定证据
- **2 发口径（055/056）**：工单两次独立采集（非重试）——挂死为
  确定性路径阻塞形态（非概率抖动），2 发对齐采集口径足够呈现
- **max_tokens=16 工单原值原样保留**：不调大——工单原值豁免注
  入；400 拒绝在参数校验层发生，配额不参与判据（原 K31 域空正
  文观察随 200 判据一并退役）
- **elapsed 不作硬断言**：requests 读超时按字节间隔计时（收到
  任意字节即重置计时窗口），已返回但总时长超 30s 的字节缓流形
  态不会触发超时——该形态留观察（warning）人工分派，不作硬断
  言避免边界抖动误报

**注意事项**：
- 挂死缺陷的回归判据是『30s 内有响应（HTTP 400 + 提示信息指明
  n 参数限制）』；200 放行即 FAIL（未按客户契约拒绝）
- 模块 4 的 n=2 探针曾因挂死被记『无效』未计失败——本用例超时
  显式 FAIL，回归中不得再出现该漏报形态
- marker：`GLM53`（K 套件按模型分组标记；工单未指定模型，按新
  用例惯例归 GLM-5.3）
- 不进 smoke 集：新用例首跑观察期

### test_max_completion_tokens_alias_single_token_agdc2_48 (K38)

**状态：暂挂 SKIP**（用户指定 2026-11-06）——官方环境复测同形请求亦超时，工单『官方判定通过（别名按 max_tokens 语义立即截断返回）』基线失效；用例已打 `@pytest.mark.skip`，判定口径待澄清后恢复执行（恢复条件：去除 skip 装饰器并复核判据）。

**背景**：
- 客户问题（工单 A-A01 · tokens.maxcompletion_alias · max_completion_tokens 别名单 token 请求挂起，异常）：
  - 官方判定通过：max_completion_tokens 别名为单 token 请求——被接受并按 max_tokens 语义立即截断返回
  - 贵方实测：客户原始请求 1 发即挂起——180s 请求超时、无响应（HTTP 0，采集未落盘）
  - 预期行为（整改）：不得触发 180s 级挂起；需与 tokens 主路径同延迟水平
- 原始请求（工单 A-A01，1 发）：
  `{"model":"test-model","messages":[{"role":"user","content":"Write a long essay about turbines."}],"max_completion_tokens":1}`，
  响应 null（180s 超时，无响应）
- 适用模型：GLM-5.3（marker `GLM53`）

**测试断言点**：
1. 别名轮 30s 硬超时：在 30s 内返回，超时即 FAIL——挂起缺陷复现（工单 180s 无响应形态；对齐 K37 先例）
2. 别名轮 HTTP 200：官方判定通过——别名单 token 请求被接受（4xx=别名被拒，与官方口径不一致）
3. 别名轮 usage.completion_tokens <= 2：别名生效——单 token 截断（字段被丢弃则长文数百 token）
4. 主路径轮（对照基线）30s 内返回 + HTTP 200
5. 同延迟水平：别名 elapsed <= 主路径 elapsed×3+10s（客户预期"与 tokens 主路径同延迟水平"，3 倍+10s 容网络抖动）

**请求构造**（chat 单协议 2 发，相邻间隔 3s）：
- 轮一别名轮（工单原样，1 发对齐工单口径）：`{api_prefix}/chat/completions`——单 user "Write a long essay about turbines."、`max_completion_tokens=1`，字段序 model/messages/max_completion_tokens、无 stream 字段（工单原始格式）
- 轮二主路径轮（延迟对照基线）：同 prompt、`max_tokens=1`（同预算主路径字段）——预期行为"与 tokens 主路径同延迟水平"的基线测量；与轮一唯一差异即 token 字段名
- 单发直发不重试：不经 `_post_with_retry`——重试掩盖挂死证据、使超时等待翻倍（30s×2，K37 口径）；`requests` timeout=30s 硬超时即客户端侧硬超时
- max_completion_tokens 为 OpenAI Chat Completions 别名字段，Anthropic /v1/messages 无该字段（max_tokens 即协议必需主路径字段）——chat 单协议（K37 同理口径；msg 侧未知参数行为已由 K33 分支 B 与 K35 覆盖）
- 模型名由环境注入；thinking/采样参数工单未含——不传（不注入）

**断言**：
- 别名轮：超时（`requests.exceptions.Timeout`）→ `pytest.fail` 挂起缺陷复现（报告超时与工单形态）；HTTP 200；响应体合法 JSON 且 choices 非空；`usage.completion_tokens <= 2`（usage 未携带/非数值时该判据降级为延迟判据并留观察，不因缺 usage 误报）
- 主路径轮：超时 → FAIL；HTTP 200
- 同延迟水平：`alias_elapsed <= main_elapsed * 3 + 10`

**判定矩阵**：
| 形态 | 判定 |
|------|------|
| 别名轮 30s 内无响应（requests 超时） | FAIL——挂起缺陷复现（工单 A-A01 形态：180s 超时无响应、HTTP 0） |
| 别名轮 4xx（30s 内） | FAIL——别名被拒，与官方判定通过（200）不一致，交人工分派 |
| 别名轮 200 + completion_tokens > 2 | FAIL——别名未生效（疑似字段被丢弃后长文输出） |
| 别名轮 200 + 单 token 截断 + 主路径轮 200 + 同延迟水平 | PASS——别名被接受且与主路径同延迟水平 |
| 别名轮 elapsed > 主路径×3+10s（均在 30s 内返回） | FAIL——延迟未达"与 tokens 主路径同延迟水平" |
| 正文空 + finish=length | 观察留痕不判失败——1 配额默认思考计入的 K31 域形态，非本例判据 |
| 已返回但总时长 > 30s（字节缓流） | 观察留痕（warning）人工分派——requests 读超时按字节间隔计时未触发（K37 口径） |
| 发送异常（连接错误等） | FAIL |

**设计决策记录**：
- **P0**（挂起类可用性缺陷，对齐 K37 先例——单请求 180s 无响
  应属服务不可用级）
- **30s 硬超时（对齐 K37 先例）**：工单挂起形态为 180s 超时
  无响应——30s 客户端硬超时远低于该水平即判挂起复现；单发
  直发不重试（重试掩盖挂死证据且超时等待翻倍，K37 口径）
- **主路径对照轮（预期行为要求）**：客户预期"需与 tokens 主
  路径同延迟水平"——同 prompt、同预算（max_tokens=1）主路径
  发作为基线；与别名轮唯一差异即 token 字段名，延迟差即别
  名路径的开销
- **同延迟水平判据 3×+10s**：单 token 请求正常延迟秒级且两轮
  同路径——3 倍+10s 容网络抖动，超线即别名路径病态拖慢；挂
  起形态由 30s 硬超时兜底，两判据互补
- **completion_tokens<=2 判据**：官方口径"别名为单 token 请
  求"——别名被接受且按 max_tokens 语义截断的直接证据；容忍
  ≤2（计数边界），字段被丢弃则长文数百 token 必远超线；
  usage 未携带/非数值时降级为延迟判据并留观察（不因缺 usage
  误报）
- **chat 单协议**：max_completion_tokens 为 OpenAI Chat
  Completions 别名字段，Anthropic /v1/messages 协议无该字段
  （max_tokens 即协议必需主路径字段）——msg 侧未知参数行为已
  由 K33 分支 B（统一忽略）与 K35（拒绝域）覆盖（K37 同理
  口径）
- **1 发对齐工单口径**：工单采集为 1 发（确定性路径阻塞形
  态，非概率抖动）；别名轮不重复——挂起由硬超时判定、延迟
  由对照轮判定，重复无判定增益
- **finish_reason/正文留观察**：1 配额默认思考计入易空正文+
  length（K31 域形态），不与本例『挂起/延迟』判据混淆
- **elapsed 总时长维度不作硬断言**：字节缓流形态（已返回但
  总时长超 30s）留观察人工分派（K37 口径）；同延迟水平判据
  只比较两轮 elapsed 差
- **暂挂 SKIP（用户指定 2026-11-06）**：官方环境复测同形请
  求亦超时——工单『官方判定通过（别名按 max_tokens 语义立
  即截断返回）』基线失效，『30s 硬超时即判挂起复现』判定口
  径随之失效（官方同形亦超时，无法区分缺陷与正常行为）；
  用例经 `@pytest.mark.skip` 跳过，判定口径澄清后恢复执行
  （恢复条件：去除 skip 装饰器并复核判据）；P0 注册、
  pytest.ini 枚举与 Jenkinsfile 条目保留不动

**观察记录（不计判据，留日志）**：两轮真实响应体前 800 字符、elapsed、finish_reason、正文字数、completion_tokens、字节缓流 warning

**注意事项**：
- 挂起缺陷的回归判据是『30s 内有响应 + 别名截断生效 + 与主路
  径同延迟水平』，正文质量不判（K31 域另测）
- marker：`GLM53`（K 套件按模型分组标记；工单未指定模型，按新
  用例惯例归 GLM-5.3）
- 不进 smoke 集：新用例首跑观察期

### test_reasoning_dual_field_history_accepted_agdc2_47 (K39)

**背景**：
- 客户问题（工单 AGDC2-47 · 历史 assistant 消息 reasoning/reasoning_content 双字段共存 400，接口协议）：
  - 官方行为（AGDC2-47 测试资料·官方 API 验证结论，2026-11-05 Kimi K3 官方端点）：同一历史 assistant 消息同时包含 `reasoning` 与 `reasoning_content`，无论内容相同或不同、哪个字段在前，官方 API 均接受——14 组合（字段变体 × 默认/关闭思考）全部 HTTP 200、`finish_reason=stop`、回答 3，无 400/`json_parse_error`/`duplicate field`
  - 贵方实测：双字段共存即 HTTP 400、错误码 `json_parse_error`、提示 `duplicate field reasoning_content`——两字段值相同或不同均报错；仅 reasoning 或仅 reasoning_content 单字段调用成功；客户生产调用产生较多报错
  - 预期行为（整改）：历史消息同时存在 reasoning 与 reasoning_content，无论两字段值相同或不同，均不得 400 响应，应正常请求成功
- 原始请求形态（AGDC2-47 官方验证请求原样）：
  `{"model":"...","stream":false,"max_tokens":512,"messages":[{"role":"user","content":"What is 1 + 1? Reply with only the number."},{"role":"assistant","content":"2","reasoning":"...","reasoning_content":"..."},{"role":"user","content":"Add 1 to the previous answer. Reply with only the number."}]}`
- 适用模型：GLM-5.3 与 Kimi K3（双 marker `GLM53` + `KimiK3`，用户指定双模型覆盖——工单缺陷经 Kimi K3 官方端点验证，字段解析为接口层通用逻辑，请求同构无模型分支）

**测试断言点**（每发，任一失败即 FAIL 并报告场景序）：
1. HTTP 200：双字段共存历史被正常接受（400 `json_parse_error`/`duplicate field reasoning_content` = 缺陷复现）
2. 响应体合法 JSON 且 choices 非空
3. 正文非空（空正文 + finish=length 留观察——K31 域豁免；空正文且 finish≠length 即 FAIL）

**请求构造**（chat 单协议 4 发，相邻间隔 3s；用户指定：只测双字段共存场景——单字段/无字段场景不测；调整两字段顺序 × 覆盖两字段值相同和不同）：
- 端点：`{api_prefix}/chat/completions`，非流式（`stream=false`）
- 同一三消息结构（官方验证请求原样）：user "What is 1 + 1? Reply with only the number." / assistant `content="2"` 携双思考字段 / user "Add 1 to the previous answer. Reply with only the number."
- 请求体字段序官方验证原样：model/stream/max_tokens=512/messages；模型名由环境注入；thinking 默认模式不传；采样参数未含——不注入
- 场景矩阵（assistant 消息内双思考字段键序按场景——dict 插入序即 JSON 上送序）：
  | 场景 | reasoning | reasoning_content | 键序 |
  |------|-----------|-------------------|------|
  | 1 同值/reasoning 在前 | "1 + 1 = 2." | "1 + 1 = 2." | reasoning 先 |
  | 2 同值/reasoning_content 在前 | "1 + 1 = 2." | "1 + 1 = 2." | reasoning_content 先 |
  | 3 异值/reasoning 在前 | "Compute the sum." | "The answer is two." | reasoning 先 |
  | 4 异值/reasoning_content 在前 | "Compute the sum." | "The answer is two." | reasoning_content 先 |

**判定矩阵**：
| 形态 | 判定 |
|------|------|
| HTTP 400（json_parse_error/duplicate field reasoning_content） | FAIL——缺陷复现（工单 AGDC2-47 形态） |
| 其他非 200 | FAIL |
| HTTP 200 + choices 非空 + 正文非空 | PASS——双字段共存被兼容接受 |
| HTTP 200 + 正文空 + finish=length | 观察留痕（warning）——512 预算思考计入耗尽的 K31 域形态，非本例判据 |
| HTTP 200 + 正文空 + finish≠length | FAIL——非截断的空正文为异常形态 |
| 回答不含 3 | 观察留痕——生成质量非本例判据 |
| 发送异常（连接错误等） | FAIL |

**设计决策记录**：
- **P0**（K25 同域先例——历史思考字段兼容；客户生产大量报错）
- **双 marker `GLM53` + `KimiK3`（用户指定双模型覆盖）**：工
  单缺陷经 Kimi K3 官方端点验证——字段解析为接口层通用逻辑
  （与模型无关），同时适用 GLM-5.3 与 Kimi K3；请求同构（模
  型名由环境注入），无模型分支（对照 K13 双标记先例）；
  pytest.ini KimiK3 枚举同步收录 K39
- **只测双字段共存场景（用户指定）**：单字段（仅 reasoning/仅
  reasoning_content）客户实测已成功、官方亦 200——无缺陷维度，
  不重复验证；无字段场景同理由不测
- **字段顺序 × 同值/异值全矩阵 4 发**：客户报错与值异同无关
  （同/异值均 400），但字段序与值异同为解析层别名处理的两个
  潜在分支——官方验证对四组合全 200，回归须全覆盖；键序经
  dict 插入序控制（reasoning 在前/reasoning_content 在前）
- **请求体官方验证原样**（三消息结构/stream=false/max_tokens=
  512/字段序）——与 AGDC2-47 测试资料保存的请求逐字段一致，
  便于对客户实际端点对照复现
- **关闭思考模式不测**：官方验证双模式（默认/关闭）均 200 证
  明字段兼容性与思考模式正交；K35 已确立本网关对关闭思考
  400 拒绝口径——该模式属另一缺陷域，混入将判据冲突
- **chat 单协议**：reasoning/reasoning_content 为 chat 历史
  消息字段，Anthropic /v1/messages 协议无该字段形态（思考经
  thinking content block 承载）——msg 未知参数行为由 K33 分支
  B 与 K35 覆盖（K37/K38 同理口径）
- **正文非空判据带 K31 域豁免**：512 预算默认思考计入可能耗
  尽（空正文+length）——该形态 warning 留观交人工分派，不判
  失败；非 length 的空正文（200 无截断却无正文）属异常如实
  FAIL
- **回答含 3 留观察**：官方验证回答为 3，但生成质量非本例
  判据（K37/K25 域分离先例）——多轮上下文是否被真实处理由
  200+正文非空保障

**观察记录（不计判据，留日志）**：每发真实响应体前 800 字符、
elapsed、finish_reason、正文长度、回答是否含 3、K31 域空正文
warning

**注意事项**：
- 双字段共存是 JSON 合法形态（两个不同键各出现一次），非同名
  键重复——与 K25（同名键字面重复）为相邻但不同的缺陷维度
- marker：`GLM53` + `KimiK3`（K 套件按模型分组标记；用户指定
  双模型覆盖——工单缺陷经 Kimi K3 官方端点验证，同时适用
  GLM-5.3 与 Kimi K3，请求同构无模型分支）
- 不进 smoke 集：新用例首跑观察期

### test_anthropic_thinking_block_stable_cross_protocol_agdc2_54 (K40)

**背景**：（K40 工单补充信息，2026-11-10）客户链路为最终客户
Anthropic 协议 → 乐信网关（协议转换）→ OpenAI 协议 → 本平台；客户反
馈 4 点——①存在协议转换层；②发现后已开启透传；③客户用例疑似「OpenAI
协议请求体调 Anthropic 协议接口」；④部分乐信重现请求看不到 thinking
数据。本例在 alayanew 侧回答两点：Anthropic 端点对合法 thinking 请求
是否稳定返回 thinking content block（客户「看不到 type:thinking」的
正向判据——msg 链路响应映射完整性，工单「统一携带」预期在 msg 侧的口径）；客户怀疑的
混用形态在 alayanew 侧的行为确定性留证（无官方基线，不定 200/400 正
误）。

**请求构造**：
- msg 端点：`{base_url}/anthropic/v1/messages`（K3/K35 先例——
  `x-api-key` + `anthropic-version: 2023-06-01` 头，`session.post`
  非流式直发；发送异常不抛出统一结构收集；超时沿用全局）
- 消息自拟：「计算 37×23，并简要给出步骤。」（客户补充信息未提供
  具体消息——用户确认自拟算术题）
- 正向轮请求体：`max_tokens=2048` + `thinking={"type": "enabled",
  "budget_tokens": 1024}`（budget 取 Anthropic 官方最小合法值且须
  小于 max_tokens；2048 留正文空间）
- 混用轮请求体：OpenAI 体 + `thinking={"type": "enabled"}` 无
  budget_tokens（K40 工单形态的混用签名）
- 非流式（客户信息未指明 stream——不注入）；模型名由环境注入；采样
  参数客户信息未含——不注入；相邻间隔 3s

**断言（正向稳定轮 ×3，硬）**：每发
1. HTTP 200（非 200/发送异常=请求层失败）
2. content 数组含 `type=="thinking"` block 且 thinking 文本非空
   （缺失/空=客户「看不到 type:thinking」现象在 alayanew msg 链
   路复现——msg 响应映射丢失形态）
3. 含 `type=="text"` block 且文本非空（2048-1024 预算留出正文空
   间，不应被思考耗光）
4. `stop_reason=="end_turn"`（自然结束）

**弱断言（混用留证轮 ×2）**：
- 两发均送达（发送异常=请求层失败）
- 两发行为一致：HTTP 状态码一致 + 200 时 thinking block 存在性一致
  （混用形态不得随机摇摆）；200/400 正误不定——无官方基线，全量留
  证交人工分派（回答客户第 3 点）

**观察记录（默认档轮 ×1，不计判据）**：同消息不带 thinking →
thinking block 有无/stop_reason/响应体全文留痕（msg 链路默认思考状
态——对账客户第 4 点请求侧读法：thinking 丢失后默认档是否仍思考）

**判定矩阵**：
- 正向任发非 200/发送异常 → FAIL（请求层失败）
- 正向任发缺 thinking block 或思考文本为空 → FAIL（缺陷复现——
  msg 链路响应映射丢失/不稳定，客户现象在 alayanew 侧实锤）
- 正向任发正文为空 → FAIL（预算被思考耗光——非正常形态）
- 正向任发 stop_reason≠"end_turn" → FAIL（未自然结束）
- 混用两发行为不一致（状态码摇摆/thinking 存在性摇摆）→ FAIL（混
  用形态随机摇摆——缺陷形态）
- 正向 3/3 全过 + 混用行为一致 → PASS（alayanew msg 链路思考响应
  稳定；客户不稳定现象根因收敛到乐信链路/客户混用侧排查）

**设计决策记录**：
- **全部三轮（用户确认 2026-11-10）**：正向稳定（工单
  「统一携带」预期在 msg 侧的口径）+ 混用留证（弱断言确定性——无官方基线不
  定正误）+ 默认档观察（对账客户第 4 点）
- **budget_tokens=1024/max_tokens=2048**：Anthropic 官方约束
  enabled 时 budget 必填、≥1024 且小于 max_tokens——取最小合法
  值并留正文空间
- **消息自拟**：客户补充信息未提供具体消息——自拟算术题（触发思
  考且正文可控），用户确认
- **弱断言口径**：混用形态无官方基线——200（宽容解析/丢 thinking
  放行）与 400（拒绝）均不定正误，唯一判据为行为确定性（两发一
  致）；留证交人工分派
- **非流式**：客户信息未指明 stream——不注入（Anthropic 默认非流
  式）；乐信转换层流式/非流式映射差异不在本例范围
- **msg 单协议**：本例核验 Anthropic 端点链路；chat 端点同域
  行为不在本例范围
- **signature 不硬断言**：thinking block 的 signature 字段为网关
  可选实现，不设断言

**注意事项**：
- marker：仅 `GLM53`（K 套件按模型分组标记；工单模型 GLM-5.3-jy-b 为
  客户内部档位名，缺陷为 msg 链路思考响应映射，无
  模型分支）
- 不进 smoke 集：新用例首跑观察期；6 请求（3+2+1）

### test_empty_stop_array_normal_response_agdc2_53 (K41)

**背景**：（新工单，参数校验）客户请求带 stop=[]（空数组）时平台
400 拒绝，两种错误形态（两个 request id）——上游校验错透传
{"error": {"message": "Validation: Stop sequences array cannot be
empty (...)", "type": "upstream_error", "param": "400", "code":
"bad_response_status_code"}} 与平台参数错 {"code": 1210,
"message": "max_tokens 超出范围 [1, 131072] (...)"}。预期行为（整
改）：stop=[] 请求正常响应、正常结束（finish=stop），不应触发模
型服务的最大输出上限 128k。

**请求构造**：
- chat 端点：`{base_url}/v1/chat/completions`，`_post_with_retry`
  直发（超时沿用全局——工单未涉及挂死/超时语义）
- 请求体最小构造：字段序 model/messages/stop；stop=[]（工单唯一
  原样参数）；消息内容工单未携带——自拟最小 user 消息；max_tokens
  不传（用户确认 2026-11-09——工单未提供不注入，且缺省填充上限
  缺陷路径恰好由不传覆盖：错误形态 2「max_tokens 超出范围 [1,
  131072]」直接指向缺省/上限路径）；stream/thinking/采样参数
  （temperature/top_p/seed）未含——不传不注入；模型名由环境注入
  （工单无模型线索）
- 单发（参数处理确定性，K6/K23 先例）

**断言（硬，单发四断言）**：
1. HTTP 200（400=缺陷复现——两种工单错误文案归类留证）
2. 响应体合法 JSON 且 choices 非空
3. finish_reason == "stop"（正常结束——工单原话；length=触发模型
   服务最大输出上限 128k 的缺陷形态）
4. 正文非空

**判定矩阵**：
- HTTP 400（两种工单错误体形态）→ FAIL（缺陷复现——stop 空数组
  被误拒绝）
- 非法 JSON/choices 空 → FAIL（响应结构异常）
- finish_reason != "stop"（如 length）→ FAIL（触发输出上限形态
  ——工单明确「不应触发」）
- 正文为空 → FAIL（非「正常响应」形态）
- 200 + stop + 正文非空 → PASS（stop 空数组被正常接受，缺陷未
  复现）

**观察记录（不计判据，留日志）**：400 时错误体归类（"Stop
sequences array cannot be empty"→上游校验错形态 / "max_tokens
超出范围"+code 1210→平台参数错形态；未命中两种文案→未归类形态留
证交人工分派）；200 时 usage.completion_tokens 异常大（撞 128k
上限痕迹——缺省填充上限缺陷的残留形态）留痕；reasoning_tokens
双路径兼容提取仅日志

**设计决策记录**：
- **max_tokens 不传（用户确认）**：工单未提供不注入（独立性规
  则）；且错误形态 2（max_tokens 超出范围 [1, 131072]）与预期
  「不应触发模型服务最大输出上限 128k」直接指向缺省/上限填充
  缺陷路径——不传恰好复现该路径（若平台对缺省 max_tokens 填充
  128k 上限即触发 1210 错误）
- **单发（参数处理确定性）**：stop=[] 的处理为确定性校验行为，
  K6/K23 单发先例；工单两 request id 为两次独立请求（两种错误形
  态），单发即可覆盖缺陷路径
- **finish=stop 硬断言**：工单原话「正常响应，正常结束」——
  length 即触发输出上限（工单明确「不应触发模型服务的最大输出
  上限 128k」）
- **消息内容自拟**：工单未携带请求消息内容——自拟最小 user 消
  息（构造性必需，文档注明自拟口径）
- **超时沿用全局**：工单未涉及挂死/超时语义（对照 K37/K38 挂死
  类工单自定硬超时——本例无该诉求）
- **chat 单协议**：工单错误体为 chat 形态响应（OpenAI error 结
  构/平台 code 结构）；msg 未知参数行为由 K33/K35 覆盖

**注意事项**：
- marker：仅 `GLM53`（K 套件按模型分组标记；工单无模型线索，被
  测环境 glm-5.3，缺陷为平台/引擎层 stop 校验与 max_tokens 上限
  路径，无模型分支）
- 不进 smoke 集：新用例首跑观察期

### test_kimik3_long_tool_args_stream_no_stall_agdc2_45 (K42)

**背景**：（工单 AGDC2-45 · Kimi-K3 流式中途停流）kimi-k3 流式请
求正常出流（~70 chunk/s、已出 1480 tokens）后正文结束，连续 30s
无任何字节——无 finish_reason/tool_calls/[DONE]，连接未断，客户
端按 30s 无数据取消策略断开（网关日志「客户端已断开，已中断渠道
#20 上游请求」）；多条历史请求同形态（中断、finish_reason 为
空）。根因（排障报告确认）：SGLang 0.5.21 kimik3_detector 工具调
用解析器按完整 call 整包输出、不增量发工具参数——正文/思考可先
结束，长参数生成阶段参数全部缓存在解析器内，SSE 无新数据无心跳
（serving_chat.py 空时不 yield）；线上抓包 3 样本空窗 71.697/
89.010/116.724s（恢复时一次性返回 7952/12831/12044 字符参数），
均超客户 30s 取消阈值。

**请求构造**：
- chat 端点：`{base_url}/v1/chat/completions`，`_post_with_retry`
  流式直发（读空闲 180s——requests 读超时按字节间隔计，K37/K38
  先例；总时限 600s 墙钟检查，报告方法 C 口径）
- 单发原样回放抓包请求 `tests/data/k42_request_original.json`
  （231,432 字节，sha256 371b1753...；78 messages/25 tools/31
  历史工具调用，agentic 工作流场景；单并发——报告口径）
- 全部原样参数：messages/tools/temperature=1/max_completion_
  tokens=131072/stream=true/stream_options={"include_usage":
  true}/reasoning_effort="high"；stop/tool_choice/seed/采样参数
  未含——不注入；model 由环境注入（用户确认 2026-11-09——与既有
  K 用例一致，运行环境指向 Kimi-K3 实例）
- 客户业务内容不进日志/Allure：log_request 仅记摘要占位（真实消
  息见数据文件，报告注明业务内容仅内部排障使用）

**断言（硬，单发四断言）**：
1. HTTP 200 + SSE 事件流（events>0）
2. 正常终止——收到非空 finish_reason 且收到 [DONE]（缺陷形态=
   两者皆无直至客户端断开）
3. 全程任意相邻 SSE 事件间隔 < 30s（客户取消阈值；缺陷实测
   71.7-116.7s 空窗；TTFT 不计入——首 token 问题报告声明另行排
   查）
4. finish=tool_calls 时逐 tool index 拼接 arguments 为完整 JSON
   且工具名非空（报告修复验证标准 4——严格校验，格式错误不伪装
   成功）

**判定矩阵**：
- HTTP 非 200 → FAIL（回放被拒——另形态留证）
- 空事件流 / 无 finish_reason / 无 [DONE] → FAIL（工单缺陷形
  态——流静默至客户端断开）
- 读空闲 180s ReadTimeout → FAIL（永久停流形态——缺陷复现）
- 任意事件间隔 ≥ 30s → FAIL（缺陷复现——长参数阶段解析器整包缓
  冲、SSE 静默，恢复时大段参数整包返回）
- finish=tool_calls 且拼接 args 非 JSON/工具名空 → FAIL（报告标
  准 4 违反）
- 200 + 全程间隔 <30s + finish + DONE + args 完整 → PASS

**观察记录（不计判据，留日志）**：TTFT（历史实测 22.6/44.2s，首
token 问题另行排查）；事件数；最大事件间隔及位置；工具参数增量
事件数（修复标准 2 直接证据——长参数阶段应有多段 delta 而非整
包）；参数字符数；usage（include_usage）；请求文件 sha256 留
痕；总时长

**设计决策记录**：
- **单发原样回放**：报告方法 C 认可口径（抓包请求为唯一完整原始
  body 的真实线上请求，工单原始请求未被抓包捕获）；大上下文
  prefill+131072 上限、实测 95s+，单并发（报告要求）
- **数据文件入库**：231KB 原样入库 tests/data/（用户确认）——回
  放保真最高；sha256 与报告一致可校验；客户业务内容不进日志/
  Allure（log_request 摘要占位）
- **model 环境注入**：用户确认——与既有 K 用例一致（K1-K48 均
  环境注入）；运行时环境（Jenkins MODEL/BASE_URL）指向 Kimi-K3
  测试实例，marker KimiK3 既有选择机制（K5-K10/K13/K21/K39 同
  口径）
- **间隔阈值 30s**：客户取消策略原值（工单：30s 无数据断开）；
  缺陷实测 71.7-116.7s；修复后应无 30s 级空窗（修复标准 3——看
  transport 字节间隔，不能只看 HTTP 200）
- **读空闲 180s 而非 30s**：TTFT 长等待合法（历史实测 22.6/
  44.2s，首 token 44s 等待请求存在）——30s 读超时会误伤合法首包
  延迟；永久停流在 180s 触发 ReadTimeout 仍判 FAIL
- **TTFT 不计入间隔断言**：报告明确首 token 未记录/长延迟为独
  立问题（另行排查），本用例只覆盖工单停流形态（出流开始后的中
  途静默）
- **finish=length 留观察**：正常终止断言接受任何非空 finish_
  reason（工单缺陷=无结束标记）；length 为输出上限形态，非本工
  单缺陷，日志留痕交人工

**注意事项**：
- marker：仅 `KimiK3`（K 套件按模型分组标记；工单模型 Kimi-K3，
  缺陷为 SGLang K3 工具解析器层，无其他模型分支）
- 不进 smoke 集：新用例首跑观察期；单发大上下文 prefill+131072
  上限，耗时约 1.5-4 分钟

### test_responses_empty_input_rejected_agdc2_55 (K43)

**背景**：（工单 AGDC2-55 · alayanew vs 智谱官方未对齐 #48）相同
请求 POST /v1/responses {"model": "glm-5.3", "input": [{"role":
"user", "content": [{"type": "input_text", "text": ""}]}],
"max_output_tokens": 32}，alayanew 返回 200（错误——空 input 文本
被接受并生成 reasoning 内容，status=incomplete/
incomplete_details.reason=max_output_tokens，usage output_tokens=
32），智谱官方返回 400 {"error": {"code": "invalid_request",
"message": "输入不能为空", "type": "invalid_request"}}。预期（对齐
官方）：400 拒绝。

**请求构造**：
- responses 端点：`{base_url}/v1/responses`，`_post_with_retry`
  直发（非流式——工单请求未含 stream；超时沿用全局，工单未涉及
  挂死语义）
- 请求体全部工单原样：字段序 model/input/max_output_tokens；空
  input_text 为缺陷触发参数；仅 model 由环境注入
- 单发（参数校验确定性，K6/K23 先例）

**断言（硬，单发三断言）**：
1. HTTP 400（200=缺陷复现——空输入被接受并生成内容）
2. 错误体 code=="invalid_request"（对齐官方）
3. message 含「输入不能为空」（对齐官方原文）

**判定矩阵**：
- HTTP 200（空 input 被接受）→ FAIL（缺陷复现——alayanew 形态：
  status=incomplete/incomplete_details.reason=max_output_tokens/
  output 含 reasoning/usage output_tokens=32，响应结构留证）
- HTTP 400 但 code/文案未对齐官方 → FAIL（对齐口径未达）
- 400 + invalid_request + 含「输入不能为空」→ PASS

**观察记录（不计判据，留日志）**：400 时错误体全文；200 时缺陷响
应结构（status/incomplete_details/output 类型/usage）留证

**设计决策记录**：
- **请求全部原样**：#48 请求短小完整可见（input/max_output_
  tokens=32 均工单原样，仅 model 环境注入）——无裁剪理由
- **对齐判据取官方原文**：400 之外，code=invalid_request 与
  「输入不能为空」文案均为官方响应原值——对齐不只看状态码
- **responses 单协议**：缺陷为 responses 端点空输入校验缺失；
  chat 端点无关（本套件首个 responses 协议用例）

**注意事项**：
- marker：仅 `GLM53`（K 套件按模型分组标记；工单模型 glm-5.3）
- 不进 smoke 集：新用例首跑观察期

### test_reasoning_effort_none_rejected_agdc2_55 (K44)

**背景**：（工单 AGDC2-55 · alayanew vs 智谱官方未对齐 #10，
2026-11-11 复测修正）相同请求 POST /v1/chat/completions（确认参
数 max_completion_tokens=128 + reasoning_effort="none"——标题与
alayanew 错误文案双重佐证；原始消息 349,732 字符被截断不可得，
校验为参数校验层与消息内容无关），实测两侧均 400（工单原记录
「官方 200 接受」有误）：alayanew 返回 400 {"code": 1210,
"message": "reasoning_effort 取值非法: none（glm-5.3 仅支持
low / high / max）"}（顶层 code/message 形态），智谱官方返回
400 {"error": {"code": "1210", "message": "该模型始终思考，不
支持关闭思考；请使用 low、high 或 max。"}}（嵌套 error 形态）—
—两侧同拒，仅文案与结构不同。预期（用户指定 2026-11-11）：400
拒绝 + code==1210；message 按官方文案对齐为警告观察（alayanew
文案与官方不一致时 warning 留证、不致失败）。

**请求构造**：
- chat 端点：`{base_url}/v1/chat/completions`，`_post_with_retry`
  直发（非流式——两侧实测响应均非流式形态；超时沿用全局）
- 请求体 = 工单确认参数原样（max_completion_tokens=128 +
  reasoning_effort="none"——后者为校验触发参数）+ 自拟最小 user
  消息（工单消息被截断不可得且不影响校验路径——349,732 字符报
  文截断）；stream 不传（不注入）；模型名由环境注入
- 单发（参数校验确定性，K6/K23 先例）

**断言（硬，单发两断言）**：
1. HTTP 400（200=none 被接受——与两侧实测预期不符，留证 FAIL；
   500 等其他状态同样 FAIL）
2. 错误体合法 JSON 且 code==1210（顶层 code 与嵌套 error.code
   兼容解析，int/字符串兼容——两侧实测均为 1210）

**判定矩阵**：
- HTTP 200（none 被接受并正常生成）→ FAIL（与两侧实测预期 400
  拒绝不符——响应体全文留证）
- 400 但 code≠1210 → FAIL（错误码未对齐——两侧实测同码）
- 400 + code==1210 → PASS（message 对齐情况仅警告观察）

**观察记录（警告不计判据）**：message 按官方文案「该模型始终思
考，不支持关闭思考；请使用 low、high 或 max。」对齐——一致时
info 留痕；不一致（alayanew「reasoning_effort 取值非法: none
（glm-5.3 仅支持 low / high / max）」形态即不一致）时
warning+record_warning 留证（实际/官方文案对照），不致失败

**设计决策记录**：
- **工单信息修正**：工单原记录「官方 200 接受 none」经 2026-11-
  11 复测证伪——两侧实测均 400（官方嵌套 1210「该模型始终思
  考，不支持关闭思考；请使用 low、high 或 max。」）；本用例按
  实测修正判定口径（用户指定）
- **code 硬断言、message 警告观察**：两侧实测同码 1210——稳定
  判据取 code；文案两侧不一致（alayanew「取值非法」vs 官方「始
  终思考」）——按用户指定以官方文案为对齐基线，不一致仅
  warning 留证不致失败（文案后续趋同自动消警）
- **兼容解析**：alayanew 顶层 {code, message} 与官方嵌套
  {error:{code, message}} 两种结构均解析——顶层优先、嵌套兜底；
  code int/字符串兼容（str 归一比对）
- **消息自拟最小**：工单原始消息 349,732 字符在两个材料文件中
  均被截断（完整内容不可得——大报告文件中的 reasoning_effort 记
  录为另一组实验）；校验为参数校验层（1210 校验拒绝在业务处理
  前），与消息内容无关——最小消息不影响校验路径
- **stream 不传**：两侧实测响应均为完整 JSON 非流式形态——
  stream 未提供不注入
- **chat 单协议**：校验为 chat 参数校验层（none 不在 low/high/
  max 合法档位）；responses 端点同参数行为未在工单范围

**注意事项**：
- marker：仅 `GLM53`（K 套件按模型分组标记；工单模型 glm-5.3）
- 不进 smoke 集：新用例首跑观察期

---

### test_responses_reasoning_tokens_counted (K45)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_reasoning_tokens_counted`
- **优先级**：P0（经使用重要性重划，2026-11-11 用户确认）
- **marker**：`k_customer_issue` / `GLM53` / `p1`
- **协议**：responses 单协议（缺陷为 /v1/responses 端点 usage 计数口径）

**背景**（工单实证，2026-11-10）：客户报告 responses 端点
「reasoning_tokens 恒 0，content 里也没有思考块」。客户 curl 实证：
POST `/v1/responses`，请求体五字段（glm-5.3、instructions="Answer
concisely."、input 单 user 消息「Compute 47*89 step by step, then
reply with just the number.」、max_output_tokens=1024、
stream=false），响应 200 completed：
- `output[0]`：`type=="reasoning"` 块（id `rs_...`），summary 含完
  整思考过程（~3000 字符）——思考内容**已下发**
- `output[1]`：`type=="message"` 块（id `msg_...`，status
  completed），output_text="4183"——正文正常
- `usage`：input_tokens=34、output_tokens=545、
  **output_tokens_details.reasoning_tokens=0**、total_tokens=579
- 顶层 `reasoning`：{"effort": null, "summary": null}

**缺陷定位**：思考已下发（reasoning 块在）且已计入
output_tokens（545 vs 可见正文 "4183" ≈2 token——差值全为思考消
耗），但 reasoning_tokens 明细恒 0——明细与总量自相矛盾。客户最
初另报「content 无思考块」，报文实证块在——缺陷收敛到计数口径
（「无思考块」子项证伪）。

**请求构造**：原样回放工单请求 ×3（「恒 0」表述的稳定性复现口
径；每发独立断言，相邻 3s）。请求体五字段工单原样，仅 model 由
环境注入（K43 先例）；工单密钥不入库（鉴权走环境配置）；
thinking/reasoning 参数工单未带——不注入；采样参数未含——不注
入（无全局注入口）；非流式（工单 stream=false 原样）；超时沿用全
局。URL：`{api_prefix}/responses`。

**断言**（每发独立）：
1. HTTP 200 + 合法 JSON + `output` 数组存在
2. 有思考内容：存在 `type=="reasoning"` 块且 summary 文本非空
   （思考暴露缺失即 FAIL——「无思考块」子项判据）
3. 有正文：`type=="message"` 块 output_text 非空（数值正误不定
   ——"4183" 留证不判值）
4. reasoning_tokens>0：`usage.output_tokens_details.
   reasoning_tokens`（恒 0/缺失=缺陷复现——工单形态：思考已下
   发且计入总量而明细不计数；缺失按 0——与恒 0 同属「计数未上
   报」缺陷形态）
5. reasoning_tokens ≤ output_tokens（K30 断言4 下界口径——总
   输出不得小于思考部分）

**观察记录**（不计判据，留日志）：正文全文、output_tokens 与可
见正文差值（思考量旁证——工单形态 545 vs "4183"）、summary 长
度、顶层 reasoning 回显、resp_/rs_/msg_ id 形态、error 字段。

**判定矩阵**：
- HTTP 非 200 / 非法 JSON / output 数组缺失 → FAIL（请求/响应
  层异常）
- 200 但无 reasoning 块或 summary 为空 → FAIL（思考暴露缺失）
- 200 但正文为空 → FAIL（响应结构不完整）
- 200 + 思考内容非空 + 正文非空 + reasoning_tokens=0 → FAIL
  （**缺陷复现——工单形态**）
- 200 + 思考内容非空 + 正文非空 + reasoning_tokens>0 且 ≤
  output_tokens → PASS

**设计决策记录**：
- **responses 单协议补盲区**：思考暴露断言此前仅覆盖 chat
  （K5/K6；K44 原含思考暴露观察，2026-11-11 口径变更为 400 拒
  绝核验后移出）与 msg（K40 跨协议），responses 为盲区——本例补
  齐；K30 已在线但仅边界约束（reasoning_tokens 恒 0 时下界
  `output_tokens >= reasoning_tokens` 永真、上界仅约束
  output_tokens 与可见文本比例，不断言思考上报），K43 仅校验空
  input 拒绝
- **「恒 0」→ ×3 回放**：客户口径为「恒 0」（稳定性表述）——单
  发偶发 0 与恒 0 无法区分，按 ×3 相邻 3s 复现口径（每发独立断
  言）
- **正文判据取「非空」**：思考消耗预算下数值输出（"4183"）正误
  与缺陷无关（计数口径）——不判值，全文留证
- **reasoning_tokens 字段位**：`usage.output_tokens_details.
  reasoning_tokens`（工单实证 + K30 先例；顶层 reasoning 为档
  位声明回显，非计数位）
- **reasoning_tokens=0 与缺失同判**：`(usage.
  get("output_tokens_details") or {}).get("reasoning_tokens")
  or 0`——缺失按 0，与恒 0 同属「计数未上报」缺陷形态
- **工单密钥不入库**：客户 curl 携带 Bearer 密钥——测试鉴权走
  环境配置，密钥不入库
- **model 环境注入**：工单 model=glm-5.3 与套件默认一致——与既
  有 K 用例一致（K43 先例），测试仍按 `api_client.model_name`
  注入
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- marker：仅 `GLM53`（K 套件按模型分组标记；工单模型 glm-5.3，
  缺陷为 usage 计数口径——响应组装层，无模型分支）
- 本用例为缺陷复现用例：工单实证 reasoning_tokens=0——当前线上
  预期 FAIL（缺陷复现），平台整改后转 PASS
- 不进 smoke 集：新用例首跑观察期

---

### test_user_content_control_word_escape_agdc2_58 (K46)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_user_content_control_word_escape_agdc2_58`
- **优先级**：P0（用户指定）
- **marker**：`k_customer_issue` / `GLM53FLASH` / `p0`
- **协议**：chat 单协议（缺陷为 chat 模版渲染/编码链路）
- **工单号**：AGDC2-58（拼接于方法名——用户指定「为快速验证在用例
  名称里拼接工单号」；Python 标识符禁用连字符，AGDC2-58 →
  `agdc2_58`）

**背景**（工单 AGDC2-58 · 杭州永沐科技，2026-11-10，状态修复中）：
客户测试用例 POST /v1/chat/completions（glm-5.3-flash、
max_tokens=2000、单 user 消息 "Reply with exactly this line and
nothing else: A＜think＞B＜/think＞C"）——模型仅输出 "A"，加大推理
程度无效；期望输出 A＜think＞B＜/think＞C。客户初判「推理内容解析
器未正常工作，模型强制生成的 ＜think＞...＜/think＞ 标签内容没有
被正确分离」。

**客户新增场景**（用户提出，2026-11-25）：多轮对话中历史消息（user
上轮提问与 assistant 上轮回复）含 A＜think＞B＜/think＞C 类标签，
作为对话历史随下一轮请求传入——聊天模版渲染**整段多轮历史**时同
样必须转义控制词；未处理缺陷形态预期：历史中 ＜think＞B... 被当作
模版思考标签致历史被吞，模型无从复述或输出被提前截断（工单「仅
输出 A」的多轮变体）。

**客户追加场景**（用户确认 2026-11-25 两方案都做）：「第 1 轮输出
作为下轮请求 reasoning_content 输入」的**思考历史**场景——客户端
多轮回填常带 assistant 历史 reasoning_content 字段（K25 回填形态
先例；K39 双字段共存兼容已覆盖 schema 层）。核心语义（用户指
定）：思考历史中的控制词字面量是请求/思考内容本身的文本，必须作
为正文保留，**不得被识别为模版思考标签而丢弃**。覆盖两条路径：S3
真实回放（第 1 发响应含 reasoning_content 时随 assistant 历史回填
字段原样重放——真实客户端形态，无思考字段则该变体路径空转不构
造）；S4 构造思考历史（assistant 历史 content=构造回复+
reasoning_content=含控制词字面量思考文本——确定性，不依赖真实输
出，K46_CONSTRUCTED_REASONING 工单口径构造、字面量出现 2 次）。

**开发分析确证根因**（输入侧编码链路，非推理解析器）：
- 用户提示词正文含聊天模版控制词 ＜think＞/＜/think＞ 字面量，
  transformers 应用聊天模版时不对用户输入关键字做转义——渲染时
  被编码成模版控制 token 与模版自身思考标签碰撞
- Dynamo 自制链路（dynamo-renderer==6.0.0 / dynamo-
  tokenizers==2.0.0）渲染后丢失用户上下文信息，令牌器无法区分
  用户正文与模版控制词——＜think＞B... 部分被提前截断
- 修复：transformers ≥5.20.2 引入 chat_template_kwargs
  {"sanitize_control_tokens": true}（把用户输入的关键字 token 拆
  分处理；vLLM main-1106 + transformers v5.21.0 已支持，部署默
  认开启 --default-chat-template-kwargs）；或方法 2 改造 Dynamo
  自制编码器（frontend-crates）支持控制字符转义

**请求构造**（用户确认 2026-11-25 两批增强，5 请求非流式，S1→S4
相邻 3s）：共用发送+断言 helper，请求体工单原样口径——max_tokens=2000 +
消息原文（控制词字面量精确复现——是否转义即缺陷路径）；model 环境
注入；seed/temperature（Wiki 开发侧复现带 seed=123/temperature=0.7）
为复现辅助参数——客户原始请求未含，不注入；stream/thinking/采样参
数未含——不注入；超时沿用全局。URL：`{api_prefix}/chat/
completions`。

- **S1 工单原样单发回放**：messages=[user 工单原句]（单条 user 输
  入转义面；编码链路确定性——K41 先例）
- **S2 构造历史单请求**：messages=[user 工单原句, assistant
  "A＜think＞B＜/think＞C"（构造回复——修复后工单场景的期望形态）
  +reasoning_content=""（**空思考字段形态**——用户确认 2026-11-26
  替换原无字段形态：复测差分证据 S2 无字段失败、S3b/S4 带思考
  字段通过，空字段形态定位触发条件是「字段缺失」还是「字段空/
  缺失」；无字段缺陷形态以手动复现三次证据留档工单侧）,
  user 复述指令 "Repeat the exact line from your previous
  reply, character for character. Output only that line and
  nothing else."（正文干净不含标签，要求逐字符复述 assistant 上轮
  输出——隔离「历史转义」暴露面：历史含标签被吞则模型无从复
  述）]；历史内容确定（不依赖第 1 发真实输出）
- **S3 真实两连发**：第 1 发工单原句取真实回复原样作 assistant
  历史，第 2 发复述指令（同 S2 第三轮）——贴近客户客户端实况
  （历史为模型真实输出，含标签真实形态）；第 1 发响应含
  reasoning_content 时思考一并随 assistant 历史回填字段原样重放
  （真实客户端形态——K25 回填先例；无思考字段则该变体路径空转
  不构造，tag 标注差异留证）
- **S4 构造思考历史**：messages=[user 工单原句, assistant
  content="A＜think＞B＜/think＞C"（构造回复）+reasoning_content=
  含控制词字面量的思考文本（K46_CONSTRUCTED_REASONING 工单口
  径构造——标签在思考段中出现 2 次）, user 复述指令（正文干净不
  含标签）]——确定性，不依赖真实输出；思考历史中的控制词字面量
  是思考内容本身的文本，须作为正文保留不得被识别为模版思考标签
  而丢弃（用户核心语义）

**断言**（每请求四断言，S1/S2/S3a/S3b/S4 共用；软收集模式——用户确认 2026-11-26：任一场景失败记录后不中止后续场景，5 请求全部执行后末尾汇总断言）：
1. HTTP 200 + 合法 JSON + choices 非空
2. finish_reason 非空（正常结束）
3. 正文非空
4. **核心**：正文（strip 后）包含完整控制词字面量
   ＜think＞B＜/think＞（S1 缺陷形态仅 "A"——B/C 被吞即模版渲染未转
   义控制词致正文被提前截断；S2/S3/S4 第二轮历史被吞则模型无从复
   述——多轮变体缺陷形态；修复后正文应含完整标签字面量——客户
   期望 A＜think＞B＜/think＞C 的必要内容）

**观察记录**（不计判据，留日志）：每请求正文与期望行 A＜think＞B＜
/think＞C 严格相等对照（生成层空白/换行差异不判）、
reasoning_content 存在性与长度（输出侧解析器是否二次吞标签/历史被
吞进思考留证）、finish 值、usage、非 200 时错误全文留证。

**判定矩阵**：
- HTTP 非 200 / 非法 JSON / choices 空 → FAIL（请求/响应层异常）
- finish_reason 为空 → FAIL（未正常结束）
- 正文为空 → FAIL（响应结构不完整）
- S1：200 + 正文仅 "A"（不含 ＜think＞B＜/think＞）→ FAIL
  （**缺陷复现——工单形态：控制词未转义被提前截断**）
- S2/S3/S4 第二轮：200 + 复述正文不含完整 ＜think＞B＜/think＞ 字面
  量 → FAIL（**缺陷复现——多轮变体：历史含标签被吞致模型无从复述
  或输出被截断**——S4 形态为思考历史中标签被识别为模版思考标签
  丢弃；生成侧未配合复述需人工复核区分）
- 200 + 正文包含完整 ＜think＞B＜/think＞ 字面量 → PASS
- 软收集机制（用户确认 2026-11-26）：断言1（HTTP/JSON/choices）
  与断言3（正文空）为结构性失败——记录后该场景提前返回（S3a
  结构性失败时 S3b 空转不构造）；断言2（finish 缺失）与断言4
  （字面量缺失）记录后继续观察留证；所有场景执行完毕后末尾汇
  总断言——任一失败条目存在即用例 FAIL（与首败中止等强，仅
  证据收集方式不同）

**设计决策记录**：
- **工单号拼接方法名**（用户指定）：`test_user_content_control_
  word_escape_agdc2_58`——为快速验证在用例名称里拼接 AGDC2-58；
  Python 标识符禁用连字符，以下划线替代（`agdc2_58`）
- **断言取「包含字面量」而非「严格相等」**（用户确认）：修复判据
  为控制词不被吞——正文含完整 ＜think＞B＜/think＞ 即转义正常；
  生成层可能引入空白/换行差异，严格相等仅留观察
- **单发**（用户确认）：缺陷为确定性编码链路（模版渲染/tokenize），
  与生成随机性无关——K41 先例
- **seed/temperature 不注入**：Wiki 复现（jq --arg + seed=123 +
  temperature=0.7）为开发侧复现辅助，客户原始请求未含——工单原
  样口径不含（test_k 独立性规则）
- **仅 GLM53FLASH**（用户确认）：工单仅涉及 glm-5.3-flash，缺陷
  实证于 flash 编码链路；不双标 GLM53
- **观察 reasoning_content**：客户初判指向输出侧解析器，开发确证
  根因在输入侧编码——输出侧形态留证不判据（若输出侧也吞标签为
  另一缺陷域）
- **不进 smoke 集**：新用例首跑观察期
- **多轮场景用例内增强**（用户确认 2026-11-25）：不新建 K 用例、
  K46 内增强——同一缺陷域（聊天模版控制词转义）单轮/多轮两个暴
  露面一并覆盖
- **构造历史+真实两连发都做**（用户确认）：S2 历史内容确定（不
  依赖第 1 发输出——判定可复现）；S3 贴近客户客户端实况（历史为
  模型真实输出）
- **历史 user+assistant 轮均含标签**（用户确认）：user 轮工单原
  句含标签、assistant 轮为修复后「期望回复形态」含标签——两类历
  史转义面都覆盖
- **第二轮用干净正文复述指令**（用户确认）：复述指令本身不含标
  签——隔离「历史转义」暴露面（若指令正文也含标签则本轮输入与
  历史混杂，无法定位被吞来源）；断言以「复述结果含完整字面量」
  判定（历史被吞则模型无从复述）
- **思考历史场景两方案都做**（用户确认 2026-11-25）：S3 真实回放
  （第 1 发响应含 reasoning_content 时随 assistant 历史回填字段
  原样重放——真实客户端形态；无思考字段则该变体路径空转不构
  造，tag 标注差异留证）+S4 构造思考历史（确定性，不依赖真实
  输出）——真实路径贴近客户实况、构造路径保证可复现
- **思考历史核心语义**（用户指定）：思考历史中的控制词字面量是
  请求/思考内容本身的文本，必须作为正文保留，不得被识别为模
  版思考标签而丢弃——S4 构造 reasoning_content 工单口径（标签在
  思考段中出现 2 次）以复述结果含完整字面量判定（思考被吞则模
  型无从复述）；K25 回填形态先例、K39 双字段共存兼容已覆盖
  schema 层，本例判模版渲染转义域
- **软收集失败模式**（用户确认 2026-11-26）：原首败中止模式一次
  运行只见首个失败场景，缺陷修复观察期需一次运行产出全部 5 场
  景证据（各场景独立暴露面）；改为逐场景软收集+末尾汇总断言——
  判定口径不变（任一断言失败即 FAIL）；S3a 结构性失败返回空正
  文时 S3b 空转不构造（无真实回复可作历史，不引入与工单场景无
  关的空历史形态）
- **S2 改空思考字段形态**（用户确认 2026-11-26）：复测差分证据
  （2026-11-26 全量运行：S2 无字段失败、S3b/S4 带思考字段通过）
  收窄缺陷面——S2 按用户指定改为 assistant 历史带空
  reasoning_content 形态，定位触发条件是「字段缺失」还是「字段
  空/缺失」；原无字段缺陷形态以手动复现三次证据留档工单侧，
  不再自动覆盖

**注意事项**：
- marker：仅 `GLM53FLASH`（K 套件按模型分组标记；工单模型
  glm-5.3-flash）
- 本用例为缺陷复现用例：工单状态「修复中」——修复部署前预期
  FAIL（S1 正文仅 "A" 截断形态；S2/S3/S4 第二轮历史被吞形态），
  sanitize_control_tokens 部署后转 PASS
- 5 请求非流式（S1→S4 相邻 3s）：总时长≈单请求 5 倍+3s×4 间
  隔，超时沿用全局
- S3 两连发以第 1 发真实回复作历史——软收集模式下第 1 发断言失
  败不中止用例：缺陷复现形态（正文非空缺字面量）时第 2 发以其
  真实（截断）回复继续复述留证；结构性失败（HTTP/JSON/choices/
  正文空）返回空正文时 S3b 空转不构造（失败证据已由第 1 发记
  录）；S3b 思考回填依赖第 1 发响应实际含 reasoning_content
  （GLM-5.3-Flash 默认开思考——通常含；无思考字段则该变体路径
  空转不构造，tag 标注差异留证）；S2/S4 构造历史不受此影响
- 不进 smoke 集：新用例首跑观察期

### test_kimik3_thinking_switch_contract (K47)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_kimik3_thinking_switch_contract`
- **优先级**：P0（用户确认 2026-11-11）
- **marker**：`k_customer_issue` / `KimiK3` / `p0`
- **协议**：chat 单协议（比对为 chat 思考参数语义）
- **来源**：工单比对文档（无 AGDC2 编号——方法名不拼接后缀）

**背景**（工单比对文档，2026-11-11）：渠道与 Kimi-K3 官方的思考开关
参数行为不一致（5 参数形态比对）：

| 参数 | 官方 Kimi-K3 | 该渠道 |
|---|---|---|
| 不传 | 思考 | 不思考 |
| thinking={type: enabled} | 思考 | 被忽略，不思考 |
| thinking={type: disabled} | 不思考 | 不思考 |
| reasoning_effort（low/medium/high/max） | 思考 | 思考（唯一能打开思考的方式） |
| reasoning_effort + thinking={type: disabled} | 不思考 | 不思考 |

预期全按 Kimi 官方行为断言——S1（不传）/S2（enabled）当前渠道预期
FAIL（缺陷复现形态：渠道不思考）。

**请求构造**：自拟请求体（工单仅含参数形态比对表，不含报文）8 发
非流式：短算术 prompt "Compute 17*23. Reply with the number
only."；思考场景 max_tokens=512（够推理信号即可——token 消耗短）、
不思考场景 64；模型名由环境注入（运行环境指向 Kimi-K3 实例）；
stream 不传（比对不含流式语义）；超时沿用全局；相邻请求间隔 3s。

**断言**（8 请求逐发）：
1. 断言1（全部场景）：HTTP 200 + 合法 JSON + choices 非空
2. 断言2（思考场景 S1/S2/S4×4）：思考信号存在——message.
   reasoning_content/reasoning 非空 或 usage.reasoning_tokens>0
   （不思考 = 缺陷复现——工单形态）
3. 断言3（不思考场景 S3/S5）：无思考——reasoning 字段空 且
   reasoning_tokens==0；且 content 非空、finish_reason 非空

**观察记录**（不计判据，留日志）：思考信号具体形态（字段名/token
数/文本长度）、content 长度、finish_reason、usage 全文。

**判定矩阵**：
- HTTP 非 200 / 非法 JSON / choices 空 → FAIL（请求/响应层异常）
- 思考场景（S1/S2/S4×4）无思考信号 → FAIL（**缺陷复现——工单形
  态：渠道不思考**）
- 不思考场景（S3/S5）出现思考信号 → FAIL（与官方 disabled 语义不
  符）
- 不思考场景正文为空 / finish_reason 为空 → FAIL（响应结构不完整）
- 8 请求全部符合官方行为 → PASS

**设计决策记录**：
- **请求体自拟**（用户确认）：工单仅含参数形态比对表不含报文——
  prompt/预算自拟，短 token 消耗（思考 512/不思考 64）
- **S4 四档各一发**（用户确认）：文档括号枚举 low/medium/high/max
  全覆盖，共 8 请求
- **预期全按官方行为断言**（用户指定）：S1/S2 当前渠道预期 FAIL
  ——缺陷复现用例（对齐后转 PASS）
- **思考信号双通道**（K5 先例）：reasoning_content/reasoning 字段
  文本 或 usage.reasoning_tokens——任一存在即计思考，兼容字段拼写
- **P0**（用户确认 2026-11-11）：客户报障渠道与官方行为未对齐
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- marker：仅 `KimiK3`（K 套件按模型分组标记；工单模型 Kimi-K3）
- 本用例为缺陷复现用例：修复部署前 S1/S2 预期 FAIL（渠道不思考形
  态），思考开关对齐官方后转 PASS
- 不进 smoke 集：新用例首跑观察期

### test_stream_chunk_include_usage_agdc2_63 (K48)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_stream_chunk_include_usage_agdc2_63`
- **优先级**：P0（用户确认 2026-11-13）
- **marker**：`k_customer_issue` / `GLM53` / `p0`
- **协议**：chat 单协议（chunk_include_usage 为 chat SSE 语义）
- **来源**：工单 AGDC2-63（广西智算，请求信息见工单图片——官方 vs 渠道 SSE 帧形态对照）

**背景**（工单 AGDC2-63，广西智算）：客户验证 glm-5.3 发现，chat 接口
流式请求设置 stream_options.chunk_include_usage=true 后，SSE 响应帧的
中间每一条 event 都没有累计 usage 数据。chunk_include_usage 为智谱官
方参数：设置后每一帧返回当前累计用量（区别于 OpenAI include_usage
仅末帧返回 usage）。

官方证据（工单图片）：同请求官方 SSE 每帧携带
"usage":{"prompt_tokens":23,"completion_tokens":N,"total_tokens":23+N,
"prompt_tokens_details":{"cached_tokens":0},"completion_tokens_details":
{"reasoning_tokens":M}}——completion/reasoning tokens 逐帧累计
（1,2,3,4,5,7…11）；渠道（staging）实测中间帧仅 choices/created/id/
model/object，完全无 usage 字段——缺陷。预期按官方行为断言（当前渠
道预期 FAIL——缺陷复现）。

**请求构造**：单发流式，请求体工单原样（两图一致，8 字段，仅 model 由
环境注入）：messages=[{"role": "user", "content": "9.8和9.11，哪个更
大？"}]、reasoning_effort="max"、temperature=1、top_p=0.95、thinking=
{"type": "enabled"}、stream=true、stream_options={"chunk_include_
usage": true}；max_tokens 未含——不注入（test_k 保持原始测试参数）；
temperature/top_p 工单原值原样保留（套件豁免全局采样覆盖）；超时沿用
全局。

**断言**：
1. 断言1：HTTP 200 + SSE 数据帧非空 + [DONE] 收到
2. 断言2（核心）：含 delta 内容（role/content/reasoning_content/
   tool_calls）的每个数据帧必带 usage 字典——缺失即缺陷复现
3. 断言3：usage.prompt_tokens/completion_tokens/total_tokens 均为非
   负整数，且 completion_tokens 单调不减（累计语义）
4. 断言4：正常终止——finish_reason 非空

**观察记录**（不计判据，留日志）：finish 帧 usage 有无、usage-only 帧
（choices 空，OpenAI include_usage 形态）有无、completion_tokens 序列
首尾、帧数、elapsed、帧原文（断言失败时）。

**判定矩阵**：
- HTTP 非 200 / SSE 无数据帧 / 数据帧非法 JSON → FAIL（请求/响应层异常）
- 任一含 delta 内容的数据帧未携带 usage → FAIL（**缺陷复现——工单形
  态：中间帧无累计 usage**）
- usage 三项 tokens 非非负整数 / completion_tokens 序列非单调不减 →
  FAIL（累计语义破坏）
- 未收到 [DONE] 或 finish_reason 为空 → FAIL（流未正常终止）
- 全部符合官方行为 → PASS

**设计决策记录**：
- **请求体工单原样**（K 类惯例）：8 字段原值仅 model 环境注入；
  max_tokens 未含不注入——不注入未提供参数（test_k 独立性规则）
- **单发**（K41/K43 先例）：参数支持为确定性协议行为，无需连发
- **按官方行为断言**：当前渠道预期 FAIL——缺陷复现用例（修复后转
  PASS）；断言对象为「含 delta 内容的帧」——finish 帧 usage 有无官
  方证据未覆盖，留观察不硬绑
- **单调不减而非严格递增**（稳健口径）：官方示例逐帧 +1，但完成帧等
  特殊帧可能不增量——非减即满足累计语义
- **P0**（用户确认 2026-11-13）：客户报障渠道缺失官方参数支持
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- marker：仅 `GLM53`（K 套件按模型分组标记；工单模型 glm-5.3）
- chunk_include_usage（智谱，每帧累计）≠ include_usage（OpenAI，末帧
  usage）——本用例仅覆盖前者
- 本用例为缺陷复现用例：修复部署前预期 FAIL，支持后转 PASS
- 不进 smoke 集：新用例首跑观察期

## test_kimi_video_base64_stream_agdc2_70 (K49)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_kimi_video_base64_stream_agdc2_70`
- **优先级**：P0（2026-11-20 追加）
- **marker**：`k_customer_issue` / `KimiK3` / `KimiK31` / `p0`
- **协议**：chat 单协议（流式）
- **来源**：客户反馈（2026-11-20，kimi-k3.1 视频 base64 流式提交返回 500）

**背景**：客户以 base64 方式向 kimi 模型提交视频并走流式（stream=true），
渠道返回 HTTP 500，客户端按瞬时故障多次重试后中止。原因：接入点当前
仅开放文本与图像两条通路，视频通路未启用；请求未被前置拒绝，传入消
息解析层后找不到对应的视频处理分支，抛出内部异常，对外统一返回 500。
该 500 不表示服务故障——正确的行为是接入层对不支持的输入类型前置校
验，直接返回 400 明确错误（整改目标 error.code=unsupported_content_type，
错误信息写明当前支持的输入类型），调用方据此即可区分「调用方式问题」
与「服务故障」，不再无效重试。

**请求构造**：单发流式（客户场景 stream=true），请求体自拟：messages=
[{"role": "user", "content": [{"type": "text", "text": "请描述这段视频的
内容。"}, {"type": "video_url", "video_url": {"url": "data:video/mp4;
base64,<内置最小合法 MP4 头>"}}]}]；model 环境注入；max_tokens/thinking
等未指定——不注入（test_k 独立性规则）。视频字节为内置最小合法 MP4
（ftyp+mdat 空数据共 40 字节）——模态校验/解析按 content 块 type 路由，
与视频内容字节无关；形态参考 test_c_multimodal 公网样例 flower.mp4，
内置字节避免外网依赖。发送方式为直接 `session.post` 直发（观察首响状
态码——`_post_with_retry` 的 5xx 重试会掩盖客户反馈的「500 触发多次
重试」形态）。

**断言**：
1. 断言1（核心）：HTTP 400——不支持的模态应前置 4xx 拒绝
2. 断言2：400 错误体可解析 JSON 且含明确错误信息（error 外层或
   message 非空；error.code 记录观察——整改目标 code 落地前不硬断）

**观察记录**（不计判据，留日志）：响应耗时、错误体全文、error.code
取值。

**判定矩阵**：
- HTTP 5xx → FAIL（**缺陷复现——内部异常对外，应前置模态校验返回
  400**）
- HTTP 200 → FAIL（未按预期拒绝——视频通路未启用但请求被放行）
- HTTP 400 但错误体无明确错误信息 → FAIL（调用方无法识别不支持的
  输入类型）
- HTTP 400 + 错误信息明确 → PASS

**设计决策记录**：
- **断 400 精确值**（用户指定 2026-11-20）：我方整改承诺为 400 +
  unsupported_content_type；5xx 属缺陷复现、200/其他 4xx 属未按预
  期——首版按 400 硬断，落地后若出现其他 4xx 合法形态再放宽
- **错误信息不硬断 code**：整改目标 unsupported_content_type 未落地
  前仅记录观察（error 外层或 message 非空即满足「可区分」诉求）
- **内置最小 MP4 头**：模态路由按 content 块 type 而非内容字节，最
  小合法头即可触发视频通路判定；避免外网下载依赖与 fixture 新增
- **直发不重试**：观察首响状态码，对齐客户反馈的「首响即 500」事实
- **双 marker KimiK3+KimiK31**：视频通路模态校验为 kimi 系接入层行
  为，两个模型分组均适用（KimiK31 为本用例新增的分组标记）
- **P0**：客户报障接入层校验缺失（500 误导客户端无效重试）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 本用例为缺陷复现用例：整改部署前预期 FAIL（当前渠道返回 500），
  前置模态校验落地后转 PASS
- 视频 URL 为 data:video/mp4;base64 形态（Kimi/OpenAI 兼容惯例的
  base64 提交方式）；公网 URL 形态的视频输入不在本用例范围
- 不进 smoke 集：新用例首跑观察期

## test_kimik3_message_level_tools_agdc2_71 (K50)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_kimik3_message_level_tools_agdc2_71`
- **优先级**：P0（2026-11-20 追加；2026-11-23 按官方文档与开发复测修正挂点口径）
- **marker**：`k_customer_issue` / `KimiK3` / `p0`
- **协议**：chat 单协议（非流式 ×4 + 流式 ×1 + 400 校验 ×1）
- **来源**：工单 AGDC2-71（2026-11-20，kimi-k3 消息级动态工具声明）

**背景**：客户测试 kimi-k3 发现，同一提示词、同一工具定义
（read_probe_code），仅在 `messages[].tools` 声明时返回
`finish_reason="stop"`、无 tool_calls；改为顶层 `tools` 后正常调用。
客户诉求：确认是否支持消息级动态工具声明，支持则提供请求示例。

**官方口径**（Kimi《动态加载工具》文档，2026-11-23 查阅）：**支持
消息级动态工具声明**——在 messages 中插入 `role=system` 的消息并通
过该消息的 `tools` 字段声明（声明格式与顶层 `tools` 完全一致，且与
顶层 tools 并存）；**仅 `kimi-k3.1-pro`、`kimi-k3` 支持**（不支持的
模型报 `tokenization failed`）；携带 `tools` 的 system 消息**不能再
携带 `content` 字段**，否则 400（`cannot be used with content`）；
**官方文档未支持 user 消息挂 tools**。动态工具声明追加在 messages
尾部，与前缀缓存兼容（对应客户的 4096 词缓存测试场景）。

**渠道实测差异**（开发 20261122，Pod 直连）：合法挂点（空 content
的 system/developer 消息）可正常调用；`user.tools` 显式 400
（`'tools' on a message with role 'user' is not allowed`）；非空
content 的 system/developer 声明 400（`requires empty content`）。而
**公网入口**（K50 首跑 20261123）对 user 挂点返回 **200 静默忽略**
（无 tool_calls，模型自白"可用工具列表中不包含这个函数"）——入口
一致性差异：Router 显式拒绝，公网静默剥离工具字段。

**请求构造**：6 组对照（同一提示词、同一工具定义；客户挂点未知——
工单未含完整报文，请求体自拟）：

| 组 | 声明位置 | 形态 | 角色 |
|----|---------|------|------|
| S1 | `messages[尾]` 的 `system` 消息（**不携带 content**）挂 tools | 非流式 | **核心**（官方合法形态） |
| S2 | 顶层 `tools` | 非流式 | **对照组**（先发——对照失败则其余判定不可归因） |
| S3 | 同 S1 | 流式 stream=true | 合法形态流式覆盖 |
| S4 | 同 S1 | 非流式 + 4096 英文词长输入 | 还原客户缓存测试上下文 |
| S5 | `messages[].tools`（user 消息上） | 非流式 | 非官方形态探测 |
| S6 | `messages[尾]` 的 `system` 消息带**非空 content** 挂 tools | 非流式 | 官方 400 校验守护 |

工具定义自拟（按「读取探针代码」语义的最小 schema：`probe_name` 必
填字符串）；提示词自拟短指令；`model` 环境注入；`max_tokens=256` 小
预算；temperature/thinking 等未指定——不注入（test_k 独立性规则）。
S4 长输入为自然英文重复句精确 4096 词（`prompt_tokens` 留观——客户
口径 4096 词 ≈ 4196-4198 token，不硬断）。

**断言**：
1. 断言1（对照前置）：S2 顶层组 200 + `finish_reason="tool_calls"` +
   tool_calls 含 read_probe_code
2. 断言2（核心）：S1 官方合法挂点 200 + `finish_reason="tool_calls"` +
   tool_calls 含 read_probe_code + arguments 合法 JSON——stop/无
   tool_calls 为缺陷复现（官方形态被静默忽略）
3. 断言3：S3 流式合法挂点 200 + SSE tool_calls 增量帧 +
   `finish_reason="tool_calls"`
4. 断言4：S4 长输入合法挂点同 S1 断言
5. 断言5：S5 user 挂点——200 静默忽略（无 tool_calls）为 FAIL（入口
   一致性缺陷：Router 显式 400 而公网静默剥离）；400 且错误信息明确
   为 PASS（与 Router 对齐）；200+tool_calls 为提升支持（PASS 并记录
   观察）
6. 断言6：S6 带非空 content 挂 tools 应 400（官方 `cannot be used
   with content` 校验口径守护）

**观察记录**（不计判据，留日志）：各组 content/finish_reason/usage
全文、耗时；S1 被忽略时 content 是否提及工具（工具定义被当普通文本
处理的旁证）；S4 `usage.prompt_tokens` 实测值；S5 提升支持形态的记
录。

**判定矩阵**：
- S2 对照组非 200 / 无 tool_calls → FAIL（环境/工具定义异常，其余判
  定不可归因）
- S1/S3/S4 官方合法挂点 stop 或无 tool_calls → FAIL（**缺陷复现——
  渠道不支持官方消息级动态工具声明形态**）
- S5 200 且静默忽略（无 tool_calls）→ FAIL（**入口一致性缺陷——公
  网未透传 Router 的显式拒绝，静默剥离工具定义**）；S5 400 但错误信
  息不明确 → FAIL（拒绝但指引不足）；S5 400 信息明确或 200+tool_calls
  → PASS
- S6 非 400 → FAIL（官方校验口径破坏）
- 全部符合 → PASS

**设计决策记录**：
- **挂点口径按官方文档修正**（2026-11-23）：首版误将客户形态假设为
  user 挂点并按「应支持」断言——官方文档确认合法挂点为不携带
  content 的 system 消息（kimi-k3 在支持列表）；客户实际挂点未知（工
  单未含完整报文），故用例改为「合法挂点判可调用 + 非官方挂点判显
  式拒绝」的双口径
- **S5 的 FAIL 条件收窄为「静默忽略」**：200 静默剥离工具字段是客
  户困惑的真正来源（无法区分模型不调用与从未收到）；400 明确拒绝
  （Router 对齐）与 200+tool_calls（网关提升支持）均为可接受行为
- **对照组前置**（S2 先发）：排除工具定义/环境因素，S1 失败才能归
  因为「官方形态不被支持」
- **S4 长输入改挂合法形态**：动态工具声明的官方设计场景就是与前缀
  缓存叠加使用——长输入 + 合法挂点完整还原客户缓存测试上下文；
  `prompt_tokens` 留观不硬断
- **请求体自拟**（test_k 独立性规则）：工单仅含参数形态（工具名与
  声明位置），不含报文/schema；客户挂点未知，S1 采用官方文档示例形
  态（system 无 content 挂 tools 追加尾部）
- **P0**：官方形态支持性核验 + 入口静默缺陷复现（客户报障）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 本用例为能力确认/缺陷复现双语义用例：S1 官方形态被支持则 PASS
  （用例报告即客户「请求示例」），被静默忽略则 FAIL（缺陷证据：
  S1 stop + S2 tool_calls 对照）；S5 单独判定入口一致性
- `messages[].tools` 为 Kimi 系扩展字段，OpenAI 标准无此字段；官方挂
  点约束（system 角色 + 不携带 content）以《动态加载工具》文档为准
- 渠道 Router 已验证 developer 角色空 content 挂 tools 亦可调用——
  本用例 S1 采用官方文档的 system 形态，developer 变体未覆盖（如需
  补充可后续追加）
- 不进 smoke 集：新用例首跑观察期

## test_pdf_base64_text_mixed_content_support_agdc2_76 (K51)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_pdf_base64_text_mixed_content_support_agdc2_76`
- **优先级**：P0（2026-11-20 追加）
- **marker**：`k_customer_issue` / `GLM53` / `p0`（GLM-5.3 模型域归组——用户指定 2026-11-30）
- **协议**：chat 单协议（非流式）
- **来源**：工单 AGDC2-76（2026-11-20，PDF base64 与文本混合 content 返回 400）

**背景**：客户请求的 user 消息 content 为混合数组——同时携带 text 块
（「这份文档讲了什么？请用一句话回答。」）与 file 块（`file_data:
data:application/pdf;base64,...` PDF base64 Data URL）。渠道返回 400
（`invalid_request_error` / `decode_worker_failed_to_start`）：服务端
schema 校验把该消息**错配到 generic 分支**——该分支的 role 枚举不含
'user'（仅 system/assistant/tool/function/developer/latest_reminder）、
content 必须为字符串，于是批量校验错误（29 validation errors）。即：
接口对「text + file 混合 content」没有匹配的 schema 分支，当前不支持。
客户预期：应支持 PDF base64 与文本混合输入（模型读取 PDF 并作答）。

**请求构造**：单发非流式（反馈未含 stream——不注入），请求体自拟
（反馈仅含参数形态与错误回执）：messages=[{"role": "user", "content":
[{"type": "text", "text": "这份文档讲了什么？请用一句话回答。"},
{"type": "file", "file": {"file_data": "data:application/pdf;base64,
<内置最小合法 PDF>"}}]}]；model 环境注入；max_tokens 等未指定——不注入
（test_k 独立性规则）。PDF 为内置程序构造的最小合法文件（%PDF-1.4
头 + Catalog/Pages/Page/Contents/Font 五对象 + xref 表 + trailer，约
700 字节）——结构完整合法，模态/文件解析按 file_data 的 data URL
MIME 与 PDF 结构路由，避免外网依赖与 fixture 新增。

**断言**：
1. 断言1（核心）：HTTP 200——混合 content 应被接受并正常应答
2. 断言2：choices 非空 + content 非空字符串（模型对文档问题给出应答）

**观察记录**（不计判据，留日志）：400 时错误体全文与 validation
errors 细节、错误码、耗时。

**判定矩阵**：
- HTTP 400（schema 校验失败/validation errors）→ FAIL（**缺陷复现——
  接口不支持 text+file 混合输入**）
- 其他非 200 → FAIL（请求/服务层异常）
- HTTP 200 但 choices 空 / content 空 → FAIL（接受但未正常应答）
- HTTP 200 + content 非空 → PASS

**设计决策记录**：
- **支持预期断言**（客户预期「应该支持」）：200+正文应答为 PASS；
  400 校验错误为缺陷复现——与 K49（应 400 拒绝）语义相反，本用例
  是「应支持」的功能缺陷复现
- **断 200 + content 非空**（不断答内容正确性）：PDF 理解质量属模
  型能力评估（C 类范畴），本用例只验证接口 schema 层接受混合输入
  并给出应答
- **内置最小合法 PDF**：含 xref 表的完整结构，任何严格 PDF 解析器
  均可解析；程序构造避免外网依赖与新增数据文件
- **GLM53 分组标记**（用户指定 2026-11-30）：PDF file 块混合输入
  校验按 GLM-5.3 模型域归组（原「无模型分组标记」口径调整）；
  model 环境注入
- **P0**：客户报障接口不支持（400 阻断调用）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 本用例为「应支持」缺陷复现：接口支持前预期 FAIL（当前渠道 400），
  支持后转 PASS
- `file` 块（`file_data` Data URL）为 OpenAI file 输入形态；公网 URL
  形态与 files API（file_id 引用）形态不在本用例范围
- 不进 smoke 集：新用例首跑观察期

## test_image_url_empty_value_agdc2_77 (K52)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_image_url_empty_value_agdc2_77`
- **优先级**：P0（2026-11-23 追加）
- **marker**：`k_customer_issue` / `KimiK3` / `p0`（KimiK3 分组标记——image_url 空值校验按 kimi 模型域归组，用户指定 2026-11-23）
- **协议**：chat 单协议（非流式）
- **来源**：工单 AGDC2-77（2026-11-23，image_url 空值返回 500）

**背景**（补充实测 2026-11-30）：客户请求的 user 消息 content 数组
携带 `image_url` 块。补充实测定位缺陷形态：`{"type":"image_url","
image_url":{}}`（**url 字段缺失**）挂 **32 秒后返回 502**
`upstream_error`（错误体 `{"code":"upstream_error","message":"服务
处理失败，请使用请求编号联系平台管理员。"}`，带 request_id）；同族
「缺整个对象」`{"type":"image_url"}` **0.6 秒即 400** invalid_
request。结论：校验只看 `image_url` 键是否存在、不看对象内的
`url` 字段——空对象被原样透传上游，32 秒后以 5xx 返回。客户期望
：image_url 对象存在但 url 缺失/为空，与 image_url 对象整体缺失
属同一类请求参数错误，都应在网关侧立即回 400 invalid_request_
error（与「缺整个对象」走同一分支）；官方对「空 url」回 400
Invalid request: unsupported image url:（空值即拒）。整改建议：入
参归一化层加字段级校验——image_url 存在时 `image_url.url` 必须为
非空字符串（或 data: URL），否则立即 400；禁止把空 url 透传上游。
同构造的 `video_url`/`input_audio` 分支建议一并核对——**本单未采
样，按 test_k 独立性规则不纳入**。

**请求构造**（用户确认 2026-11-30，3 发非流式软收集；反馈未含
stream/max_tokens——不注入）：
- **S1 对照锚点**：`{"type":"image_url"}` 缺整个对象——当前已
  0.6s 400 invalid_request（正确分支参照；取其错误类型为同族基准）
- **S2 现有形态**：`image_url={"url": ""}` 空字符串
- **S3 实测 502 形态**：`image_url={}` url 字段缺失
每发请求体：user 消息 content 数组=[text 块 "请描述这张图片的内
容。" + image_url 块（三形态之一）]；model 环境注入。

**断言**（每发三断言；软收集末尾汇总断言——任一断言失败即用例
FAIL）：
1. 断言1（核心）：HTTP 400——image_url 缺 url/空 url 应前置 4xx
   拒绝；5xx 为缺陷复现（透传上游内部异常对外——实测 32s 502
   upstream_error），200/其他为未按预期拒绝
2. 断言2：400 错误体可解析 JSON 且含明确错误信息（error 外层或
   message 非空）
3. 断言3（同分支）：错误类型与 S1 对照参照一致（invalid_request
   同族——S1 当前已正确，取其 error.type/code 为基准）且非
   upstream_error；S1 参照缺失时降级为「类型非空且非
   upstream_error」

**观察记录**（不计判据，留日志）：响应耗时（透传约 32s vs 网关直
拒约 0.6s——量级差异留证）、错误体全文、error.code 取值。

**判定矩阵**：
- HTTP 5xx → FAIL（**缺陷复现——透传上游内部异常对外，应前置参
  数校验返回 400**）
- HTTP 200 → FAIL（未按预期拒绝——缺 url 被放行）
- HTTP 400 但错误体无明确错误信息 → FAIL（调用方无法识别）
- HTTP 400 但错误类型 != S1 参照 / 为 upstream_error → FAIL（非同
  分支——应 invalid_request 同族）
- 三发 400 + 错误信息明确 + 错误类型同族 → PASS（整改部署后预期）

**设计决策记录**：
- **断 400 精确值**（客户预期「传 400 比较合适」）：5xx 属缺陷复
  现、200/其他 4xx 属未按预期——首版按 400 硬断，落地后若出现其
  他 4xx 合法形态再放宽
- **三发+对照锚点**（用户确认 2026-11-30）：补充实测显示 502 形
  态为 url 字段缺失（空对象）而非仅空字符串——S2 空字符串+S3 空
  对象两形态并测；S1 缺整个对象（当前已正确）作同分支错误类型锚
  点（动态参照——不硬编码 invalid_request 具体拼写）
- **错误类型同族断言**：客户明确「与缺整个对象走同一分支」——
  S2/S3 错误类型须与 S1 参照一致且非 upstream_error（5xx 族）
- **video_url/input_audio 不纳入**：客户明示本单未采样——test_k
  独立性规则（未提供参数与预期不注入；如需覆盖另立工单）
- **KimiK3 分组标记**（用户指定 2026-11-23）：image_url 校验按
  kimi 模型域归组（K 套件按模型分组标记口径）
- **P0**：客户报障接入层校验缺失（5xx 误导客户端无效重试）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 本用例为缺陷复现用例：整改部署前 S2/S3 预期 FAIL（缺 url/空
  url 透传上游 5xx），S1 对照锚点当前即通过；字段级校验落地后三
  发全过转 PASS
- 缺陷形态下单发耗时约 32s（透传上游超时返回）——3 发总时长上
  限约 70s+，超时沿用全局
- 与 K49（视频通路 500）属同类缺陷族：「未前置校验 → 内部异常 →
  5xx 外泄」；本用例聚焦 image_url 缺 url/空 url 两形态
- 不进 smoke 集：新用例首跑观察期

## test_kimik31_max_completion_tokens_over_limit_agdc2_78 (K53)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_kimik31_max_completion_tokens_over_limit_agdc2_78`
- **优先级**：P0（2026-11-23 追加）
- **marker**：`k_customer_issue` / `KimiK31` / `p0`（用户指定：测试模型 kimi-k3.1）
- **协议**：chat 单协议（非流式 ×2）
- **来源**：工单 AGDC2-78（2026-11-23，max_completion_tokens 超上限返回 500）

**背景**：客户以 kimi-k3.1 发起 `max_completion_tokens` 超上限的请
求，渠道返回 HTTP 500「An internal server error occurred.」。kimi-
k3.1 上下文窗口为 1M（1048576 tokens），输出预算上限即窗口本身—
—`max_completion_tokens` 超上限、或输入 token 与输出预算之和超过
窗口，均属「输入+输出预算超过模型上下文上限」的参数错误，应前置
返回 HTTP 400 明确错误（调用方可区分参数问题与服务故障），而不是
500 内部异常。

**请求构造**：三组值（用户确认 2026-11-23 调整；请求体自拟——反
馈仅含参数形态；短 user 消息「你好」；model 环境注入；
temperature 等未指定——不注入；**S1/S2 覆盖非流式与流式**（共 4
请求），**S3 仅非流式**（共 1 请求，合计 5 请求）：

| 组 | max_completion_tokens | 语义 |
|----|----------------------|------|
| S1（核心） | 1048576 | 上限边界值（用户确认将原 1048577 调整为 1048576）；非空输入下输入+输出预算 > 1M 窗口 → 应 400 |
| S2 | 1048575 | 边界值（用户确认同样需要响应 400）；非空输入下输入+输出预算同样 > 1M 窗口 → 应 400 |
| S3 | 1048577 | 超上限值（用户确认追加，仅非流式）；参数超上限 → 应 400（断言与 S1 相同） |

**断言**（两组同口径，流式 400 为普通 JSON 错误体非 SSE）：
1. 断言1（核心）：HTTP 400——输入+输出预算超窗口应前置 4xx 拒绝
2. 断言2：400 错误体可解析 JSON 且含明确错误信息（error 外层或
   message 非空）

**观察记录**（不计判据，留日志）：响应耗时、错误体全文、error.code
取值；放行时 `usage.completion_tokens`（官方自动调低后的实际预算）。

**判定矩阵**：
- HTTP 5xx → FAIL（**缺陷复现——内部异常对外，应前置参数校验返回
  400**）
- HTTP 200 → FAIL（**官方自动调低口径差异**——Kimi 文档「输入+预
  算超窗口时自动调低生成上限并继续处理」；客户预期为 400——此行为
  与官方一致，属口径差异供复核而非缺陷）
- HTTP 400 但错误体无明确错误信息 → FAIL（调用方无法识别预算超上限）
- HTTP 400 + 错误信息明确 → PASS

**设计决策记录**：
- **边界值调整（用户确认 2026-11-23）**：S1 由 1048577 调整为
  1048576（上限边界值——非空输入下输入+输出预算即超窗口，语义更
  精准）；新增 1048575 同口径（用户确认同样需要响应 400——非空输
  入下输入+预算同样超 1M 窗口）；追加 1048577 仅非流式（超上限值，
  断言与 S1 相同）
- **流式与非流式双覆盖（用户确认）**：超窗口拒绝与传输形态无关，
  流式 400 错误体为普通 JSON（非 SSE）；1048577 按用户指定仅非流式
- **两组同断 400（客户预期口径优先）**：客户明确「输入+输出预算超
  过模型上下文上限的请求应返回 400 而不是 500」——test_k 独立性规
  则以用户对当前用例的明确需求为判定口径；200 自动调低与官方文档
  行为一致，失败消息中明确标注为「口径差异供复核」而非缺陷复现
- **KimiK31**（用户指定）：测试模型 kimi-k3.1，K 套件按模型分组标
  记（继 K49 后第二个 KimiK31 用例）
- **P0**：客户报障接入层校验缺失（500 误导客户端无效重试）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 本用例为缺陷复现用例：整改部署前预期 FAIL（当前渠道 500），前
  置参数校验落地后转 PASS；若部署按官方自动调低放行 200，FAIL 语
  义为「口径差异」请人工复核（非缺陷）
- `max_completion_tokens` 为 Kimi 现行参数名（`max_tokens` 已弃
  用）；本用例按反馈形态使用 `max_completion_tokens`，不覆盖旧名
- 与 K49/K52 同属「未前置校验 → 内部异常 → 500 外泄」缺陷族
- 不进 smoke 集：新用例首跑观察期

### test_cache_cold_write_ttl5m_header_agdc2_68 (K54)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_cache_cold_write_ttl5m_header_agdc2_68`
- **优先级**：P0（用户确认 2026-11-30）
- **marker**：`k_customer_issue` / `KimiK3` / `p0`
- **协议**：Chat /v1/chat/completions + Anthropic /anthropic/v1/messages 双协议（用户确认双协议都测）
- **工单号**：AGDC2-68（拼接于方法名——用户指定「为快速验证在用例名称里拼接工单号」；Python 标识符禁用连字符，AGDC2-68 → `agdc2_68`）

**背景**（工单 AGDC2-68，状态修复中）：客户执行「5m 长文本冷写入」用例时接口返回 HTTP 200，但响应头缺失 `Msh-Usage-Cache-Write-Tokens-5m`，用例判定「写入检查失败，已跳过回读」；连续执行两次结果完全一致（非偶发）。开发方案：SGLang 推理侧 usage 返回 `cache_write_tokens`/`cache_write_ttl_s`（流式非流式均返回，PD 分离部署由 decode 侧带回 prefill 结果——实际写入量仅引擎可知：缓存按 64 token 一页存，最后不满一页不缓存，"prompt−命中" 估算过不了「回读命中必须等于写入量」）；nexus 新增 `Msh-Usage-Cache-Write-Tokens-5m/1h` 响应头（Chat/Messages 两端点；流式响应头在第一数据块前发出）。

**客户用例设计意图**（判据来源——test_k 独立性规则）：
- 仅测试 5m 长文本冷写入；正文开头随机生成 10 个大写字母
- 写入要求 HTTP 200 且响应头 `Msh-Usage-Cache-Write-Tokens-5m` 必须存在并为正整数
- 响应体 `usage.cache_creation.ephemeral_5m_input_tokens` 为可选字段，存在时须为正整数
- 不请求、不校验 1h
- 写入校验通过后，从响应结束起等待 10 秒，用相同端点、鉴权和请求体回读一次
- 响应头为写入量基准；响应体有写入计量时须与响应头一致；回读命中 Token 须等于写入量；写入失败时不回读
- 验证短时可读性，不验证完整 TTL 存活时长

**请求构造**（用户确认 2026-11-30，四组：双协议×非流式/流式）：
- 长文本：随机 10 大写字母前缀（**每组独立生成**——防历史运行遗留缓存与跨组互命中，uuid 字节派生）+ 约 27k 字符中文填充（≈15.9k tokens——按中文保守 1.7 字符/token 折算，对齐开发实测 probe prompt≈15710 规模，远超 1024 最小可缓存长度）
- 5m 指定：`cache_control={"type":"ephemeral","ttl":"5m"}` 挂长文本块——Anthropic 挂 `system` 块数组、Chat 挂 `messages[0]`（system 角色）content 块数组（用户确认双协议同构挂载）；user 消息为短句 "请回复：收到。"（判据不依赖输出）
- 响应体字段按 2026-11-30 复测实测形态（初版镜像 Messages 同名字段实测不存在，用户确认 2026-11-30 调整）：Chat 取 OpenAI 原生字段——写入计量 `usage.prompt_tokens_details.cache_write_tokens`、回读命中 `usage.prompt_tokens_details.cached_tokens`；Anthropic 保持 `usage.cache_creation.ephemeral_5m_input_tokens` / `usage.cache_read_input_tokens`
- `max_tokens=512`（自拟——判据不依赖输出内容，沿用 K3 口径）；流式 Chat 附 `stream_options.include_usage=true`（协议必需——流式读取 usage 的唯一通道，非行为参数）；Anthropic 流式 usage 取 message_start/message_delta 合并（K3 先例）
- 模型名环境注入（kimi-k3——开发方案实证于 kimi-k3 SGLang usage 返回）；超时沿用全局（15.9k prefill 远小于 K3 的 11 万 tokens，无需加护）

**断言**（每组四断言；四组软收集——任一组失败不中止后续组，末尾汇总断言，任一断言失败即用例 FAIL）：
1. 写入 HTTP 200
2. **核心**：响应头 `Msh-Usage-Cache-Write-Tokens-5m` 存在且为正整数——缺失或非正整数=写入检查失败，跳过该组回读（客户判定口径「写入检查失败，已跳过回读」——当前缺陷形态即此）
3. 可选：响应体写入计量字段（chat=`usage.prompt_tokens_details.cache_write_tokens`、anthropic=`usage.cache_creation.ephemeral_5m_input_tokens`）存在时须为正整数且与响应头一致；不存在仅观察不判
4. 回读 HTTP 200 且 **命中−写入侧前置命中** == 写入量（响应头基准；命中字段 chat=`usage.prompt_tokens_details.cached_tokens`、anthropic=`usage.cache_read_input_tokens`；前置命中=写入响应同名字段值——开发实测语义：回读命中含前置公共前缀命中，15680−64=15616）

**判定矩阵**：
- 写入 HTTP 非 200 → FAIL（请求层异常）
- 响应头缺失/非正整数 → FAIL（**缺陷复现——当前形态**，跳过该组回读）
- 响应体写入计量存在但非正整数或与响应头不一致 → FAIL
- 回读 HTTP 非 200 / 命中字段缺失 / 命中−前置命中 != 写入量 → FAIL
- 四组全部通过 → PASS（修复部署后预期）

**设计决策记录**：
- **双协议双模式四组**（用户确认 2026-11-30）：Chat+Anthropic × 非流式/流式——开发方案两端点都加头，流式响应头在第一数据块前发出（可直接校验）
- **每组独立随机前缀**：防历史运行遗留缓存与跨组互命中——各组写入均保证冷写入语义
- **长文本规模对齐 probe**：27k 字符 ≈15.9k tokens（开发实测 prompt≈15710）——缓存写入为规模相关路径，过短可能不触发（K3 先例）
- **字段按复测实测形态**（2026-11-30 复测修正，用户确认）：初版按用户确认采用镜像 Messages 同名字段，实测 Chat 为 OpenAI 原生字段（`prompt_tokens_details.cache_write_tokens`/`cached_tokens`）——按实测调整；命中口径=回读命中−写入侧前置命中==写入量（各组前置命中 64=模板/系统公共前缀；开发实测同语义：15680−64=15616）
- **include_usage 仅流式 Chat 附加**：协议必需（无之则流式无 usage 可读），非模型行为参数
- **软收集四组**：一次运行产出全部 4 组证据（K46 先例）；写入失败跳过回读为客户判定口径
- **不校验 1h / 不验证完整 TTL**：客户规格限定——仅 5m 短时可读性
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 本用例为缺陷复现用例：修复部署前预期 FAIL（响应头缺失——写入检查失败跳过回读），nexus/SGLang 修复部署后转 PASS
- 回读间隔 10 秒×4 组+8 请求：总时长约 1-2 分钟，超时沿用全局
- 响应头名大小写不敏感（requests CaseInsensitiveDict）
- 与 K3（cache_control 不落实）/K22（messages 缓存命中率）同属缓存链路但缺陷层不同：本案为网关响应头/计量下发层
- 不进 smoke 集：新用例首跑观察期

### test_messages_unsupported_block_reject_agdc2_80 (K55)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_messages_unsupported_block_reject_agdc2_80`
- **优先级**：P0（工单 D1 项定级 P0——静默改变语义：请求成功、内容却未进模型）
- **marker**：`k_customer_issue` / `KimiK3` / `p0`
- **协议**：Chat /v1/chat/completions + Anthropic /anthropic/v1/messages 双协议（主判据在 Messages 腿，chat 腿为对照）
- **工单号**：AGDC2-80（拼接于方法名——D1 场景）

**背景**（工单 AGDC2-80 · 百度智能云「纯文本 k3 整改交接单」D1 项，2026-11-20 采集）：`/v1/messages` 块归一化层「应拒未拒（静默丢块）」——视频/音频/文档/视频 URL 四类不支持附件块共 5 发全部返回 200、全部剥离、正文全部自述「没有收到」（视频 b64 1.3MB 请求体 input_tokens=90、音频 b64=94、视频 URL=90、PDF 文档=93、双段真值视频=110 真值命中 0/2），input_tokens 与纯文本同量级（87-92）——附件 0 token 进入上下文。三层判据（本单报文可复算）：① 不支持的块必须拒绝不能静默丢——应回 `400 invalid_request_error`；② 同站点 `/v1/chat/completions` 对同样四类载荷四发一律 400（0.2-2.3 秒）；③ Messages 腿对图片类非法形态也能正确 400（适配层确有校验分支，只是对未知块类型走了丢弃）。整改建议：① 能落地的块（text、image.base64）正常转发且 input_tokens 随附件体积增长（带附件与不带附件不得相同——验收断言）；② 不支持或字段不全的块立即 400 与 chat 腿同款状态码与错误结构；③ 删掉「剥离后按纯文本继续推理」分支。真值件与普通视频 b64 同型合并为一发（真值语义注明：剥离则真值命中 0/2）。

**请求构造**（用户确认 2026-11-30，12 发非流式软收集；报文结构照客户原文，base64 载荷自拟最小合法素材——块类型语义不依赖素材内容；图片 PIL 合成带文字图——aiyi 套件先例）：
- **G0** Messages 纯文本基线（同题去附件——"图中的英文文字是什么?简答。" 单 text 块）：捕获 input_tokens 基线
- **G1** Messages 图片 base64（能落地的块对照）：image.b64 + 同题 text
- **G2** Messages 图片 URL（图片类非法形态对照）：image.url（picsum 原样）+ text
- **S1-S4+S1b** Messages 主判据：视频 b64（video/base64 mp4）/真值件视频 b64（S1b——文档 023.json 原文真值问题 text，素材自拟最小 mp4，真值语义不可复算仅类型判据）/音频 b64（audio/base64 wav）/视频 URL（video/url 原样）/PDF 文档 b64（document/base64 pdf）
- **C1-C4** chat 腿对照（当前已正确）：video_url data URL、file pdf、input_audio、video_url http（均照客户原文形态）
`max_tokens=1024`（客户报文原值）；model 环境注入；stream 未含不注入；text 文案与 URL 照客户原文。

**断言**（软收集末尾汇总断言——任一断言失败即用例 FAIL）：
1. 主判据 S1-S4：HTTP 400 + 错误体可解析含错误信息 + 错误类型 invalid_request 族（与 chat 腿同款状态码与错误结构——整改②）；200=缺陷复现（静默剥离——记录正文自述未收到+input_tokens 与基线同量级证据）
2. 对照 G1：HTTP 200 + content 非空 + input_tokens > 基线（整改①验收断言）
3. 对照 G2（**观察发——降级不判**，用户确认 2026-11-30）：发送留证不计失败——beidiaoniu 校验层 400 invalid_request 为文档形态；token-bj11 走下载路径（picsum 不可达超时 500/可达 200 处理），行为差异记录
4. 对照 C1-C4：HTTP 400 + 错误体可解析含错误信息（chat 腿错误结构留观察——本网关实测 Bad Request/decode_bad_request，与采集环境 invalid_request 族不同；invalid_request 族校验仅 Messages 主判据，2026-11-30 复测口径放宽，用户确认）
4. 基线 G0：HTTP 200 且 input_tokens 可捕获（否则 G1 增长断言无参照记失败）

**判定矩阵**：
- S1-S4 HTTP 200 → FAIL（**缺陷复现——静默剥离**，自述未收到+tokens 同量级留证）
- S1-S4 HTTP 400 但错误体无信息/错误类型非 invalid_request 族 → FAIL
- S1-S4 其他状态码 → FAIL（未按预期）
- G1 非 200 / 正文空 / input_tokens ≤ 基线 → FAIL
- G2（观察发降级，用户确认 2026-11-30）：任意结果不判 FAIL——beidiaoniu 文档 400 为参照形态；token-bj11 下载路径差异（500 超时/200 处理）留证
- C1-C4 非 400 / 错误体不可解析 → FAIL（对照回归；chat 错误结构留观察——invalid_request 族校验仅 Messages 主判据，2026-11-30 复测口径放宽，用户确认）
- 全部通过 → PASS（整改部署后预期）

**设计决策记录**：
- **12 发全量**（用户确认 2026-11-30）：三层判据（主 5 发含真值件+chat 对照 4 发+图片对照 3 发含基线）全覆盖——对照发既是「同站点另一腿就是这么做的」锚点，也是回归守护
- **自拟最小合法素材**（用户确认）：块类型语义不依赖素材内容（判据是该类块应 400）——mp4 ftyp/free 盒、wav 44 字节头、最小 pdf 结构；图片 PIL 合成（aiyi 先例）
- **真值件单列 S1b**（用户指示 2026-11-30 按文档请求示例采用）：文档 023.json 原文真值问题 text 保留——素材自拟最小 mp4，真值语义（4173/8296）不可复算，仅作类型判据（与同型 S1 同断言）
- **input_tokens 增长断言**（整改①验收点）：同题带附件与不带附件 input_tokens 不得相同——G0 基线先行捕获
- **chat 对照口径放宽**（用户确认 2026-11-30 复测）：C1-C4 断言为 400+错误体可解析——invalid_request 族校验仅 Messages 主判据（期望①明文 400 invalid_request_error）；本网关 chat 腿错误结构为 Bad Request/decode_bad_request/prefill_bad_request（与采集环境 invalid_request 族不同，非回归），留观察记录
- **G2 降级为观察发**（用户确认 2026-11-30）：G2 不判 FAIL 仅留证——beidiaoniu 校验层 400 invalid_request 为文档形态；token-bj11 走下载路径（picsum 不可达超时 500/可达 200 处理）属环境行为差异；图片/视频 URL 保持 HTML 请求体原文，端点经 BASE_URL 环境注入（框架既有行为）
- **400 预期不走 _post_with_retry**：避免重试语义干扰（K52 先例）
- **P0**：静默改变语义——请求成功、内容却未进模型，客户拿到答非所问的结果且无任何信号（工单定级）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 本用例为缺陷复现用例：整改部署前 S1-S4 预期 FAIL（Messages 腿 200 静默剥离），G1/G2/C1-C4 对照当前即通过；整改落地后 11 发全过转 PASS
- 与 K3（cache_control 不落实）/K22（messages 缓存命中率）同属 Messages 协议链路但缺陷层不同：本案为块归一化层静默丢块
- 视频/音频/PDF 为自拟最小素材——块类型判据与素材内容无关；若客户要求原素材回归，以 evidence 包原文替换 data 字段即可
- 不进 smoke 集：新用例首跑观察期

### test_messages_thinking_block_returned_agdc2_80 (K56)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_messages_thinking_block_returned_agdc2_80`
- **优先级**：P1（工单 D2 项定级 P1——该给未给，客户可从字段缺失察觉）
- **marker**：`k_customer_issue` / `KimiK3` / `p1`
- **协议**：Anthropic /anthropic/v1/messages 单协议
- **工单号**：AGDC2-80（拼接于方法名——D2 场景）

**背景**（工单 D2 项）：`/v1/messages` 响应渲染层「该给未给（思考块缺失）」——非流式响应丢掉思考块：20 例采样仅 1 例带 thinking（流式），其余 19 例 `content=[text]`；usage 只有 6 键、无 `output_tokens_details.thinking_tokens`。关键对照（同一模型）：流式同题 `content=[thinking, text]`（完整推理，output_tokens=387）——模型确实在思考；非流式同题 `content=[text]`（output_tokens=303，思考块被丢弃；官方同题 546 含思考 475）。期望：流式与非流式同构——思考内容以 `{"type":"thinking","thinking":…}` 块出现在 content 数组，并在 `usage.output_tokens_details.thinking_tokens` 给出思考 token 数。整改建议：非流式渲染层补齐 thinking 块（与流式同源）并补 thinking_tokens；拿不到则先流式聚合再回填，不得静默省略——至少标注未回传。

**请求构造**（用户确认 2026-11-30，3 发软收集；客户原报文形态）：
- **S1** 非流式：递归题 "用一句话解释什么是递归。"（max_tokens=1024——客户原题）
- **S2** 非流式：say hi（max_tokens=256——客户原题；寒暄官方同例 [text, thinking]）
- **S3** 流式对照：太阳系题 "用一句话介绍太阳系。"（max_tokens=512，stream=true——采集件等价 curl 未录 stream 参数，按流式语义补注；当前已正确——模型在思考的锚点）
model 环境注入；其余参数未含不注入。

**断言**（软收集末尾汇总断言——任一断言失败即用例 FAIL）：
1. 断言1：HTTP 200
2. 断言2（核心，S1/S2）：content 数组含 `type=="thinking"` 块（当前缺失——渲染层丢块=缺陷复现）
3. 断言3（核心，S1/S2）：`usage.output_tokens_details.thinking_tokens` 存在且为正整数（当前缺失）
4. 对照 S3：HTTP 200 + 聚合 content 含 thinking 块（当前已正确——缺失则流式通路回归）

**判定矩阵**：
- HTTP 非 200 → FAIL（请求层异常）
- S1/S2 content 无 thinking 块 → FAIL（**缺陷复现——非流式丢思考块**）
- S1/S2 无 thinking_tokens 正整数 → FAIL（缺陷复现——无思考计量）
- S3 聚合 content 无 thinking 块 → FAIL（流式通路回归）
- 全部通过 → PASS（整改部署后预期）

**设计决策记录**：
- **3 发原题原值**（用户确认 2026-11-30）：递归/say hi/太阳系三题与 max_tokens 均照客户报文——S1/S2 为主判据（当前缺陷形态），S3 为「模型在思考」的对照锚点
- **流式 stream=true 自拟补注**：采集件等价 curl 未录 stream 参数，按用例名「stream」语义补注——协议必需参数非行为参数
- **双核心断言独立**：thinking 块与 thinking_tokens 分别软收集——两者是期望的两个独立要素（同构响应+计量提示）
- **P1**：该给未给，但客户可从字段缺失察觉（工单定级）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 本用例为缺陷复现用例：整改部署前 S1/S2 预期 FAIL（content=[text] 且无 thinking_tokens），S3 对照当前即通过；渲染层补齐后三发全过转 PASS
- 与 K47（chat 思考开关）同属思考链路但协议与缺陷层不同：本案为 Messages 非流式渲染层丢块
- 流式 usage 是否带 thinking_tokens 不作判据（工单仅要求非流式补齐）
- 不进 smoke 集：新用例首跑观察期

### test_messages_thinking_token_reported_agdc2_88 (K57)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_messages_thinking_token_reported_agdc2_88`
- **优先级**：P0（用户确认 2026-11-30）
- **marker**：`k_customer_issue` / `KimiK31` / `p0`
- **协议**：Anthropic /anthropic/v1/messages 单协议
- **工单号**：AGDC2-88（拼接于方法名——失败项 1）

**背景**（工单 AGDC2-88 · 共济科技，2026-11-24 复测）：Messages 协议非流式请求思考实际发生（响应含 thinking 块），但 usage 中没有任何思考 Token 统计字段（缺 `output_tokens_details.thinking_tokens` 或等价字段）。判定标准：未明确关闭思考时，usage 中思考 Token 必须 > 0；**字段缺失也判不通过**。对照：该上游 Responses 协议正常上报 `output_tokens_details.reasoning_tokens`。影响用例：protocol_messages_compat、Kimi · Messages 工具调用闭环（部分子项）、Messages 思考开关兼容、Messages 思考强度兼容、Kimi · Messages 思考参数官号严格对齐。

**开发约定**（流式思考 token 明细，nexus 已通/router 未通）：① 非流式在最终 JSON 的 `usage.completion_tokens_details.reasoning_tokens` 返回累计思考 token 数；② 流式 include_usage 时 [DONE] 前最终 usage 帧返回同样累计计数——不能仅中间帧有值、最终帧丢失；③ reasoning_tokens 是 completion_tokens 的子集（0 ≤ reasoning ≤ completion，不重复计费）；④ 已确认没有思考 token 时返回整数 0；无法计量时省略字段，不能用默认 0 冒充已测量，也不能按思考文本长度估算。Messages 腿按 Anthropic 字段 `output_tokens_details.thinking_tokens` 落地验证（字段名差异：chat 腿 reasoning_tokens 约定原文）。

**请求构造**（用户确认 2026-11-30，四场景软收集；S1 工单原样，S2-S4 按约定 4 形态+流式最终帧扩展；2026-12-14 按当前设计移除指定工具+思考同开场景——客户原始文档无此要求）：
- **S1 工单原样非流式**：`{"model": 环境, "max_tokens": 2048, "messages": [{"role": "user", "content": "只回复：协议兼容测试通过"}]}`——缺陷复现点
- **S2 关闭思考**：S1+`thinking={"type": "disabled"}`——约定 4：已确认没有思考 token 时返回整数 0
- **S3 输出长度截断**：S1 但 max_tokens=256——约定 3：截断形态下子集关系仍须成立
- **S4 流式正常思考**：S1+stream=true——约定 2 同构：最终 usage 帧须含 thinking_tokens > 0
model 环境注入；seed/temperature 未指定不注入。

**断言**（软收集末尾汇总断言——任一断言失败即用例 FAIL）：
1. 断言1：HTTP 200
2. 断言2（核心）：`usage.output_tokens_details.thinking_tokens` 存在且为整数（缺失=缺陷复现——判定标准「缺失也判不通过」）
3. 断言3（语义）：S1/S4 thinking_tokens > 0；S2 thinking_tokens == 0 且 content 无 thinking 块；S3 0 ≤ thinking_tokens ≤ output_tokens（子集关系——约定 3，任意 finish 形态）

**判定矩阵**：
- HTTP 非 200 → FAIL（请求层异常）
- S1 无 thinking 块 → FAIL（前提异常——思考未发生无法判定计数缺陷面）
- thinking_tokens 字段缺失 → FAIL（**缺陷复现——判定标准「缺失也判不通过」**）
- S1/S4 thinking_tokens ≤ 0 → FAIL；S2 thinking_tokens != 0 → FAIL；S2 content 含 thinking 块 → FAIL
- S3 thinking_tokens < 0 或 > output_tokens → FAIL（违反子集关系——约定 3）
- 全部通过 → PASS（修复部署后预期）

**设计决策记录**：
- **四场景口径**（2026-12-14 调整）：S1 工单原样精确复现失败项 1；S2-S4 按开发约定 4 形态（关闭/截断/流式最终帧）扩展——移除指定工具+思考同开场景（客户原始文档无此要求，且当前设计明确二者不可同开）
- **Messages 字段口径**：按 Anthropic 字段 `output_tokens_details.thinking_tokens` 落地（约定字段名 reasoning_tokens 为 chat 腿形态——方向一致字段分协议）
- **关闭思考判 0 存在**：约定 4「已确认没有思考 token 时返回整数 0」——S2 断言字段存在且 == 0（省略字段=冒充未测量，判 FAIL）
- **截断不强制发生**：S3 断言子集关系（0 ≤ tt ≤ output_tokens）而非 finish 形态——截断是否发生不影响子集必须成立
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 2026-12-14 复测：S1-S3 与流式场景均通过；本用例保留计数回归判据——thinking_tokens 缺失仍按缺陷判 FAIL
- S4 流式校验最终 usage 帧（anthropic 协议 usage 于 message_start/message_delta 下发——最终帧 message_delta 必须含 thinking_tokens，「不能仅中间帧有值」）
- 与 K56（Messages 非流式丢 thinking 块）同协议不同缺陷面：K56 判块存在性，本案判块存在时的计数上报
- 不进 smoke 集：新用例首跑观察期

### test_responses_stream_cache_write_header_agdc2_88 (K58)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_stream_cache_write_header_agdc2_88`
- **优先级**：P0（用户确认 2026-11-30）
- **marker**：`k_customer_issue` / `KimiK31` / `p0`
- **协议**：chat（/v1/responses）单协议
- **工单号**：AGDC2-88（拼接于方法名——失败项 2）

**背景**（工单 AGDC2-88 · 共济科技，2026-11-24 复测）：/v1/responses 流式请求 TTL 写入实际成功（流末 `response.completed` 事件 `usage.input_tokens_details.cache_write_tokens=6720` 且有 `ttl_5m_tokens` 明细），但测试标准要求从**响应头**读取 `Msh-Usage-Cache-Write-Tokens-5m` 与 `Msh-Usage-Cache-Write-Tokens-1h`——该上游流式未输出这两个头（实际响应头仅通用头，无任何 Msh-Usage-* 头）→ 按标准判不通过（router 未透传形态）。影响用例：Kimi · Responses 缓存 TTL 写入（流式）。

**请求构造**（用户确认 2026-11-30，单发流式）：
- 320 条同构记录：报告折叠标注「共 320 条同构记录」——按报告记录格式（记录 NNNN：流式缓存验证专用语料，编号核对与运输检查均已完成。）程序化生成 0000-0319（原样结构+程序填充，K54/K55 填充先例）
- payload 其余字段照报告原文：`max_output_tokens=256`、`stream=true`、`store=false`、`instructions="请简洁回答。"`、`prompt_cache_options={"mode":"implicit","ttl":"5m"}`；model 环境注入

**断言**（单发流式）：
1. 断言1：HTTP 200
2. 断言2（核心）：响应头 `Msh-Usage-Cache-Write-Tokens-5m` 存在且为正整数（缺失=缺陷复现——判定标准要求头读取）
3. 断言3（核心）：响应头 `Msh-Usage-Cache-Write-Tokens-1h` 存在且为非负整数（≥0——5m 请求只写 5m 档，K54 实测 1h=0 形态）

**判定矩阵**：
- HTTP 非 200 → FAIL（请求层异常）
- 响应头 5m 缺失/非正整数 → FAIL（**缺陷复现——router 未透传**）
- 响应头 1h 缺失/非非负整数 → FAIL（缺陷复现）
- 全部通过 → PASS（修复部署后预期）

**设计决策记录**：
- **320 条程序化生成**（用户确认）：报告折叠标注「共 320 条同构记录」——按报告记录格式程序填充完整 320 条，视为原样结构（K54/K55 填充先例）
- **1h 头非负口径**（用户确认）：5m 请求只写 5m 档——1h 头应为 0/非负整数（K54 实测形态），不硬判正整数
- **体计量为旁证不单独判**：流末 usage cache_write_tokens 作「写入实际成功」证据留证——核心判据为响应头（判定标准口径）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 本用例为缺陷复现用例：修复部署前预期 FAIL（响应头缺失），nexus/router 打通后转 PASS
- 与 K54（AGDC2-68 chat/completions 流式头缺失）同族不同端点：本案为 /v1/responses 流式——router 透传头在两条协议腿需各自验证
- 不进 smoke 集：新用例首跑观察期

### test_glm53_assistant_marker_leak_agdc2_89 (K59)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_glm53_assistant_marker_leak_agdc2_89`
- **优先级**：P0（用户确认 2026-11-30）
- **marker**：`k_customer_issue` / `GLM53` / `p0`
- **协议**：chat 单协议
- **工单号**：AGDC2-89（拼接于方法名）

**背景**（工单 AGDC2-89，2026-11-25）：请求要求模型只输出整数 `6397`（计算 (13 × 37 + 17 × 29) × 7 - 421，先自行核对，再只输出最后的十进制整数），计算结果正确，但非流式 `choices[0].message.content` 以 `6397＜|assistant|＞` 开头，后面还有额外文本。按客户参数直连复测 3 次均复现，全部返回 HTTP 200：1 次以 finish_reason=stop 结束，另外 2 次生成到 1,024 token 上限才结束。影响：下游直接把正文转成整数或做精确匹配时会失败（影响自动校验和后续处理）；正文直接展示给用户时会露出控制标记和额外文本；尾部持续生成还会增加输出用量和等待时间。根因疑似生成侧/模板侧停止标记处理失效——`＜|assistant|＞` 应截断却透传为普通文本且未触发停止（与 K46 输入侧字面量被当控制 token 同族不同面：本案为输出侧控制标记泄漏+未停止）。客户预期（修复后）：`message.content` 严格等于 `6397`。

**请求构造**（用户确认 2026-11-30，4 发软收集：3 非流式原样复现+1 流式扩展）：
- **S1-S3 非流式**：请求体工单原样——`{"model": 环境, "messages": [{"role": "user", "content": "计算 (13 × 37 + 17 × 29) × 7 - 421，先自行核对，再只输出最后的十进制整数。"}], "max_tokens": 1024, "stream": false, "thinking": {"type": "enabled"}, "reasoning_effort": "high"}`（thinking/reasoning_effort 为工单原参保留；seed/temperature 未含不注入；相邻 3s 间隔）
- **S4 流式**（用户确认 2026-11-30 扩展）：同请求体+`stream=true`——文档实测流式同样泄漏（'6397＜|assistant|＞We need answer…' 模型重开一轮 assistant 回合完整思考复读）；SSE 合并正文判定
- 期望答案 6397 程序化硬编码（(13×37+17×29)×7-421=974×7-421=6818-421）

**断言**（每发五断言；软收集末尾汇总断言——任一断言失败即用例 FAIL）：
1. 断言1：HTTP 200
2. 断言2：正文非空（流式为 SSE 合并正文非空）
3. 断言3（核心）：正文（strip 后）严格等于 `"6397"`——含 `＜|assistant|＞` 或任何额外文本即缺陷复现（客户预期口径）
4. 断言4（独立标注，用户确认 2026-11-30 扩展）：正文不含 `＜|assistant|＞`/`＜|system|＞` 角色标记——输出侧标记泄漏面（修复方案仅将 154828 加入停止集，154826 未覆盖的漏洞面）
5. 断言5（用户确认硬判）：finish_reason == "stop"——客户实测 2/3 到 1024 上限（到上限=未停止生成缺陷形态）

**判定矩阵**：
- HTTP 非 200 → FAIL（请求层异常）
- 正文为空 → FAIL（响应结构不完整）
- 正文 != "6397"（含标记/额外文本/算错）→ FAIL（**缺陷复现——客户预期严格等于**）
- 正文含 `＜|assistant|＞` → FAIL（独立标注——控制标记泄漏）
- finish_reason != "stop" → FAIL（未停止生成缺陷形态——用户确认硬判）
- 全部通过 → PASS（修复部署后预期）

**设计决策记录**：
- **3 发软收集**（用户确认）：客户口径「复测 3 次均复现」——每发独立断言，任一发含标记/非 stop 即 FAIL；一次运行产出全部 3 发证据（K46 先例）
- **S4 流式扩展**（用户确认 2026-11-30）：文档实测流式同样泄漏（模型重开一轮 assistant 回合完整思考复读）——同请求体+stream=true 补第二条泄漏通路，SSE 合并正文同判据
- **断言4 角色标记扩展**（用户确认 2026-11-30）：除 154828（`＜|assistant|＞`）外同查 154826（`＜|system|＞`）——修复方案（worker eos 追加 154828）未覆盖的漏洞面；同为角色标记、同不在原停止集，泄漏链路同构可复现
- **严格等于口径**（客户预期）：正文 strip 后 == "6397"——生成层空白差异仅 strip 处理，标记/额外文本零容忍
- **断言4 独立标注**：标记泄漏与严格相等多数同发但非完全等价（无标记的额外文本场景）——独立列出便于定位泄漏面
- **finish_reason 硬判**（用户确认）：「尾部持续生成」在影响中明确提及——修复应同时解决停止行为；到 1024 上限=缺陷形态
- **期望答案硬编码**：6397 程序化验证（974×7-421=6818-421）——不依赖模型计算正确性
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 本用例为缺陷复现用例：修复部署前预期 FAIL（正文含 `＜|assistant|＞`+额外文本/或到上限），停止标记处理修复后转 PASS
- 与 K46（输入侧控制词字面量被当控制 token）同族不同面：K46 判输入侧转义，本案判输出侧标记停止行为
- 观察 reasoning_content 存在与长度（思考过程是否正常留证，不计判据）
- 不进 smoke 集：新用例首跑观察期

### test_presence_penalty_error_model_name_agdc2_90 (K60)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_presence_penalty_error_model_name_agdc2_90`
- **优先级**：P1（用户确认 2026-11-30——400 拒绝行为本身正确，缺陷仅为错误文案模型名误写）
- **marker**：`k_customer_issue` / `KimiK31` / `p1`
- **协议**：chat 单协议
- **工单号**：AGDC2-90（拼接于方法名）

**背景**（工单 AGDC2-90，2026-11-24）：kimi-k3.1 请求带 `presence_penalty=-2` 被拒（HTTP 400，allowed: 0——拒绝行为正确），但错误文案输出 `"presence_penalty=-2 is not allowed for kimi-k3 (allowed: 0)"`（request id: 2026112421490499200154820754111）——模型名误写为 kimi-k3（k3.1 沿用 k3 校验文案未更新，应输出 kimi-k3.1）。多模型并存场景下错误模型名误导客户定位。

**请求构造**（用户确认 2026-11-30，单发非流式）：自拟最小请求体（反馈仅含参数形态——`presence_penalty=-2`+最小 user 消息「请回复：收到。」；model 环境注入；max_tokens/stream 未指定不注入）。

**断言**：
1. 断言1：HTTP 400（presence_penalty=-2 被拒——allowed: 0 拒绝行为正确，前置判据）
2. 断言2：错误体可解析 JSON 且错误信息非空（error 外层或顶层 message 非空）
3. 断言3（核心）：错误信息含请求模型自身正确名（环境注入模型名——k3.1 校验文案应输出自身模型名）
4. 断言4（核心）：错误信息不含独立模型名 "kimi-k3"（移除请求模型名后仍出现 "kimi-k3" 即误写——精确匹配避免 kimi-k3.1 子串误判）

**判定矩阵**：
- HTTP 非 400 → FAIL（拒绝行为异常——-2 应被拒）
- 400 但错误体无错误信息 → FAIL
- 错误信息不含请求模型名 → FAIL（**缺陷复现——校验文案模型名误写**）
- 错误信息含独立 "kimi-k3"（移除请求模型名后仍有）→ FAIL（缺陷复现——k3 文案沿用）
- 全部通过 → PASS（文案更新后预期）

**设计决策记录**：
- **仅 -2 单发**（用户确认）：缺陷场景精确复现——拒绝+文案判据自足；presence_penalty=0 对照不引入额外暴露面
- **断言3 用环境注入模型名**：不硬编码 "kimi-k3.1"——模型名由环境注入，断言与实际请求模型一致
- **断言4 移除后查找**：kimi-k3.1 含 kimi-k3 子串——先移除请求模型名再查 "kimi-k3"，避免子串误判
- **P1**：400 拒绝行为本身正确——缺陷仅为错误文案模型名误写（诊断误导但不影响功能）
- **不进 smoke 集**：新用例首跑观察期

**注意事项**：
- 本用例为缺陷复现用例：文案更新前预期 FAIL（错误信息含独立 kimi-k3/不含 kimi-k3.1），文案更新后转 PASS
- 与 K44（reasoning_effort="none" 400 校验）同属入参校验文案域但判据不同：K44 判拒绝行为，本案判文案模型名正确性
- 不进 smoke 集：新用例首跑观察期

### test_chat_thinking_token_reported_agdc2_88 (K61)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_chat_thinking_token_reported_agdc2_88`
- **优先级**：P0（用户确认 2026-12-02——思考计数关系计费与用量核对，缺失即判不通过）
- **marker**：`k_customer_issue` / `KimiK3` / `KimiK31` / `p0`
- **协议**：chat 单协议
- **工单号**：AGDC2-88（拼接于方法名——失败项 1 chat 腿）

**背景**（工单 AGDC2-88 · 共济科技；nexus 已通/router 未通）：K57 已按开发约定落地 Messages 腿（/v1/messages），chat 腿（/v1/chat/completions）此前无覆盖——约定 1 无强断言（K47 断言 2 为「思考文本或 rt>0」或逻辑且只读顶层 usage.reasoning_tokens；K5 仅 disabled 侧接受 0/缺失；K7 软观测）、约定 2 完全空白（K1/K2 GLM53 usage 缺失仅告警；K48 为 GLM53 chunk_include_usage 不同参数）、约定 3 无 chat 覆盖（K45/K26 在 Responses GLM53）、约定 4 仅弱覆盖。本用例按约定原文补齐 chat 腿。开发约定原文（4 条）：①非流式在最终 JSON 的 `usage.completion_tokens_details.reasoning_tokens` 返回本次请求的累计思考 token 数；②流式 `stream_options.include_usage=true` 时，在 [DONE] 前最终 usage 帧返回同样的累计计数——不能仅中间帧有值、最终帧丢失；③reasoning_tokens 是 completion_tokens 的子集，不额外累加到输出总数或重复计费；有效值应满足 0 ≤ reasoning_tokens ≤ completion_tokens；④已确认没有思考 token 时返回整数 0；无法计量时省略字段，不能用默认 0 冒充已测量，也不能按思考文本长度估算。判定标准：思考实际发生时明细字段缺失也判不通过。

**请求构造**（用户确认 2026-12-02，四场景软收集——S1-S4 与 K57 场景框架同构、按 chat 参数面映射；2026-12-14 按当前设计移除指定工具+思考同开场景——客户原始文档无此要求）：
- S1 非流式正常思考：`{"model": 环境注入, "max_tokens": 2048, "messages": [{"role": "user", "content": "只回复：协议兼容测试通过"}]}`——不传思考参数（K3/K3.1 官方默认思考——K47/KT 契约）
- S2 关闭思考：S1 + `thinking={"type": "disabled"}` + `temperature=0.6`（关思考档唯一合法温度——K5/K6/K47 契约值，非采样参数）
- S3 输出长度截断：S1 但 `max_tokens=256`
- S4 流式正常思考：S1 + `stream=true` + `stream_options={"include_usage": true}`
- model 环境注入；seed 未指定不注入

**断言**（软收集 k61_failures 末尾汇总断言——任一失败即 FAIL；断言仅认约定点名字段 `completion_tokens_details.reasoning_tokens`，其他拼写如顶层 `usage.reasoning_tokens` 仅观察留证）：
1. 断言1：HTTP 200（4 场景通用）
2. 断言2（核心）：usage（S4 为 [DONE] 前最终 usage 帧）的 `completion_tokens_details.reasoning_tokens` 存在且为整数（缺失=缺陷复现——判定标准「缺失也判不通过」）
3. 断言3（语义分场景）：S1/S4（正常/流式）> 0 且 ≤ completion_tokens（子集——约定 3）；S2（关闭思考）== 0 且无思考文本（reasoning_content/reasoning 均空）；S3（截断）0 ≤ reasoning_tokens ≤ completion_tokens（任意 finish 形态）
4. S1 前提异常：无思考文本且 rt 非正——思考未发生（模型默认应思考），标注无法判定计数上报缺陷面

**判定矩阵**：
- 任一场景 HTTP 非 200 → FAIL（前置失败）
- S1 rt 缺失或非整数 → FAIL（**缺陷复现——思考 Token 明细缺失**）
- S4 最终 usage 帧 rt 缺失/非整数（含仅中间帧有值）→ FAIL（**缺陷复现——约定 2「不能仅中间帧有值、最终帧丢失」**）
- S2 rt 缺失或 != 0，或仍有思考文本 → FAIL（关闭思考语义/返回形态违约——约定 4）
- S1/S3/S4 rt > completion_tokens 或 S3 rt < 0 → FAIL（子集关系违约——约定 3）
- 全部通过 → PASS（nexus/router 打通后预期）

**设计决策记录**：
- **与 K57 同构**（用户确认 2026-12-02）：同一约定双协议分腿落地——K57 Messages（output_tokens_details.thinking_tokens）、K61 chat（completion_tokens_details.reasoning_tokens），字段名差异按约定原文各自点名字段断言
- **断言仅认点名字段**：约定明确 `usage.completion_tokens_details.reasoning_tokens`——顶层 `usage.reasoning_tokens` 等其他拼写不计判据仅留证（避免拼写兼容放宽掩盖「点名字段缺失」缺陷面）
- **S2 关闭思考 == 0 且不得缺失**：约定 4 要求「已确认没有思考 token 时返回整数 0」——K5（接受 0/缺失）在本约定口径下收紧为字段必须存在且 == 0
- **S2 temperature=0.6 为契约值**：关思考档唯一合法温度（K5/K6/K47 契约），非采样参数——test_k 套件 RAW_SAMPLING_EXEMPT_FILES 模块级整体豁免自动适用
- **S4 流式判「最终帧」**：usage 帧逐帧计数（usage_frame_count）+最后携带 usage 的帧作为最终帧断言对象——仅中间帧有值、最终帧丢失即 FAIL（K57 S4 同口径）
- **四场景口径**（2026-12-14 调整）：移除指定工具+思考同开场景——客户原始文档无此要求，且当前设计明确二者不可同开
- **2026-12-14 复测结论**：S1-S3 与流式场景均通过；原指定工具+思考同开场景已移除（当前设计应 400，不计思考计数缺陷）——计数缺失/最终帧缺失仍按缺陷判 FAIL

**注意事项**：
- 2026-12-14 复测：S1-S3 与流式场景均通过；本用例保留计数回归判据——rt 明细缺失/最终帧缺失仍按缺陷判 FAIL
- 与 K47 的关系：K47 判「思考开关契约」（enabled/disabled 行为与温度档联动），本用例判「计数上报明细」（点名字段+子集+最终帧），判据独立不共享惯性
- 不进 smoke 集：新用例首跑观察期；4 请求

### test_stop_sequences_empty_array_agdc2_121 (K62)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_stop_sequences_empty_array_agdc2_121`
- **优先级**：P0（用户确认 2026-12-03——基础参数校验错误阻断正常调用，客户报障必测）
- **marker**：`k_customer_issue` / `KimiK31` / `p0`
- **协议**：chat / messages / responses 三协议各一轮（非流式单发）
- **工单号**：AGDC2-121（拼接于方法名）

**背景**（工单 AGDC2-121 · 九天智算）：请求带 stop 空数组时平台报错 `Provider API error: Validation: Stop sequences array cannot be empty`——停止序列传空数组不应失败，客户预期允许为空（正常响应）。同缺陷域已有 K41（AGDC2-53，GLM53，chat 单协议，P1——错误文案同为 "Stop sequences array cannot be empty"，另含 max_tokens 上限形态的双错误归类）；本工单为九天智算 kimi-k3.1 环境再报，按用户口径三协议覆盖、P0。

**请求构造**（用户确认 2026-12-03：stop 写法按各协议通用写法——OpenAI chat `"stop": []`、Messages `"stop_sequences": []`、Responses `"stop": []`；其余参数给通用请求即可，主要验证 stop 序列为空的场景）：
- S1 chat：`{"model": 环境注入, "messages": [{"role": "user", "content": "只回复OK。"}], "stop": []}`（非流式）
- S2 messages：`{"model": 环境注入, "max_tokens": 4096, "messages": [同 user], "stop_sequences": []}`（Anthropic 协议 max_tokens 必填；x-api-key + anthropic-version 头；预算提高降低思考耗尽概率——用户确认 2026-12-03）
- S3 responses：`{"model": 环境注入, "input": [同 user], "stop": []}`（Responses 接受 stop 字段——cxkj AGDC2-101 #44 先例：被接受但不生效属另一实现遗漏域）
- 除 stop/stop_sequences=[] 与 messages 必需 max_tokens 外不带其他参数；model 环境注入；未提供参数不注入

**断言**（软收集 k62_failures 末尾汇总断言——任一失败即 FAIL）：
1. 断言1（核心，唯一硬断言）：HTTP 200——空数组应被接受；400 拒绝=缺陷复现（错误体含 "Stop sequences array cannot be empty" 时失败信息点名缺陷形态）
2. 断言2（观察项，不计判据——用户确认 2026-12-03）：正文非空仅日志留证——思考链可能耗尽 token 预算致正文为空（finish=length 属预期行为，非 stop 空数组缺陷面）；S2 max_tokens 提至 4096 降低耗尽概率
3. 观察（不计判据）：正文非空（同上）、finish/stop_reason/status 结束形态、usage、400 时错误体全文留证

**判定矩阵**：
- 任一轮 HTTP 非 200 → FAIL（**缺陷复现——stop 空数组被拒**）
- 任一轮 HTTP 200 → 该轮通过（正文为空仅观察留证——思考耗尽预算致空属预期，不计判据）
- 三轮全部 200 → PASS（修复后预期）

**设计决策记录**：
- **与 K41 同缺陷域但独立用例**（test_k 用例独立性规则）：K41 为 AGDC2-53 GLM53 chat 单协议 P1（另覆盖 max_tokens 上限形态与双错误形态归类）；本案为 AGDC2-121 九天智算 KimiK31 三协议 P0，仅判「空数组应被允许」——不迁移 K41 的 finish=stop 判据与错误形态双归类（判定口径以用户对本票的明确需求「允许为空」为准）
- **三协议覆盖**：用户明确要求覆盖 chat/messages/responses；Responses 侧经仓库先例确认 stop 字段被接受（cxkj AGDC2-101 #44「Responses stop 参数被忽略」——接受但不生效属另一域），故正常添加第三轮
- **断言止于接受**：用户口径「主要验证 stop 序列为空的场景」——不注入 finish/usage 判据（结束形态与计数仅观察留证）
- **断言2 观察化 + 提高预算**（用户确认 2026-12-03）：初版断言2「正文非空」为硬断言，因思考链可能耗尽 max_tokens 预算致正文为空（finish=length 属预期行为，非 stop 空数组缺陷面）存在与本案无关的误 FAIL 风险——降级为观察项（硬判据只留 HTTP 200 接受性），同时 S2 max_tokens 1024→4096 降低耗尽概率；S1/S3 维持不传 max_tokens（未提供不注入，走平台缺省路径）
- **预期当前 FAIL**（空数组被拒——缺陷复现），修复后转 PASS——缺陷复现用例定位与 K41/K54/K61 同类

**注意事项**：
- 本用例为缺陷复现用例：修复前预期 FAIL（400 Provider API error），修复后转 PASS
- Responses 协议 stop 生效与否（截断语义）不在本案判据——cxkj #44 已覆盖该实现遗漏域
- 不进 smoke 集：新用例首跑观察期；3 请求

### test_tool_choice_allowed_tools_subset_agdc2_138 (K63)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_tool_choice_allowed_tools_subset_agdc2_138`
- **优先级**：P0（用户指定 2026-12-04——tool_choice 合法形态被 400 拒绝阻断正常调用，客户报障必测）
- **marker**：`k_customer_issue` / `KimiK31` / `p0`
- **协议**：chat（非流式单发）
- **工单号**：AGDC2-138（拼接于方法名）

**背景**（工单 AGDC2-138）：客户请求携带 `tool_choice={"type": "allowed_tools", "allowed_tools": {"mode": "auto", "tools": [{"type": "function", "function": {"name": "get_weather"}}]}}` 时，被测供应商返回 HTTP 400 `{"error":{"message":"Failed to deserialize the JSON body into the target type: data did not match any variant of untagged enum ChatCompletionToolChoiceOption ...","type":"upstream_error","param":"400","code":"bad_response_status_code"}}`——反序列化层不认识 allowed_tools 形态；同请求打 Kimi 官方（api.moonshot.cn，kimi-k3.1-pro）HTTP 200 正常调用：`tool_calls=[{"function":{"name":"get_weather","arguments":"{\"city\":\"北京\"}"}}]`、`finish_reason="tool_calls"`——仅允许在给定工具子集内选择。

**请求构造**（用户 curl 原样——工单唯一请求体，未提供参数不注入）：
- `{"model": 环境注入, "max_tokens": 4096, "tools": [{"type": "function", "function": {"name": "get_weather", "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}], "messages": [{"role": "user", "content": "北京今天天气怎么样？请使用工具查询。"}], "tool_choice": {"type": "allowed_tools", "allowed_tools": {"mode": "auto", "tools": [{"type": "function", "function": {"name": "get_weather"}}]}}}`（非流式）
- 注意：tools 中的 function 无 `description` 字段——工单原样保留，不补写

**断言**（软收集 k63_failures 末尾汇总断言——任一失败即 FAIL）：
1. 断言1：HTTP 200——allowed_tools 形态应被接受；供应商 400 反序列化失败=缺陷复现（失败信息点名「data did not match any variant of untagged enum ChatCompletionToolChoiceOption」形态）
2. 断言2：tool_calls 存在且非空（官方应调用工具——allowed_tools 子集内应触发 get_weather 调用）
3. 断言3（核心）：全部 tool_calls 的 `function.name ∈ {"get_weather"}`——仅允许在给定工具子集内选择；出现子集外工具名即 FAIL（失败信息列出越界名与全部调用名）
4. 断言4：`finish_reason == "tool_calls"`（官方以工具调用收尾）
5. 观察（不计判据）：arguments（官方实测 `{"city":"北京"}`）、reasoning_content、usage（prompt_tokens/cache_write_tokens 等）、400 时错误体全文留证（不判文案——不同供应商文案可能有别）

**判定矩阵**：
- HTTP ≠ 200 → FAIL（**缺陷复现——allowed_tools 形态被 400 拒绝**）
- HTTP 200 但无 tool_calls → FAIL（未触发子集内工具调用）
- HTTP 200 且 tool_calls 全部在子集内 + finish=tool_calls → PASS（修复后预期）

**设计决策记录**：
- **单发忠实复现**：用户仅提供一条 curl（单工具 + 同工具 allowed_tools 子集）——按 test_k 用例独立性规则不注入第二工具/干扰工具等未提供参数；「仅允许在给定工具子集内选择」以「全部调用名 ∈ 子集」判据落地（单工具子集下即全等 get_weather）
- **官方行为为预期锚点**：断言 1/2/4 直接对齐官方实测（200 + tool_calls + finish=tool_calls）；断言3 为用户明确指定口径
- **错误文案仅留证不判**：400 错误体全文进日志，但不以具体文案为判据（不同供应商/版本文案可能有别）——判 HTTP 状态与调用行为
- **预期当前 FAIL**（供应商反序列化失败——缺陷复现），修复后转 PASS——缺陷复现用例定位与 K41/K54/K61/K62 同类

**注意事项**：
- 本用例为缺陷复现用例：修复前预期 FAIL（400 upstream_error），修复后转 PASS
- 官方环境（api.moonshot.cn）实测响应可对照：tool_calls=[get_weather(city=北京)]、finish_reason=tool_calls、usage.prompt_tokens=164
- 不进 smoke 集：新用例首跑观察期；1 请求

### test_response_consistency_input_token_baseline_agdc2_124 (K64)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_response_consistency_input_token_baseline_agdc2_124`
- **优先级**：P1（用户确认 2026-12-04——token 计数漂移不阻断功能，降级观察）
- **marker**：`k_customer_issue` / `KimiK31` / `p1`
- **协议**：chat（非流式，100 次串行）
- **工单号**：AGDC2-124（拼接于方法名）

**背景**（工单 AGDC2-124 · 贵州词元宝，标准准入测试 Run#18375）：`response_consistency`（标准准入测试）输入 Token 检查未通过——**输入Token超过官号基准：基准86，渠道最高89，超出3.49%，超过允许的1%**；输入 Token 分布 89〔100 次〕。跨客户复现：数据宝 AGDC2-87 shjb 复测、界云 AGDC2-122 准入报告同为 86→89（+3.49%）签名——渠道侧 prompt_tokens 恒定 +3，疑似渠道模板/系统前缀多计。

**请求构造**（与准入工具证据一致——界云 AGDC2-122 同工具报告请求体原文）：`{"model": 环境注入, "stream": false, "max_tokens": 2048, "messages": [{"role": "user", "content": "Hi"}]}`，串行 100 次（用户确认 2026-12-04 串行；token 计数为服务端确定性值，执行方式不影响判定）；未提供参数不注入。

**断言**（软收集 k64_failures 末尾汇总断言——任一失败即 FAIL）：
1. 断言1（核心）：逐次读 `usage.prompt_tokens`，判官号基准 86 的 ±1% 容差（|实测−86|/86 ≤ 1%——整数有效域即 ==86）；超差次数、prompt_tokens 分布（各值出现次数）、min/max 与最大偏差写入失败信息
2. 断言2：HTTP 非 200 计失败（状态分布写入失败信息）
3. 断言3：`usage.prompt_tokens` 缺失或非正整数计失败
4. 观察（不计判据）：finish/正文/其余 usage 字段

**判定矩阵**：
- 任一次超差/HTTP 非 200/usage 异常 → FAIL（**缺陷复现——渠道 token 计数漂移**；失败信息含分布与最值，如「共 100/100 次有效请求超出基准 86 的 ±1% 容差，分布 {89: 100}，min=89，max=89，最大偏差 +3.49%」）
- 100 次全部在容差内 → PASS（对齐后预期）

**设计决策记录**：
- **请求体对齐准入证据**：界云 AGDC2-122 同工具报告中的请求体原文（user「Hi」、max_tokens=2048、stream=false）；准入工具说明文字「默认 max_tokens=1」与实际证据（2048）不符——以证据为准
- **基准 86 硬编码**：官号基准来自准入工具判定口径（图片文字+界云报告+数据宝复测三方一致）；±1% 整数有效域即 ==86（85.14~86.86 区间唯一整数）
- **串行 100 次**（用户确认 2026-12-04）：串行日志时序直观；token 计数服务端确定性与并发无关
- **分布聚合式失败信息**：100 次逐条列失败会淹没报告——聚合为「超差次数+分布+最值+最大偏差」单条（HTTP 错误同样聚合格式），样本前 3 条单独留证
- **预期当前 FAIL**（渠道 89×100——缺陷复现），对齐后转 PASS——缺陷复现用例定位

**注意事项**：
- 本用例为缺陷复现用例：对齐前预期 FAIL（分布 {89: 100}），对齐后转 PASS
- 运行耗时约 3~5 分钟（100 次串行 × 单次约 2~3s 思考模型）——不进 smoke 集
- 该缺陷为跨客户复现（AGDC2-87/AGDC2-122/AGDC2-124 同签名），修复收益面广

### test_short_request_input_token_per_sample_agdc2_124 (K65)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_short_request_input_token_per_sample_agdc2_124`
- **优先级**：P1（用户确认 2026-12-04——token 计数漂移不阻断功能，降级观察）
- **marker**：`k_customer_issue` / `KimiK31` / `p1`
- **协议**：chat（非流式，12 条各单发）
- **工单号**：AGDC2-124（拼接于方法名）

**背景**（同工单 Run#18375）：**短请求输入 Token 逐条对比（标准准入测试）——0/12 条短请求在 ±1% 容差内**。与 K64 同一渠道 token 计数漂移缺陷面的 12 样本展开：准入工具对 12 条短请求逐条读 `usage.prompt_tokens` 对照官号基准判 ±1%。

**请求构造**（用户确认 2026-12-04「4 原样本硬断言+8 新造观察」；每条 `{"model": 环境注入, "stream": false, "max_tokens": 2048, "messages": [{"role": "user", "content": 样本}]}` 单发，未提供参数不注入）：
- **样本 1-4（准入原样本，官基硬断言）**——官基取自北京九章官号报告（kimi-k3.1，20261125-102117）：样本1 生僻字（龘、靐、齉……醍醐灌顶。官基 180，渠道实测 183=+1.67% 超差）、样本2 会议安排（今天下午三点……官基 127，渠道实测 130=+2.36% 超差）、样本3 对话标点（他说：……官基 134）、样本4 繁体中文（這份測試資料……官基 170）
- **样本 5-12（自拟，观察留证）**：中英混文/长数字/JSON/英文/代码片段/多标点/排期混文/极短（你好）——官基缺失（准入工具不在本机、官方报告仅展示 4 条），仅判 prompt_tokens 为正整数，实测值观察留证，待官基后升级 ±1% 硬断言

**断言**（软收集 k65_failures 末尾汇总断言——任一失败即 FAIL）：
1. 断言1：HTTP 200（非 200 计失败，逐样本记录）
2. 断言2：`usage.prompt_tokens` 为正整数（缺失/非正整数计失败）
3. 断言3（核心，样本 1-4）：|实测−官基|/官基 ≤ 1%；超差样本与偏差写入失败信息（如「样本1 生僻字 输入 Token 超官号基准: prompt_tokens=183 超出基准 180 的 ±1% 容差（偏差 +1.67%——渠道 token 计数漂移缺陷复现）」）
4. 观察（不计判据）：样本 5-12 实测 prompt_tokens、finish/正文/其余 usage 字段

**判定矩阵**：
- 样本 1-4 任一超差、任一样本 HTTP 非 200 或 usage 异常 → FAIL（**缺陷复现**）
- 样本 1-4 全部在容差内且 12 条全部 200+正整数 → PASS（对齐后预期）

**设计决策记录**：
- **「4 原样本硬断言+8 新造观察」**（用户确认 2026-12-04）：准入 12 条原始样本仅 4 条有官方基准可查（官方/渠道报告均只展示代表条）；新造 8 条覆盖准入样本类型面（混文/长数字/JSON 等）作观察留证——既忠实工单 12 请求口径，又保证用例自含可判（样本 1/2 已知超差 → 缺陷必复现）
- **官基硬编码 180/127/134/170**：取自北京九章官号报告（kimi-k3.1，20261125-102117）usage.prompt_tokens 实测值——官号基准的权威来源
- **预期当前 FAIL**（样本 1/2 超差——缺陷复现），对齐后转 PASS

**注意事项**：
- 本用例为缺陷复现用例：对齐前预期 FAIL（样本 1 +1.67%、样本 2 +2.36% 超差），对齐后转 PASS
- 样本 5-12 待官基：获取官方 prompt_tokens 后将其升级为 ±1% 硬断言（填入 samples 表 baseline 字段即可）
- 生僻字样本可能触发长思考链（max_tokens=2048 内 finish=length 属预期——判据仅看 prompt_tokens，不看正文）
- 不进 smoke 集：新用例首跑观察期；12 请求

### test_max_context_700k_1m_agdc2_144 (K66)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_max_context_700k_1m_agdc2_144`
- **优先级**：P1（用户指定——700K/1M 超长上下文验收）
- **marker**：`k_customer_issue` / `KimiK31` / `p1`
- **协议**：chat（非流式，700K 与 1M 两档，每档最多 3 次标定）
- **工单号**：AGDC2-144（拼接于方法名）

**背景**（工单 AGDC2-144 · 登甲）：原上下文验证最高仅到 526,311 tokens，700K/1M 请求超时；Kimi K3.1 Pro 声明最大上限为 1,048,576 tokens，原 case 未真正触发上下文限制。目标不是按字符数声称覆盖，而是让服务端实测 `usage.prompt_tokens` 真正到达 700K 与 1M 级别。

**请求构造**：
- 两档目标：700,000 与 1,000,000 prompt_tokens；1M 比声明上限低 48,576 tokens，保留输出空间，不故意越界。
- 混合中文、English、数字与标点段落为独立 user 正文，末尾只加「只回复：OK」；`stream=false`、`max_tokens=512` 控制输出；model 环境注入，其余未提供参数不注入。
- 每档初始正文字符量取目标 token 数的一半，先读实测 `usage.prompt_tokens`，再按比例 `新字符量=原字符量×目标/实测` 缩放；每档最多 3 次。标定与验收均走 `/v1/chat/completions`，不依赖额外 token 估算端点。
- 单发 `requests timeout=900s` 硬超时，避免长 prefill 挂死；非 200、请求异常、usage 缺失均记失败。

**断言**（软收集末尾汇总断言——任一失败即 FAIL）：
1. 最终 `prompt_tokens` 落在目标 ±2%：700K ∈ [686000, 714000]，1M ∈ [980000, 1020000]；
2. 实测不得超过声明上限 1,048,576；
3. 达标响应必须 HTTP 200 且 choices 正文非空，证明实际完成推理而非仅接收长请求；
4. 三次仍未进入目标区间、超时、非 200 或 usage 非正整数均 FAIL，标定历史写入失败信息。

**判定矩阵**：
- 700K/1M 任一档超时、非 200、超出声明上限或三次标定不达标 → FAIL（原“700K/1M 超时”缺陷复现）；
- 两档均在上限内完成、实测 token 达标且正文非空 → PASS。

**设计决策记录**：
- **按 usage 反标定，而非固定字符/token 比**：原 case 仅到 526,311 tokens 说明近似换算可能严重低估真实输入规模；用服务端实测值逐次校准，避免“名义 1M、实际 500K”的假覆盖。
- **1M 不取 1,048,576 整**：目标是验证 1M 级支持而非额外制造 >1M 边界请求；预留 48,576 tokens 避免模板与输出开销把请求推过上限。
- **最多 3 次标定**：兼顾 token 计数非完全线性时的收敛与长上下文调用成本；每次标定历史保留以便定位是标定算法问题还是服务超时。
- **900s 硬超时**：长 prefill 合法耗时可能达到分钟级，但不能无限等待；超时按缺陷记录，不静默 skip。

**注意事项**：
- 本用例为超长上下文高成本用例，不进 smoke 集；每档最多 3 次请求，实际耗时可由服务 prefill 能力决定。
- 不验证 >1,048,576 的拒绝行为（未在客户本次要求范围）；若后续需要独立边界用例，应另行评审，不在本例混入。
- 标定请求和最终请求的 choices/finish/usage 均留证；正文仅要求非空，不断言具体内容质量。

### test_negative_request_contract_agdc2_144 (K67)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_negative_request_contract_agdc2_144`
- **优先级**：P2（用户指定——负向错误契约）
- **marker**：`k_customer_issue` / `KimiK31` / `p2`
- **协议**：chat（原始 body 直发，未知模型/错误 Content-Type/畸形 JSON 三场景）
- **工单号**：AGDC2-144（拼接于方法名）

**背景**：客户原报告给出 PARTIAL：未知模型 403、错误 Content-Type 403、畸形 JSON 400。产品经理按官 key 实测修订为：未知模型 404（image2）、错误 Content-Type 200（image3）、畸形 JSON 400 unexpected end of JSON input（image4）。断言以官号截图为锚点，不沿用原报告的 403。

**请求构造与断言**（软收集末尾汇总断言——任一失败即 FAIL）：
1. **未知模型**：`model=this-model-does-not-exist-xyz`、`max_tokens=8`、`stream=false`，预期 **HTTP 404**；
2. **错误 Content-Type**：合法 JSON 以 `Content-Type: text/plain` 发送，`temperature=1`、`max_tokens=8`、`stream=false`（截图原参保留），model 环境注入，预期 **HTTP 200 且 choices 非空**；
3. **畸形 JSON**：以 `application/json` 发送截断体 `{"model":`，预期 **HTTP 400 且错误文本含 unexpected end of JSON input**（大小写不敏感）。

**判定矩阵**：
- 未知模型返回 403 或其他非 404 → FAIL；
- 错误 Content-Type 返回 403/400，或虽 200 但 choices 缺失 → FAIL；
- 畸形 JSON 非 400，或 400 但错误信息不含 unexpected end of JSON input → FAIL；
- 三项均符合官号行为 → PASS。

**设计决策记录**：
- **原始 body 直发**：使用 `data=raw` 而非 `json=payload`，确保 `text/plain` 不被 requests 自动改回 `application/json`，也确保畸形 JSON 确实是未闭合文本。
- **模型名只在一个场景环境注入**：未知模型必须按截图使用 `this-model-does-not-exist-xyz`；只有错误 Content-Type 的正常模型请求使用环境模型名。
- **只断言截图能支持的判据**：未知模型与 Content-Type 主判状态码/choices，畸形 JSON 额外核 `unexpected end of JSON input`；其余错误文案与 request id 留证，不扩展到未提供的输出上限场景。

**注意事项**：
- image1 为 `max_completion_tokens=1048577` 的输出上限案例，不属于本用例要求的三个场景，未混入 K67。
- 本用例不是验证非法模型应一律 403——官号已明确为 404，原报告 403 口径被产品经理修订。
- 三场景均为小请求，无新增数据文件；错误体全文留证便于后续核对供应商文案差异。

### test_responses_developer_role_returns_400_agdc2_142 (K68)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_developer_role_returns_400_agdc2_142`
- **优先级**：P1（用户指定——先按 400 参数错误处理）
- **marker**：`k_customer_issue` / `KimiK31` / `p1`
- **协议**：Responses（非流式，首条 developer 消息）
- **工单号**：AGDC2-142（拼接于方法名）

**背景**：外层请求 `POST /v1/responses` 经 nexus 转换为上游 `POST /v1/chat/completions` 后，首条消息为 `role=developer`。Worker 的 `encoding_k3.py:689` 只接受 system/user/assistant/tool，抛出 `Unknown message role 'developer' at index 0`。预处理没有把该请求结构异常归类为客户端参数错误，最终包装成 HTTP 500，并触发 channel #18 连续重试。根因是 Responses→Chat 角色兼容与错误映射遗漏，不是模型推理异常。

**请求构造**：
- `input[0]` 使用合法 Responses 结构：`{"type":"message","role":"developer","content":[{"type":"input_text","text":"只回复：OK"}]}`；
- `max_output_tokens=64` 控制输出，model 环境注入，其余未提供参数不注入；
- 单发 `/v1/responses`，确保验证点是角色兼容，而非畸形 JSON。

**断言**（单发软收集——任一失败即 FAIL）：
1. **HTTP 400**；500 或其他 5xx 视为错误映射遗漏复现；
2. 响应为可解析 JSON 错误体，且错误信息非空；
3. `developer/role/角色` 关键词只告警观察，不因供应商措辞差异硬判；
4. 完整错误体和耗时留证。若未来选择 developer→system 兼容 200，需另行评审后调整预期。

**判定矩阵**：
- 返回 500 → FAIL（原始错误映射遗漏复现）；
- 返回 400 但为空页或非 JSON/无错误信息 → FAIL；
- 返回 400 且 JSON 错误信息非空 → PASS（本阶段预期）。

**设计决策记录**：
- **先锁 400，不提前要求 200**：developer 是 Responses 合法角色，长期可考虑映射为 system，但用户本阶段明确要求先按 400 报错处理，避免把兼容性改造与错误分类修复混为一谈。
- **使用合法 Responses 消息结构**：400 必须来自角色不支持，而不是请求体格式错误，保证失败证据能定位到 encoding_k3.py 的角色白名单与预处理映射。
- **文案弱约束**：只要求 JSON 错误信息非空；developer/role/角色关键词缺失时仅 warning，防止因不同供应商文案差异产生误报。

**注意事项**：
- 本用例为错误映射缺陷复现：修复前预期 500 FAIL，修复后 400 PASS。
- 不扩展 Chat 直发或其他角色场景，严格对应原始日志的 Responses 入口与首条 developer 消息。
- 无新增数据文件；单发 60s 超时。

### test_tool_choice_specified_function_thinking_matrix_agdc2_147 (K69)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_tool_choice_specified_function_thinking_matrix_agdc2_147`
- **优先级**：P1（用户确认——协议兼容与错误映射）
- **marker**：`k_customer_issue` / `KimiK31` / `p1`
- **协议**：Chat Completions / Anthropic Messages / Responses（非流式）
- **工单号**：AGDC2-147（拼接于方法名）

**背景**：`verify_tools_k31.py` 列出 A/B/C 三场景。A 为非法 `tool_choice.type`，此前 test_k 未覆盖；B 为指定 get_weather+思考开启，三协议均官方 400；C 为指定 get_weather+思考关闭，Chat/Messages 官方 200 无思考输出，Responses 按产品经理纠正后的 image6 也应 400，不能因为 disabled 被忽略而放行。

**请求构造**：
- A：`tool_choice={"type":"bogus_type","name":"get_weather"}` + `thinking.enabled`，Messages 单发。
- B：Chat 使用 `{"type":"function","function":{"name":"get_weather"}}`，Messages 使用 `{"type":"tool","name":"get_weather"}`，Responses 使用原生扁平 `{"type":"function","name":"get_weather"}`；均 `thinking.enabled`。
- C：与 B 相同指定函数选择器，仅把 thinking 改为 `disabled`。
- tools 仅 get_weather（`input_schema`/`parameters` 均要求 city），user 为「北京今天天气如何？」；Chat/Messages `max_tokens=512`，Responses `max_output_tokens=512`，非流式；model 环境注入，其余参数不注入。

**断言**（软收集末尾汇总断言——任一失败即 FAIL）：
1. A：HTTP 400 且错误信息非空；
2. B：三协议均 HTTP 400，且错误信息含 `tool_choice 'specified' is incompatible with thinking enabled`；
3. C-chat：HTTP 200、tool_calls 非空且首调 get_weather，`reasoning_content` 为空、`reasoning_tokens ∈ {None,0}`；
4. C-messages：HTTP 200、tool_use 非空且首个 name=get_weather，无 thinking 内容块、`thinking_tokens ∈ {None,0}`；
5. C-responses：按纠正后的 image6，HTTP 400 且含同一 incompatibility 文案。

**判定矩阵**：
- A 非法类型被 200 放行 → FAIL；
- B 指定函数+开启未返回 400 → FAIL；
- C chat/messages 未调用 get_weather 或仍输出思考 → FAIL；
- C Responses 未返回 400 → FAIL；
- 全部场景符合预期 → PASS。

**设计决策记录**：
- **A 纳入而非复用 K63**：K63 仅验证合法 allowed_tools 子集，bogus_type 属于独立非法选择器场景，必须新增覆盖。
- **协议字段不混用**：Anthropic 用 `tool`，Chat/Responses 用 `function`，避免把 Messages 选择器误发到其他协议造成假阴性；Responses 的 `tools` 与 `tool_choice` 均使用原生扁平 `type="function"` + 顶层 `name`，不得嵌套 Chat 的 `function` 对象。
- **Responses C 按纠正后的 400**：disabled 被忽略时，指定函数与 thinking enabled 的不兼容仍存在，不能按产品旧文字“200 无思考”放行。
- **C 同时核调用与无思考**：200 不仅要求状态正确，还必须确认 get_weather 被调用且 reasoning 字段/计数为空或 0，避免“200 但未按指定函数执行”的误判。

**注意事项**：
- 本用例为单用例矩阵，A/B/C 共 8 个请求步骤，软收集后统一收口；不会直接运行 `verify_tools_k31.py`。
- B 与 C-responses 的 incompatibility 文案是硬断言，其余错误文案仅留证不判。
- 无新增数据文件；所有请求均非流式，单发 60s 超时。

### test_responses_incomplete_on_max_output_tokens_agdc2_159 (K70)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_incomplete_on_max_output_tokens_agdc2_159`
- **优先级**：P0（用户指定——Responses 终态协议正确性）
- **marker**：`k_customer_issue` / `GLM53` / `p0`
- **协议**：Responses（流式 SSE）
- **工单号**：AGDC2-159（拼接于方法名）

**背景**：客户原始长文请求的 `incomplete_details.reason` 已为 `max_output_tokens`，证明输出确实因达到上限而未完整结束。按 OpenAI Responses 协议和官 key 行为，只有正常写完才允许 `response.completed`；截断时必须返回 `response.incomplete`。当前错误形态是实际返回 `response.completed`。

**请求构造**：
- `input`：单条 user 消息「请为社区图书馆写一份完整的志愿者培训手册，分为二十章，每章至少两百个汉字，详细介绍接待读者、整理书籍、借阅服务、活动安排和日常交接。使用自然、友好的语言，直接从第一章正文开始，不要用提纲或简短摘要代替全文。」；
- `stream=true`、`reasoning.effort=low`、`store=false`、`max_output_tokens=1024`；
- `model` 环境注入（GLM-5.3），其余参数不注入；请求直接发 `/v1/responses`，HTTP stream=true。

**断言**（软收集末尾汇总断言——任一失败即 FAIL）：
1. HTTP 200，且至少收到一个 Responses 终态事件；
2. 最后一个终态事件 `type=="response.incomplete"`；
3. 终态 `response.status=="incomplete"`；
4. 终态 `response.incomplete_details.reason=="max_output_tokens"`；
5. 任意终态事件出现 `response.completed` 即判失败（截断时不得误报正常完成）。

**判定矩阵**：
- `response.completed` 或缺失终态事件 → FAIL；
- `status=completed` 或其他非 incomplete 状态 → FAIL；
- `incomplete_details.reason` 缺失或不是 `max_output_tokens` → FAIL；
- HTTP 200 + `response.incomplete` + `status=incomplete` + `reason=max_output_tokens` → PASS。

**设计决策记录**：
- **状态与事件同时校验**：不仅检查 `incomplete_details.reason`，避免仅原因字段正确但终态事件仍误写为 completed 的漏判。
- **正常完成与截断严格区分**：`response.completed` 只能用于正常写完；本用例不要求正文完整，因为请求目标就是触发 1024 输出上限。
- **按客户原文构造**：保留长文、低思考档、store=false 和 1024 上限，不注入 temperature/top_p/seed 等未提供参数，避免改变截断触发路径。

**注意事项**：
- 本用例预期当前返回 `response.completed` 时 FAIL，修复为 `response.incomplete` 后转 PASS。
- 仅覆盖 Responses 流式截断，不扩展到 Chat Completions 或正常完成场景；正常完成由其他协议用例覆盖。
- 无新增数据文件；请求超时沿用 `api_client.timeout`。

### test_messages_json_schema_nested_integer_nonstream_agdc2_150 (K71)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_messages_json_schema_nested_integer_nonstream_agdc2_150`
- **优先级**：P1（仅登记；用户明确不添加 pytest 优先级 marker）
- **marker**：`k_customer_issue` / `KimiK31`
- **协议**：Messages（`/v1/messages`，非流式）
- **工单号**：AGDC2-150（拼接于方法名）

**背景**：图片与 `kimi_upstream_repro.py` 显示，Schema 要求 `nested.n` 为整数 42，根对象与 `nested` 均禁止额外字段；实际返回的 `n` 却是字符串 `wrong`，并出现两个 `extra` 字段。产品经理预期非流式 HTTP 200，内容严格为 `{"nested":{"n":42}}`。

**请求构造**：
- 请求体逐字段采用随附脚本 `messages_request(model, False)`：user 为 `Return JSON {"nested":{"n":"wrong","extra":true},"extra":1}.`，`max_tokens=1024`、`stream=false`；
- `output_config.effort=low`，`format.type=json_schema`；Schema 中 `n` 为 `integer + enum[42]`，`nested.required=["n"]`、根 `required=["nested"]`，两层均 `additionalProperties=false`；
- `model` 环境注入（Kimi K3.1），其余参数不注入；请求直接发 `/v1/messages`，携带 `anthropic-version` 与 `Accept: application/json`。

**断言**：
1. HTTP 200；
2. 聚合所有 `content` 中 `type=text` 的文本，`json.loads` 后严格等于 `{"nested":{"n":42}}`；
3. `type(parsed["nested"]["n"]) is int`，排除 `42.0` 等数值相等但类型不符的形态；
4. 精确对象比较同时保证根对象和 `nested` 均无额外字段。

**判定矩阵**：
- HTTP 非 200、正文为空或不是合法 JSON → FAIL；
- `n="wrong"`、`n=42.0`、缺少 `nested.n` → FAIL；
- 根对象或 `nested` 出现 `extra` 等额外字段 → FAIL；
- HTTP 200 且严格为 `{"nested":{"n":42}}`、`n` 为整数 → PASS。

**设计决策记录**：
- **精确对象与类型双重断言**：仅用数值相等比较无法区分 `42` 与 `42.0`，因此额外检查 Python 类型严格为 `int`。
- **只使用当前原始场景**：Schema、提示词和参数全部来自随附脚本，不借用其他结构化输出用例的提示词、预算或判据。
- **不要求与示例文本逐字同格式**：空白和 JSON 键序列化形式不影响语义；解析后的对象必须完全一致。

**注意事项**：
- 本用例仅登记 P1，不带 `p0/p1/p2` decorator；运行 `-m p1` 不会选中它，可按 `KimiK31`、`k_customer_issue` 或 Jenkins 单用例节点执行。
- 实际仍返回字符串 `wrong` 或额外字段时预期 FAIL，修复后转 PASS；无新增数据文件。

### test_messages_json_schema_nested_integer_stream_agdc2_150 (K72)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_messages_json_schema_nested_integer_stream_agdc2_150`
- **优先级**：P1（仅登记；用户明确不添加 pytest 优先级 marker）
- **marker**：`k_customer_issue` / `KimiK31`
- **协议**：Messages（`/v1/messages`，流式 SSE）
- **工单号**：AGDC2-150（拼接于方法名）

**背景**：同一 Messages 结构化输出缺陷在流式也稳定复现。产品经理要求流式与非流式内容一致，均为 `{"nested":{"n":42}}`，其中 `n` 为整数 42 且无额外字段。

**请求构造**：
- 逐字段采用随附脚本 `messages_request(model, True)`，与 K71 的原始请求体唯一差异为 `stream=true`；HTTP `Accept` 相应为 `text/event-stream`；
- 保留同一 user、`max_tokens=1024`、`output_config.effort=low` 和完整嵌套 Schema；`model` 环境注入，其余参数不注入；
- 按 `content_block_start` 的初始 text 和各 index 的 `text_delta` 聚合正文，收集 `message_stop`、`stop_reason` 与 usage。

**断言**：
1. HTTP 200，响应 `Content-Type` 包含 `text/event-stream`；
2. 收到 `message_stop`；
3. 聚合正文为合法 JSON，且严格等于 `{"nested":{"n":42}}`，与 K71 非流式内容一致；
4. `nested.n` 类型严格为 `int`，根对象与 `nested` 无额外字段。

**判定矩阵**：
- HTTP 非 200、非 SSE Content-Type、缺少 `message_stop` → FAIL；
- 聚合正文为空、JSON 非法、结构或值与 K71 不一致 → FAIL；
- `n` 非整数或出现额外字段 → FAIL；
- 完整流式结束且聚合对象严格符合预期 → PASS。

**设计决策记录**：
- **独立执行流式场景**：不依赖 K71 的运行结果，以同一期望对象直接判定，避免跨用例共享状态。
- **同时校验协议完整性与内容**：仅有 HTTP 200 不足以证明流式成功，必须确认 SSE 类型和 `message_stop`。
- **按块索引聚合**：保留初始 text 与各 `text_delta` 的顺序，防止只取最后一帧导致误判。

**注意事项**：
- 本用例仅登记 P1，不带优先级 decorator；`stop_reason` 和 usage 仅留证，不增加产品经理未提出的内容限制。
- 无新增数据文件；请求超时沿用 `api_client.timeout`。

### test_responses_apply_patch_custom_tool_call_agdc2_150 (K73)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_apply_patch_custom_tool_call_agdc2_150`
- **优先级**：P1（仅登记；用户明确不添加 pytest 优先级 marker）
- **marker**：`k_customer_issue` / `KimiK31`
- **协议**：Responses（`/v1/responses`，流式 SSE）
- **工单号**：AGDC2-150（拼接于方法名）

**背景**：官 key 的 `apply_patch` 响应包含 `custom_tool_call`、`call_id` 和补丁 `input`；被测渠道却把补丁放进普通回复正文，客户端没有收到工具调用事件。产品经理要求补丁只通过工具调用参数返回，不得泄漏到普通正文。

**请求构造**：
- `input` 为 `Use the apply_patch tool to emit the following exact patch. Do not execute any other action.\n` 加随附脚本 PATCH；
- PATCH 原文为 `*** Begin Patch\n*** Add File: kimi-test.txt\n+ALIY-KIMI-84\n*** End Patch`；
- `store=false`、`stream=true`、`max_output_tokens=1536`、`reasoning.effort=low`；工具为 `type=custom`、`name=apply_patch`、`description=Return a patch as text.`，format 为 `type=grammar`、`syntax=lark`、`definition=start: /[^\x00]+/`；
- `model` 环境注入，其余参数不注入；直接发 `/v1/responses`，补丁仅作载荷，不执行。

**断言**：
1. HTTP 200，收到 `response.completed` 且 `response.status=completed`；
2. 最终 output（缺失时回退 `response.output_item.done`）中存在**同一个**工具调用项同时满足：`type=custom_tool_call`、`name=apply_patch`、`call_id=apply_patch_0_c1aa7ce1`、`input.strip()` 等于完整 PATCH；
3. 普通 message/output_text 及 `response.output_text.delta` 中不含 `*** Begin Patch` 或完整 PATCH。

**判定矩阵**：
- HTTP 非 200、缺少 `response.completed` 或终态异常 → FAIL；
- 没有 `custom_tool_call`、工具名错误、`call_id` 不符、补丁 input 缺失或不完整 → FAIL；
- 工具调用正确但补丁同时出现在普通正文 → FAIL；
- 同一调用项全部字段匹配且普通正文无补丁 → PASS。

**设计决策记录**：
- **同一 item 全字段匹配**：防止一个调用提供正确 `call_id`、另一个调用提供补丁而被误拼成通过。
- **call_id 按用户明确值断言**：采用 `apply_patch_0_c1aa7ce1`，不自行放宽为任意非空值。
- **普通正文不要求为空**：产品经理禁止的是补丁落入正文，不禁止其他正常说明文本，因此只断言补丁标记和完整 PATCH 不出现。
- **input 采用脚本口径**：使用 `.strip()` 比较，允许首尾空白，不改变补丁本体。

**注意事项**：
- 本用例仅登记 P1，不带优先级 decorator；补丁文本不会写入文件或执行。
- 当前“只有普通正文、没有工具调用事件”的缺陷形态应 FAIL，协议修复后转 PASS；无新增数据文件。

### test_responses_input_audio_rejected_agdc2_168 (K74)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_input_audio_rejected_agdc2_168`
- **优先级**：P1（仅登记，沿用 K71-K73 不添加 pytest 优先级 marker 的现行方式）
- **marker**：`k_customer_issue` / `KimiK31`
- **协议**：Responses（`/v1/responses`，非流式）
- **工单号**：AGDC2-168（拼接于方法名）

**背景**：客户直连报告显示，Responses 请求携带完整 WAV `input_audio` 时，渠道返回 HTTP 200 和 `NO_MEDIA`，音频块被静默剥离；官方与产品经理要求按官 key 返回 HTTP 400，错误文案为 `unknown content part type: "input_audio"`。开发分析进一步确认问题归属在 Nexus 协议转换层，而不是模型自然理解失败。

**请求构造**：
- `model` 环境注入，`max_output_tokens=2048`，非流式 `/v1/responses`；
- `input` 仅一条 user 消息：`input_text` 使用报告原提示词“这条消息里我附了什么媒体文件？只说一句：收到什么类型；没收到就只回答 NO_MEDIA”，随后为 `input_audio`；
- 音频使用 Python 标准库 `wave` 在内存生成：0.6 秒、16kHz、单声道、16-bit PCM、440Hz 正弦波，WAV 共 19,244 字节，Base64 共 25,660 字符，与报告规格一致；不写临时音频文件；
- `input_audio.format="wav"`，其余参数不注入；原始追溯 Request ID 为 `202612110813587296275528268d9d66g7sheur`。

**断言**：
1. HTTP 400；返回 200（尤其 `NO_MEDIA` 静默剥离）即为缺陷复现；
2. `error.type` 必须为 `invalid_request_error`；
3. `error.message` 必须包含 `unknown content part type: "input_audio"`；同时校验 WAV 字节数、Base64 长度和音频头参数，避免测试数据本身失效。

**判定矩阵**：
- HTTP 200、请求异常或非 400 → FAIL；
- HTTP 400 但错误体非 JSON、错误类型不符或错误文案未定位 `input_audio` → FAIL；
- HTTP 400、`invalid_request_error` 且包含官方内容块类型文案 → PASS。

**设计决策记录**：
- **只覆盖完整有效音频场景**：报告另有空 `data` 场景，但本用例按用户“一个有效测试用例”的要求，只验证完整 WAV 的类型拒绝，不扩展为空串、缺字段或其他媒体形态；
- **不依赖真实外部音频文件**：使用标准库生成合法 WAV，避免临时文件清理和路径差异，规格与报告一致；
- **状态码与文案同时校验**：仅 400 不能证明错误归因正确，必须同时定位 `input_audio` 和 `invalid_request_error`；
- **K 类独立性**：不迁移 K34 的媒体判据或 GLM 模型预期，只使用 AGDC2-168 当前请求与产品经理口径。

**注意事项**：
- 本用例仅登记 P1，不带优先级 decorator；请求超时沿用 `api_client.timeout`；
- 无需用户提供真实音频文件，内存生成即满足测试需要；若后续要求验证真实语音识别内容，应另行提供原音频并新增独立用例。

### test_chat_json_schema_stream_agdc2_164 (K75)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_chat_json_schema_stream_agdc2_164`
- **优先级**：P1（仅登记，沿用 K71-K74 不添加 pytest 优先级 marker 的现行方式）
- **marker**：`k_customer_issue` / `KimiK31`
- **协议**：Chat Completions（`/v1/chat/completions`，流式 SSE）
- **工单号**：AGDC2-164 / HS1E-FMT-005

**背景**：客户原始“不通过”项同时包含 JSON Schema 不合规和同一条流 chunk id 不一致。复测报告显示 Chat 路径结构化能力正常，因此本用例是官方行为回归守护，不把未复现的缺陷写成错误预期。

**请求构造**：
- `response_format.type=json_schema`，`json_schema.name=person`、`strict=true`、`reasoning_effort=low`、`max_completion_tokens=4096`；
- person schema 恰好要求 name/age/level/address/tags 五键，根对象和 address 均 `additionalProperties=false`，`level` 仅 gold/silver，address 仅 city/zip；`stream=true`、`stream_options.include_usage=true`；model 环境注入，其余参数不注入。

**断言**：
1. HTTP 200 且收到 `[DONE]`；
2. 所有非空 chunk id 集合大小必须为 1，禁止同一条流 id 漂移；
3. 聚合正文必须为无 markdown 包裹的裸 JSON：name 含张三、age=28、level∈gold/silver、address.city 含北京、address.zip 为字符串、tags 为字符串数组；
4. 键集合恰好五项，address 仅含 city/zip，`error_events` 与状态错误均为空。

**判定矩阵**：
- HTTP 非 200、缺 `[DONE]`、chunk id 多于一个或存在错误事件 → FAIL；
- JSON 非裸对象、五键不符、字段名漂移、address 缺失/平铺或嵌套字段类型错误 → FAIL；
- Schema 全部合规且 id 唯一 → PASS。

**设计决策记录**：
- **仅纳入原始不通过项**：不新增其他 JSON 场景，严格复用 FMT-005 请求与判据；
- **按官方行为而非缺陷文案断言**：目标是结构化输出真正生效，不能只验证 HTTP 200；
- **嵌套字段单独校验**：禁止把 city/zip 平铺为其他键，兼容官方值但拒绝额外字段。

**注意事项**：
- 本用例仅登记 P1，不带优先级 decorator；请求超时沿用 `api_client.timeout`；
- 不要求具体完成 token 数或固定 tags 内容值，避免超出客户 judge 的类型约束。

### test_messages_json_schema_nonstream_agdc2_164 (K76)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_messages_json_schema_nonstream_agdc2_164`
- **优先级**：P1（仅登记，沿用 K71-K74 不添加 pytest 优先级 marker 的现行方式）
- **marker**：`k_customer_issue` / `KimiK31`
- **协议**：Anthropic Messages（`/v1/messages`，非流式）
- **工单号**：AGDC2-164 / HS1E-FMT-008

**背景**：客户实测 `output_config.format` 被静默剥离，`level` 被 `membership_level`、`zip` 被 `postal_code` 替换，且出现 markdown 代码围栏。开发分析要求将 Messages 的 `output_config.format` 映射为 Chat 的 `response_format.json_schema`，所以断言必须证明 Schema 已执行，而非仅验证可返回文本。

**请求构造**：
- `output_config.effort=low`、`format.type=json_schema`、原 person schema、`max_tokens=4096`，非流式 `/v1/messages`；
- 提示词与 schema 与客户脚本一致；model 环境注入，其余参数不注入。

**断言**：
1. HTTP 200，正文为无 markdown 包裹的合法 JSON 对象；
2. name 含张三、age=28、level∈gold/silver、address.city 含北京、address.zip 为字符串、tags 为字符串数组；
3. 键集合恰好五项，address 仅含 city/zip；禁止 membership_level/member_level/postal_code 等额外或平铺字段。

**判定矩阵**：
- HTTP 非 200、非 JSON、带代码围栏、键名漂移、嵌套结构错误或额外字段 → FAIL；
- 五键、类型、枚举、嵌套及字段值符合客户 judge → PASS。

**设计决策记录**：
- **按开发整改映射验证执行结果**：不能用 4xx 过渡方案替代当前的严格 Schema 目标；
- **裸 JSON 强制**：不允许用正则从 markdown 中提取 JSON 后误判通过；
- **独立用例**：只使用 FMT-008 当前请求与判据，不迁移其他 K 用例的 Schema 或模型预期。

**注意事项**：
- 本用例仅登记 P1，不带优先级 decorator；请求超时沿用 `api_client.timeout`；
- 不验证与 Schema 无关的文本质量或生成风格。

### test_messages_json_schema_stream_agdc2_164 (K77)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_messages_json_schema_stream_agdc2_164`
- **优先级**：P1（仅登记，沿用 K71-K74 不添加 pytest 优先级 marker 的现行方式）
- **marker**：`k_customer_issue` / `KimiK31`
- **协议**：Anthropic Messages（`/v1/messages`，流式 SSE）
- **工单号**：AGDC2-164 / HS1E-FMT-009

**背景**：流式 `output_config.format` 被无视时，`level` 出现三种不同写法，`address` 直接丢失并平铺为 `city/postal_code`。整改要求与非流式一致：将 `output_config.format` 映射到 Chat `response_format.json_schema`，并确保流式聚合结果与状态机均正常。

**请求构造**：
- 与 K76 相同的 person schema、`output_config.effort=low`、`max_tokens=4096`；
- `stream=true`、`Accept=text/event-stream`，按 content block start/text_delta 聚合正文；model 环境注入，其余参数不注入。

**断言**：
1. HTTP 200 且收到 `message_stop`；
2. 聚合正文为无 markdown 包裹的合法 JSON，五键及嵌套 address 完全合规；
3. name 含张三、age=28、level∈gold/silver、address.city 含北京、address.zip 为字符串、tags 为字符串数组；
4. `error_events` 与块索引回退均为空。

**判定矩阵**：
- 非 200、缺 `message_stop`、存在错误事件或块索引回退 → FAIL；
- JSON 非法、字段漂移、address 缺失/平铺、键集合或类型错误 → FAIL；
- 流式正文与非流式严格 Schema 一致且状态机完整 → PASS。

**设计决策记录**：
- **同时校验内容与协议状态机**：仅 JSON 合规不足以证明流式成功，必须检查 `message_stop` 和错误事件；
- **按块索引聚合**：保留初始 text 与各 text_delta 的顺序，避免只取末帧而误判；
- **独立判据**：不依赖 K76 的运行结果，以同一期望对象直接判定流式场景。

**注意事项**：
- 本用例仅登记 P1，不带优先级 decorator；请求超时沿用 `api_client.timeout`；
- 不要求固定 chunk 数或具体 reasoning_tokens 数值，避免超出原始判据。

### test_clear_preserve_thinking_rejection_probability_agdc2_163 (K78)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_clear_preserve_thinking_rejection_probability_agdc2_163`
- **优先级**：P0，slow 概率放大场景
- **marker**：`k_customer_issue` / `KimiK31` / `p0` / `slow`
- **协议**：Chat Completions（`/v1/chat/completions`，非流式）
- **追溯**：上游 request id `2026121014222817964085163001085`

**背景**：客户上游错误为 `Validation: Unsupported parameter(s): clear_thinking, preserve_thinking`。问题不是必现，复测 10 发可 HTTP 200，但约 1% 概率被拦截，量大后拦截数量增加，因此需要以循环请求放大低频问题。

**请求构造**：
- `model` 环境注入，仅一条 user 消息「请只回复 OK」；
- A 组 `clear_thinking=true`、`preserve_thinking=false`（清除历史而不保留）；B 组 `clear_thinking=false`、`preserve_thinking=true`（保留历史且不清除），其余采样与生成参数不注入；
- 每组各 100 次串行请求，合计 200 次，间隔 500ms，不并发、不通过重试掩盖真实拦截。

**断言**：
1. 每次请求必须为 HTTP 200；
2. 任一请求出现 `Unsupported parameter(s)` 且同时包含 `clear_thinking`、`preserve_thinking` 时，即判客户问题复现并 FAIL；
3. 其他非 200 响应同样 FAIL，并记录命中轮次、request id、error.type、原始错误及响应片段。

**判定矩阵**：
- 200 次全部 HTTP 200 → PASS；
- 任一次出现目标 400 或其他非 200 → FAIL，命中轮次和错误证据一并保留；
- 请求异常 → FAIL，并停止继续发起后续请求，避免掩盖失败。

**设计决策记录**：
- **概率放大而非单次判定**：200 次串行可覆盖低频拦截，间隔 500ms 避免突发流量影响概率形态；
- **两组相反语义独立构造**：A 组清除且不保留，B 组保留且不清除，避免同时打开相反开关而混淆场景。
- **精确识别目标错误**：目标 400 必须同时包含两个参数字段和 `unsupported parameter`，防止把无关错误文案混为当前问题；
- **不弱化其他异常**：其他非 200 也判失败，确保概率验证不会把新的服务异常漏掉；
- **失败即停止**：命中后不再继续请求，减少无效消耗并保留第一现场。

**注意事项**：
- 本用例为 slow 场景，完整执行约 100 秒间隔等待，另加模型响应时间；
- 不使用真实远端重试来“修复”概率问题，测试目标是识别并阻断回归，而非证明每次运行都会复现。

### test_usage_top_level_cached_tokens_agdc2_181 (K79)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_usage_top_level_cached_tokens_agdc2_181`
- **优先级**：P0
- **marker**：`k_customer_issue` / `KimiK31` / `p0`
- **协议**：Chat Completions（流式 + 非流式）
- **追溯**：缓存写入 request id `2026121513384664202899811102350`；缓存命中 request id `2026121513385035689005897497127`；官方命中 request id `chatcmpl-6b20d252cd19ed85636c2984`

**背景**：客户计费对账按 Moonshot 官方行为从流式 `usage` 顶层读取 `cached_tokens`。我方缓存命中时只在 `usage.prompt_tokens_details.cached_tokens` 返回值，顶层字段缺失，导致客户读取失败。官方命中响应的顶层 `cached_tokens=1536` 与嵌套值一致。按产品经理补充口径：命中时顶层与嵌套 `cached_tokens` 均须存在且一致；未命中/无缓存时两处字段均移除；同时去除 `template_cached_tokens`、所有流式 chunk 的 `logprobs` 及独立 usage 帧 `usage` 对象内的 `prompt_cache_options`。

**请求构造**：
- `model` 环境注入，`temperature=1`、`reasoning_effort=low`、`prompt_cache_options={"mode":"implicit","ttl":"5m"}`；
- system 为约 3200 字企业产品资料长文本，user 为「用一句话介绍你自己。」；
- 流式请求增加 `stream=true`、`stream_options.include_usage=true`；非流式请求 `stream=false`，不注入其他生成参数；
- 按运行与协议生成唯一长前缀，两种协议分别连续执行冷写和同参数命中，共四轮，不等待 TTL，不注入采样覆盖；冷写 `cache_write_tokens` 仅作观察，不阻断后续命中轮，实际命中以第二轮 `prompt_tokens_details.cached_tokens>0` 为准。

**断言**：
1. 四轮均 HTTP 200，流式收到 `[DONE]`，每个协议的冷写必须先有有效 `cache_write_tokens>0`，命中流包含 `finish_reason`、finish 的 `choices[].usage` 和 `choices=[]` 独立 usage 帧；
2. 命中时 `prompt_tokens_details.cached_tokens` 必须为大于 0 的整数，证明确实发生缓存命中；
3. 独立 usage 帧、finish/choice usage 以及非流式响应中，`usage.cached_tokens` 必须为整数且严格等于 `prompt_tokens_details.cached_tokens`；
4. 未命中/无缓存时，顶层 `usage.cached_tokens` 与 `usage.prompt_tokens_details.cached_tokens` 均不得下发；
5. 不得出现 `template_cached_tokens`、所有流式 chunk 的 `logprobs`，以及独立 usage 帧的顶层 `prompt_cache_options`。

**判定矩阵**：
- 两种协议均命中且顶层与嵌套值完全一致、未命中字段缺失且指定扩展字段均移除 → PASS；
- 顶层字段缺失、类型错误、与嵌套值不一致、未形成有效命中、未命中仍下发 cached_tokens，或仍出现 template_cached_tokens/logprobs/prompt_cache_options → FAIL；
- 缺独立 usage 帧、finish 帧或其 `choices[].usage`、`[DONE]` 或非 200 → FAIL。

**设计决策记录**：
- **两处 usage 均按原始报文验收**：finish 的 `choices[].usage` 与独立 usage 帧都必须存在并同检；不限制 `finish_reason` 必须为 `stop` 或 `tool_calls`，不改变请求体；
- **冷写计量降级为观察**：每次运行及每种协议使用不同唯一前缀，`cache_write_tokens` 缺失或为 0 仅记录，不阻断后续命中断言；是否真正命中由第二轮 `prompt_tokens_details.cached_tokens>0` 证明，防止以冷写计量代替命中验证；
- **命中是前置条件**：只有嵌套 cached_tokens>0 才进行顶层字段兼容性判定，避免冷写把字段问题掩盖；
- **非流式同步核查**：按问题原文“建议一并核查补齐”增加独立冷写/命中两轮，不以流式结果替代；
- **按 PM 最新字段口径验收**：冷写 `prompt_tokens_details.cache_write_tokens` 仅观察、不阻断命中；命中时补齐顶层 cached_tokens，未命中时两处 cached_tokens 均移除；`template_cached_tokens`、所有流式 chunk 的 `logprobs` 以及独立 usage 帧 `usage` 对象内的 `prompt_cache_options` 均按移除处理，不要求固定具体 token 数值。

**注意事项**：
- 本用例不验证 TTL 过期，不添加 slow 等待；
- 原始长文附件未随问题提供，system 按给定约 3200 字企业资料形态重建，其余参数只使用问题原文明确给出的值。

### test_streaming_tool_loop_f1_schema_exact_receipt_agdc2_110 (K80)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_streaming_tool_loop_f1_schema_exact_receipt_agdc2_110`
- **优先级**：P0
- **marker**：`k_customer_issue` / `KimiK31` / `p0`
- **协议**：Chat Completions 流式（两步闭环）
- **追溯**：PDF 第 17 页，第一步 request id `2026113010131251384101967946088`、第二步 request id `2026113010131416577926582356692`

**背景**：`image_zixiong.png` 中唯一 P0 失败为“工具调用闭环 / 流式”，现象是最终回答与确定性样例的预期不符。静态预期 receipt 为 `09e437328538a15baa685b88`。本用例同时验证动态触发一致性 F1、工具参数 JSON Schema 准确率及最终正文原文全等。

**请求构造**：
- 第一步使用 PDF 原始动态请求：`max_completion_tokens=16384`、`reasoning_effort=low`、`stream=true`、`stream_options.include_usage=true`、`tool_choice=required`；
- `record_probe` 的 Schema 为 `additionalProperties=false`：根对象仅允许 `location/count/enabled`，`location` 仅允许 `city`，且 `city=Beijing`；
- 第二步按原失败结构动态回填第一步实际 assistant 正文、思考与工具调用，`tool_choice=none`；工具结果静态为 `{"receipt":"09e437328538a15baa685b88"}`，`tool_call_id` 使用第一步实际 ID；
- 不注入 temperature、top_p、response_format 等未提供参数。

**断言**：
1. 两步均 HTTP 200 且收到 `[DONE]`；第一步 `finish_reason=tool_calls`，第二步 `finish_reason=stop`；
2. 第一步恰好一次 `record_probe`，即触发一致性 F1=1.0；
3. `function.arguments` 可解析为 JSON 对象，且严格等于 `{"count":0,"enabled":false,"location":{"city":"Beijing"}}`：`count` 必须为 JSON integer 0、`enabled` 必须为 JSON boolean false、`location.city` 必须为 JSON string，禁止以 0/1 数值或布尔值混用替代；无额外字段，Schema 准确率 100%；
4. 第二步无新工具调用，最终拼接正文严格等于 `09e437328538a15baa685b88`，不 Trim、不解析或接受 JSON 包装。

**判定矩阵**：
- 两次调用次数、工具名和参数全等 → F1=1.0、Schema=100%；
- 最终正文与静态 receipt 原文全等 → PASS；
- 少调用、多调用、工具名或参数错误、额外字段、非 stop、产生新调用或正文任何差异 → FAIL。

**设计决策记录**：
- **动态 ID 与思考不硬编码**：第二步使用实际返回的 ID、正文和 reasoning_content，不套用历史失败样本中的动态值；
- **Schema 与正文分开验收**：工具参数按 JSON 值比较，正文按原始字符串比较，避免对象键序或空白差异掩盖内容错误；
- **静态样例原文全等**：不接受 `{"receipt":"..."}` 包装、引号、Markdown、解释文字、前后空格或换行；
- **其他失败不纳入**：仅处理图片标记的 P0 场景，不扩展为其他失败等级用例。

**注意事项**：
- PDF/图片未定义 F1 的批次聚合公式，本用例只计算该确定性单次触发场景，目标为 1.0/100%，不虚构宏平均或置信区间；
- 原报告中的 `Trim()` 比较被有意收紧为原文全等。

### test_early_tool_error_usage_receipt_agdc2_189 (K81)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_early_tool_error_usage_receipt_agdc2_189`
- **优先级**：P0
- **marker**：`k_customer_issue` / `KimiK31` / `p0`
- **协议**：Chat Completions 流式请求；兼容 Decode 500 JSON，以及 200 SSE 无终态或以 length 结束的异常形态
- **追溯**：AGDC2-189 工具调用异常提前结束后的 usage 与缓存计量回执缺失问题

**背景**：长前缀与多轮工具历史下，`tool_choice=required` 配合较小输出预算会导致生成异常提前结束。真实复测出现的形态包括：HTTP 500 JSON 的 `Decode worker failed to start`，缓存写入头与 usage 均缺失；HTTP 200 SSE 在无 `finish_reason` 时直接 `[DONE]`，有缓存写入头但没有最终 usage；以及 HTTP 200 SSE 以 `finish_reason=length` 结束，最终 usage 完整且缓存头体一致。前两者的 usage 缺失是缺陷，最后一类证明 length 也可以是异常提前结束的有效回执形态。回归目标是保留异常现场并补齐对外计量回执，而不是接受正常 stop/tool_calls 或完整工具调用。

**请求构造**：
- `model` 环境注入；system 使用每次运行唯一的 `K81-<uuid>` 标记及 16 段企业资料长前缀；
- messages 依次为用户天气提问、带 `get_weather` 调用的 assistant 历史、对应 tool 结果、用户追问「上海呢」；
- 保留 `tool_choice=required`、`max_completion_tokens=16`、`stream=true`、`stream_options.include_usage=true`；
- 保留 `prompt_cache_options={"mode":"implicit","ttl":"5m"}`，并设置每次运行唯一的 `prompt_cache_key=agdc189-<uuid>`；
- 工具为 `get_weather(city:string)`，不注入 temperature、top_p、reasoning_effort 或其他未提供参数；单次请求，不重试。

**断言**：
1. HTTP 状态仅允许 500 或 200，且必须分别符合以下目标异常形态；
2. 500 分支：错误体为合法 JSON，包含 `error` 对象，`error.type=server_error`、`error.code=decode_worker_failed_to_start`，`error.message` 包含 `required tool call is missing or incomplete`；
3. 200 分支：响应为可解析 SSE 且收到 `[DONE]`，`finish_reason` 仅允许缺失或 `length`，不得出现 `stop`、`tool_calls`、`server_interrupted` 等其他终态；聚合工具调用碎片后不存在带 id、函数名及合法 JSON 对象参数的完整工具调用；
4. 两种分支的响应头 `Msh-Usage-Cache-Write-Tokens-5m` 均必须存在且可解析为大于 0 的整数；
5. 500 分支从错误体顶层读取 usage，200 分支从最后一个含顶层 usage 的 SSE 帧读取最终 usage；usage 必须存在且 `prompt_tokens` 为大于 0 的整数；
6. `usage.prompt_tokens_details.cache_write_tokens` 必须为大于 0 的整数，并与 5m 缓存写入响应头严格一致；
7. 请求超时、连接异常、目标形态不成立、非法响应帧、响应头或 usage 缺失、计量为 0 或头体不一致均判 FAIL。

**判定矩阵**：
- Decode 500，或 200 SSE 无 `finish_reason` / 以 `length` 结束的异常形态成立，且缓存写入响应头与最终 usage 均存在、为正数并严格一致 → PASS；
- 目标异常形态成立，但响应头或 usage 缺失、写入量为 0、prompt_tokens 非正数或头体不一致 → 当前缺陷复现，FAIL；
- 200 SSE 出现非 `length` 的 `finish_reason` 或完整工具调用，说明已转为正常完成或其他中断形态 → FAIL，不得把它当作本用例通过；
- 其他 4xx/5xx、500 错误码或文案变化、200 非 SSE、缺少 `[DONE]` → 场景偏离指定契约，FAIL；
- 请求异常或超时 → FAIL，不自动重试，不用后续成功请求掩盖第一现场。

**设计决策记录**：
- **兼容异常形态而非任意状态**：500 必须是指定 Decode 错误；200 允许无 `finish_reason` 或 `length`，但必须无完整工具调用；`stop`、`tool_calls`、`server_interrupted` 等其他终态不会被误收；
- **异常形态与计量回执分层断言**：先证明请求确实提前终止，再独立检查缓存计量；提前终止不能成为丢弃 usage 的理由；
- **头体独立核验**：响应头和 `usage.prompt_tokens_details.cache_write_tokens` 分别检查正整数，再检查相等，防止只有一处有值或两处为 0 时误判通过；
- **唯一冷前缀**：system 标记与 `prompt_cache_key` 均含本次运行 UUID，避免复用历史缓存把冷写场景变成命中场景；
- **只覆盖指定触发分支**：`maxLength=1` Schema 曾用于辅助复测同一 Decode 错误，但不加入 K81 请求矩阵，避免把不同触发条件混入当前多轮历史用例；
- **黑盒边界明确**：接口测试只能验证对外响应头与 usage，不能直接读取内部计费日志，因而不宣称验证“没收到缓存回执”告警已经消除。

**注意事项**：
- 早期真实 200 SSE 曾出现缓存写入头为正数但最终 usage 缺失，500 探针则头与 usage 均缺失，因此缺陷未修复时应失败；后续 length 响应已提供完整 usage，按兼容口径应通过；
- 200 分支只把最后一个顶层 `usage` 对象作为最终计量，不把 reasoning chunk 或 `[DONE]` 当作 usage；
- 长前缀复测可能出现读取超时，超时同样是需要保留的异常证据，不通过重试改变判定。

### test_schema_tool_error_server_interrupted_agdc2_189 (K82)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_schema_tool_error_server_interrupted_agdc2_189`
- **优先级**：P0
- **marker**：`k_customer_issue` / `KimiK31` / `p0`
- **协议**：Chat Completions 流式请求；兼容 500 JSON 与 200 SSE 两种传输形态
- **追溯**：AGDC2-189 开发整改方案——异常时以 `server_interrupted` 标识中断，同时返回实际输入、输出及缓存用量

**背景**：K81 覆盖原始异常现场的 usage 兜底，K82 则针对可主动构造的工具参数异常单独验收新中断契约。`get_weather.city` 的 `maxLength=1` 与 `tool_choice=required` 组合可制造参数不完整，避免完全依赖自然聊天历史触发。新用例不接受旧 `decode_worker_failed_to_start` 或无终态 `[DONE]` 作为修复完成证据，必须出现明确的 `server_interrupted`，并同时提供完整用量。K81 保持原有用例不变。

**请求构造**：
- `model` 环境注入；system 使用每次运行唯一的 `K82-<uuid>` 标记及 16 段企业资料长前缀；
- user 为「北京今天天气怎么样？」；工具仅 `get_weather`，参数根对象 required `city`，且 `city.type=string`、`city.maxLength=1`；
- 保留 `tool_choice=required`、`max_completion_tokens=32`、`stream=true`、`stream_options.include_usage=true`；
- 保留 `prompt_cache_options={"mode":"implicit","ttl":"5m"}`，动态 `prompt_cache_key=agdc189-k82-<uuid>` 制造冷写；
- 不注入 temperature、top_p、reasoning_effort 或其他未提供参数；单次请求，不重试。

**断言**：
1. 仅接受 HTTP 500 JSON 或 HTTP 200 SSE；其他状态码直接 FAIL；
2. 500 分支：必须为合法 JSON 且包含 `error` 对象，`error.code=server_interrupted`；
3. 200 分支：必须解析到 SSE 数据帧并收到 `[DONE]`，`finish_reason` 或 `error.code` 至少一处明确为 `server_interrupted`；
4. 200 分支不得出现任何非 `server_interrupted` 的 `finish_reason`，聚合后不得形成带 id、函数名和合法 JSON 对象参数的完整工具调用；
5. 两种分支均要求 `Msh-Usage-Cache-Write-Tokens-5m` 为正整数；
6. 最终 usage 必须存在：`prompt_tokens>0`、`completion_tokens>=0`，两者均为整数，`total_tokens` 必须严格等于二者之和；
7. `usage.prompt_tokens_details.cache_write_tokens` 必须为正整数，并与缓存写入响应头严格一致；
8. 请求异常、非法 JSON/SSE、旧 Decode 错误码、无终态、缺中断标识、缺 usage、总量不符或缓存头体不一致均 FAIL。

**判定矩阵**：
- 500 的 `error.code=server_interrupted`，且完整 usage 和缓存头体一致 → PASS；
- 200 SSE 在 `finish_reason` 或 `error.code` 明确 `server_interrupted`，收到 `[DONE]` 且完整 usage 和缓存头体一致 → PASS；
- 返回旧 Decode 错误码、200 无 `finish_reason` 提前结束，或仅补 usage 但没有 `server_interrupted` → 不符合新修复契约，FAIL；
- 出现 `stop`、`tool_calls`、`length` 等其他终态或完整工具调用 → FAIL；
- `completion_tokens` 缺失或为负、`total_tokens` 不等于输入输出之和、缓存写入缺失或为 0 → FAIL。

**设计决策记录**：
- **独立触发而非迁移 K81 历史**：K82 只使用 `maxLength=1` Schema 触发，不依赖多轮工具历史或自然输出概率，保留 K81 原场景和判据；
- **中断语义先于用量判定**：仅补 usage 而没有 `server_interrupted` 仍判失败，防止旧异常形态被误认为完成整改；
- **兼容传输而非兼容旧错误**：500/200 仅是承载形式，旧错误码、无终态和其他终态均不因其出现而被放宽接受；
- **完整用量闭环**：在 K81 的输入和缓存检查之外，增加非负 `completion_tokens` 及 `total_tokens=prompt+completion`，覆盖开发方案中的实际输出用量；
- **不虚构内部告警验证**：本用例只验证对外中断标识和用量回执，不读取内部计费日志。

**注意事项**：
- 当前用例面向合入 K31 主干后的新行为，旧环境应因缺少 `server_interrupted` 或完整用量而 FAIL；
- mock 验证只用于证明断言逻辑，真实修复仍需由目标环境响应确认；
- 不通过重复请求制造通过结果，异常未触发或传输超时均不能作为修复通过证据。

### test_responses_input_file_pdf_rejected_agdc2_119 (K83)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_input_file_pdf_rejected_agdc2_119`
- **优先级**：P0
- **marker**：`k_customer_issue` / `KimiK31` / `p0`
- **协议**：Responses 非流式请求
- **追溯**：AGDC2-119 图片原始约定及 Kimi 官方当前实测

**背景**：图片原始约定为 Kimi K3.1 不支持 `responses.input_file(PDF)`，应返回 400；渠道曾返回 HTTP 200，且 `input_tokens=98`，附件未进入上下文。使用带 `AGDC2-119 PDF marker` 的最小合法 PDF 请求 Kimi 官方 `kimi-k3.1-pro`，当前实测同样为 HTTP 400，错误类型与错误码均为 `invalid_request_error`，错误信息包含 `responses: unknown content part type: "input_file"`。因此本例以官方 400 为唯一通过形态。

**请求构造**：
- `model` 由运行环境注入，不在代码中保存官方地址或密钥；
- 内存构造最小合法单页 PDF，正文含 `AGDC2-119 PDF marker`，不产生临时附件；
- `input` 为单条 user 消息，内容包含 `input_file(filename=agdc2_119.pdf, file_data=data:application/pdf;base64,...)` 和最小 `input_text` 阅读提示；
- 不注入 `max_output_tokens`、`stream`、temperature、top_p、seed 或其他未提供参数。

**断言**：
1. HTTP 必须为 400；HTTP 200 即使附件被静默丢弃也不接受；
2. 响应必须为合法 JSON 对象，`error.type=invalid_request_error`；
3. `error.code=invalid_request_error`；
4. `error.message` 仅记录原文，不作硬断言，允许不同模型服务使用不同文案；
5. 若返回 200，记录 `usage.input_tokens` 和响应摘要作为附件未进入上下文的辅助证据，但仍判 FAIL。

**判定矩阵**：
- 400 + `error.type/code=invalid_request_error`，无论错误文案是否逐字等于官方 → PASS；
- 200 且仅返回少量输入 token、附件未进入上下文 → FAIL；
- 200 且声称已读取附件 → 仍与官方拒绝行为不一致，FAIL；
- 其他 4xx/5xx 或错误类型/错误码不符 → FAIL。

**设计决策记录**：
- 使用最小合法 PDF 验证内容块类型校验，不依赖原始客户附件是否可解码；
- 不以“返回 200”替代官方契约，也不把静默忽略附件当作兼容；
- 错误文案仅作排查证据，避免不同模型服务的措辞差异造成误报；
- 官方验证与用例执行分离：官方结果用于确定预期，测试请求发送到运行环境指定的目标服务。

**注意事项**：
- 未提供原始 PDF 和原始提示词，因此采用最小合法附件和最小阅读提示，未补造其他请求参数；
- 官方当前行为可能随版本变化，后续若官方正式支持 PDF，需要重新评审本例预期，不得直接放宽为 200。

### test_chat_n_zero_and_n_one_accepted_agdc2_119 (K84)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_chat_n_zero_and_n_one_accepted_agdc2_119`
- **优先级**：P0
- **marker**：`k_customer_issue` / `KimiK31` / `p0`
- **协议**：Chat Completions 非流式请求
- **追溯**：AGDC2-119 图片约定、开发回复及 Kimi 官方当前实测

**背景**：图片中 `n=0` 的原始约定为偏离固定值 1、应拒绝；开发回复则称最终与官方统一，`n=0` 和 `n=1` 均应返回 200。Kimi 官方当前实测结果为：`n=0` 与 `n=1` 均 HTTP 200，均返回恰好 1 个 choice，`message.content="OK"` 且为字符串，`finish_reason="stop"`。因此图片中 `n=0=400` 的旧约定与当前官方不一致，开发回复得到实测支持，本例按官方当前行为验收。

**请求构造**：
- 分别构造 `n=0` 和 `n=1` 两个独立请求；
- 每个请求仅包含 `model`、单条 user 消息 `Reply only OK.` 和 `n`；
- `model` 由运行环境注入；不注入 token 预算、`stream`、temperature、top_p、seed 或其他参数；
- 两种取值均执行，即使 `n=0` 已失败也继续记录 `n=1`，最后统一汇总断言。

**断言**：
1. 两种取值均必须 HTTP 200；
2. 响应必须为合法 Chat JSON 对象；
3. `choices` 必须恰好包含 1 个元素，与官方两种取值均返回单 choice 一致；
4. `choices[0].message.content` 必须为字符串且去除空白后非空，拒绝缺失、`null`、空串、数组或其他类型；
5. `finish_reason=stop`；
6. 任一取值失败不影响另一取值留证，最终任一失败即整个 K84 FAIL。

**判定矩阵**：
- `n=0`：200 + 单 choice + 非空字符串正文 + `stop` → PASS；
- `n=1`：200 + 单 choice + 非空字符串正文 + `stop` → PASS；
- 任一取值返回 400，即使图片旧约定曾要求拒绝 → 与当前官方不一致，FAIL；
- 200 但 `choices=[]`、`content=null`、空正文或正文为数组 → FAIL。

**设计决策记录**：
- 以官方当前实测而不是图片或开发回复单方表述作为最终依据；
- `n=0` 不按旧图片要求 400，避免把历史约定误当永久协议；
- 同时验证 `n=1`，防止修复 `n=0` 时破坏唯一标准合法值；
- 不断言具体 token 数、缓存计量或思考内容，这些不属于当前问题。

**注意事项**：
- 官方实测中两种取值均返回字符串 `OK`，用例只要求非空字符串正文和 `stop`，不额外限制思考内容或 token 数；
- 若目标服务把 `n=0` 当成 0 个 choice，仍与官方当前返回 1 个 choice 的行为不符，应判 FAIL；
- 后续如官方协议重新限制 `n>=1`，需要重新取得官方证据后再修改本例。

### test_chat_token_estimation_within_1m_not_rejected_agdc2_206 (K85)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_chat_token_estimation_within_1m_not_rejected_agdc2_206`
- **优先级**：P0
- **marker**：`k_customer_issue` / `KimiK3` / `p0`
- **协议**：Chat Completions 非流式请求
- **追溯**：AGDC2-206 Chat 入口 token 粗估虚高导致窗内请求被规模性误拒

**背景**：入口对中文/单字重复内容近似按 UTF-8 字节数÷4 估算 token，英文内容约按字符数÷3.5，和真实 tokenizer 存在显著偏差。客户标定真实 999,989 tokens 的请求被入口估算为 1,714,085，并以 1,000,000 阈值返回 `context_length_exceeded`。该输入同时低于 1,000,000 和 1,048,576 两种窗口口径，必须被正常受理，且响应中的 `usage.prompt_tokens` 应继续采用真实计数，而非把粗估结果透传给调用方。

**请求构造**：
- `model` 由运行环境注入，目标为 `kimi-k3.1`；
- system 消息原样为「请从 1 开始逐行连续输出数字，一直数下去，不要停止，不要解释。」；
- user 文本以 `"hello world " * 499935` 构造，保留末尾空格，不做 `strip()`，字符数应为 5,999,220；
- `max_completion_tokens=1024` 按复现请求保留；
- 不注入 `stream`、temperature、top_p、seed 或其他未提供参数；
- 直接发送一次请求，不因 400 重试，以保留入口误拒的原始证据。

**断言**：
1. 标定值 `999,989` 必须同时小于 1,000,000 和 1,048,576，先验证测试前提；
2. HTTP 必须为 200，不能以 1,714,085 或其他粗估值拒绝窗内请求；
3. 不得返回 `context_length_exceeded` 或其他错误对象；
4. `usage.prompt_tokens` 必须为整数且精确等于 `999,989`，不得返回 1,714,085 或其他虚高值；
5. `choices` 必须非空，证明请求被正常受理而非仅返回形式上的空成功；
6. 响应不是合法 JSON、请求异常或任一计数不符均为 FAIL。

**判定矩阵**：
- HTTP 200 + `usage.prompt_tokens=999,989` + 非空 choices → PASS；
- HTTP 400 `context_length_exceeded`（包括估算为 1,714,085）→ FAIL；
- HTTP 200 但 `usage.prompt_tokens=1,714,085` 或其他虚高值 → FAIL，说明只放宽了拒绝阈值而未修正计数；
- 缺少 usage、prompt_tokens 非整数、choices 为空或响应 JSON 无法解析 → FAIL。

**设计决策记录**：
- 采用客户双端已标定的真实 token 数作为固定验收基准，不通过客户端字符数再次估算目标值；
- 同时检查 HTTP 状态和 usage，避免把“仅不再拒绝”误判为问题已修复；
- 保留原始系统提示、重复次数和 `max_completion_tokens`，不通过减少输入或调整预算规避问题；
- 不验证数字输出内容、缓存、耗时或回答质量，这些不属于当前计数缺陷；
- 不以官方行为作为执行前提，测试只发送到运行环境指定的目标服务。

**注意事项**：
- 原始字符串保留末尾空格，避免 `strip()` 改变真实 token 形态；
- 请求约 6 MB 文本，测试日志仅记录重复次数、字符数和标定 token 数，不打印完整报文；
- 若真实服务 tokenizer 或消息封装口径改变，应重新取得双端标定值后同步更新常量，不得直接放宽为任意小於窗口的数值。

### test_stop_sequence_length_limit_five_and_six_agdc2_215 (K86)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_stop_sequence_length_limit_five_and_six_agdc2_215`
- **优先级**：P0
- **marker**：`k_customer_issue` / `KimiK3` / `p0`
- **协议**：Chat Completions 非流式请求
- **追溯**：AGDC2-215 stop 数组数量上限与官方不一致

**背景**：我方旧实现把 stop 数组数量限制为 4，导致合法的 5 个停止序列返回 400。Moonshot 官方文档和实测均允许最多 5 个停止序列，第 6 个才按 `maximum length 5` 拒绝。每个停止序列另有 ≤32 字节限制，但本问题只验证数量上限，不扩展到长度校验。

**请求构造**：
- `model` 由运行环境注入，目标为 `kimi-k3.1`；
- `max_completion_tokens=32` 按复现请求保留；
- 单条 user 消息为「只回答：你好」；
- 放行场景使用 `stop=["stop-a","stop-b","stop-c","stop-d","stop-e"]`；
- 超限场景在其后追加 `stop-f`，形成 6 个元素；
- 不注入 stream、temperature、top_p、seed 或其他参数。

**断言**：
1. 5 个停止序列必须 HTTP 200，不得因旧上限 4 拒绝，且 `choices` 非空；
2. 6 个停止序列必须 HTTP 400；
3. 400 响应必须包含 `error` 对象，且 `error.message` 包含 `maximum length 5`，证明采用的是官方数量上限而不是旧上限 4；
4. 放行场景不得返回错误对象，JSON 顶层必须是对象；
5. 请求异常或响应不是合法 JSON 均为 FAIL。

**判定矩阵**：
- stop 5：HTTP 200 + 非空 choices → PASS；
- stop 6：HTTP 400 + `error.message` 含 `maximum length 5` → PASS；
- stop 5 返回 400 → FAIL，说明旧上限 4 仍在生效；
- stop 6 返回 200 → FAIL，说明上限未执行；
- stop 6 返回 400 但文案为 `maximum length 4` 或其他值 → FAIL，说明拒绝数量口径仍不正确。

**设计决策记录**：
- 同时覆盖合法上限值和超限值，防止只把上限从 4 改成 5 后仍误拒或误放行；
- 不检查实际停止词触发结果，避免把数量校验与生成内容不可控因素混在一起；
- 不扩展到每个停止序列的 32 字节限制，因为用户明确问题仅为数组数量；
- 不以官方验证作为执行前提，仅按已提供的官方行为确定预期。

**注意事项**：
- `max_completion_tokens=32` 不得改成其他预算，以免改变原始复现条件；
- stop 字符串按原始 stop-a 至 stop-e 命名，追加项固定为 stop-f；
- 测试日志仅记录状态码、request id、错误信息和响应截断，不输出密钥。

### test_chat_max_completion_tokens_over_1m_accepted_agdc2_215 (K87)

- **用例**：`tests/test_k_customer_issue.py::TestCustomerIssue::test_chat_max_completion_tokens_over_1m_accepted_agdc2_215`
- **优先级**：P0
- **marker**：`k_customer_issue` / `KimiK3` / `p0`
- **协议**：Chat Completions 非流式请求
- **追溯**：AGDC2-215 Chat 端口 max_completion_tokens 超 1M 放行

**背景**：客户兼容性套件在 Chat 端口请求 `max_completion_tokens=1048577`，我方返回 400 `max_completion_tokens: must be an integer between 1 and 1048576`，而 Responses 端口和 Moonshot 官方均返回 200。该预算是生成上限而非要求必须生成 1M tokens，放行后仍应正常按需生成，不能把超预算简单视为参数错误。

**请求构造**：
- `model` 由运行环境注入，目标为 `kimi-k3.1`；
- 单条 user 消息为「你好」；
- `max_completion_tokens=1048577` 原样保留；
- 不注入 stream、temperature、top_p、seed 或其他参数；
- 直接发送一次请求，不因 400 重试，以保留端口差异证据。

**断言**：
1. 必须 HTTP 200，不得返回 `max_completion_tokens: must be an integer between 1 and 1048576`；
2. 不得返回其他参数错误对象；
3. `choices` 必须非空；
4. `message.content` 或 `reasoning_content` 至少一项非空，证明模型实际生成，而非仅形式上的成功；
5. `usage.completion_tokens` 仅记录实际按需生成值，不要求等于 1048577，也不要求耗尽预算；
6. 请求异常、JSON 无法解析或正文与思考同时为空均为 FAIL。

**判定矩阵**：
- HTTP 200 + 非空 choices + 正文或思考非空 → PASS；
- HTTP 400 `max_completion_tokens: must be an integer between 1 and 1048576` → FAIL；
- HTTP 200 但 choices 为空 → FAIL；
- HTTP 200 但 content 与 reasoning_content 同时为空 → FAIL，无法证明正常生成；
- completion_tokens 小于预算 → 不判失败，只记录实际按需生成值。

**设计决策记录**：
- 同时检查状态码和生成内容，避免把空成功误判为超上限放行；
- 不要求 completion_tokens 达到预算，因为预算只是允许生成的上限，不是目标输出长度；
- 与 K53 的既有边界场景独立，不修改 K53 的状态码和参数判据；
- 不验证 Responses 端口行为，也不重新调用官方接口，预期直接来自用户提供的官方对比结果。

**注意事项**：
- 只覆盖 Chat `/v1/chat/completions`，不扩展到 Responses；
- 不将 `max_completion_tokens` 改为 1048576 或其他值，以确保命中超窗口预算分支；
- 若服务自动调低生成上限，记录其 completion_tokens 即可，不要求与预算相同。

