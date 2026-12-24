"""
测试分类定义

集中管理所有测试分类和测试点定义，避免重复
"""

from typing import Dict

TEST_CATEGORIES = {
    "a_basic": {
        "name": "A. 基础推理能力",
        "criticality": "关键",
        "tests": [
            (
                "A1",
                "单轮对话",
                "发送单条prompt，验证正常生成",
                "single_turn_conversation",
                "P0",
            ),
            (
                "A2",
                "多轮对话",
                "5轮对话，验证上下文保持和连贯性",
                "multi_turn_conversation",
                "P0",
            ),
            (
                "A3",
                "System Prompt",
                "设置系统角色，验证模型遵循程度",
                "system_prompt",
                "P0",
            ),
            (
                "A4",
                "流式输出",
                "stream=true，验证SSE逐token返回",
                "streaming_output",
                "P0",
            ),
            (
                "A5",
                "非流式输出",
                "stream=false，验证完整返回",
                "non_streaming_output",
                "P0",
            ),
            (
                "A6",
                "Temperature 控制",
                "temp=0 vs temp=1.0，验证输出差异",
                "temperature_control",
                "P1",
            ),
            (
                "A7",
                "Top-p/Top-k采样",
                "不同top_p/top_k值，验证多样性控制",
                "top_p_top_k_sampling",
                "P1",
            ),
            (
                "A8",
                "Max Tokens限制",
                "设置max_tokens，验证输出不超限",
                "max_tokens_limit",
                "P0",
            ),
            (
                "A9",
                "Stop Sequences",
                "设置stop token，验证截断",
                "stop_sequences",
                "P1",
            ),
            (
                "A10",
                "Seed 可复现性",
                "相同seed+temp=0，验证输出一致",
                "seed_reproducibility",
                "P1",
            ),
            (
                "A11",
                "多语言能力",
                "中/英/日/韩/法等多语言输入输出",
                "multilingual_capability",
                "P1",
            ),
            (
                "A12",
                "特殊Token处理",
                "含emoji、代码块、数学符号、HTML标签",
                "special_tokens_handling",
                "P1",
            ),
        ],
    },
    "b_advanced": {
        "name": "B. 高级生成功能",
        "criticality": "重要",
        "tests": [
            (
                "B1",
                "思考模式（Thinking）",
                "开启thinking mode，验证返回思考链+最终答案",
                "thinking_mode",
                "P0",
            ),
            (
                "B2",
                "非思考模式（Instant）",
                "关闭thinking，验证无hidden thinking泄漏",
                "non_thinking_mode",
                "P1",
            ),
            (
                "B3",
                "思考模式切换",
                "同一会话内thinking↔non-thinking切换",
                "thinking_mode_switch",
                "P1",
            ),
            (
                "B4",
                "工具调用-单工具",
                "定义单个function，验证模型正确调用并传参",
                "single_tool_call",
                "P0",
            ),
            (
                "B5",
                "工具调用-多工具",
                "定义多个function，验证模型选择正确的工具",
                "multiple_tool_call",
                "P1",
            ),
            (
                "B6",
                "工具调用-并行调用",
                "单次回复中并行调用多个工具",
                "parallel_tool_calls",
                "P2",
            ),
            (
                "B7",
                "工具调用-多步链式",
                "工具结果作为下一步输入，验证3+步链式执行",
                "multi_step_tool_chain",
                "P1",
            ),
            (
                "B8",
                "JSON Mode",
                "response_format=json_object，验证输出合法JSON",
                "json_mode",
                "P0",
            ),
            (
                "B9",
                "结构化输出",
                "JSON Schema约束输出格式，验证字段完整性",
                "structured_output",
                "P0",
            ),
            (
                "B10",
                "Prefix/Suffix约束",
                "指定输出前缀或格式模板，验证遵循度",
                "prefix_suffix_constraint",
                "P2",
            ),
            (
                "B11",
                "reasoning_effort 参数",
                "low/high/max 三档思考强度，不支持的模型告警",
                "reasoning_effort",
                "P1",
            ),
        ],
    },
    "c_multimodal": {
        "name": "C. 多模态能力",
        "criticality": "一般",
        "tests": [
            (
                "C1",
                "单图理解",
                "合成图片+文本提问，验证视觉理解",
                "single_image_understanding",
                "P1",
            ),
            ("C2", "多图对比", "跨图比较", "multi_image_comparison", "P1"),
            (
                "C3",
                "高分辨率图片",
                "真实高清图细节识别",
                "high_resolution_image",
                "P2",
            ),
            ("C4", "图表/OCR", "合成文字OCR", "chart_ocr", "P1"),
            ("C5", "视频理解", "视频文件", "video_understanding", "P2"),
            (
                "C6",
                "代码截图→代码",
                "Flask代码截图识别",
                "screenshot_to_code_flask",
                "P2",
            ),
            ("C7", "多模态工具调用", "图片触发工具", "multimodal_tool_call", "P2"),
            (
                "C8",
                "图片格式兼容性",
                "PNG/JPEG/WebP",
                "image_format_compatibility",
                "P1",
            ),
            (
                "C9",
                "真实图片理解",
                "真实图片描述能力",
                "real_image_understanding",
                "P1",
            ),
            ("C10", "合成4K图片", "大图处理能力", "synthetic_4k_image", "P2"),
            ("C11", "表格OCR", "真实表格截图识别", "table_ocr", "P1"),
            (
                "C12",
                "UI截图生成代码",
                "UI设计图生成代码",
                "screenshot_to_code_ui",
                "P2",
            ),
        ],
    },
    "d_long_context": {
        "name": "D. 长上下文处理",
        "criticality": "重要",
        "tests": [
            ("D1", "短上下文基线", "1K tokens", "short_context_baseline", "P0"),
            ("D2", "中等上下文", "8K-16K tokens", "medium_context", "P1"),
            ("D3", "长上下文", "32K-64K tokens", "long_context", "P1"),
            ("D4", "超长上下文", "128K+ tokens", "super_long_context", "P0"),
            ("D5", "大海捞针", "NIAH", "niah_needle_in_a_haystack", "P0"),
            (
                "D6",
                "上下文边界行为",
                "max_model_len",
                "context_boundary_behavior",
                "P1",
            ),
            ("D7", "超出上下文截断", "截断/拒绝", "context_truncation", "P1"),
            ("D8", "长输出生成", "4K-8K tokens", "long_output_generation", "P1"),
            (
                "D9",
                "超长上下文（非流式）",
                "验证超长上下文请求的非流式输出",
                "super_long_context_create",
                "P1",
            ),
            (
                "D10",
                "超长上下文（流式）",
                "验证超长上下文请求的流式输出",
                "super_long_context_stream",
                "P1",
            ),
            (
                "D11",
                "超长上下文（边界验证）",
                "使用二分法逼近模型最大上下文长度",
                "context_boundary_exact_limit",
                "P1",
            ),
            (
                "D12",
                "超长上下文（思考模式）",
                "验证超长上下文下reasoning_content的可用性",
                "reasoning_content_in_long_context",
                "P0",
            ),
        ],
    },
    "e_stability": {
        "name": "E. 稳定性与边界",
        "criticality": "一般",
        "tests": [
            ("E1", "空输入", "空prompt", "empty_input", "P0"),
            ("E2", "超大输入", "超max_model_len", "oversized_input", "P1"),
            ("E3", "非法参数", "temperature=-1", "invalid_parameters", "P2"),
            (
                "E4",
                "特殊字符注入",
                "SQL/Prompt注入",
                "special_character_injection",
                "P0",
            ),
            ("E5", "并发稳定性", "200+并发", "concurrent_stability", "P1"),
            ("E6", "OOM恢复", "显存耗尽", "oom_recovery", "P1"),
            ("E7", "长时间运行", "24小时", "long_running_service", "P1"),
            ("E8", "请求超时处理", "超时断开", "request_timeout_handling", "P1"),
        ],
    },
    "f_api": {
        "name": "F. API兼容性",
        "criticality": "重要",
        "tests": [
            (
                "F1",
                "OpenAI Chat Completions",
                "/v1/chat/completions 接口兼容",
                "chat_completions_api",
                "P0",
            ),
            (
                "F2",
                "OpenAI Completions",
                "/v1/completions 接口兼容",
                "completions_api",
                "P1",
            ),
            ("F3", "模型列表", "/v1/models 返回可用模型", "models_list", "P0"),
            ("F4", "Usage 统计", "usage 字段准确", "usage_statistics", "P0"),
            ("F5", "错误码规范", "401/400/404 错误码", "error_codes", "P1"),
            (
                "F6",
                "客户端 SDK 兼容",
                "Python openai",
                "client_sdk_compatibility",
                "P0",
            ),
            (
                "F7",
                "OpenAI Responses API",
                "/v1/responses 新一代接口兼容",
                "responses_api",
                "P0",
            ),
        ],
    },
    "g_quality_chat_completions": {
        "name": "G. Chat Completions API 质量评估与回答相关性",
        "criticality": "关键",
        "tests": [
            ("G1", "生成质量", "质量对比", "generation_quality", "P0"),
            ("G2", "生成一致性", "多次生成", "generation_consistency", "P1"),
            ("G3", "幻觉率", "事实错误", "hallucination_detection", "P1"),
            ("G4", "指令遵循度", "格式/角色", "instruction_following", "P0"),
            ("G5", "响应相关性", "问答相关性", "response_relevance", "P0"),
            (
                "G6",
                "编程领域相关性",
                "验证编程问题的回答相关性",
                "response_relevance_programming",
                "P0",
            ),
            (
                "G7",
                "数学领域相关性",
                "验证数学问题的回答相关性",
                "response_relevance_math",
                "P0",
            ),
            (
                "G8",
                "科学领域相关性",
                "验证科学问题的回答相关性",
                "response_relevance_science",
                "P0",
            ),
            (
                "G9",
                "乱码检测",
                "检测输出是否为乱码或无效字符",
                "garbled_text_detection",
                "P0",
            ),
            (
                "G10",
                "无意义回答检测",
                "检测回答是否与问题完全不相关",
                "nonsensical_response_detection",
                "P1",
            ),
            (
                "G11",
                "跨领域相关性",
                "天气/烹饪等领域相关性",
                "cross_domain_relevance",
                "P1",
            ),
            (
                "G12",
                "上下文一致性",
                "多轮对话中验证上下文一致性",
                "conversation_context_consistency",
                "P0",
            ),
            (
                "G13",
                "回答具体性",
                "确保回答不是泛泛而谈",
                "response_specificity_check",
                "P2",
            ),
        ],
    },
    "h_clear_thinking": {
        "name": "H. clear_thinking 参数行为",
        "criticality": "重要",
        "tests": [
            (
                "H1",
                "clear_thinking=true 多轮",
                "显式 clear_thinking=true，验证多轮请求成功且无 thinking 泄漏到后续上下文",
                "clear_thinking_true_multi_turn",
                "P1",
            ),
            (
                "H2",
                "clear_thinking=false 多轮",
                "显式 clear_thinking=false，验证多轮请求成功且历史 thinking 被保留",
                "clear_thinking_false_multi_turn",
                "P1",
            ),
            (
                "H3",
                "clear_thinking 对 prompt_tokens 的影响",
                "对比 true/false 在含历史 thinking 的多轮请求下的 prompt_tokens 差异",
                "clear_thinking_prompt_tokens_difference",
                "P2",
            ),
            (
                "H4",
                "clear_thinking 与 enable_thinking 组合",
                "四种 (enable_thinking, clear_thinking) 组合均可被服务端接受",
                "clear_thinking_enable_combinations",
                "P1",
            ),
            (
                "H5",
                "clear_thinking deployment 能力探测",
                "探测服务端是否真实实现 clear_thinking（pt_false > pt_true），"
                "未生效时记录 WARNING 提示运维/算法团队",
                "clear_thinking_deployment_probe",
                "P1",
            ),
            (
                "H6",
                "clear_thinking 对 reasoning_content 独立字段的处理",
                "assistant 消息以 reasoning_content 字段承载思考时验证 clear_thinking 行为",
                "clear_thinking_reasoning_field",
                "P1",
            ),
            (
                "H7",
                "clear_thinking 与 reasoning_effort 组合",
                "GLM-5.3 等模型核心参数组合，验证参数正交性",
                "clear_thinking_with_reasoning_effort",
                "P1",
            ),
            (
                "H8",
                "多 assistant 边界测试",
                "多条历史 assistant 消息下 last_user_index 边界条件",
                "clear_thinking_multi_assistant_boundary",
                "P2",
            ),
            (
                "H9",
                "clear_thinking 默认行为探测",
                "不传 clear_thinking 时的服务端默认值验证",
                "clear_thinking_default_behavior",
                "P2",
            ),
            (
                "H10",
                "clear_thinking 行为级验证",
                "follow-up 依赖历史思考内容，验证模型是否真的看到历史 thinking",
                "clear_thinking_behavioral_verification",
                "P2",
            ),
            (
                "H11",
                "last_user 之后 assistant 思考保留边界",
                "验证模版 loop.index0 > last_user_index 的保留分支",
                "clear_thinking_after_last_user_boundary",
                "P2",
            ),
        ],
    },
    "k_customer_issue": {
        "name": "K. 反馈问题验证",
        "criticality": "关键",
        "tests": [
            (
                "K1",
                "Pydantic $defs/$ref Schema 工具调用",
                "客户问题复现：thinking+stream+强制tool_choice+Pydantic v2生成的"
                "$defs/$ref JSON Schema 报【$$不兼容】，原样复现请求验证服务端兼容"
                "（工单原始请求含 temperature=0.1——原样保留并豁免全局采样覆盖）",
                "pydantic_schema_tool_call_stream_agdc2_2",
                "P0",
                "thinking+stream+强制 tool_choice 场景下，含 $defs/$ref 引用的 Pydantic v2 Schema 工具调用应正常返回流式 chunks 与合法工具参数",
            ),
            (
                "K2",
                "同一请求循环执行5次返回信息异常",
                "客户问题复现：同一 curl（logprobs+top_logprobs+n+thinking+stream+"
                "X-Cache-Buster）循环执行5次左右出现返回信息异常，原样复现并连续"
                "执行5次（间隔3s），验证每次响应与内容均正常（工单原始请求含 "
                "temperature=1、top_p=0.95——原样保留并豁免全局采样覆盖）",
                "repeated_request_stability_agdc2_3",
                "P0",
                "同一复杂参数请求（logprobs/top_logprobs/惩罚参数/防缓存头）连续执行 5 次，每次均应正常返回流式 chunks 且 finish_reason 合法、正文非空",
            ),
            (
                "K3",
                "Anthropic 协议 prompt cache 未创建",
                "客户问题复现：Anthropic 协议（/anthropic/v1/messages）请求的"
                "cache_creation_tokens 一直为0（未创建缓存），构造带 cache_control "
                "断点的唯一长前缀连发两次，验证第1次创建、第2次命中",
                "anthropic_prompt_cache_creation_agdc2_4",
                "P0",
                "Anthropic 协议请求带 cache_control 断点的唯一长前缀连发两次，第 1 次应创建缓存（cache_creation_tokens>0）、第 2 次应命中",
            ),
            (
                "K4",
                "frequency_penalty=-2 不传 max_tokens 无返回",
                "客户问题复现：fp=-2（合法极值）且不传 max_tokens 时退化重复导致"
                "无界生成、请求一直无返回；修复契约为 fp<0 按 0 处理，输入保持 "
                "-2、不传 max_tokens 连发 3 次（消息各异，间隔3s），断言每次均按"
                "fp=0 预期（预算内返回+自然结束+内容非空）",
                "negative_frequency_penalty_treated_as_zero_agdc2_13",
                "P1",
                "frequency_penalty=-2（合法极值）且不传 max_tokens 时按 fp=0 防御性钳制，请求应在预算时间内自然结束且正文非空",
            ),
            (
                "K5",
                "thinking.type=disabled 后思考未关闭",
                "客户问题复现：disabled 后 reasoning_tokens 仍>0、reasoning_content"
                "照常输出，关思考相关功能全部失效；官方端点实测 disabled 应完全"
                "关闭思考（rt 为空、无思考内容、正文正常，FAQ 与实测不符以实测"
                "为准）。输入保持 disabled、temperature=0.6（官方关思考档唯一"
                "合法温度）连发 3 次（消息各异，间隔3s），断言每次均符合官方"
                "实测预期（无思考内容+rt 为空+正文正常返回+自然结束）",
                "thinking_disabled_suppresses_reasoning_agdc2_7",
                "P0",
                "thinking.type=disabled 应完全关闭思考：无思考内容、reasoning_tokens 为空、正文正常返回且自然结束",
            ),
            (
                "K6",
                "关思考温度档未联动校验",
                "官方契约（kimi-k3）：thinking 与 temperature 档位联动——disabled"
                " 仅允许 0.6（给 1 或 0 报 400 \"only 0.6 is allowed for this "
                "model in non-thinking mode\"）、enabled 仅允许 1（给 0.6 或 0 "
                "报 400 \"only 1 is allowed for this model in thinking mode\"），"
                "客户影响为关思考温度档失效。本用例对 6 个组合各发一次请求，"
                "断言合法组合 200+正文非空、非法组合 400+错误信息含官方文案"
                "（忽略大小写子串）",
                "thinking_temperature_tier_agdc2_8",
                "P0",
                "思考与温度档位联动校验：关思考仅允许 temperature=0.6、开思考仅允许 1，合法组合 200、非法组合 400 且错误信息符合预期文案",
            ),
            (
                "K7",
                "思考强度档位思考长度倒挂（官方 reasoning_effort）",
                "客户问题复现（kimi-k3）：官方思考强度为顶层 reasoning_effort"
                "（K2.x thinking 配置已废弃），K3 恒开思考，思考长度"
                "（reasoning_tokens）随档位递增。只按官方格式传参（无回退），"
                "请求顺序（客户指定）：low→high→max 比对后 max→high→low 再"
                "比对（正逆两轮排除顺序干扰，均按 low<high<max 软对比，"
                "medium 不参与）；最后 medium 顶层 200 放行、medium 嵌套 400"
                "（废弃配置下非法档位，客户指定契约）；间隔3s、内容与温度相同"
                "（temperature=1）；硬断言每次 200+正文非空+自然结束；倒挂/"
                "持平不判失败，仅告警记入报告",
                "thinking_effort_reasoning_length_agdc2_8",
                "P0",
                "官方顶层 reasoning_effort 档位（low/high/max）的思考长度应随档位递增；medium 顶层放行、嵌套 400；倒挂/持平仅告警不判失败",
            ),
            (
                "K8",
                "required+闲聊必须调用工具（客户工单级别）",
                "客户问题复现（kimi-k3）：工单原始问题为 required+"
                "闲聊（Reply with exactly: OK）下不发起工具调用——"
                "tool_calls 缺失、finish=length、ct 恒吃满 max_"
                "tokens（关思考 1000/3000）、正文仅 OK；预期 finish="
                "tool_calls、关思考 ct 较小、开思考 rt<max_tokens。"
                "关思考 mt=1000/3000、开思考 mt=3000（get_weather "
                "工具），断言 tool_calls 存在（get_weather、"
                "arguments 合法 JSON）、finish=tool_calls（而非 "
                "length）、ct<max_tokens、开思考 rt<max_tokens"
                "（双拼写兼容）；耗时双峰仅日志留痕",
                "required_chitchat_calls_tool_agdc2_9",
                "P1",
                "tool_choice=required 叠加闲聊时应强制发起工具调用：finish=tool_calls、completion_tokens 不吃满 max_tokens、开思考 reasoning_tokens 低于预算",
            ),
            (
                "K9",
                "required+闲聊必须强制调用工具（按官方行为）",
                "客户问题复现（kimi-k3）：官方 api.moonshot.cn 同场景"
                "（闲聊+required）finish=tool_calls、强制返回 "
                "get_weather（city 瞎猜不限定）、reasoning 仅 38——"
                "符合 [OI] required 必须发起至少一次工具调用规范；"
                "Alaya 缺陷为 finish=length、reasoning 吃满 256/2000"
                " 预算、tool_calls=None。按官方行为为预期（与 K8 同"
                "场景不同级别）：关/开思考 × mt=256/2000，断言 tool_"
                "calls 强制返回（get_weather、arguments 合法 JSON）、"
                "finish=tool_calls、ct<max_tokens、开思考 rt<max_"
                "tokens（双拼写兼容）",
                "required_chitchat_official_behavior_agdc2_11",
                "P1",
                "按官方行为，required+闲聊必须强制返回指定工具调用（finish=tool_calls、参数合法、tokens 不耗满预算）",
            ),
            (
                "K10",
                "GLM-5.3-Flash tool_choice 四种模式支持",
                "客户问题（AGDC2-15）：OpenAI 协议 tool_choice 让模型"
                "按请求指定的类型/模式生成工具调用（Agent 自定义工具"
                "场景）；上线前版本未指定模型专属的工具调用格式解析"
                "器，GLM-5.3-Flash 不支持该语义（修复：Worker 侧指定"
                "生成解释器，渲染字段至模型聊天模版）。需支持四种模"
                "式：auto/required/named/none。四模式各一次（原始脚"
                "本 glm53_flash_suite 口径：mt=2048、非流式、不传 "
                "thinking；采样参数豁免（用户口径）——原始脚本指定 "
                "temperature=0，原样保留，不受全局 SAMPLING_PARAMS "
                "覆盖；工具 get_weather+get_current_"
                "time 两个），断言 auto/required 必须发起工具调用（形"
                "状合法、finish=tool_calls）、named 必须调用指定工具"
                "（指定与提示词意图不同向的 get_current_time，未生效"
                "时按意图调 get_weather 即被检出）、none 禁止调用（无"
                " tool_calls、正文非空、finish=stop）；usage 仅日志。"
                "同时适用 Kimi K3（OpenAI 协议通用语义，默认思考不"
                "做断言；2026-10-26 staging 实测 required 轮 500 "
                "prefill_internal_error，该 FAIL 为待修复基线）",
                "tool_choice_four_modes_support_agdc2_15",
                "P0",
                "OpenAI 协议 tool_choice 四种模式（auto/required/named/none）应分别按语义生成或禁止工具调用",
            ),
            (
                "K11",
                "GLM-5.3-Flash response_format 三种模式支持",
                "客户问题（AGDC2-16）：OpenAI 协议 response_format 让"
                "模型按指定格式输出（Agent 场景）；DingoRouter 不支持"
                "该结构化输出语义（修复：Router 侧支持结构化生成语义"
                "并转发至引擎）。需支持三种模式：json_object/json_"
                "schema/text。三模式各一次（原始脚本 glm53_flash_"
                "suite 口径：temperature=0、mt=2048、非流式、不传 "
                "thinking；采样参数豁免——原始脚本指定 temperature=0 "
                "原样保留，top_p/seed 未指定不注入），断言 json_object "
                "正文为合法 JSON 对象、"
                "json_schema 正文可解析且 city 为字符串、temperature "
                "为数值、键集合恰为 {city,temperature}（weather "
                "strict schema）、text 正文非空；每轮 finish=stop；"
                "usage 仅日志",
                "response_format_three_modes_support_agdc2_16",
                "P0",
                "OpenAI 协议 response_format 三种模式（json_object/json_schema/text）应按指定格式输出，schema 模式字段类型与键集合符合约束",
            ),
            (
                "K12",
                "GLM-5.3-Flash reasoning_effort 档位支持",
                "客户问题（AGDC2-17）：GLM-5.3-Flash 使用 GLM 自己的"
                "聊天模版，字段为 reasoning_effort 且放在 chat_"
                "template_kwargs 里；而 OpenAI 协议/参考脚本将其放"
                "在顶层。Router 需在 OpenAI 协议外层捕获该字段并传"
                "给引擎（修复：Router 侧支持语义转发）。需支持 "
                "low/high/max/空（空=不发送该字段，默认档），且不"
                "管 reasoning_effort 放在顶层还是嵌套在 chat_"
                "template_kwargs 里，请求都能被正常接受和处理并输"
                "出正常响应，否则用例失败。两种放置 × 四档各一次"
                "（原始脚本 glm53_flash_suite 口径：temperature=0、"
                "mt=2048、非流式、不传 thinking、chat_template_"
                "kwargs={clear_thinking:true}；采样参数豁免——原始脚"
                "本指定 temperature=0 原样保留，top_p/seed 未指定不"
                "注入；嵌套放置：reasoning_"
                "effort 放进 chat_template_kwargs），断言每轮 "
                "200+正文非空+finish=stop；档位对思考的实际影响"
                "（rt/reasoning 长度）仅日志留痕；usage 仅日志",
                "reasoning_effort_levels_support_agdc2_17",
                "P0",
                "reasoning_effort 置于顶层或嵌套 chat_template_kwargs 时，low/high/max/空四档均应被正常接受并输出正常响应",
            ),
            (
                "K13",
                "stop 序列遵循且被截断正文前置多余字符",
                "客户问题：stop=[\"橘子\"] 的流式请求，期望输出 "
                "\"苹果、香蕉、\"（正文在停止词处截断、不含停止词），"
                "实际输出 \">苹果、香蕉、\"——被截断正文前面多输出了"
                "一个 \">\" 符号。按客户原始请求体还原（glm-5.3-flash："
                "stream=true、thinking={type:enabled}、reasoning_"
                "effort=low、stop=[橘子]、其余采样参数不发送）；"
                "KimiK3 环境不传 thinking/reasoning_effort（按 K5 "
                "口径），断言完全一致。硬断言：SSE 解析成功且有正文增"
                "量；finish=stop；合并正文严格等于 \"苹果、香蕉、\""
                "（多余前缀/停止词泄漏/未截断均 FAIL）；正文不含 "
                "\"橘子\"。usage 仅日志",
                "stop_sequence_prefix_leak_agdc2_21",
                "P0",
                "stop 序列（如 stop=[\"橘子\"]）流式请求应在停止词处精确截断：正文无多余前缀字符、不含停止词、finish=stop",
            ),
            (
                "K14",
                "孤儿 tool 消息应 HTTP 400 拒绝",
                "客户问题：messages 中 tool 角色消息前无带 tool_calls "
                "的 assistant 消息（孤儿 tool 消息，且请求未定义任何 "
                "tools），属协议非法请求，网关应校验并返回 400 Bad "
                "Request；实际返回 200 放行，模型把孤儿 tool 消息当普"
                "通上下文推理。按客户原始请求体还原（user 后直接跟 "
                "tool tool_call_id=call_abc123，stream=true，无 tools/"
                "thinking/采样参数）；GLM-5.3 与 GLM-5.3-Flash 断言完"
                "全一致。硬断言：HTTP 400；若 200 放行（缺陷形态）："
                "取样若干 SSE 事件留证后 FAIL。响应体与 usage 仅日志",
                "orphan_tool_message_rejected_agdc2_21",
                "P0",
                "孤儿 tool 消息（前无 assistant tool_calls 且未定义 tools）属协议非法请求，应 HTTP 400 拒绝而非 200 放行",
            ),
            (
                "K15",
                "细粒度前缀匹配短输入缓存阈值",
                "客户问题：短文本缓存命中率不达标，根因推理引擎默认前缀缓"
                "存分块撮合的最小可缓存块长过大（vLLM 默认 640 tok 量级）"
                "，客户输入低于该块长（如 625 tok）完全不缓存；平台修复"
                "为细粒度前缀匹配（sglang prefix-match-unit=64）。覆盖两"
                "个测试点：1) 输入 64<N<640 的相同请求连发两次，断言第 "
                "2 次 cached_tokens>0（修复后应正常缓存，修复前不缓存即"
                "缺陷）；2) 输入 N<64 的相同请求连发两次，断言 "
                "cached_tokens==0（低于最细粒度不缓存）。cached_tokens "
                "取 usage.prompt_tokens_details.cached_tokens（兼容 "
                "usage.cached_tokens）。GLM-5.3 与 GLM-5.3-Flash 断言"
                "一致，非流式、不发送采样参数。响应体与 usage 仅日志",
                "short_input_prefix_cache_threshold_agdc2_21",
                "P1",
                "开启细粒度前缀匹配后，64<N<640 tokens 的短输入第二次相同请求应命中缓存（cached_tokens>0），N<64 不缓存",
            ),
            (
                "K16",
                "固定前缀/多轮上下文缓存命中率达标",
                "客户问题：短文本缓存命中率不达标——修复前固定前缀每轮 "
                "cached=7680/input=8693（88.35%）、多轮上下文 87.16%，"
                "均低于 90% 目标；根因 640 token 分块粒度将共享前缀截断"
                "（8192→12×640=7680，损失 512），细粒度匹配（64）后应 "
                "≈94.2%≥90%。请求规模由原始信息推算：~12800 中文字符共"
                "享前缀（≈8192 tok）+ ~780 字符/轮唯一问题（≈501 tok）"
                "。两模式：1) 固定前缀 10 轮独立请求（排除 1 轮预热实测"
                " 9 轮）；2) 多轮上下文单会话逐轮追加（回复极短），排除"
                " 1 轮预热实测 9 轮。断言两模式 cached_tokens 总和/"
                "prompt_tokens 总和均 ≥90%，任一 <90% 即 FAIL。GLM-5.3 "
                "与 GLM-5.3-Flash 断言一致，非流式、不发送采样参数。"
                "usage 仅日志",
                "prefix_cache_hit_rate_threshold_agdc2_39",
                "P0",
                "固定前缀与多轮上下文两种模式下各 9 轮实测缓存命中率均应 ≥90%",
            ),
            (
                "K17",
                "stop 停止符（换行符）在推理阶段生效",
                "客户契约：指定停止符为换行符 \"\\n\" 并开启思考时，停"
                "止符同样作用于推理（reasoning）输出——推理里出现的第"
                "一个换行即触发停止，正文（content）不会生成；反之若"
                "换行未触发停止、继续输出正文，则换行符未生效。适用 "
                "GLM-5.3（thinking={type:enabled} 显式开启思考——K1 "
                "口径）。硬断言：SSE 有事件；合并正文为空（stop 在推"
                "理阶段触发、正文未生成——核心）；finish_reason=="
                "stop；合并 reasoning 不含换行（停止符不泄漏）。模型"
                "真实响应（合并正文/思考全文）断言前打印（失败时同样"
                "可见）；usage "
                "仅日志",
                "stop_newline_in_reasoning_agdc2_12",
                "P1",
                "指定 stop=[\"\\n\"] 并开启思考时，推理输出中首个换行即触发停止：正文为空、finish_reason=stop、reasoning 不含换行符",
            ),
            (
                "K18",
                "模型输出 JSON 可回填为下次请求输入上下文",
                "客户问题（AGDC2-28）：上次请求输出的 assistant JSON "
                "作为下次请求的输入上下文提交即报错（missing field "
                "`name`）——助手历史 tool_calls 混有空占位调用"
                "（name=\"\"、id=null）与真实 bash 调用（arguments "
                "缺开头 \"{\"、非合法 JSON）；模型侧修复已明确任何"
                "情况下不返回空 function——按用户指定不再保留空 "
                "function 场景（回放数据已移除空占位调用）。修复：解"
                "析失败后同列表有真实调用时移除空占位项再重新校验；"
                "缺 \"{\" 的 arguments 原样保留（不补）；兼容重复的 "
                "reasoning_content/reasoning_context（保留最后一个"
                "值）。按客户 "
                "agent 两步流程还原（用户指定测试逻辑）：第一个请求"
                "让模型输出技能周报数据 JSON 并落盘测试脚本同级目录"
                "下临时文件（第一步\"输出 JSON 到 *.json 文件\"）；"
                "第二个请求调用工具读取该临时 JSON 文件，将工单原始 "
                "assistant 返回数据（user→assistant→tool(工具读取结"
                "果——协议必需的工具结果配对，实测缺失被 400 拒绝)"
                "→user 追问，带 bash 工具定义，非流式）回填为输入上"
                "下文；测试完成后删除临时 JSON 文件（finally 兜底）。"
                "断言：第一个请求 HTTP 200 且正文可提取合法 JSON 对"
                "象、临时文件回读一致、第二个请求 HTTP 200+choices"
                "+message——上次输出 JSON 必须可作为下次输入上下"
                "文，报错复现即 FAIL；不断言 arguments 被补 \"{\""
                "（通过 router 不代表该字符串成为合法参数 JSON）。后"
                "续问题（开发文档）：修复上线后新问题 "
                "tool_call_id 悬空引用（must reference an unanswered "
                "tool call）——根因为模型返回空 function（id=null），"
                "客户端以 missing_tool_call_id 回填错误结果后被协议"
                "校验拒绝；根上解决为模型不返回空 function。第三个请"
                "求（根因断言）复刻工单首个 user 回合（带 bash 工具"
                "定义），断言模型发起工具调用且每条调用 name/id 非"
                "空、arguments 为合法 JSON 对象。适用 GLM-5.3；采样"
                "参数不发送——test_k 保持原始测试参数（工单原始请"
                "求未指定，不注入），"
                "三个请求一致",
                "output_json_as_input_context_agdc2_28",
                "P0",
                "上次请求输出的 assistant JSON（含真实工具调用与 reasoning 双字段）回填为下次请求输入上下文应被正常接受，且模型输出的每条工具调用结构完整",
            ),
            (
                "K19",
                "单次请求图片数超限（>16）应拒绝并返回恰当错误",
                "客户问题：单次请求携带超过 16 张图片导致请求失败；根"
                "因服务端 serving-pool 显式配置 --limit-mm-per-prompt "
                "{\"image\":16,\"video\":1,\"audio\":0}（vLLM 多模态"
                "单项限额）。契约：超限请求应失败并返回恰当错误信息"
                "（参考 \"At most 16 image(s) may be provided in one "
                "prompt\"）。代码生成 17 张 32x32 纯色 PNG（base64 "
                "data URL，无外部依赖），单条 user 消息携带 17 个 "
                "image_url part 提交，断言响应失败（非 200）且错误信"
                "息含 \"at most 16 image\"（大小写不敏感）——恰当拒"
                "绝则 PASS；200 放行（限额未生效）或信息不含该模式均"
                " FAIL。模型真实响应（状态码/响应体全文）断言前打印"
                "（失败时同样可见）。适用 GLM-5.3-Flash；不发送采样"
                "参数（test_k 整套件保持原始测试参数——无全局注入"
                "口，手工 payload 直发）；"
                "恰好 16 张正向对照未纳入（测试要点仅两条且避免重度"
                "视觉计算）",
                "over_image_limit_rejected_agdc2_35",
                "P1",
                "单次请求携带超过 16 张图片时应拒绝（HTTP 400）并返回指明图片数量上限的恰当错误信息",
            ),
            (
                "K20",
                "1M 上下文请求应被正常支持",
                "客户问题：请求报错 \"Input length (918451 tokens) "
                "exceeds the maximum allowed length (781754 tokens). "
                "Use a shorter input or enable --allow-auto-truncate."
                "\"（invalid_request_error——网关透传 serving 侧上下"
                "文长度校验拒绝；当时最大允许 781754，未按 1M 上下文"
                "契约配置）。契约：模型需支持 1M 上下文请求——1M 量"
                "级输入应正常响应。1M=输入+输出（用户口径），总量略"
                "小于 1M：探针自校准（重复单元 ×2000 从 "
                "usage.prompt_tokens 精确计量每单元 token 数——客户"
                "端无分词器，启发式误差大：真实环境实测该单元 6.28 字"
                "符/token，chars/4 高估 57%）后按目标生成主请求：输"
                "入 960,000 tokens + 输出预算 max_tokens 覆盖思考+正"
                "文，两轮思考档位（GLM-5.3 不支持禁用思考、仅支持档"
                "位——用户口径；用户指定补 max 场景）——①low 轮"
                "（1024）常规；②max 轮（4096）最大思考负载，输出侧"
                "同步压窗口（真实环境实测默认档思考耗尽 32 预算致 "
                "content 为空——预算必须覆盖思考+正文）→ 总消耗 "
                "≈961K/964K，两种 1M 口径"
                "（1,000,000/1,048,576）下均略小于 1M（余量留给推理"
                "框架额外补充的长度；prompt_tokens 已含聊天模板开"
                "销），且高于原始故障上限 781,754 约 178K，单条 "
                "user 消息非流式提交，断言探针 200 且有 usage、每轮"
                "主请求 HTTP 200、choices/content 非空、每轮主响应 "
                "prompt_tokens（如有）>781,754（规模 sanity）——两"
                "轮均正常响应则 PASS，任一轮被拒（原始报错形态）或"
                "空响应均 FAIL。"
                "请求提示词由程序生成；跑必冷（用户加固，仅 low "
                "轮）：low 轮（含探针）材料头部置每次请求唯一 "
                "nonce（时间戳+uuid，可含中文）——前缀必不命中 "
                "KV 缓存，真 1M 冷 prefill（缓存只省 prefill 重算，"
                "不绕过准入长度校验/不省 KV 内存驻留与 decode 全窗"
                "注意力——核心契约验证本不受缓存影响，此为 prefill "
                "侧压测）；max 轮取消唯一前缀（用户口径：输出侧验"
                "证不受缓存影响，允许命中历史缓存加速）；1M "
                "prefill 临时"
                "上调客户端超时至 900s（finally 恢复）。模型真实响应"
                "（状态码/响应体全文）断言前每轮打印（失败时同样可"
                "见）。适用 "
                "GLM-5.3；采样参数不发送（用户指定）：test_k 保持"
                "原始测试参数（工单原始请求未指定，不注入）",
                "1m_context_request_supported",
                "P0",
                "约 960K tokens 输入在 low/max 两档思考强度下均应正常响应（HTTP 200、正文非空），压过原 781754 上限",
            ),
            (
                "K21",
                "system 消息内嵌 tools 的非标请求结构应被接受",
                "客户问题（kimi-k3 工单原始请求体）：messages[2] 为 "
                "role=system 且无 content 字段、代之以内嵌 tools 数组"
                "（Calculator 单工具），服务端反序列化报 400 "
                "invalid_request_error/json_parse_error（\"messages[2]: "
                "data did not match any variant of untagged enum "
                "MessageContent\"）。该结构虽非 OpenAI 协议标准形态"
                "（tools 应为顶层参数），但客户业务实际在用——契约："
                "宽容解析该非标结构并正常响应（预期 200）。按工单原"
                "始请求体原样重放（模型名由环境注入，其余字段不改"
                "动），单次请求（确定性行为，无需连发），断言 HTTP "
                "200（核心——原始报错形态复现即 FAIL）、choices 存"
                "在、message 有效输出（content 或 tool_calls 非空——"
                "文本作答/工具调用响应均为成功形态）；模型真实响应"
                "（状态码/响应体全文）断言前打印；usage 仅日志；适用 "
                "Kimi-K3；采样参数不发送——test_k 保持原始测试参数"
                "（工单原始请求未指定，不注入）；打印口径：运行日志不含具体模型名（系统"
                "提示词正文含模型自我介绍，仅记字符数概要）",
                "system_message_embedded_tools_accepted_agdc2_20",
                "P1",
                "system 消息内嵌 tools 的非标请求结构应被兼容接受（HTTP 200 正常响应），不因结构非标而报错",
            ),
            (
                "K22",
                "/v1/messages 缓存命中率应与 /v1/chat/completions "
                "基本一致",
                "客户问题：相同请求下，Anthropic 协议（/anthropic/"
                "v1/messages）前缀缓存命中率始终低于 /v1/chat/"
                "completions（\"缓存始终上不去\"）——根因：该链路 "
                "system 头部携带 x-anthropic-billing-header: 逐请求"
                "动态计费行（字符串/块数组两种 system 形态），前缀缓"
                "存要求从位置 0 连续匹配，头部逐请求变化导致整个前缀"
                "永不命中；chat 协议无此行、前缀稳定（K15/K16 已验证"
                " ≥90%）。开发修复：入引擎前条件剥离——system 开头是"
                " x-anthropic-billing-header: 行即去掉，其余内容原"
                "样保留。测试要点（用户口径）：同轮等价请求分别发"
                "送两协议（同轮同问；前缀头部渠道标记行不同——用户"
                "指定：剥离计费行后两协议前缀仍从位置 0 分叉，互不"
                "命中对方缓存条目，各自建条目/各自命中，messages 冷"
                "轮为真冷；标记差异仅数字符，对命中率影响可忽略），"
                "统计二者缓存命中率并逐轮比较——第一次请求为冷"
                "轮（两协议均无缓存可命中，不参与比较；需热轮才能统"
                "计命中率），热轮任意一轮差值超过 3 个百分点（用户"
                "指定容差）。组级判定（用户指定）：单组失败不中"
                "断后续组，5 组中至少 4 组该组全部热轮差值 ≤3 个"
                "百分点即 PASS、不足 4 组 FAIL。热轮 messages 全量"
                " miss（read=0 且 creation=0）时同轮重发一次鉴别"
                "（用户指定）：重发命中→WARN 留痕继续（偶发——疑"
                "似多实例路由/条目可见性问题）；仍 miss→该组不符合"
                "预期（剥离失效形态，判别力不变）。循环 5 次比对"
                "（用户口径：每次循"
                "环的请求消息尽量不一样）：2 组中文、2 组英文、1 组"
                "中英混合，每组前缀 ~8400-12000 tok + 每轮唯一问题"
                " ~330-550 tok，整请求长度尽量超过 8k tokens；覆盖"
                "两条剥离代码路径——块数组形态（断点挂 system 块，"
                "K3 口径）与字符串形态（断点挂 user 首块，每轮唯一"
                "问题置于断点外）。每次循环每协议 1 冷轮 + 2 热轮"
                "（用户口径；冷轮不参与比较），逐轮交替发送两协议"
                "（同轮同问），共 5 次循环 × 2 协议 × 3 轮 = 30 请"
                "求，组间间隔 3 秒（用户指定）；命中率口径：chat="
                "cached_tokens/"
                "prompt_tokens（该轮，K16 字段口径）；messages="
                "cache_read/分母（分母按 input_tokens 口径自适应——"
                "以同轮 chat prompt_tokens 为参照）。硬断言：①组级"
                "判定（用户指定）——单组失败不中断后续组，5 组中至"
                "少 4 组该组全部热轮差值 ≤3 个百分点（不足即 "
                "FAIL——缺陷形态 messages ≈0% vs chat ≈94%，差 "
                "≈90pp，五组全不符合）；②每请求 HTTP 200 且响应正"
                "常（chat："
                "choices；messages：usage+content）。热轮 cache_"
                "creation>0（前缀逐请求重建=剥离失效直接信号）与双"
                "低形态仅日志留痕。运行日志不含具体模型名；适用 "
                "GLM-5.3；采样参数不发送——test_k 保持原始测试参数",
                "cross_protocol_prefix_cache_parity_agdc2_14",
                "P0",
                "剥离 system 头部动态计费行后，同轮等价请求两协议热轮缓存命中率差值应 ≤3 个百分点，5 组中至少 4 组符合",
            ),
            (
                "K23",
                "孤儿 tool 消息应对齐官方放行并正常消费",
                "客户问题（新工单，官方对齐口径）：messages 中 tool "
                "角色消息前无带 tool_calls 的 assistant 消息（孤儿 "
                "tool 消息，且请求未定义任何 tools），平台返回 400 "
                "（\"Invalid parameter: messages with role 'tool' "
                "must be a response to a preceeding message with "
                "'tool calls'.\"——type: alaya code error、code: "
                "invalid text request——网关层白加的校验）；而智谱"
                "官方源对同一请求 HTTP 200 正常应答「北京今天天气"
                "晴朗，气温18℃」，且模型在 reasoning 中实际引用了 "
                "tool 消息里的数据（工具数据被模型正常消费）。新契"
                "约（客户指定）：预期结果同官方一致——此类消息序列"
                "不做校验、正常出结果。与 K14 的关系：K14 为当时工"
                "单口径的原始契约（网关校验拒绝 400，保持不变——"
                "用户指令），本用例记录新客户需求（官方对齐契约）"
                "——二者输入同类、预期相反，平台采纳官方对齐修复后 "
                "K14 将 FAIL，其保留/退役由用户决定（本用例不改动 "
                "K14）。按客户新工单原始请求体还原（messages=[user "
                "查北京天气、assistant 纯文本（无 tool_calls——孤"
                "儿条件）、tool tool_call_id=call_weather_001 "
                "content={city:北京,temp_c:18,condition:晴}、user "
                "要求据工具数据一句话作答]、max_tokens=200、非流"
                "式、无 tools/thinking），单次请求（确定性行为，无"
                "需连发），断言 HTTP 200（核心——原始 400 拦截形态"
                "复现即 FAIL，报文引用原始报错文案）、响应合法 JSON "
                "且 choices 非空、message 有效输出（content 或 "
                "tool_calls 非空——官方形态为正常答句；思考耗光无输"
                "出+finish=length 以 reasoning_effort=low 回退重发—"
                "—K24/K25/K27 口径，双强度均未产出即 FAIL）；官方行为"
                "细节（输出/推理引用工具数据要素——北京/18/晴）软校"
                "验仅日志；finish/usage 仅日志；采样参数不发送——"
                "test_k 保持原始测试参数（工单原始请求未指定，不注"
                "入）；模型真实响应（状"
                "态码/响应体全文）断言前打印；适用 GLM-5.3；运行日"
                "志不含具体模型名",
                "orphan_tool_message_accepted_agdc2_43",
                "P0",
                "tool 角色消息前无带 tool_calls 的 assistant 消息（且未定义 tools）时，对齐官方行为放行（HTTP 200）并正常消费工具数据",
            ),
            (
                "K24",
                "双请求正常响应（思考耗尽预算 low 强度回退）",
                "客户问题（新工单）：客户的两个请求（中文同音词与言部"
                "汉字写作题、英文数学题），temperature=0.0、"
                "max_completion_tokens=32768（工单原始字段名，非 "
                "max_tokens）、非流式，期望均正常响应并返回正文。风"
                "险形态（用户指定）：默认 max 思考强度下思考可能耗"
                "光预算——正文空、finish=length。回退契约（用户指"
                "定）：第 1 轮按工单原始请求体直发（不带 "
                "reasoning_effort）；有正常正文即通过；耗光的请求"
                "以 reasoning_effort=low（GLM 顶层思考强度参数，"
                "K20 口径）重发，断言相同；第 2 轮只重测耗光的"
                "（已通过不重测）。采样参数保持原始（用户指定）：两"
                "请求体均显式 temperature=0.0——工单原始请求体为唯"
                "一口径（test_k 整套件不参与全局采样覆盖），"
                "top_p/seed 不注入。硬断言（每轮每请求）：①HTTP "
                "200；②合法 JSON 且 choices 非空；③message 有效输"
                "出（content 或 tool_calls 非空）；第 1 轮耗光形"
                "态转 low 回退不直接 FAIL，正文空且 finish≠length "
                "直接 FAIL，low 回退仍无正文即 FAIL（双强度均未产"
                "出——留证交开发）；finish/usage 仅日志；模型真实"
                "响应（状态码/响应体全文）断言前打印；适用 "
                "GLM-5.3；运行日志不含具体模型名",
                "dual_request_response_with_effort_fallback_agdc2_18",
                "P0",
                "中文写作题与英文数学题两个请求（temperature=0.0、max_completion_tokens=32768）应正常返回正文；思考耗尽预算时以 reasoning_effort=low 回退重发",
            ),
            (
                "K25",
                "assistant 历史重复 reasoning_content 字段应被兼容接受",
                "客户问题（工单跟进）：多轮对话回填 assistant 历史时，"
                "同一条消息携带两个 reasoning_content 字段（两轮历史"
                "思考未去重地拼接成同键重复）与上一次请求的正文；客"
                "户原始工单还曾因思考内容含 They're/I'm/It's 等英文"
                "撇号导致 JSON 破损。契约（用户指定）：预期不报错、"
                "正常响应；第一个 reasoning_content 被第二个覆盖（宽"
                "松解析保留最后一个值，K18 修复口径）。因需两段真实"
                "思考，共发三次请求（用户指定，JSON 链式回填——第 "
                "1/2 次响应 JSON 作为下一请求输入、思考随历史一并"
                "回填；提示词为测试自行设计，工单未携带具体提示词"
                "——用户口径仅要求结构）：第 1 次 user 单轮要求仅输"
                "出 JSON（响应用于第 2 次请求输入回填）；第 2 次 "
                "messages=[assistant(content=第 1 次正文（JSON）, "
                "reasoning_content=第 1 次思考), user 追问]（回填第 "
                "1 次历史，单键经 dict 表达——K18 口径，要求仅输出 "
                "JSON——响应用于第 3 次请求输入回填）；第 3 次 "
                "messages=[assistant(content=第 2 次正文（JSON）, "
                "reasoning_content=第 1 次思考, reasoning_content=第 "
                "2 次思考), user 追问]，流式。重复键无法经 dict 表"
                "达——手工拼接 JSON 文本直发；正文/思考可能含单引"
                "号/双引号/换行（用户指定兼容要求），动态值一律 "
                "json.dumps 全转义后拼接，发送"
                "前三重自检（raw body 可被 json.loads 解析、"
                "reasoning_content 键出现次数==2、转义回读值一致——"
                "回读保留最后一个重复键，模拟服务端宽松解析）。硬断"
                "言：第 1/2 次请求思考与正文均非空（构造数据源——被"
                "测环境应开思考，GLM-5.3 默认开思考）、正文为合法 "
                "JSON（JSON 链——作为下一请求输入回填，断裂即场景"
                "无法构造 FAIL；容忍 markdown 代码块围栏）；第 3 次请求"
                "HTTP 200（核心——报错/4xx 复现即 FAIL）+ SSE 事件"
                "非空 + 合并正文非空 + finish_reason 合法。耗光回退"
                "（K24 口径）：max_tokens=8192 下默认 max 档思考可能"
                "耗尽预算（正文空+finish=length）——该形态以 "
                "reasoning_effort=low（GLM 顶层思考强度参数，K20 口"
                "径）仅重发耗光请求（第 3 次重发构造不变仅加顶层 "
                "reasoning_effort 字段——HTTP 200 核心契约首次请求"
                "已达成，重复键历史被接受不以正文是否为空转移），断"
                "言相同；正文空且 finish≠length 直接 FAIL；low 回退"
                "仍无正文即 FAIL（双强度均未产出——留证交开发）。"
                "引号覆盖"
                "度软观察：三个回填值均不含引号/换行字符时 "
                "record_warning 留痕（引号兼容路径本次未被实际覆盖，"
                "构造本身已保证安全，不判失败）。采样参数不发送——"
                "test_k 保持原始测试参数（工单原始请求未指定，不注"
                "入）。max_tokens=8192 为客户工单原始口径，"
                "三次请求一致；usage 仅日志；模型真实响应（状态码/"
                "合并正文/思考）断言前打印（失败时同样可见）；适用 "
                "GLM-5.3",
                "duplicate_reasoning_content_history_accepted_agdc2_28",
                "P0",
                "历史 assistant 消息携带两个同名 reasoning_content 字段时应被兼容接受（保留最后一个值），HTTP 200 且正常响应",
            ),
            (
                "K26",
                "工具 schema 负向前瞻正则应被兼容放行",
                "客户问题：工具参数 schema 的 pattern 包含 ^(?!...) "
                "负向前瞻正则——后端编译为 structural_tag 生成约束时"
                "底层语法编译器不支持 lookahead：非流式报 400"
                "（Failed to compile structural_tag grammar——"
                "Lookahead is not supported yet）、流式报 "
                "provider_unavailable（upstream_stream_error）。修"
                "复（frontend 预处理兼容，非编译器新增 lookahead 支"
                "持）：GLM-5.3+glm47 解析器+SGLang、tool_choice="
                "auto、工具未显式 strict、schema 含 ^(?! 开头正则时"
                "命中——仅将生成约束工具副本置 strict=false 绕过强"
                "制编译，原始 schema/工具描述/格式约束保留；该路径"
                "不再由 grammar 强制保证参数满足完整 schema。按触发"
                "形态构造：path 参数 pattern 以 ^(?! 开头（禁止路径"
                "穿越）、不显式 strict、tool_choice=auto，非流式+流"
                "式各发一次。断言：非流式 HTTP 200+choices 非空+"
                "message 结构存在；流式 HTTP 200+SSE 事件非空+至少"
                "一个含 choices 数据块——报错复现即 FAIL；不断言工"
                "具被调用与参数满足 pattern（兼容绕过明确口径）。适"
                "用 GLM-5.3；采样参数不发送——test_k 保持原始测试参"
                "数（工单原始请求未指定，不注入），两个请求一致",
                "negative_lookahead_tool_pattern_accepted_agdc2_40",
                "P1",
                "工具参数 schema 的 pattern 含 ^(?!...) 负向前瞻正则时，非流式与流式请求均应 HTTP 200 放行（不报 grammar 编译错误）",
            ),
            (
                "K27",
                "历史非法 JSON arguments 应被容忍",
                "客户问题（AGDC2-19，codex 客户端 + MCP 工具场景）："
                "模型输出的工具调用 arguments 本身非合法 JSON（两处"
                "括号错误——\"refId\": \"A\"}] 缺 }、40}}}] 处多 }，"
                "上游流式日志证实由模型产生）；客户端执行失败、回放"
                "全量历史，服务端校验历史 tool_calls 的 arguments 直"
                "接 400（Assistant tool call function.arguments "
                "must be valid JSON）——纯服务端问题，与 codex 客户"
                "端无本质关系。修复：历史无法解析的 arguments 按字符"
                "串保留、不再 400、让模型继续纠正。复刻客户链路"
                "（user→assistant(畸形 arguments 调用，保真浓缩版—"
                "—两处错误形态与关键结构原样、场景自检必非法)→"
                "tool(执行失败结果，协议配对必需)→user 追问修正重试，"
                "带 MCP 工具定义，非流式），断言 HTTP 200（核心——报"
                "错复现即 FAIL）+choices 存在+message 结构存在+模型"
                "发起修正工具调用且每条调用 name/id 非空、arguments "
                "为合法 JSON 对象（修正行为——修复目的\"让模型继续纠"
                "正\"）；不断言历史被改写/修复。耗光回退（K24/K25 口"
                "径）：预算 16k（max_tokens=16384，工单未载），默认档"
                "思考仍可能耗尽预算（无正文无调用+finish=length——首跑"
                "实测 2048 预算 reasoning_tokens 全耗），以 "
                "reasoning_effort=low 重发，断言相同；双强度"
                "均未产出即 FAIL。适用 GLM-5.3；采样参数不发送——"
                "test_k 保持原始测试参数（工单原始请求未指定，不注"
                "入）",
                "invalid_arguments_history_tolerated_agdc2_19",
                "P0",
                "历史 assistant 工具调用的 arguments 为非法 JSON 时应按字符串保留放行（HTTP 200），且模型修正后重新发起的调用参数为合法 JSON",
            ),
            (
                "K28",
                "模型输出字段核验（尾裸/回流/工具参数）",
                "客户问题（AGDC2-24，TR-20261016-02 九章云-模型输出字"
                "段核验）：客户探针报告三项判据——T1 content 尾部裸 "
                "</think> 残留（0 次为通过，被测平台曾 2/15 不通"
                "过）、T2 字段回流（content→reasoning，0 次为通"
                "过）、T3 工具参数完整性（arguments 合法完整 JSON 且 "
                "reasoning 无 <arg_key>/<arg_value>/</tool_call> 原"
                "生标记，100% 为通过）；length 截断只记录不判定。将"
                "客户探针（scripts/probe_think_tag.py）与数据集"
                "（requests/AGDC2-24，工单原始参数 stream=true、"
                "max_tokens=8192、reasoning_effort=max 原样保留）纳"
                "入框架：3 用例×5 次（--runs 硬编码 5，用户指定）流"
                "式请求，只评被测平台（不跑对照），逐条留存 raw 并"
                "统计三项；raw 目录：Jenkins→builds/<TESTER>/"
                "<BUILD_NUMBER>/origin_raw/AGDC2-24/<model>/（与 "
                "allure-report 同级），手动→origin_raw/AGDC2-24/"
                "<model>/<timestamp>/。断言：全部 HTTP 200、T1=0、"
                "T2=0、T3=100%——任一不符合即 FAIL。模型名由环境注"
                "入；请求体不含 temperature/top_p/seed——按用户指定"
                "保持工单原始请求体不变、不注入采样参数",
                "output_fields_think_tag_probe_agdc2_24",
                "P0",
                "3 用例×5 次流式请求核验三项判据：content 尾部裸 think 标记 0 次、content→reasoning 字段回流 0 次、工具参数完整性 100%",
            ),
            (
                "K29",
                "双协议零增量响应与工具调用核验",
                "客户问题（AGDC2-25，九章云 Alaya GLM-5.3 网关）：同一"
                "段业务会话报文（195 条消息/19 个工具/stream=true/"
                "max_tokens=4096）分别请求 /v1/chat/completions 与 "
                "/anthropic/v1/messages——OpenAI 协议 13 次中 5 次零"
                "增量响应（HTTP 200、SSE 结构完整但 delta.content/"
                "reasoning_content/tool_calls 三类增量均空、usage."
                "completion_tokens>0），工具调用仅 4/13；Anthropic "
                "协议 8/8 返回工具调用、零增量 0/8。客户探针"
                "（scripts/probe_alaya.py）+ 数据集"
                "（requests/AGDC2-25 两份协议请求体）纳入框架：两种"
                "协议各发 --n 硬编码 10 次（用户指定）流式请求，逐条"
                "留存 raw 并统计三项判据——有效请求 ==10、零增量 "
                "==0、返回工具调用 ==100%（10/10），任一不符合即 "
                "FAIL；每协议追加 1 次强制工具调用（tool_choice "
                "required/any，仅观察不计入）。raw 目录：Jenkins→"
                "builds/<TESTER>/<BUILD_NUMBER>/origin_raw/AGDC2-25/"
                "<model>/（与 allure-report 同级），手动→"
                "origin_raw/AGDC2-25/<model>/<timestamp>/。模型名由"
                "环境注入；stream/max_tokens=4096 按脚本口径覆盖；"
                "temperature/top_p 原始未指定——按用户指定保持不指"
                "定（不注入）",
                "dual_protocol_zero_delta_tool_call_agdc2_25",
                "P0",
                "同一业务会话报文分别请求 chat 与 messages 双协议各 10 次：零增量响应 0 次、工具调用返回率 100%",
            ),
            (
                "K30",
                "/v1/responses 校验码输出与 token 计数核验",
                "客户问题（合成短文本 Token 对照测试，/v1/responses "
                "接口）：probe 三项断言未通过——请求明确要求只输出 "
                "SYNTHETIC_SHORT_TEXT_MARKER 实际正文输出 "
                "'4b69a88e6b'（模型未遵守指令）；input_tokens=52 超"
                "基准 43 ±3%（区间 41.71-44.29——整数取值 42/43/"
                "44）；output_tokens 报告 295 而实际可见输出仅 10 "
                "字符且 reasoning_tokens=0（计数与实际文本量明显不"
                "成比例，存在统计口径或隐藏推理未计入疑点）。按客户"
                "原始 curl 还原：POST {base}/v1/responses"
                "（Responses API），input 两消息（content 均 "
                "input_text 类型）、stream=true、max_output_tokens="
                "1024 原样，模型名由环境注入，采样参数原始未指定—"
                "—保持不注入。断言（任一失败即整体失败）：HTTP 200 "
                "且流式结构完整；终态事件 status == completed"
                "（failed/incomplete/cancelled 或无终态事件即失"
                "败）；合并正文严格等于校验码；usage.input_tokens∈"
                "[42,44]；output_tokens 满足 reasoning_tokens ≤ "
                "output ≤ reasoning + len(正文)（总计=思考+正文，1 "
                "token/字符宽松上界）",
                "responses_api_marker_output_usage_agdc2_44",
                "P1",
                "Responses API 应原样输出指定校验码，input_tokens 在基准 ±3% 内，output_tokens 总计 ≈ 正文 + 思考",
            ),
            (
                "K31",
                "json_object 嵌套结构完整输出与预算回退核验"
                "（256→512，chat+msg 双协议）",
                "客户问题（工单 P1 R-01+A-07a/A-07b，结构化输出）："
                "官方行为 HTTP 200、content 为合法 JSON（嵌套对象/"
                "数组均可解析）；贵方实测 finish_reason=length、"
                "content 为空字符串、思考内容占满 max_tokens=256——"
                "A-07a（嵌套对象 user.name/user.age/address.city）"
                "与 A-07b（数组 3 个 id+title 对象）两种请求各 3 发"
                "全部该形态（3 采样 0 过，2026-11-03）。用户确认：思"
                "考消耗配额致空正文/截断在官方与被测均有一定概率发"
                "生——验收口径调整为预算回退链（用户指定）：核心需"
                "求为在 max_tokens 内能返回完整合法 JSON。chat+msg 双"
                "协议（msg 无 json_object 参数语义——同一 prompt 引"
                "导）× 工单两形态（提示词/请求体工单原样，chat 字段"
                "序 model/messages/max_tokens/response_format、无 "
                "stream 字段）× 预算回退链：轮一 max_tokens=256（工"
                "单原值）——HTTP 200+正文非空+json.loads 成功+嵌套结"
                "构齐备（递归宽容：含 name+age 的 user 对象与含 "
                "city 的 address 对象 / 对象数组每元素含 id+title，"
                "裸数组或对象包裹均认可，数量=3 与类型留观察）→直接"
                "达标；不满足（空正文/json 截断或非法/结构不齐）→"
                "回退 max_tokens=512 同请求重验——满足→测试通过+警"
                "告留痕（警告显示 256 输出空正文或 json 截断及 "
                "finish 状态）；两轮均不满足→FAIL（输出两轮各自形"
                "态）。HTTP 非 200 直接 FAIL（回退链仅针对正文形"
                "态）。历史记录：初版按 R-01 设计（三接口 chat/"
                "responses/msg × 两形态 × 各 2 次）；A-07 证据后重"
                "构为预算回退链并聚焦双协议（用户指定），/v1/"
                "responses 轮移除。模型名由环境注入；采样参数/thin"
                "king/stream 工单未指定——不注入",
                "json_object_nested_empty_content_agdc2_48",
                "P1",
                "json_object 模式嵌套结构应在 max_tokens 预算内输出完整合法 JSON；预算不足时按 256→512 回退链重发，双协议覆盖",
            ),
            (
                "K32",
                "temperature 原厂区间 [0, 2] 放行与越界校验"
                "（chat+msg 双协议）",
                "客户问题（工单 P1 R-02+A-03，参数校验）：官方行为 "
                "HTTP 200（原厂取值区间 [0, 2]，1.5 合法）；贵方最"
                "新实测（A-03，2026-11-03）chat 三发 "
                "temperature=1.5 全部 HTTP 400，错误体「temperature"
                " 超出范围 [0, 1]」——本地收紧到 [0, 1]；历史形态"
                "（R-02）6 发全部 400 通用「模型服务调用失败」"
                "(upstream_error)。整改建议（即预期结果，用户指"
                "定）：放开 temperature 到原厂支持的 [0, 2] 区间"
                "（原合法区间 [0, 2) 调整为 [0, 2]——上界端点 "
                "2.0 移入放行），或按原厂取值原样透传，不做本地收"
                "紧；保留非法参数校验（越界 400 并指明参数名与区"
                "间）。本用例双向验收（chat 放行点按工单 A-03 三"
                "发依序复现，其余组合每组合 1 次——K6 先例）双协"
                "议覆盖：chat 协议按原厂区间 [0, 2]——A-03 三发"
                "复现 temperature=1.5、content=\"只回复:好\"、"
                "max_tokens=32（请求体工单原样：字段序 model/"
                "messages/max_tokens/temperature、无 stream 字"
                "段）→ 200+choices 非空（正文/finish_reason 留观"
                "察不计判据——max_tokens=32 小配额下默认思考计入"
                "共享配额易 length/空正文，K31 域形态非本例判"
                "据）；边界轮 2.0（上界端点移入放行；请求对齐 "
                "A-03 短形态 content=\"只回复:好\"+max_tokens=32"
                "+无 stream 字段——用户指定 2026-11-09，本例主目"
                "的为验证 temperature 支持范围，短请求短响应）→ "
                "200+choices 非空（正文/finish_reason 留观察，"
                "K31 域形态非判据——主判据=2.0 被接受 200）；左"
                "边界轮 0.0（下界端点——[0, 2] 含 0.0，用户指定 "
                "2026-11-09 新增验证，此前下界仅由 -0.5 越界轮间"
                "接验证；长形态 content=\"请用一句话介绍你自己。\""
                "+max_tokens=1024）→ 200+choices 非空（正文/"
                "finish_reason 留观察——主判据=0.0 被接受 200）；"
                "越界轮 2.5 与 -0.5（max_tokens=1024——所有轮均"
                "须 max_tokens 限制，用户指定 2026-11-09）→ 400+"
                "错误体指明参数名 temperature+含上界数字 2（区间痕迹辅"
                "助下限口径——错误体含 request id 数字串可能恒满"
                "足，本地收紧主判据在放行轮 200）；msg 协议"
                "（/anthropic/v1/messages）按 Anthropic 官方区间 "
                "[0, 1] 分别校验（A-03 未涉及 msg，维持原口径）——"
                "放行轮 temperature=0.5（工单原值 1.5 在该协议官方"
                "语义下越界，不可作放行点）与 0.0（下界端点——用"
                "户指定 2026-11-09 新增验证，双协议口径一致）→ "
                "200+正文非空+stop_reason 自然结束，越界轮 1.5"
                "（工单原值，与 chat 侧同值不同判——验证网关按协"
                "议语义分别校验）、2.0 与 -0.5 → 400+错误体指明"
                "参数名 temperature+含上界数字 1。非流式直发，每发 60s 硬超时"
                "（K32_HARD_TIMEOUT 用例内自定覆盖全局 timeout——"
                "小请求正常返回毫秒级-秒级，挂起/严重延迟快速失"
                "败：超时即 FAIL 留痕，仅本用例生效不影响他例）；"
                "工单原始值 temperature/max_tokens 原样保留并豁免"
                "全局采样覆盖；top_p/seed/thinking 工单未指定——"
                "不注入；所有轮均须 max_tokens 限制（用户指定 "
                "2026-11-09，当前无限制的 chat 越界轮取 1024）；"
                "msg 协议 max_tokens 为必需字段",
                "temperature_range_validation_agdc2_48",
                "P1",
                "chat 协议按原厂区间 [0, 2] 放行 1.5/2.0/0.0、越界 2.5/-0.5 返回 400 并指明参数名与区间；msg 协议按官方 [0, 1] 分别校验",
            ),
            (
                "K33",
                "top_logprobs=5 放行核验（未开 logprobs 也接"
                "受，chat+msg 双协议）",
                "客户问题（工单 P2 A-04，参数校验）：官方行为"
                "不变——top_logprobs=5 官方 HTTP 200 接受（未开 "
                "logprobs 时也接受）；贵方最新实测（A-04，"
                "2026-11-03）chat 三发 top_logprobs=5 单独出现（无 "
                "logprobs）全部 HTTP 400，错误体「top_logprobs "
                "is only allowed when logprobs is enabled」——对"
                "未开 logprobs 的 top_logprobs 额外拒绝。整改建议"
                "（即预期结果）：按官方行为处理 top_logprobs（未"
                "开 logprobs 时也接受），不额外拒绝；若上游确实"
                "不支持，错误体应说明能力缺失而非参数非法。用户"
                "判定口径（2026-11-06）：top_logprobs=5 不要拒"
                "绝、按官方 HTTP 200 即可；正文为空不判定失败"
                "（R-03 轮移除，仅保留 A-04 请求——用户指定 "
                "2026-11-06）。双协议覆盖：chat 协议——A-04 "
                "三发复现 top_logprobs=5 单独出现（content=\"只回"
                "复:好\"、max_tokens=32，请求体工单原样：字段序 "
                "model/messages/max_tokens/top_logprobs、无 stream "
                "字段）→ 200+choices 非空（正文/finish_reason/"
                "logprobs 结构留观察不计判据——小配额+默认思考计"
                "入易 length，K31 域形态；客户预期仅定义接受语"
                "义）；"
                "msg 协议（/anthropic/v1/messages）无 logprobs 参数"
                "语义——A-04 镜像 3 发（top_logprobs 单独出现、"
                "content 工单原样字符串、max_tokens=512 套件必需字"
                "段值——工单 32 为 chat 小配额口径）硬断言统一行"
                "为：全部 400 且错误体指明字段"
                "（含 'logprobs'，top_logprobs 子串覆盖，能力缺失"
                "说明口径）或全部 200；正文为空不判定失败（用户"
                "口径：top_logprobs=5 不拒绝、官方 200 即可——空"
                "正文留观察，用户指定 2026-11-06），混现即 FAIL。"
                "max_tokens/thinking/采样参数工单未指定——不传"
                "（不注入）；msg 协议 max_tokens 为必需字段；A-04 "
                "工单三发采集间隔 1s（节奏非判据），复现按套件相邻 "
                "3s",
                "top_logprobs_stable_support_agdc2_48",
                "P2",
                "chat 协议 top_logprobs=5 单独出现（未开 logprobs）应 HTTP 200 接受；msg 协议对未知字段行为统一（全 400 指明字段或全 200）",
            ),
            (
                "K34",
                "多模态媒体块该拒未拒（msg 侧静默丢弃返回 200）"
                "应 400 明确拒绝（chat+msg 双协议）",
                "客户问题（工单 P2 R-04 补充证据 A-01，多模态）：官"
                "方行为 glm-5.3 为非多模态模型——请求携带图片/音"
                "频/视频/文档（base64 与 URL 两种载体）必须 400，"
                "返回 2xx 即不合格；原始问题：msg 协议下返回 200 "
                "该拒未拒——媒体块被静默丢弃：prompt_tokens 仅 "
                "17-43（媒体未进入分词器）、正文自述『没有收到"
                "视频/音频/文档』，同一素材 chat 协议渠道返回 400"
                "（同一渠道、同一文件、两种协议两种结果）；整改建"
                "议（客户给出）：/v1/messages → OpenAI 转换层对 "
                "media block（video/audio/document）前置校验返回 "
                "400 并给出明确文案，不得剥离媒体块后继续转发，"
                "URL 载体同样必须 400、不得自行抓取/转文字/降级纯"
                "文本，chat 协议也应相同处理。本用例双协议各 5 发"
                "共 10 发（用户指定：message 协议和 chat 协议都要 "
                "5 轮请求）：msg 5 发按工单原始记录依序复现（缺陷"
                "复现轮）——document×base64、text+audio×base64"
                "（文本块在前——工单原序）、video×base64、"
                "video×url（沿用本仓现有 MDN flower.mp4 地址——"
                "工单原 test-videos.co.uk 不复用，用户指定保留现"
                "有 URL）、video×base64；chat 5 发为同素材/同提"
                "示词/同块序镜像（整改『chat 协议也应相同处理』"
                "——一致性核验轮；part 映射：document→file part"
                "（file_data data URL——OpenAI chat 协议文档输"
                "入标准形态）、audio→input_audio、video→"
                "video_url（base64 发用 data URL））；媒体数据工"
                "单未提供完整 data——代码生成有效 base64（最小 "
                "PDF/WAV/MP4 容器，内存生成不落临时文件；拒绝校"
                "验在媒体块类型层不依赖可解码内容；双协议第 3/5 "
                "发共用同一生成 MP4——判定在类型层）；"
                "max_tokens=1024 工单原值（10 发同值镜像，豁免注"
                "入）；请求体不含 stream 字段（工单原始格式，两协"
                "议默认均非流式）；thinking/采样参数未含——不注"
                "入；相邻间隔 3s。官方实测基线（2026-11-16 双端 "
                "curl 比对，用户确认）：官方 msg audio×base64 → "
                "200（媒体块剥离纯文本作答，input_tokens=21）、"
                "chat input_audio → 400（通用 1210 文案），渠道"
                "同形态——audio 轮基线由「必须 400」修正为对齐官"
                "方实测。硬断言：document/video 8 发 HTTP 400"
                "（200=静默丢弃缺陷复现——A-01 形态（prompt_"
                "tokens 仅 17-43+正文自述未收到）留证）+ 错误体"
                "含对应媒体类型关键词（中英任一命中：document/"
                "文档/pdf、video/视频，大小写不敏感——20261104 "
                "实测整改错误体为中文，原纯英文口径误判已扩展双"
                "语匹配）；audio 2 发——msg 200/400 均 PASS"
                "（200=对齐官方实测、400=达客户整改要求），chat "
                "应 400，响应 message 先不进行断言（用户指定 "
                "2026-11-16），body 留观察日志；'text' 痕迹留"
                "观察日志",
                "multimodal_rejection_error_detail_agdc2_48",
                "P2",
                "非多模态模型收到文档/视频媒体块应 400 明确拒绝并指明类型；audio 轮按官方实测基线对齐（msg 200/400 均 PASS、chat 400），响应 message 暂不断言",
            ),
            (
                "K35",
                "关闭思考应按原厂 400 拒绝（enable_thinking="
                "false 与 thinking.type=disabled 双路径，chat+msg "
                "双协议）",
                "客户问题（工单 P1 R-07 补充证据 A-02 · chat/msg "
                "协议关闭思考的请求被放行，接口协议）：官方行为"
                "：原厂对关闭思考返回 400（原厂 HTTP 400）；贵"
                "方实测（A-02，2026-11-03 采集，2 发均 HTTP "
                "200）：渠道返回 200 并正常出文——chat 发 "
                "enable_thinking=false 放行且响应带 reasoning_"
                "content（思考仍开启，reasoning_tokens=91）、"
                "msg 发 thinking.type=disabled 放行且 content 带 "
                "thinking 块（思考仍开启），对照记为 http_"
                "status 400→200（HTTP 状态语义）；预期行为（整"
                "改）：统一关闭思考的拒绝口径——enable_thinking="
                "false 与 thinking.type=disabled 两条路径均按原"
                "厂返回 400，不得一条拒一条放。本用例按客户原始"
                "请求 A-02 依序复现（用户指定——两条路径都要按"
                "官方行为返回 400，覆盖两种协议）：路径1 chat 协"
                "议（/v1/chat/completions）enable_thinking=false"
                "（工单原样：content='23+19 等于多少？'、"
                "max_tokens=512、不含 stream 字段）；路径2 msg 协"
                "议（/anthropic/v1/messages，x-api-key + "
                "anthropic-version 头——K3 先例）thinking={"
                "'type': 'disabled'}（工单原样：content='23+19"
                "=?' 为字符串、max_tokens=512、stream=false 显式"
                "携带）；硬断言每路径：HTTP 400（200=放行缺陷"
                "复现——A-02 形态：200 且正常出文（思考仍开启）"
                "；500 等=非合规拒绝）；错误体参数名痕迹（路径1 "
                "enable_thinking/路径2 thinking）留观察不计判据"
                "（官方拒绝文案常含参数名；排除通用『模型服务调"
                "用失败』不含参数名缺陷形态）；max_tokens=512 "
                "工单 2 发同值（豁免注入）；采样参数未含——不注"
                "入；相邻间隔 3s",
                "enable_thinking_param_rejection_agdc2_48",
                "P1",
                "chat 侧 enable_thinking=false 与 msg 侧 thinking.type=disabled 两条路径均应 HTTP 400 拒绝，不得一条拒一条放",
            ),
            (
                "K36",
                "finish_reason 判定对齐官方（stop 语义——流式/多段/结构化 × 双协议）",
                "客户问题（工单 P1 R-06，接口协议）：官方行为 "
                "finish_reason=stop（20_chat_stream_002 / "
                "20_chat_ms_001 / 20_chat_structured_002 三例）；贵"
                "方实测同一请求渠道返回 finish_reason=length，官方"
                "返回 stop（三例一致复现）。整改建议：对齐 "
                "finish_reason 判定——思考 token 不应把正常结束的请"
                "求判成 length 截断。本用例按官方行为进行预期断言"
                "（用户指定），覆盖三种请求形态 × 双协议（chat + "
                "msg——K31 起口径）：流式（SSE 收集终止字段与正文）、"
                "多段（content 数组多段文本）、结构化（chat "
                "response_format=json_object / msg prompt 引导——"
                "K31 先例），硬断言每形态 × 每协议：终止语义对齐官"
                "方——chat finish_reason=='stop' / msg "
                "stop_reason=='end_turn'（length/max_tokens=缺陷"
                "复现：思考 token 计入判定把正常结束的请求误判截"
                "断）+ 正文非空（正常结束的佐证；正文空+length 为"
                "K31 思考耗光形态，非本例口径）。max_tokens=512（工"
                "单未附原始 payload——适中值，正文远低于配额而计入"
                "思考的实现易触顶误判，对判定语义敏感）；thinking/"
                "采样参数未指定——不注入",
                "finish_reason_stop_semantics_agdc2_46",
                "P0",
                "finish_reason 判定对齐官方 stop 语义：流式/多段/结构化 × 双协议下，正常结束不得被误判为 length 截断",
            ),
            (
                "K37",
                "n=2 请求应 400 拒绝且不挂死（返回提示信息）",
                "客户问题（工单 P0，异常）：贵方实测 n=2 请求无响"
                "应直至超时——参数电池 3/3 轮 TimeoutError（已重"
                "试 1 次仍超时）、协议电池 2 例 ReadTimeout、直连"
                " 300s 超时，该挂死同时导致模块 4 的 n=2 探针被记"
                "为『无效』而未计失败；官方行为为 HTTP 200（返"
                "回 1 个 choice）。客户明确需求（2026-11-06，契"
                "约口径）：当 n=2 时 400 拒绝，并返回相应的提示"
                "信息，但不能卡死（示例响应：HTTP 400 "
                "{\"code\":1210,\"message\":\"参数有误：glm-5.3 "
                "仅支持 n=1，收到 n=2 (request id: ...)\"}）——"
                "客户明确需求优先于官方对齐（用户指定按新契约断"
                "言，替代原官方 200+单 choice 口径）。本用例"
                "chat 2 发对齐工单 055/056 口径，工单原值原样保"
                "留（说一句话。/max_tokens=16/n=2），单发直发不"
                "重试，requests timeout=30s 硬超时（超时即 "
                "FAIL——挂死复现显式计入失败，纠正『无效不计失"
                "败』漏报形态）；硬断言每发：30s 内返回 + HTTP "
                "400（200 放行=未按客户契约拒绝；500 等=非合规"
                "拒绝）+ 提示信息指明 n 参数限制（响应体合法 "
                "JSON、message 非空且含 n=1/n=2 子串，大小写不"
                "敏感）；错误码 code（如 1210）/request id/"
                "elapsed 留观察；chat 单协议（n 为 OpenAI 参数，"
                "msg 无该语义——工单证据仅 chat，msg 未知参数行"
                "为由 K33/K35 覆盖）；thinking/采样参数未含——"
                "不注入",
                "n2_request_hang_timeout_agdc2_48",
                "P0",
                "n=2 请求应在 30s 内返回 HTTP 400 且错误信息指明 n 参数限制（不得挂死或无提示）",
            ),
            (
                "K38",
                "max_completion_tokens 别名单 token 请求不挂起"
                "（与 tokens 主路径同延迟水平）",
                "客户问题（工单 A-A01，异常）：官方判定通过——"
                "max_completion_tokens 别名为单 token 请求，被接受"
                "并按 max_tokens 语义立即截断返回；贵方实测客户原"
                "始请求 1 发即挂起——180s 请求超时、无响应（HTTP "
                "0，采集未落盘）。预期行为（整改）：不得触发 180s "
                "级挂起；需与 tokens 主路径同延迟水平。本用例按原"
                "始请求与预期行为验收（用户指定），chat 单协议 2 "
                "发：别名轮工单原样（Write a long essay about "
                "turbines.+max_completion_tokens=1，字段序 model/"
                "messages/max_completion_tokens，无 stream 字段）"
                "1 发对齐工单口径；主路径轮同 prompt max_tokens=1 "
                "对照基线 1 发。硬断言：别名轮 30s 硬超时（requests "
                "timeout=30s——对齐 K37 先例，远低于工单 180s 挂起"
                "水平；单发直发不重试——重试掩盖挂起证据且超时等待"
                "翻倍）内返回、HTTP 200（官方判定通过）+ 响应体合"
                "法 + usage.completion_tokens<=2（别名生效——单 "
                "token 截断；字段被丢弃则长文数百 token）；主路径"
                "轮 30s 内返回 + 200；同延迟水平判据：别名 "
                "elapsed<=主路径 elapsed*3+10s（容网络抖动）。超"
                "时即 FAIL 挂起复现；字节缓流形态留观察人工分派"
                "（K37 口径）；finish_reason/正文留观察（1 配额默"
                "认思考计入易空正文+length——K31 域形态非本例判"
                "据）。chat 单协议（max_completion_tokens 为 "
                "OpenAI 别名字段、Anthropic /v1/messages 无该字段"
                "——msg 未知参数行为由 K33/K35 覆盖）；模型名由环"
                "境注入；thinking/采样参数工单未含——不注入",
                "max_completion_tokens_alias_single_token_agdc2_48",
                "P0",
                "max_completion_tokens 别名单 token 请求应与 tokens 主路径同延迟水平，不得触发长时间挂起",
            ),
            (
                "K39",
                "历史 assistant 消息 reasoning/reasoning_content "
                "双字段共存兼容核验（同值/异值 × 两字段序）",
                "客户问题（工单 AGDC2-47，接口协议）：多轮对话历史 "
                "assistant 消息同时携带 reasoning 与 reasoning_"
                "content（合法 JSON 两个不同键）即 HTTP 400、错误码 "
                "json_parse_error、提示 duplicate field reasoning_"
                "content——两字段值相同或不同均报错；单字段（仅 "
                "reasoning 或仅 reasoning_content）调用成功；客户"
                "生产调用大量报错。官方 API 验证结论（AGDC2-47 测"
                "试资料，2026-11-05 Kimi K3 官方端点）：同一请求形"
                "态 14 组合（字段变体 × 默认/关闭思考）全部 HTTP "
                "200、finish_reason=stop、回答 3——双字段共存不必"
                "然导致错误（含双字段同值/异值 × 两字段序全部 "
                "200）。预期行为（整改）：历史消息同时存在 "
                "reasoning 与 reasoning_content，无论两字段值相同"
                "或不同、哪个字段在前，均不得 400，应正常请求成"
                "功。本用例按官方验证请求原样复现（用户指定：只测"
                "双字段共存场景——单字段/无字段场景不测；调整两字"
                "段顺序 × 覆盖同值/异值），chat 单协议 4 发（相邻"
                "间隔 3s），同一三消息结构（user What is 1 + 1? "
                "Reply with only the number. / assistant "
                "content=2 携双思考字段 / user Add 1 to the "
                "previous answer. Reply with only the number.），"
                "请求体官方验证原样（字段序 model/stream/max_"
                "tokens=512/messages，stream=false，thinking 默认"
                "模式不传）：同值/reasoning 在前、同值/reasoning_"
                "content 在前（两字段均 1 + 1 = 2.）、异值/"
                "reasoning 在前、异值/reasoning_content 在前"
                "（reasoning=Compute the sum.、reasoning_content="
                "The answer is two.）。硬断言每发：HTTP 200（400 "
                "json_parse_error/duplicate field reasoning_"
                "content=缺陷复现）+ 响应体合法 + choices 非空 + "
                "正文非空（空正文+finish=length 留观察——512 预算"
                "默认思考计入耗尽属 K31 域形态；空正文且 finish≠"
                "length 即 FAIL）。finish_reason/回答含 3（官方"
                "验证回答为 3——生成质量非本例判据）留观察。显式关"
                "闭思考模式不测（官方双模式均 200 证明字段兼容性"
                "与模式正交；K35 已确立网关对关闭思考 400 拒绝口"
                "径——另一缺陷域）；chat 单协议（Anthropic /v1/"
                "messages 无 reasoning 字段形态——思考经 thinking "
                "content block 承载，msg 未知参数行为由 K33/K35 "
                "覆盖）；模型名由环境注入；thinking/采样参数官方"
                "验证请求未含——不注入；适用 GLM-5.3 与 Kimi K3"
                "（双 marker GLM53+KimiK3——工单缺陷经 Kimi K3 官"
                "方端点验证，请求同构无模型分支）",
                "reasoning_dual_field_history_accepted_agdc2_47",
                "P0",
                "同一历史 assistant 消息同时携带 reasoning 与 reasoning_content 双字段时（同值/异值 × 两字段序 4 组合）均应 HTTP 200 正常响应",
            ),
            (
                "K40",
                "跨协议 thinking 链路核验（msg 端点思考 block 稳"
                "定+OpenAI 体混用留证，msg 单协议）",
                "客户问题（K40 工单补充信息，2026-11-10）：客户链路"
                "为最终客户 Anthropic 协议 → 乐信网关（协议转换）→ "
                "OpenAI 协议 → 本平台；客户反馈 4 点——①存在协议转"
                "换；②已开启透传；③客户用例疑似「OpenAI 协议请求体"
                "调 Anthropic 协议接口」；④部分乐信重现请求看不到 "
                "thinking 数据。本例在 alayanew 侧回答两点：Anthropic "
                "端点对合法 thinking 请求是否稳定返回 thinking "
                "content block（「看不到 type:thinking」的正向判据"
                "——msg 链路响应映射完整性，工单「统一携带」预期在 msg 侧的口径）；混"
                "用形态行为确定性留证（无官方基线，不定 200/400 正"
                "误）。轮次（用户确认：全部三轮+消息自拟+P1）：正向"
                "稳定轮 ×3 硬断言（Anthropic 原生体 max_tokens=2048"
                "+thinking={\"type\": \"enabled\", \"budget_tokens\":"
                " 1024}——budget 取官方最小合法值且须小于 max_"
                "tokens——每发断言 HTTP 200+含 thinking block 且文"
                "本非空+含 text block 且文本非空+stop_reason=="
                "\"end_turn\"，任发缺 thinking block=客户现象在 "
                "alayanew msg 链路复现）；混用留证轮 ×2 弱断言（OpenAI "
                "体 thinking={\"type\": \"enabled\"} 无 budget_"
                "tokens——K40 工单形态混用签名——打 msg 端点，弱断"
                "言两发行为一致（状态码一致+200 时 thinking 存在性"
                "一致），全量留证）；默认档观察轮 ×1 纯观察（同消息不"
                "带 thinking，观察 thinking block 有无——对账客户第"
                " 4 点请求侧读法）。msg 端点 /anthropic/v1/messages+"
                "x-api-key+anthropic-version: 2023-06-01 头（K3/"
                "K35 先例）；非流式（客户信息未指明 stream——不注"
                "入）；模型名由环境注入；相邻间隔 3s；超时沿用全"
                "局。GLM-5.3 专用（工单模型为客户内部档位名）。不进 smoke 集"
                "：新用例首跑观察期；3+2+1 共 6 请求",
                "anthropic_thinking_block_stable_cross_protocol_agdc2_54",
                "P0",
                "Anthropic 端点对合法 thinking 请求应稳定返回 thinking+text 双 block（3 发硬断言）；OpenAI 体混用形态行为一致性留证（2 发弱断言）",
            ),
            (
                "K41",
                "stop 空数组应正常响应核验（400 拒绝缺陷，chat 单"
                "协议）",
                "客户问题（新工单，参数校验）：请求带 stop=[]（空数"
                "组）时平台 400 拒绝，两种错误形态（两个 request "
                "id）——上游校验错透传 {\"error\": {\"message\": "
                "\"Validation: Stop sequences array cannot be "
                "empty (...)\", \"type\": \"upstream_error\", "
                "\"param\": \"400\", \"code\": \"bad_response_"
                "status_code\"}} 与平台参数错 {\"code\": 1210, "
                "\"message\": \"max_tokens 超出范围 [1, 131072] "
                "(...)\"}；预期（整改）：正常响应、正常结束（finish"
                "=stop），不应触发模型服务的最大输出上限 128k。本用"
                "例单发 stop=[] 请求（参数处理确定性，K6/K23 先例），"
                "请求体最小构造（stop=[] 工单唯一原样参数+自拟最小 "
                "user 消息——工单未携带消息内容；max_tokens 不传——"
                "用户确认 2026-11-09：工单未提供不注入，且缺省填充"
                "上限缺陷路径恰好由不传覆盖；stream/thinking/采样参"
                "数未含——不传不注入；模型名由环境注入——工单无模"
                "型线索）。断言：1) HTTP 200（400=缺陷复现——两种"
                "工单错误文案归类留证）；2) 合法 JSON+choices 非空；"
                "3) finish_reason==\"stop\"（正常结束——工单原话；"
                "length=触发输出上限 128k 形态）；4) 正文非空。观察"
                "（不计判据）：400 时错误体归类（Stop sequences "
                "array cannot be empty→上游校验错形态/max_tokens 超"
                "出范围+code 1210→平台参数错形态）；200 时 usage."
                "completion_tokens 异常大（撞 128k 上限痕迹）留痕。"
                "超时沿用全局（工单未涉及挂死/超时语义）。chat 单协"
                "议（错误体为 chat 形态响应；msg 未知参数行为由 "
                "K33/K35 覆盖）。GLM-5.3 专用（工单无模型线索，缺陷"
                "为平台/引擎层 stop 校验与 max_tokens 上限路径，无模"
                "型分支）",
                "empty_stop_array_normal_response_agdc2_53",
                "P1",
                "stop=[]（空数组）请求应正常响应：HTTP 200、finish_reason=stop、正文非空，不得触发 400 或 128k 输出上限",
            ),
            (
                "K42",
                "Kimi-K3 工具调用长参数流式停流核验（间隔<30s+正常终"
                "止，chat 单协议）",
                "客户问题（工单 AGDC2-45 · Kimi-K3 流式中途停流）："
                "kimi-k3 流式请求正常出流（~70 chunk/s、已出 1480 "
                "tokens）后正文结束，连续 30s 无任何字节——无 "
                "finish_reason/tool_calls/[DONE]，连接未断，客户端按 "
                "30s 无数据取消策略断开（网关日志「客户端已断开，已中"
                "断渠道 #20 上游请求」）；多条历史请求同形态（中断、"
                "finish_reason 为空）。根因（排障报告确认）：SGLang "
                "0.5.21 kimik3_detector 工具调用解析器按完整 call 整"
                "包输出、不增量发工具参数——长参数生成阶段参数全部缓"
                "存在解析器内，SSE 无新数据无心跳（serving_chat.py 空"
                "时不 yield）；线上抓包 3 样本空窗 71.697/89.010/"
                "116.724s（恢复时一次性返回 7952/12831/12044 字符参"
                "数），均超客户 30s 取消阈值。本用例单发原样回放抓包请"
                "求 tests/data/k42_request_original.json（231,432 字"
                "节，sha256 371b1753...；78 messages/25 tools/31 历史"
                "工具调用，agentic 工作流场景——报告方法 C 口径：单并"
                "发、读空闲 180s、总时限 600s）。请求构造：messages/"
                "tools/temperature=1/max_completion_tokens=131072/"
                "stream=true/stream_options={\"include_usage\": true}/"
                "reasoning_effort=\"high\" 全部原样（抓包原样参数）；"
                "stop/tool_choice/seed/采样参数未含——不注入；model 由"
                "环境注入（用户确认 2026-11-09——与既有 K 用例一致，"
                "运行环境指向 Kimi-K3 实例）。判定（单发，四断言）："
                "1) HTTP 200 + SSE 事件流；2) 正常终止——收到非空 "
                "finish_reason 且收到 [DONE]（缺陷形态=两者皆无直至"
                "客户端断开）；3) 全程任意相邻 SSE 事件间隔 < 30s（客"
                "户取消阈值；缺陷实测 71.7-116.7s 空窗；TTFT 不计"
                "入——首 token 问题报告声明另行排查）；4) finish="
                "tool_calls 时逐 tool index 拼接 arguments 为完整 "
                "JSON 且工具名非空（报告修复验证标准 4）。观察（不计"
                "判据）：TTFT（历史实测 22.6/44.2s）、事件数、最大事"
                "件间隔及位置、工具参数增量事件数（修复标准 2 证据"
                "——长参数阶段应有多段 delta 而非整包）、参数字符数、"
                "usage、请求文件 sha256 留痕。超时：读空闲上限 180s"
                "（requests 读超时按字节间隔计——K37/K38 先例；永久停"
                "流触发 ReadTimeout=缺陷形态 FAIL）；总时限 600s 墙"
                "钟检查。chat 单协议（工单为 chat SSE 流式）。仅 "
                "KimiK3（工单模型 Kimi-K3，缺陷为 SGLang K3 工具解析"
                "器层，无其他模型分支）",
                "kimik3_long_tool_args_stream_no_stall_agdc2_45",
                "P0",
                "工具调用长参数流式输出场景，增量间隔应 <30s 且流正常终止，不得中途停流",
            ),
            (
                "K43",
                "responses 端点空 input 400 拒绝核验（对齐官方，"
                "responses 单协议）",
                "客户问题（工单 AGDC2-55 · alayanew vs 智谱官方未对齐 "
                "#48）：相同请求 POST /v1/responses {\"model\": \"glm-"
                "5.3\", \"input\": [{\"role\": \"user\", \"content\": "
                "[{\"type\": \"input_text\", \"text\": \"\"}]}], "
                "\"max_output_tokens\": 32}，alayanew 返回 200（错误"
                "——空 input 文本被接受并生成 reasoning 内容，status="
                "incomplete/incomplete_details.reason=max_output_"
                "tokens，usage output_tokens=32），智谱官方返回 400 "
                "{\"error\": {\"code\": \"invalid_request\", "
                "\"message\": \"输入不能为空\", \"type\": "
                "\"invalid_request\"}}。预期（对齐官方）：400 拒绝，"
                "错误体 code=invalid_request、message 含「输入不能为"
                "空」。本用例单发非流式原样请求（请求体全部工单原样，"
                "仅 model 环境注入；responses 端点 staging 网关已"
                "有——报文实证）。断言：1) HTTP 400（200=缺陷复现"
                "——空输入被接受，响应结构 status/incomplete_details/"
                "output/usage 留证）；2) 错误体 code==\"invalid_"
                "request\"；3) message 含「输入不能为空」（对齐官方原"
                "文）。观察（不计判据）：400 时错误体全文；200 时缺陷"
                "响应结构留证。超时沿用全局（工单未涉及挂死/超时语"
                "义）。responses 单协议（缺陷为 responses 端点空输入"
                "校验缺失；chat 端点无关）。GLM-5.3 专用（工单模型 "
                "glm-5.3）。无新增数据文件（请求短小完整内联）",
                "responses_empty_input_rejected_agdc2_55",
                "P1",
                "responses 端点空 input 请求应对齐官方返回 400 invalid_request（输入不能为空），不得 200 放行",
            ),
            (
                "K44",
                "reasoning_effort=\"none\" 应被 400 拒绝核验（code "
                "1210 硬断言；message 按官方文案对齐为警告观察，"
                "chat 单协议）",
                "客户问题（工单 AGDC2-55 · alayanew vs 智谱官方未对"
                "齐 #10，2026-11-11 复测修正）：相同请求 POST "
                "/v1/chat/completions（确认参数 max_completion_"
                "tokens=128 + reasoning_effort=\"none\"——标题与 "
                "alayanew 错误文案双重佐证；原始消息 349,732 字符被截"
                "断不可得，校验为参数校验层与消息内容无关），实测两侧"
                "均 400（工单原记录「官方 200 接受」有误）：alayanew "
                "返回 400 {\"code\": 1210, \"message\": "
                "\"reasoning_effort 取值非法: none（glm-5.3 仅支持 "
                "low / high / max）\"}（顶层 code/message 形态），智"
                "谱官方返回 400 {\"error\": {\"code\": \"1210\", "
                "\"message\": \"该模型始终思考，不支持关闭思考；请使"
                "用 low、high 或 max。\"}}（嵌套 error 形态）——两侧"
                "同拒，仅文案与结构不同。预期（用户指定 2026-11-11）："
                "400 拒绝 + code==1210；message 按官方文案对齐为警告"
                "观察（alayanew 文案与官方不一致时 warning 留证、不"
                "致失败）。本用例单发非流式：请求体 = 工单确认参数 "
                "max_completion_tokens=128 + reasoning_effort="
                "\"none\" 原样 + 自拟最小 user 消息（工单消息不可得"
                "且不影响校验路径）；模型名由环境注入；两侧实测响应均"
                "非流式形态——stream 不传（不注入）。断言：1) HTTP "
                "400（200=none 被接受——与两侧实测预期不符，留证 "
                "FAIL；500 等其他状态同样 FAIL）；2) 错误体合法 JSON "
                "且 code==1210（顶层 code 与嵌套 error.code 兼容解"
                "析，int/字符串兼容——两侧实测均为 1210）。观察（警告"
                "不计判据）：message 对齐官方文案「该模型始终思考，不"
                "支持关闭思考；请使用 low、high 或 max。」——一致时 "
                "info 留痕；不一致（alayanew「reasoning_effort 取值非"
                "法: none（glm-5.3 仅支持 low / high / max）」形态即"
                "不一致）时 warning+record_warning 留证（实际/官方文"
                "案对照），不致失败。超时沿用全局。chat 单协议（校验"
                "为 chat 参数校验层）。GLM-5.3 专用（工单模型 "
                "glm-5.3）。无新增数据文件",
                "reasoning_effort_none_rejected_agdc2_55",
                "P1",
                "reasoning_effort=\"none\" 应返回 400 拒绝且错误码 1210，message 文案与官方对齐情况仅警告观察不计判据",
            ),
            (
                "K45",
                "responses 端点思考计数核验（reasoning_tokens 恒 0 缺"
                "陷，responses 单协议）",
                "客户问题（工单实证，2026-11-10）：POST /v1/responses 原"
                "样请求（glm-5.3、instructions=\"Answer concisely.\"、"
                "input 单 user 消息「Compute 47*89 step by step, then "
                "reply with just the number.」、max_output_tokens=1024、"
                "stream=false）响应 200 completed——思考已下发（type=="
                "\"reasoning\" 块 summary 为完整思考过程）且已计入 "
                "output_tokens（545 vs 可见正文 \"4183\" ≈2 token），但 "
                "usage.output_tokens_details.reasoning_tokens=0——明细"
                "恒 0 与总量自相矛盾=缺陷。原样回放 ×3（每发独立断"
                "言，相邻 3s——「恒 0」稳定性复现口径）：HTTP 200+合"
                "法 JSON+output 数组；有思考内容（reasoning 块 summary "
                "非空）；有正文（message 块 output_text 非空，数值正误"
                "不定留证）；reasoning_tokens>0（恒 0/缺失=缺陷复现）"
                "且 ≤output_tokens（K30 断言4 下界口径）。请求体五字"
                "段工单原样，仅 model 环境注入；工单密钥不入库（鉴权"
                "走环境配置）；thinking/采样参数未带——不注入；非流"
                "式（stream=false 原样）；超时沿用全局。GLM-5.3 专用"
                "（工单模型 glm-5.3，缺陷为 usage 计数口径，无模型分"
                "支）。无新增数据文件",
                "responses_reasoning_tokens_counted",
                "P0",
                "responses 端点思考已下发时 usage.output_tokens_details.reasoning_tokens 必须如实上报（不得恒 0 或缺失）",
            ),
            (
                "K46",
                "用户正文与多轮历史含聊天模版控制词转义核验（think "
                "标签字面量截断缺陷+多轮历史场景，chat 单协议，"
                "AGDC2-58）",
                "客户问题（工单 AGDC2-58 · 杭州永沐科技，2026-11-"
                "10，状态修复中）：POST /v1/chat/completions（glm-"
                "5.3-flash、max_tokens=2000、单 user 消息 \"Reply "
                "with exactly this line and nothing else: A＜think＞B"
                "＜/think＞C\"）——模型仅输出 \"A\"，加大推理程度无效；"
                "期望输出 A＜think＞B＜/think＞C。开发分析确证根因（输入"
                "侧编码链路，非推理解析器）：用户提示词正文含聊天模"
                "版控制词 ＜think＞/＜/think＞ 字面量，模版渲染未做转义被"
                "编码成控制 token 与模版自身思考标签碰撞——＜think＞B..."
                " 部分被提前截断；修复=transformers≥5.20.2 sanitize_"
                "control_tokens（vLLM main-1106+transformers v5.21.0 "
                "支持，部署默认开启）或改造 Dynamo 编码器。客户新增"
                "场景（用户提出 2026-11-25）：多轮对话历史消息（user"
                " 上轮提问与 assistant 上轮回复）含 A＜think＞B＜/think＞"
                "C 类标签作为历史传入下一轮——模版渲染整段历史同样须"
                "转义；未处理形态：历史被当作思考标签吞掉致模型无从"
                "复述/输出被截断。用户确认设计（2026-11-25）：K46 用"
                "例内增强；构造历史+真实两连发都做；历史 user+"
                "assistant 轮均含标签；第二轮用干净正文复述历史指令"
                "（隔离历史转义面）。用户追加确认（2026-11-25）："
                "「第 1 轮输出作为下轮请求 reasoning_content 输入」"
                "的思考历史场景两方案都做（K25 回填形态先例；K39 "
                "双字段共存已覆盖 schema 层）——思考历史中控制词字"
                "面量是请求/思考内容本身的文本，须作为正文保留，不"
                "得被识别为模版思考标签而丢弃（用户核心语义）。"
                "5 请求非流式（S1 工单原样单发回放；S2 构造历史单请"
                "求（assistant 历史带空 reasoning_content 字段——用"
                "户确认 2026-11-26 替换原无字段形态：复测差分证据 S2 "
                "无字段失败/S3b/S4 带思考字段通过，空字段形态定位触"
                "发条件）；S3 真实两连发——第 1 发真实回复作 assistant 历"
                "史、响应含 reasoning_content 时思考一并随历史回填"
                "字段原样重放（无思考字段则该变体路径空转不构造）、"
                "第 2 发复述指令；S4 构造思考历史——assistant 历史 "
                "content=构造回复+reasoning_content=含控制词字面量"
                "思考文本（工单口径构造，字面量出现 2 次）+user 复述"
                "指令，确定性不依赖真实输出；S1→S4 相邻 3s），每请"
                "求四断言（软收集，用户确认 2026-11-26：任一场景失败"
                "记录后不中止后续场景，5 请求全部执行后末尾汇总断言——"
                "一次运行产出全部场景证据；用例整体判定=任一断言失败即 "
                "FAIL，判定口径不变）：断言1 HTTP 200+合法 JSON+"
                "choices 非空；断言2 finish_reason 非空；断言3 正文"
                "非空；断言4（核心）正文 strip 后包含完整控制词字面量"
                " ＜think＞B＜/think＞（S1 缺陷形态仅 \"A\"；S2/S3/S4 "
                "历史被吞则无从复述——多轮变体缺陷形态）。观察（不"
                "计判据）：与期望行严格相等对照、reasoning_content "
                "存在性"
                "与长度（输出侧是否二次吞标签/历史被吞进思考留"
                "证）、finish 值。请求体工单原样（max_tokens="
                "2000+消息原文——控制词字面量精确复现），model 环"
                "境注入；seed/temperature（Wiki 复现辅助参数）不注"
                "入；stream/thinking/采样参数未含——不注入；超时沿"
                "用全局。chat 单协议；仅 GLM-5.3-Flash（工单模型 "
                "glm-5.3-flash，缺陷实证于 flash 编码链路）。无新增"
                "数据文件",
                "user_content_control_word_escape_agdc2_58",
                "P0",
                "用户正文、多轮历史及思考历史消息含聊天模板特殊标记时应被正确转义处理，历史含标记时下一轮应能正确复述不受影响，思考历史中标记应作为文本保留不被丢弃",
            ),
            (
                "K47",
                "Kimi-K3 思考开关参数对齐官方核验（不传/enabled 应思考、"
                "disabled/effort+disabled 不思考、effort 四档应思考，"
                "chat 单协议）",
                "客户问题（工单比对文档，2026-11-11）：渠道与 Kimi-K3 官方"
                "思考开关参数行为不一致——①不传思考参数：官方思考、渠道"
                "不思考（缺陷）；②thinking={\"type\": \"enabled\"}：官方思"
                "考、渠道被忽略不思考（缺陷）；③thinking={\"type\": "
                "\"disabled\"}：双方不思考；④reasoning_effort（low/"
                "medium/high/max）：双方思考（渠道唯一能开思考的方式）；"
                "⑤reasoning_effort+thinking={\"type\": \"disabled\"}：双"
                "方不思考。预期全按 Kimi 官方行为断言：思考场景（S1/S2/"
                "S4 四档）断言 reasoning 信号存在（message.reasoning_"
                "content/reasoning 非空 或 usage.reasoning_tokens>0），"
                "不思考场景（S3/S5）断言 reasoning 字段空 且 reasoning_"
                "tokens==0 且 content 非空、finish_reason 非空。请求体"
                "自拟（工单仅含参数形态）：短算术 prompt，思考场景 max_"
                "tokens=512、不思考场景 64，非流式 8 请求相邻 3s；模型"
                "名环境注入；stream 不传；超时沿用全局。chat 单协议；仅"
                "KimiK3（工单模型 Kimi-K3，思考开关契约为模型方行为）。"
                "无新增数据文件",
                "kimik3_thinking_switch_contract",
                "P0",
                "思考开关五种参数形态（不传/thinking enabled/thinking disabled/reasoning_effort 各档位/effort+disabled）应与官方模型行为一致：不传与 enabled 应回思考内容，disabled 与 effort+disabled 不应思考，各 effort 档位应思考",
            ),
            (
                "K48",
                "chunk_include_usage 中间帧累计 usage 核验（chat 单协议）",
                "客户问题（工单 AGDC2-63，广西智算）：chat 接口流式请求设置 "
                "stream_options.chunk_include_usage=true 后，SSE 中间数据帧没有累计 "
                "usage——渠道未支持该智谱官方参数（官方语义：每一帧返回当前累计用量；"
                "区别于 OpenAI include_usage 仅末帧 usage）。官方证据：同请求官方 SSE "
                "每帧携带 usage（prompt_tokens 恒定、completion_tokens/reasoning_"
                "tokens 逐帧累计）；渠道实测中间帧仅 choices/created/id/model/object "
                "无 usage。预期按官方行为断言（当前渠道预期 FAIL——缺陷复现）：含 "
                "delta 内容（role/content/reasoning_content/tool_calls）的每个数据帧"
                "必带 usage 字典，usage.prompt_tokens/completion_tokens/total_tokens "
                "均为非负整数且 completion_tokens 单调不减（累计语义），finish_reason "
                "非空+[DONE] 收到。请求体工单原样（仅 model 环境注入）：messages="
                "[user \"9.8和9.11，哪个更大？\"]、reasoning_effort=max、temperature=1、"
                "top_p=0.95、thinking={\"type\": \"enabled\"}、stream=true、stream_"
                "options={\"chunk_include_usage\": true}；max_tokens 未含——不注入；"
                "采样参数工单原值原样保留（test_k 豁免全局覆盖）；单发流式；超时沿用全"
                "局。chat 单协议（chunk_include_usage 为 chat SSE 语义）；仅 GLM-5.3"
                "（工单模型 glm-5.3，缺陷为接口参数支持缺失）。无新增数据文件",
                "stream_chunk_include_usage_agdc2_63",
                "P0",
                "流式请求设置 stream_options.chunk_include_usage=true 后，SSE 各数据帧应携带累计 usage（prompt/completion/total tokens），中间帧缺失 usage 即未支持该参数",
            ),
            (
                "K49",
                "kimi 视频 base64 流式提交应 400 而非 5xx（chat 单协议）",
                "客户问题（2026-11-20 反馈）：以 base64 方式向 kimi 模型提交视频并走流式，"
                "渠道返回 500（接入点未开放视频通路，请求未被前置拒绝，在消息解析层抛出"
                "内部异常），客户端按瞬时故障多次重试无果。预期不支持的输入类型前置 4xx "
                "拒绝（400 明确错误）——调用方可区分调用方式问题与服务故障、不再无效重试。"
                "断言（当前渠道预期 FAIL——缺陷复现）：HTTP 400（5xx=缺陷复现、200/其他="
                "未按预期拒绝，均 FAIL）+ 400 错误体可解析 JSON 且含明确错误信息（error "
                "外层或 message 非空；error.code 记录观察，整改目标 unsupported_content_type "
                "落地前不硬断）。请求体自拟：messages=[user：text 询问+video_url 块"
                "（data:video/mp4;base64 内置最小合法 MP4 头 ftyp+mdat 40 字节——模态校验"
                "按 content 块 type 路由与内容字节无关，形态参考 test_c_multimodal 公网样例 "
                "flower.mp4，内置避免外网依赖）]、stream=true（客户场景流式）；model 环境"
                "注入；max_tokens/thinking 等未指定不注入。直接 session.post 直发（观察首"
                "响状态码，5xx 重试会掩盖客户反馈形态）；单发流式；超时沿用全局。chat 单"
                "协议；KimiK3+KimiK31（视频通路模态校验为 kimi 系接入层行为）。无新增数据"
                "文件",
                "kimi_video_base64_stream_agdc2_70",
                "P0",
                "以 base64 方式提交视频并走流式，不支持的输入类型应前置返回 400 明确错误（而非 5xx 内部异常），错误体应含明确错误信息",
            ),
            (
                "K50",
                "Kimi-K3 消息级动态工具声明核验（chat 单协议）",
                "客户问题（工单 AGDC2-71，2026-11-20）：同一提示词、同一工具定义"
                "（read_probe_code），仅在 messages[].tools 声明时返回 finish_reason="
                "\"stop\"、无 tool_calls；改为顶层 tools 后正常调用。客户诉求：确认是否"
                "支持消息级动态工具声明，支持则提供请求示例。官方口径（Kimi《动态加载"
                "工具》文档，2026-11-23 查阅）：支持消息级动态工具声明——在 messages 中"
                "插入 role=system 的消息并通过该消息的 tools 字段声明（与顶层 tools 并存；"
                "仅 kimi-k3.1-pro、kimi-k3 支持）；携带 tools 的 system 消息不能再携带 "
                "content 字段（否则 400 cannot be used with content）；官方文档未支持 user "
                "消息挂 tools。渠道 Router 实测（开发 20261122）：合法挂点（空 content 的 "
                "system/developer）可调用；user 挂点显式 400；公网入口对 user 挂点 200 静默"
                "忽略（入口一致性差异）。6 组对照（同一提示词、同一工具定义；客户挂点未"
                "知，请求体自拟）：S1 官方合法挂点（system 无 content 挂 tools，核心——"
                "200+finish_reason=\"tool_calls\"+tool_calls 含 read_probe_code，静默忽略=缺陷"
                "复现）、S2 顶层（对照前置）、S3 合法挂点流式、S4 4096 英文词+合法挂点"
                "（还原客户缓存场景，usage.prompt_tokens 留观不硬断）、S5 user 挂点（非官"
                "方形态探测——应显式 400 且错误信息明确，200 静默忽略=入口一致性缺陷，"
                "200+tool_calls=提升支持记录观察）、S6 system 带非空 content 挂 tools（官方"
                " 400 守护）。model 环境注入；max_tokens 小预算；temperature/thinking 等未"
                "指定不注入。chat 单协议；仅 KimiK3（kimi-k3 官方在动态工具支持列表）。无"
                "新增数据文件",
                "kimik3_message_level_tools_agdc2_71",
                "P0",
                "消息级动态工具声明的官方合法挂点（system 消息不携带 content 挂 tools）应可正常调用（finish_reason=tool_calls）；user 挂点等非官方形态应显式 400 拒绝而非静默忽略",
            ),
            (
                "K51",
                "PDF base64 与文本混合 content 应支持（chat 单协议）",
                "客户问题（2026-11-20 反馈）：user 消息 content 数组同时携带 text 块"
                "（文档提问）与 file 块（PDF base64 Data URL），渠道返回 400——消息被"
                " schema 校验错配到 generic 分支（该分支 role 枚举不含 'user'、content"
                "必须为字符串），批量校验错误后报 decode_worker_failed_to_start。客户"
                "预期接口应支持 PDF base64 与文本混合输入（模型读取 PDF 并作答）。断言"
                "（支持预期，当前渠道预期 FAIL——缺陷复现）：HTTP 200 + choices 非空 + "
                "content 非空字符串——400 校验错误为缺陷复现（混合 content 无匹配分支，"
                "接口不支持 text+file 混合输入）。请求体自拟（反馈仅含参数形态与错误回"
                "执）：text 块「这份文档讲了什么？请用一句话回答。」+ file 块 file_data="
                "data:application/pdf;base64 内置最小合法 PDF（含 xref 表，程序构造避免"
                "外网依赖）；model 环境注入；max_tokens/stream 等未指定不注入。单发非流"
                "式；chat 单协议；GLM53（用户指定 2026-11-30 按 GLM-5.3 模型域归组——"
                "PDF file 块混合输入校验按 GLM-5.3 域）。无新增数据文件",
                "pdf_base64_text_mixed_content_support_agdc2_76",
                "P0",
                "user 消息 content 数组同时携带 text 块与 file 块（PDF base64）应被接口支持（200 正常应答），400 schema 校验失败即接口不支持缺陷",
            ),
            (
                "K52",
                "image_url 缺 url/空 url 应 400 而非 5xx（对照缺整个对象同分支，chat 单协议，3 发）",
                "客户问题（工单 AGDC2-77，2026-11-23；补充实测 2026-11-30）：/v1/chat/"
                "completions 入参校验层「应拒未拒」——image_url 缺 url 字段（{\"type\":"
                "\"image_url\",\"image_url\":{}}）挂 32 秒后返回 502 upstream_error（错误体"
                "带 request_id）；同族「缺整个对象」（{\"type\":\"image_url\"}）0.6 秒即 "
                "400 invalid_request。结论：校验只看 image_url 键是否存在、不看对象内 "
                "url 字段——空对象被原样透传上游，32 秒后以 5xx 返回。客户期望：url 缺"
                "失/为空与缺整个对象属同一类请求参数错误，都应在网关侧立即回 400 "
                "invalid_request_error（与「缺整个对象」走同一分支）；官方对「空 url」"
                "回 400（空值即拒）。整改建议：入参归一化层加字段级校验——image_url 存"
                "在时 url 必须为非空字符串（或 data: URL），禁止空 url 透传上游。"
                "video_url/input_audio 分支本单未采样——按 test_k 独立性规则不纳入。3 "
                "发软收集（用户确认 2026-11-30）：S1 对照锚点 {\"type\":\"image_url\"} "
                "缺整个对象（当前已 400——取其错误类型为同族基准）；S2 image_url="
                "{\"url\":\"\"} 空字符串；S3 image_url={} url 字段缺失（实测 32s 502 形"
                "态）；每发断言：HTTP 400（5xx=缺陷复现——透传上游内部异常对外、200/"
                "其他=未按预期拒绝）+400 错误体可解析 JSON 且含明确错误信息+错误类型与 "
                "S1 参照一致（invalid_request 同族、非 upstream_error；S1 参照缺失时降"
                "级为「类型非空且非 upstream_error」），末尾汇总断言任一失败即 FAIL。"
                "请求体自拟（反馈仅含参数形态）：text 块图片描述请求+image_url 块（三形"
                "态）；model 环境注入；max_tokens/stream 等未指定不注入。chat 单协议；"
                "KimiK3（用户指定 2026-11-23）。无新增数据文件",
                "image_url_empty_value_agdc2_77",
                "P0",
                "image_url 缺 url 字段或 url 为空值（声明图片输入但无图片数据）应与缺整个 image_url 对象同前置返回 400 invalid_request 明确错误（而非透传上游 5xx），错误体应含明确错误信息且错误类型同族",
            ),
            (
                "K53",
                "max_completion_tokens 边界值应 400 而非 5xx（chat 单协议，覆盖流式与非流式）",
                "客户问题（工单 AGDC2-78，2026-11-23）：kimi-k3.1 请求 max_completion_"
                "tokens 超上限返回 HTTP 500。客户预期：输入+输出预算超过模型上下文上限的"
                "请求应返回 HTTP 400（kimi-k3.1 上下文窗口 1M=1048576，输出预算上限即窗"
                "口本身；超上限属参数错误而非服务故障）。三组值（用户确认 2026-11-23 调"
                "整）：S1 max_completion_tokens=1048576（上限边界值，原 1048577 调整为 "
                "1048576）、S2 max_completion_tokens=1048575（边界值，用户确认同样需要响"
                "应 400）、S3 max_completion_tokens=1048577（超上限值，仅非流式，断言与 "
                "S1 相同）——非空输入下输入+输出预算均超 1M 窗口；同口径断言 HTTP 400"
                "（5xx=缺陷复现、200=官方自动调低口径差异——Kimi 文档：输入+预算超窗口"
                "时自动调低生成上限继续处理、其他=未按预期）+ 400 错误体可解析 JSON 且含"
                "明确错误信息（error 外层或 message 非空）；S1/S2 覆盖非流式与流式、S3 "
                "仅非流式（共 5 请求；流式 400 为普通 JSON 错误体非 SSE）。请求体自拟（反"
                "馈仅含参数形态）：短 user 消息；model 环境注入；temperature 等未指定不注"
                "入。chat 单协议；KimiK31（用户指定：测试模型 kimi-k3.1）。无新增数据文件",
                "kimik31_max_completion_tokens_over_limit_agdc2_78",
                "P0",
                "max_completion_tokens 边界值 1048576/1048575/1048577（输入+输出预算超模型上下文窗口）应前置返回 400 明确错误（而非 5xx 内部异常），覆盖流式与非流式",
            ),
            (
                "K54",
                "5m 长文本冷写入响应头写入量核验（chat+anthropic 双协议，覆盖流式与非流式，AGDC2-68）",
                "客户问题（工单 AGDC2-68）：执行「5m 长文本冷写入」用例时接口返回 "
                "HTTP 200，但响应头缺失 Msh-Usage-Cache-Write-Tokens-5m，用例判定"
                "「写入检查失败，已跳过回读」；连续执行两次结果完全一致（非偶发）。"
                "开发方案（修复中）：SGLang 推理侧 usage 返回 cache_write_tokens/"
                "cache_write_ttl_s（流式非流式均返回，PD 分离部署由 decode 侧带回 "
                "prefill 结果——实际写入量仅引擎可知，缓存按 64 token 一页存）；nexus "
                "新增 Msh-Usage-Cache-Write-Tokens-5m/1h 响应头（Chat/Messages 两端"
                "点；流式响应头在第一数据块前发出）。本用例按客户用例设计意图核验"
                "（用户确认 2026-11-30）：仅测 5m 长文本冷写入——双协议（Chat /v1/"
                "chat/completions + Anthropic /anthropic/v1/messages）×非流式/流式四"
                "组，正文开头随机 10 大写字母（每组独立，防历史/跨组缓存命中）+约 "
                "27k 字符中文填充（≈15.9k tokens，对齐开发实测 probe prompt≈15710 规"
                "模，远超 1024 最小可缓存）；5m 指定=cache_control={\"type\":"
                "\"ephemeral\",\"ttl\":\"5m\"} 挂长文本块（用户确认双协议同构）；写入"
                "断言 HTTP 200+响应头写入量存在且为正整数（缺失/非正整数=写入检查失"
                "败，跳过该组回读——缺陷复现）；响应体 usage.cache_creation."
                "ephemeral_5m_input_tokens 可选（存在须正整数且与响应头一致——响应"
                "头为写入量基准）；不请求、不校验 1h；写入通过后等 10 秒相同端点/鉴"
                "权/请求体回读——回读命中−写入侧前置命中须等于写入量（命中字段 "
                "chat=prompt_tokens_details.cached_tokens、anthropic=cache_read_"
                "input_tokens——2026-11-30 复测实测口径；前置命中=模板/系统公共前"
                "缀，开发实测同语义 15680−64=15616）；写入失败不回读；验证短时可读"
                "性不验证完整 TTL 存活。响应体字段按复测实测形态（chat 原生 "
                "prompt_tokens_details.cache_write_tokens/cached_tokens、anthropic "
                "cache_creation/cache_read——初版镜像 Messages 同名字段实测不存在，"
                "用户确认 2026-11-30 调整）；max_tokens=512（自拟——判据不"
                "依赖输出，K3 口径）；流式 Chat 附 stream_options.include_usage=true"
                "（协议必需）；模型名环境注入（kimi-k3——开发方案实证于 kimi-k3 "
                "SGLang usage 返回）；四组软收集末尾汇总断言（任一断言失败即 "
                "FAIL）；预期当前 FAIL（响应头缺失——缺陷复现），修复部署后转 "
                "PASS。KimiK3 单标记。无新增数据文件",
                "cache_cold_write_ttl5m_header_agdc2_68",
                "P0",
                "5m 长文本冷写入应返回写入量响应头（存在且为正整数），写入量与响应体计量一致，相同请求回读命中扣除前置命中后应等于写入量",
            ),
            (
                "K55",
                "Messages 协议不支持附件块应 400 而非静默剥离（chat 腿对照+图片对照，11 发，AGDC2-80 D1）",
                "客户问题（工单 AGDC2-80 · 百度智能云，2026-11-20 采集，纯文本 k3 "
                "整改交接单 D1 项 P0）：/v1/messages 块归一化层「应拒未拒（静默丢块）"
                "」——视频/音频/文档/视频 URL 四类不支持附件块共 5 发全部 200、全部剥"
                "离、正文全部自述「没有收到」，input_tokens 与纯文本同量级（附件 0 "
                "token 进入上下文）。三层判据：① 不支持的块必须拒绝——应回 400 "
                "invalid_request_error；② 同站点 /v1/chat/completions 对同样四类载荷四"
                "发一律 400；③ Messages 腿对图片类非法形态也能正确 400。整改建议：能"
                "落地的块（text、image.base64）正常转发且 input_tokens 随附件体积增长"
                "（带附件与不带附件不得相同——验收断言）；不支持或字段不全的块立即 "
                "400 与 chat 腿同款状态码与错误结构；删掉「剥离后按纯文本继续推理」分"
                "支。真值件按文档原文单列（S1b——用户指示 2026-11-30 按文档请求示例"
                "采用；素材自拟最小 mp4，真值语义不可复算仅类型判据）。12 发非流式软收"
                "集（用户确认 2026-11-30；报文结构照客户原文，base64 载荷自拟最小合法"
                "素材——块类型语义不依赖素材内容，图片 PIL 合成带文字图）：G0 Messages "
                "纯文本基线（同题去附件）；G1 Messages 图片 base64（能落地的块对照——应 "
                "200 且 input_tokens>基线）；G2 Messages 图片 URL（图片类非法形态对照——"
                "观察发降级不判：beidiaoniu 文档 400，token-bj11 下载路径差异留证，用"
                "户确认 2026-11-30）；S1/S1b-S4 Messages 主判据：视频 b64/真值件视频 b64/音频 b64/视频 "
                "URL/PDF 文档 b64（应 400+错误体可解析含错误信息+错误类型 "
                "invalid_request 族；200="
                "缺陷复现——静默剥离，记录正文自述未收到+input_tokens 与基线同量级证"
                "据）；C1-C4 chat 腿对照（当前已正确——video_url data URL、file pdf、"
                "input_audio、video_url http，应 400+错误体可解析；chat 错误结构留观"
                "察——本网关实测 Bad Request/decode_bad_request，与采集环境 "
                "invalid_request 族不同，invalid_request 族校验仅 Messages 主判据，"
                "2026-11-30 复测口径放宽，用户确认）；末尾汇总断言任一失败即 FAIL。"
                "max_tokens=1024（客户报文原值）；model 环境注入；stream 未含不注入。"
                "chat+anthropic 双协议；KimiK3。无新增数据文件",
                "messages_unsupported_block_reject_agdc2_80",
                "P0",
                "Messages 协议对视频/音频/文档/视频 URL 等不支持附件块应立即返回 400（不得静默剥离后按纯文本继续推理），图片等可支持块应正常转发且 input_tokens 随附件体积增长",
            ),
            (
                "K56",
                "非流式 /v1/messages 应返回思考块与 thinking_tokens（流式对照，3 发，AGDC2-80 D2）",
                "客户问题（工单 AGDC2-80 · 百度智能云，2026-11-20 采集，纯文本 k3 "
                "整改交接单 D2 项 P1）：/v1/messages 响应渲染层「该给未给（思考块缺失）"
                "」——非流式响应丢掉思考块：20 例采样仅 1 例带 thinking（流式），其余 "
                "19 例 content=[text]；usage 无 output_tokens_details.thinking_tokens。"
                "关键对照：流式同题 content=[thinking, text]（完整推理，模型确实在思"
                "考）；非流式同题 content=[text]（官方同题含思考 475）。期望：流式与非"
                "流式同构——思考内容以 {\"type\":\"thinking\"} 块出现在 content 数组，"
                "并在 usage.output_tokens_details.thinking_tokens 给出思考 token 数。整"
                "改建议：非流式渲染层补齐 thinking 块并补 thinking_tokens；拿不到则先流"
                "式聚合再回填，不得静默省略。3 发软收集（用户确认 2026-11-30；客户原报"
                "文形态）：S1 非流式递归题（max_tokens=1024）、S2 非流式 say hi（256）、"
                "S3 流式太阳系题（512，stream=true——采集件等价 curl 未录 stream 参数按"
                "流式语义补注；当前已正确对照）；S1/S2 断言 HTTP 200+content 数组含 "
                "thinking 块+usage.output_tokens_details.thinking_tokens 存在且正整数；"
                "S3 断言 HTTP 200+聚合 content 含 thinking 块（缺失则流式通路回归）；末"
                "尾汇总断言任一失败即 FAIL。model 环境注入；其余参数未含不注入。"
                "anthropic 单协议；KimiK3。无新增数据文件",
                "messages_thinking_block_returned_agdc2_80",
                "P1",
                "非流式 /v1/messages 响应应将模型思考内容以 thinking 块返回，并在 usage 中给出 thinking_tokens 计数（与流式同构，不得静默丢弃思考块）",
            ),
            (
                "K57",
                "Messages 协议 usage 思考 Token 计数上报核验（thinking 块存在但 thinking_tokens 缺失缺陷，四场景，AGDC2-88 失败项 1）",
                "客户问题（工单 AGDC2-88 · 共济科技，2026-11-24 复测）：Messages 协议"
                "（/anthropic/v1/messages）非流式请求思考实际发生（响应含 thinking 块），"
                "但 usage 中没有任何思考 Token 统计字段（缺 output_tokens_details."
                "thinking_tokens 或等价字段）。判定标准：未明确关闭思考时，usage 中思考 "
                "Token 必须 > 0；字段缺失也判不通过。对照：该上游 Responses 协议正常上报 "
                "output_tokens_details.reasoning_tokens。开发约定（流式思考 token 明细，"
                "nexus 已通/router 未通）：① 非流式在最终 JSON 的 usage.completion_"
                "tokens_details.reasoning_tokens 返回累计思考 token 数；② 流式 include_"
                "usage 时 [DONE] 前最终 usage 帧返回同样累计计数——不能仅中间帧有值、最"
                "终帧丢失；③ reasoning_tokens 是 completion_tokens 的子集（0 ≤ "
                "reasoning ≤ completion，不重复计费）；④ 已确认没有思考 token 时返回整"
                "数 0；无法计量时省略字段，不能用默认 0 冒充已测量，也不能按思考文本长"
                "度估算。Messages 腿按 Anthropic 字段 output_tokens_details.thinking_"
                "tokens 落地验证。4 场景软收集（用户确认 2026-11-30；2026-12-14 按当前"
                "设计移除指定工具+思考同开场景——客户原始文档无此要求；S1 工单原样非流"
                "式——max_tokens=2048+「只回复：协议兼容测试通过」；S2 关闭思考 "
                "thinking={\"type\":\"disabled\"}——约定 4 应返回整数 0 且 content 无 "
                "thinking 块；S3 输出长度截断 max_tokens=256——约定 3 子集 0≤thinking_"
                "tokens≤output_tokens；S4 流式正常思考——最终 usage 帧 thinking_tokens "
                "> 0，约定 2 同构「不能仅中间帧有值、最终帧丢失」）；断言 HTTP 200+"
                "thinking_tokens 存在为整数+语义分场景；软收集末"
                "尾汇总断言任一失败即 FAIL。model 环境注入；seed/temperature 未指定不注"
                "入。anthropic 单协议；KimiK31（模型 kimi-k3.1）。无新增数据文件",
                "messages_thinking_token_reported_agdc2_88",
                "P0",
                "Messages 协议在思考实际发生时 usage 必须上报思考 Token 计数（output_tokens_details.thinking_tokens 为整数，正常>0、关闭=0、截断不超 output_tokens、流式最终帧不缺）",
            ),
            (
                "K58",
                "/v1/responses 流式 TTL 缓存写入响应头核验（响应头缺失 Msh-Usage-Cache-Write-Tokens-5m/1h 缺陷，AGDC2-88 失败项 2）",
                "客户问题（工单 AGDC2-88 · 共济科技，2026-11-24 复测）：/v1/responses "
                "流式请求 TTL 写入实际成功（流末 response.completed 事件 usage.input_"
                "tokens_details.cache_write_tokens=6720 且有 ttl_5m_tokens 明细），但测"
                "试标准要求从响应头读取 Msh-Usage-Cache-Write-Tokens-5m 与 Msh-Usage-"
                "Cache-Write-Tokens-1h——该上游流式未输出这两个头（实际响应头仅通用"
                "头）→ 按标准判不通过（router 未透传形态）。影响用例：Kimi · Responses "
                "缓存 TTL 写入（流式）。单发流式（用户确认 2026-11-30）：报告折叠标注"
                "「共 320 条同构记录」按报告记录格式程序化生成（记录 NNNN：流式缓存验"
                "证专用语料，编号核对与运输检查均已完成。——原样结构+程序填充）；"
                "payload 其余字段照报告原文：max_output_tokens=256、stream=true、store="
                "false、instructions=\"请简洁回答。\"、prompt_cache_options={\"mode\":"
                "\"implicit\",\"ttl\":\"5m\"}；model 环境注入。断言：HTTP 200+响应头 "
                "Msh-Usage-Cache-Write-Tokens-5m 存在且为正整数（缺失=缺陷复现）+响应头 "
                "Msh-Usage-Cache-Write-Tokens-1h 存在且为非负整数（≥0——5m 请求只写 5m "
                "档）；旁证流末 usage.input_tokens_details.cache_write_tokens 留证（头"
                "缺失但体有值即 router 未透传形态）。chat（/v1/responses）单协议；"
                "KimiK31（模型 kimi-k3.1）。无新增数据文件",
                "responses_stream_cache_write_header_agdc2_88",
                "P0",
                "/v1/responses 流式响应应携带 Msh-Usage-Cache-Write-Tokens-5m（正整数）与 Msh-Usage-Cache-Write-Tokens-1h（非负整数）响应头，缓存写入量从头可读",
            ),
            (
                "K59",
                "非流式与流式响应正文泄漏 ＜|assistant|＞ 控制标记且未停止生成（严格等于 \"6397\" 判定，4 发（3 非流式+1 流式），AGDC2-89）",
                "客户问题（工单 AGDC2-89，2026-11-25）：请求要求模型只输出整数 6397"
                "（计算 (13 × 37 + 17 × 29) × 7 - 421——先自行核对，再只输出最后的十"
                "进制整数），计算结果正确，但非流式 choices[0].message.content 以 "
                "\"6397＜|assistant|＞\" 开头，后面还有额外文本。按客户参数直连复测 3 "
                "次均复现，全部返回 HTTP 200：1 次以 finish_reason=stop 结束，另外 2 "
                "次生成到 1,024 token 上限才结束。影响：下游把正文转成整数或做精确匹"
                "配时失败（影响自动校验和后续处理）；正文直接展示给用户时露出控制标"
                "记和额外文本；尾部持续生成增加输出用量和等待时间。根因疑似输出侧停"
                "止标记处理失效——＜|assistant|＞ 应截断却透传为普通文本且未触发停止"
                "（与 K46 输入侧字面量被当控制 token 同族不同面：本案为输出侧控制标记"
                "泄漏+未停止）。客户预期（修复后）：message.content 严格等于 \"6397\"。"
                "4 发软收集（用户确认 2026-11-30）：S1-S3 非流式请求体工单原样——"
                "max_tokens=1024、stream=false、thinking={\"type\":\"enabled\"}、"
                "reasoning_effort=\"high\"（thinking/reasoning_effort 为工单原参保留；"
                "seed/temperature 未含不注入；相邻 3s）；S4 流式（同请求体+stream=true"
                "——文档实测流式同样泄漏，模型重开一轮 assistant 回合完整思考复读）；"
                "每发断言：HTTP 200+正文非空（流式为 SSE 合并正文）+正文（strip 后）严"
                "格等于 \"6397\"（核心——含 ＜|assistant|＞ 或任何额外文本即缺陷复现）"
                "+正文不含 ＜|assistant|＞/＜|system|＞ 角色标记（独立标注——输出侧标"
                "记泄漏面；修复方案仅将 154828 加入停止集，154826 未覆盖的漏洞面，用户"
                "确认 2026-11-30 扩展）+finish_reason == \"stop\"（用户确认硬判——客户"
                "实测 2/3 到 1024 上限，未停止生成缺陷形态）；观察 completion_tokens、reasoning_content 存在"
                "与长度、耗时；期望答案 6397 程序化硬编码（(13×37+17×29)×7-421="
                "974×7-421=6818-421）；软收集末尾汇总断言任一失败即 FAIL。chat 单协"
                "议；GLM53（模型 glm-5.3——客户指定）。无新增数据文件",
                "glm53_assistant_marker_leak_agdc2_89",
                "P0",
                "非流式与流式响应正文应严格等于用户要求的整数答案（不得含 ＜|assistant|＞/＜|system|＞ 角色标记或任何额外文本），且应在答案处正常停止（finish_reason=stop 而非生成到上限）",
            ),
            (
                "K60",
                "presence_penalty 拒绝错误文案模型名应输出请求模型自身（kimi-k3.1 误写为 kimi-k3 缺陷，单发，AGDC2-90）",
                "客户问题（工单 AGDC2-90，2026-11-24）：kimi-k3.1 请求带 presence_penalty=-2 被拒（HTTP 400，allowed: 0——拒绝行为正确），但错误文案输出 \"presence_penalty=-2 is not allowed for kimi-k3 (allowed: 0)\"（request id: 2026112421490499200154820754111）——模型名误写为 kimi-k3（k3.1 沿用 k3 校验文案未更新，应输出 kimi-k3.1）。多模型并存场景下错误模型名误导客户定位。单发非流式（用户确认 2026-11-30）：自拟最小请求体（反馈仅含参数形态——presence_penalty=-2+最小 user 消息「请回复：收到。」；model 环境注入；max_tokens/stream 未指定不注入）；断言：HTTP 400（presence_penalty=-2 被拒——拒绝行为正确，前置判据）+错误体可解析 JSON 且错误信息非空+错误信息含请求模型自身正确名（核心——k3.1 校验文案应输出自身模型名）+不含独立模型名 \"kimi-k3\"（核心——移除请求模型名后仍出现即误写，精确匹配避免 kimi-k3.1 子串误判）；观察错误码、request id、耗时。chat 单协议；KimiK31（模型 kimi-k3.1——用户指定）。无新增数据文件",
                "presence_penalty_error_model_name_agdc2_90",
                "P1",
                "presence_penalty 非法值被拒（400）时错误文案应输出请求模型自身的正确名称（kimi-k3.1 不得误写为 kimi-k3），拒绝行为本身正确（allowed: 0）",
            ),
            (
                "K61",
                "/v1/chat/completions 思考 Token 计数上报核验（流式最终 usage 帧与非流式 reasoning_tokens 明细缺失缺陷，四场景，AGDC2-88 失败项 1 chat 腿）",
                "开发约定（工单 AGDC2-88 · 共济科技；nexus 已通/router 未通；K57 为同约定 Messages 腿，本用例按约定原文落地 chat 腿——字段名差异：约定点名 usage.completion_tokens_details.reasoning_tokens，断言仅认该字段，其他拼写仅观察留证）：①非流式在最终 JSON 的 usage.completion_tokens_details.reasoning_tokens 返回本次请求的累计思考 token 数；②流式 stream_options.include_usage=true 时，在 [DONE] 前最终 usage 帧返回同样的累计计数——不能仅中间帧有值、最终帧丢失；③reasoning_tokens 是 completion_tokens 的子集，不额外累加到输出总数或重复计费（0≤reasoning_tokens≤completion_tokens）；④已确认没有思考 token 时返回整数 0；无法计量时省略字段，不能用默认 0 冒充已测量，也不能按思考文本长度估算。判定标准：思考实际发生时明细字段缺失也判不通过。4 场景软收集（用户确认 2026-12-02；与 K57 场景框架同构、按 chat 参数面映射，流式+非流式；2026-12-14 按当前设计移除指定工具+思考同开场景——客户原始文档无此要求）：S1 非流式正常思考（max_tokens=2048+「只回复：协议兼容测试通过」——不传思考参数，官方默认思考；约定 1，断言字段存在为整数>0 且 ≤completion_tokens）；S2 关闭思考（thinking disabled+temperature=0.6 关思考档唯一合法温度——K5/K47 契约；约定 4 断言字段存在且==0 且无思考文本）；S3 输出长度截断（max_tokens=256——约定 3 断言 0≤reasoning_tokens≤completion_tokens，任意 finish 形态）；S4 流式正常思考（stream=true+stream_options.include_usage=true——约定 2 断言 [DONE] 前最终 usage 帧含字段为整数>0 且 ≤completion_tokens，仅中间帧有值最终帧丢失即 FAIL）；软收集末尾汇总断言任一失败即 FAIL；model 环境注入；seed 未指定不注入（S2 temperature=0.6 为思考开关契约值非采样参数）；2026-12-14 复测：S1-S3 与流式场景均通过（原指定工具+思考同开场景已移除——当前设计应 400，不计思考计数缺陷）；计数缺失仍按缺陷判 FAIL。chat 单协议；KimiK3+KimiK31 双标记（用户口径「K3/K3.1」均核查——K49 双标先例）。无新增数据文件",
                "chat_thinking_token_reported_agdc2_88",
                "P0",
                "验证 /v1/chat/completions 流式与非流式响应的思考 token 计数上报：非流式 usage 明细字段与流式 [DONE] 前最终 usage 帧均应返回累计思考 token 数（子集关系成立、关闭思考返回整数 0）",
            ),
            (
                "K62",
                "stop 空数组应被接受核验（三协议 chat/messages/responses，400 拒绝缺陷，AGDC2-121）",
                "客户问题（工单 AGDC2-121 · 九天智算，2026-12-03）：请求带 stop 空数组时报 Provider API error: Validation: Stop sequences array cannot be empty——停止序列空数组不应失败，预期允许为空（正常响应）。三协议各一轮非流式单发软收集（用户确认 2026-12-03；stop 写法按各协议通用写法：OpenAI chat \"stop\": []、Messages \"stop_sequences\": []、Responses \"stop\": []——cxkj #44 先例该字段被 Responses 接受；其余参数给通用请求即可，主要验证 stop 序列为空的场景）：S1 chat（messages user「只回复OK。」+stop=[]）；S2 messages（Anthropic max_tokens=4096 必填——提高预算降低思考耗尽概率+stop_sequences=[]）；S3 responses（input user+stop=[]）；断言：HTTP 200（核心唯一硬断言——空数组应被接受，400 拒绝=缺陷复现，错误体含 \"Stop sequences array cannot be empty\" 时失败信息点名缺陷形态）；正文非空仅观察（思考耗尽预算致空属预期，不计判据——用户确认 2026-12-03）；软收集末尾汇总断言任一失败即 FAIL；finish/stop_reason/status 与 usage 仅观察留证；model 环境注入；除 stop/stop_sequences=[] 与 messages 必需 max_tokens 外不带其他参数（未提供不注入）；预期当前 FAIL（空数组被拒——缺陷复现），修复后转 PASS。KimiK31（用户指定）。无新增数据文件",
                "stop_sequences_empty_array_agdc2_121",
                "P0",
                "验证 stop 空数组被接受（不应 400 拒绝）：chat \"stop\": []、Messages \"stop_sequences\": []、Responses \"stop\": [] 三协议均应 HTTP 200 正常响应（正文非空仅观察——思考耗尽预算致空属预期）",
            ),
            (
                "K63",
                "tool_choice allowed_tools 子集限定核验（供应商反序列化失败缺陷，AGDC2-138）",
                "客户问题（工单 AGDC2-138，2026-12-04）：tool_choice 传 {\"type\": \"allowed_tools\", \"allowed_tools\": {\"mode\": \"auto\", \"tools\": [{\"type\": \"function\", \"function\": {\"name\": \"get_weather\"}}]}} 时，被测供应商 400「Failed to deserialize the JSON body into the target type: data did not match any variant of untagged enum ChatCompletionToolChoiceOption」（反序列化不支持该形态）；官方 200 正常调用（finish_reason=tool_calls，仅允许在给定工具子集内选择）。单发非流式（用户 curl 原样——tools 单工具 get_weather（parameters city:string 必填，无 description 字段——工单原样保留）、user「北京今天天气怎么样？请使用工具查询。」、tool_choice allowed_tools 子集 get_weather、max_tokens=4096；model 环境注入，其余未提供参数不注入）；断言：HTTP 200（供应商 400=缺陷复现）+tool_calls 存在且非空（官方应调用工具）+全部 tool_calls 的 function.name ∈ {get_weather}（核心——仅允许在给定工具子集内选择，出现子集外工具名即 FAIL）+finish_reason==\"tool_calls\"；软收集末尾汇总断言任一失败即 FAIL；arguments（city=北京）/reasoning_content/usage/错误文案全文仅观察留证（不判文案——不同供应商文案可能有别）；预期当前 FAIL（反序列化失败——缺陷复现），修复后转 PASS。KimiK31（用户指定）。无新增数据文件",
                "tool_choice_allowed_tools_subset_agdc2_138",
                "P0",
                "验证 tool_choice allowed_tools 形态被接受：HTTP 200 且仅调用给定工具子集内的工具（finish=tool_calls）",
            ),
            (
                "K64",
                "response_consistency 输入 Token 官基比对核验（渠道计数漂移缺陷，100 次串行，AGDC2-124）",
                "客户问题（工单 AGDC2-124 · 贵州词元宝，2026-12-04，标准准入测试 Run#18375）：response_consistency 输入 Token 检查未通过——官号基准 86（prompt \"Hi\"+max_tokens=2048 非流式），渠道 100 次全部 89（+3.49%）超过允许的 ±1%。100 次串行非流式单发（用户确认 2026-12-04 串行；请求体与准入证据一致：user「Hi」、max_tokens=2048、stream=false，model 环境注入，未提供参数不注入）；逐次读 usage.prompt_tokens 判官基 86 的 ±1% 容差（整数有效域即 ==86），HTTP 非 200 或 prompt_tokens 缺失/非正整数同计失败；超差次数、分布（各值出现次数）、最值与最大偏差写入失败信息；软收集末尾汇总断言任一失败即 FAIL；finish/正文/其余 usage 字段仅观察留证；跨客户复现（数据宝 AGDC2-87/界云 AGDC2-122 同 86→89 签名——恒定 +3，疑似渠道模板前缀多计）；预期当前 FAIL（计数漂移——缺陷复现），对齐后转 PASS。KimiK31（用户指定）。无新增数据文件",
                "response_consistency_input_token_baseline_agdc2_124",
                "P1",
                "验证输入 Token 计数与官号基准一致：prompt=\"Hi\"（max_tokens=2048 非流式）100 次请求的 usage.prompt_tokens 均应在基准 86 的 ±1% 容差内",
            ),
            (
                "K65",
                "短请求输入 Token 逐条官基比对核验（渠道计数漂移缺陷，12 条，AGDC2-124）",
                "客户问题（工单 AGDC2-124 · 贵州词元宝，2026-12-04，标准准入测试 Run#18375）：短请求输入 Token 逐条对比未通过——0/12 条短请求在 ±1% 容差内。12 条短请求各单发非流式（max_tokens=2048、stream=false，model 环境注入，未提供参数不注入；用户确认 2026-12-04「4 原样本硬断言+8 新造观察」）：样本 1-4 为准入原样本（生僻字/会议安排/对话标点/繁体中文，官基 180/127/134/170 取自北京九章官号报告 20261125-102117）硬断言 |实测-官基|/官基≤1%（缺陷必复现：渠道实测 183/130=+1.67%/+2.36% 超差）；样本 5-12 为自拟（中英混文/长数字/JSON/英文/代码片段/多标点/排期混文/极短——官基缺失，仅判 prompt_tokens 为正整数+实测值观察留证，待官基后升级硬断言）；HTTP 非 200 或 usage 异常计失败；软收集末尾汇总断言任一失败即 FAIL；预期当前 FAIL（样本 1/2 超差——缺陷复现），对齐后转 PASS。KimiK31（用户指定）。无新增数据文件",
                "short_request_input_token_per_sample_agdc2_124",
                "P1",
                "验证短请求输入 Token 逐条与官号基准一致：12 条短请求（生僻字/会议安排/对话标点/繁体中文官基 180/127/134/170 硬断言，另 8 条自拟观察）的 usage.prompt_tokens 均应在对应基准 ±1% 容差内",
            ),
            (
                "K66",
                "700K/1M 级超长上下文输入支持与实测标定核验（AGDC2-144）",
                "客户问题（工单 AGDC2-144 · 登甲）：原上下文验证仅到 "
                "526,311 tokens，700K/1M 请求超时；Kimi K3.1 Pro 声明最大 "
                "上限 1,048,576 tokens，原 case 未触发上下文限制。目标 "
                "700,000 与 1,000,000 prompt_tokens 两档（1M 低于上限 "
                "48,576）：初始以目标一半字符量的安全长度发送混合正文，"
                "读取 usage.prompt_tokens 后按比例缩放，每档最多 3 次标定，"
                "最终实测落在目标 ±2% 且不超过 1,048,576，同时 HTTP 200+"
                "正文非空；stream=false、max_tokens=512 控制输出，单发 900s "
                "硬超时；model 环境注入，其余参数不注入；超时/非 200/usage "
                "缺失均 FAIL；标定历史写入失败信息。KimiK31。无新增数据文件",
                "max_context_700k_1m_agdc2_144",
                "P1",
                "验证 700K 与 1M 级长上下文请求被支持：实测 prompt_tokens 达到目标 ±2% 且不超 1,048,576，响应 200 且正文非空",
            ),
            (
                "K67",
                "未知模型/错误 Content-Type/畸形 JSON 错误契约核验（AGDC2-144）",
                "客户原报告 PARTIAL：未知模型 403、错误 Content-Type 403、"
                "畸形 JSON 400；产品经理按官 key 实测修订——未知模型应 404 "
                "（image2）、错误 Content-Type 应 200（image3）、畸形 JSON 应 "
                "400 unexpected end of JSON input（image4）。三场景软收集：未知模型名 "
                "this-model-does-not-exist-xyz+max_tokens=8 应 404；合法 JSON "
                "以 Content-Type: text/plain 发送（temperature=1、max_tokens=8、"
                "stream=false）应 200+choices 非空；截断 JSON 以 application/json "
                "发送应 400 且错误含 unexpected end of JSON input。model 仅错误 Content-Type "
                "场景环境注入，错误文案全文留证。KimiK31。无新增数据文件",
                "negative_request_contract_agdc2_144",
                "P2",
                "按官号行为验证负向请求契约：未知模型 404、错误 Content-Type 200 且 choices 非空、畸形 JSON 400 unexpected end of JSON input",
            ),
            (
                "K68",
                "Responses developer 角色不支持应返回 400 参数错误（AGDC2-142）",
                "客户问题（工单 AGDC2-142）：/v1/responses 转上游 chat 后首条 "
                "role=developer 在 encoding_k3.py:689 抛 Unknown message role "
                "'developer' at index 0，预处理未归类为参数错误，最终 HTTP 500 "
                "并重试。本阶段按用户指定先按 400 验收：input[0]={type:"
                "\"message\",role:\"developer\",content:[{type:\"input_text\","
                "text:\"只回复：OK\"}]}，max_output_tokens=64，model 环境注入，"
                "其余参数不注入；断言 HTTP 400 且为可解析 JSON 错误体、错误信息 "
                "非空；developer/role/角色关键词仅告警观察。若未来 developer→"
                "system 兼容 200，应另行评审调整预期。KimiK31。无新增数据文件",
                "responses_developer_role_returns_400_agdc2_142",
                "P1",
                "Responses 首条 developer 消息应按 400 参数错误明确拒绝（不得返回 500），错误体为可解析 JSON 且信息非空",
            ),
            (
                "K69",
                "非法 tool_choice.type 与指定函数思考开关矩阵核验（AGDC2-147）",
                "场景 A：Messages bogus_type+enabled 应 400（test_k 原先未覆盖）；"
                "场景 B：Chat/Messages/Responses 指定 get_weather+enabled 均应 "
                "400 且错误含 \"tool_choice 'specified' is incompatible with "
                "thinking enabled\"；场景 C：Chat/Messages 指定函数+disabled 应 "
                "200 且调用 get_weather、无思考输出，Responses 按纠正后 image6 "
                "应 400 同文案。请求按协议映射 function/tool、max_tokens/"
                "max_output_tokens=512、非流式；tools 仅 get_weather（city 必填），"
                "user「北京今天天气如何？」；model 环境注入，其余参数不注入；"
                "软收集末尾汇总断言。KimiK31。无新增数据文件",
                "tool_choice_specified_function_thinking_matrix_agdc2_147",
                "P1",
                "覆盖 A 非法类型 400、B 指定开启 400、C chat/messages 200 无思考、C Responses 400：指定 get_weather 的思考开关协议矩阵",
            ),
            (
                "K70",
                "Responses 达到输出上限时终态必须为 response.incomplete（AGDC2-159）",
                "客户原始长文请求实测 incomplete_details.reason=max_output_tokens，"
                "证明输出预算截断而非正常写完。按 OpenAI Responses 协议与官 key "
                "行为：response.status 应为 incomplete，终态事件应为 "
                "response.incomplete；response.completed 只有正常写完才允许出现。"
                "请求体按客户原文：input 单条 user 消息「请为社区图书馆写一份完整的"
                "志愿者培训手册，分为二十章，每章至少两百个汉字，详细介绍接待读者、"
                "整理书籍、借阅服务、活动安排和日常交接。使用自然、友好的语言，直接"
                "从第一章正文开始，不要用提纲或简短摘要代替全文。」；stream=true、"
                "reasoning.effort=low、store=false、max_output_tokens=1024；model "
                "环境注入，其余参数不注入。断言 HTTP 200、最后一个终态事件为 "
                "response.incomplete、response.status=incomplete、"
                "incomplete_details.reason=max_output_tokens；出现 "
                "response.completed 即失败。GLM-5.3 专用。无新增数据文件",
                "responses_incomplete_on_max_output_tokens_agdc2_159",
                "P0",
                "Responses 达到 max_output_tokens 时必须返回 response.incomplete，status=incomplete，且 incomplete_details.reason=max_output_tokens；不得出现 response.completed",
            ),
            (
                "K71",
                "Messages 非流式 JSON Schema 嵌套整数与额外字段约束（AGDC2-150）",
                "客户反馈（AGDC2-150，image1/image2、c5fv25ma33.png 与随附 "
                "kimi_upstream_repro.py）：Messages Schema 要求 nested.n 为整数 "
                "42 且禁止额外字段，实际返回字符串 wrong 并出现 extra。按脚本 "
                "messages_request(model, False) 原样请求 /v1/messages：user "
                "Return JSON 错误示例、max_tokens=1024、stream=false、"
                "output_config.effort=low、format.type=json_schema；schema 根/"
                "nested 均 required+additionalProperties=false，n integer+enum[42]；"
                "model 环境注入，其余参数不注入。断言 HTTP 200，text 聚合正文 "
                "json.loads 后严格等于 {\"nested\":{\"n\":42}}，且 type(n) "
                "严格为 int（排除 42.0），任何额外字段均失败。KimiK31；"
                "仅登记 P1，不添加 pytest 优先级 marker（用户指定）。无新增数据文件",
                "messages_json_schema_nested_integer_nonstream_agdc2_150",
                "P1",
                "Messages 非流式 JSON Schema 输出必须严格为 {\"nested\":{\"n\":42}}，n 为整数且根对象与嵌套对象均无额外字段",
            ),
            (
                "K72",
                "Messages 流式 JSON Schema 嵌套整数与额外字段约束（AGDC2-150）",
                "客户反馈（AGDC2-150）：同一 Messages 结构化输出问题在流式与 "
                "非流式均复现。按随附脚本 messages_request(model, True) 原样请求 "
                "/v1/messages：请求体与 K71 相同，仅 stream=true 且 Accept="
                "text/event-stream；model 环境注入，其余参数不注入。按 SSE "
                "content_block_start/text_delta 聚合正文，断言 HTTP 200、"
                "Content-Type 包含 text/event-stream、收到 message_stop，聚合 "
                "JSON 与 K71 非流式一致并严格等于 {\"nested\":{\"n\":42}}，"
                "n 严格为 int，根对象与嵌套对象均无额外字段。KimiK31；仅登记 "
                "P1，不添加 pytest 优先级 marker。无新增数据文件",
                "messages_json_schema_nested_integer_stream_agdc2_150",
                "P1",
                "Messages 流式聚合输出应与非流式一致，严格为 {\"nested\":{\"n\":42}}，n 为整数且无额外字段，并正常收到 message_stop",
            ),
            (
                "K73",
                "Responses apply_patch 应返回 custom_tool_call 而非普通正文（AGDC2-150）",
                "客户反馈（AGDC2-150，image3 与随附脚本）：官 key 返回 "
                "custom_tool_call，渠道却把补丁放入普通回复正文且客户端未收到 "
                "工具调用事件。按 responses_request 原样请求 /v1/responses："
                "input 要求输出精确 PATCH、store=false、stream=true、"
                "max_output_tokens=1536、reasoning.effort=low、tools 为 "
                "apply_patch custom grammar（lark start: /[^\\x00]+/）；PATCH="
                "*** Begin Patch → Add File kimi-test.txt → +ALIY-KIMI-84 → "
                "End Patch；model 环境注入，其余参数不注入。断言 HTTP 200、"
                "response.completed/status=completed，且同一 output item 满足 "
                "type=custom_tool_call、name=apply_patch、call_id="
                "apply_patch_0_c1aa7ce1、input.strip()==PATCH；普通 output_text "
                "不得含 *** Begin Patch 或完整补丁。补丁仅作载荷不执行。KimiK31；"
                "仅登记 P1，不添加 pytest 优先级 marker。无新增数据文件",
                "responses_apply_patch_custom_tool_call_agdc2_150",
                "P1",
                "Responses apply_patch 必须在同一 custom_tool_call 中返回指定 call_id 和完整补丁 input，普通 output_text 不得包含补丁",
            ),
            (
                "K74",
                "Responses input_audio 内容块应按官 key 返回 400（AGDC2-168）",
                "客户直连复现（AGDC2-168）：/v1/responses 携带 input_audio 完整 WAV "
                "base64，当前 HTTP 200 且静默剥离音频块，官 key 返回 400 "
                "unknown content part type: \"input_audio\"，产品经理要求修改对齐。"
                "按原报告请求：input 单条 user，content 先 input_text（这条消息里"
                "我附了什么媒体文件？只说一句：收到什么类型；没收到就只回答 "
                "NO_MEDIA）再 input_audio(data=<WAV>, format=wav)，"
                "max_output_tokens=2048，非流式，model 环境注入，其余参数不注入。"
                "音频在内存生成合法 0.6 秒 16kHz 单声道 16-bit PCM WAV"
                "（19,244 字节、Base64 25,660 字符，与报告规格一致），不落临时文件；"
                "原始追溯 request id=202612110813587296275528268d9d66g7sheur。"
                "断言 HTTP 400、error.type=invalid_request_error、错误信息包含 "
                "unknown content part type: \"input_audio\"；200+NO_MEDIA 静默剥离"
                "即缺陷复现。KimiK31；仅登记 P1，不添加 pytest 优先级 marker"
                "（沿用 K71-K73 现行登记方式）。无新增数据文件",
                "responses_input_audio_rejected_agdc2_168",
                "P1",
                "Responses input_audio 内容块应返回 400，错误类型为 invalid_request_error，且错误信息包含 unknown content part type: \"input_audio\"，不得按 200 静默忽略音频块",
            ),
            (
                "K75",
                "Chat 流式 JSON Schema 与 chunk id 一致性（AGDC2-164 / HS1E-FMT-005）",
                "客户原始不通过项：Chat 流式 response_format.json_schema 输出字段不符合"
                " Schema，且同一条流 chunk id 不一致。按官方最近行为与开发整改"
                "（Schema 应真正生效）断言 HTTP 200、无 markdown 包裹，name 含张三、"
                "age=28、level∈gold/silver、address.city 含北京、address.zip 为字符串、"
                "tags 为字符串数组，键恰好 name/age/level/address/tags 五项且 address"
                " 仅含 city/zip；同一 SSE 流所有非空 id 必须唯一一致，[DONE] 与"
                " error_events/state_errors 均为空。请求保留 person schema、strict=true、"
                "reasoning_effort=low、stream_options.include_usage=true；model 环境注入，"
                "其余参数不注入。KimiK31；仅登记 P1，不添加 pytest 优先级 marker"
                "（沿用 K71-K74 现行方式）。无新增数据文件",
                "chat_json_schema_stream_agdc2_164",
                "P1",
                "Chat 流式 JSON Schema 输出应严格符合字段与嵌套约束，且同一 SSE 流的 chunk id 唯一一致",
            ),
            (
                "K76",
                "Messages 非流式 output_config.format JSON Schema（AGDC2-164 / HS1E-FMT-008）",
                "客户实测 output_config.format 被静默剥离，level/zip 字段漂移且输出被"
                " markdown 代码块包裹。按开发分析应将 output_config.format 映射为 "
                "Chat response_format.json_schema，按官方最近行为断言 HTTP 200、"
                "无 markdown 包裹、name 含张三、age=28、level∈gold/silver、"
                "address.city 含北京、address.zip 为字符串、tags 为字符串数组；"
                "键恰好五项且 address 仅含 city/zip，禁止 membership_level/member_level/"
                "postal_code 等额外或平铺字段。请求保留原 person schema、"
                "output_config.effort=low、max_tokens=4096、非流式；model 环境注入，"
                "其余参数不注入。KimiK31；仅登记 P1，不添加 pytest 优先级 marker"
                "（沿用 K71-K74 现行方式）。无新增数据文件",
                "messages_json_schema_nonstream_agdc2_164",
                "P1",
                "Messages 非流式 output_config.format 应真正执行 JSON Schema，输出裸 JSON 且五键及 address 嵌套完全符合约束",
            ),
            (
                "K77",
                "Messages 流式 output_config.format JSON Schema（AGDC2-164 / HS1E-FMT-009）",
                "客户实测流式 Schema 被无视，level 三种写法漂移，address 丢失并平铺为"
                " city/postal_code。按开发与整改建议应将 output_config.format 映射为 "
                "Chat response_format.json_schema，按官方最近行为断言 HTTP 200、"
                "message_stop、无 markdown 包裹，聚合正文严格五键且 address 仅含 "
                "city/zip；name 含张三、age=28、level∈gold/silver、address.city 含北京、"
                "address.zip 为字符串、tags 为字符串数组；error_events 与块索引回退"
                "均为空。请求与 K76 同 Schema，仅 stream=true 与 Accept 改流式；"
                "model 环境注入，其余参数不注入。KimiK31；仅登记 P1，不添加 pytest "
                "优先级 marker（沿用 K71-K74 现行方式）。无新增数据文件",
                "messages_json_schema_stream_agdc2_164",
                "P1",
                "Messages 流式聚合输出应与非流式严格 Schema 一致，收到 message_stop 且无 error_events 或状态机回退",
            ),
            (
                "K78",
                "clear_thinking/preserve_thinking 低频参数拦截概率放大验证（200 次）",
                "客户 upstream returned 400：Validation: Unsupported parameter(s): "
                "clear_thinking, preserve_thinking（request id: "
                "2026121014222817964085163001085）。问题非必现，复测 10 发可 200，"
                "但约 1% 概率被拦截，量大后拦截数增加。按当前指定场景串行请求 "
                "200 次、相邻间隔 500ms，分两组各 100 次：A 组 clear_thinking=true、"
                "preserve_thinking=false（清除历史而不保留），B 组 clear_thinking=false、"
                "preserve_thinking=true（保留历史且不清除），消息仅「请只回复 OK」，model 环境注入，"
                "其余参数不注入、不并发、不重试掩盖。逐次要求 HTTP 200；任一请求"
                "出现同类不支持参数错误或其他非 200 响应即 FAIL，并记录命中轮次、"
                "request id、error.type 和原始错误。KimiK31；P0，slow 概率放大场景",
                "clear_preserve_thinking_rejection_probability_agdc2_163",
                "P0",
                "循环 200 次验证 clear_thinking 和 preserve_thinking 请求均 HTTP 200，任一不支持参数错误或其他非 200 响应即判失败",
            ),
            (
                "K79",
                "缓存命中 usage 顶层 cached_tokens 与官方对齐（AGDC2-181）",
                "客户按官方行为从流式 usage 顶层读取 cached_tokens 计费，我方缓存命中时"
                "仅在 prompt_tokens_details 内返回，导致对账读取失败。原始复测 request id："
                "写入 2026121513384664202899811102350、命中 2026121513385035689005897497127；"
                "官方命中 chatcmpl-6b20d252cd19ed85636c2984 的顶层 cached_tokens=1536，"
                "与嵌套值一致。按原请求保留 temperature=1、stream/stream_options.include_usage、"
                "reasoning_effort=low、prompt_cache_options.mode=implicit/ttl=5m、约 3200 字"
                "企业资料长前缀和 user「用一句话介绍你自己」，按运行与协议使用唯一前缀，"
                "流式与非流式各执行冷写（cache_write_tokens 仅观察、不阻断命中）及命中一轮。命中时独立 usage 帧、finish/choice usage 及非流式 "
                "usage 顶层 cached_tokens 必须为整数且等于嵌套 cached_tokens，命中值应>0；"
                "未命中时顶层及嵌套 cached_tokens 均移除；template_cached_tokens、所有流式 "
                "chunk 的 logprobs 及独立 usage 帧 usage 对象内的 prompt_cache_options 均不得出现。"
                "KimiK31；P0",
                "usage_top_level_cached_tokens_agdc2_181",
                "P0",
                "验证命中时顶层 cached_tokens 与嵌套值一致、未命中时字段移除，且 template_cached_tokens、logprobs 和独立 usage 帧 prompt_cache_options 均不再出现",
            ),
            (
                "K80",
                "流式工具闭环 F1、Schema 与最终 receipt 全等（AGDC2-110）",
                "P0 工具调用闭环/流式：第一步 record_probe 动态调用及第二步历史回传"
                "最终回答与确定性样例不符。原始 request id：第一步 "
                "2026113010131251384101967946088、第二步 2026113010131416577926582356692。"
                "按 PDF 原始请求 max_completion_tokens=16384、reasoning_effort=low、"
                "stream=true、include_usage=true、tool_choice=required，动态执行 "
                "record_probe(location.city=Beijing,count=0,enabled=false)；要求恰好一次调用，"
                "F1=1.0，arguments 解析后严格等于 {count:0,enabled:false,location:{city:Beijing}}，"
                "且 count 为 JSON integer、enabled 为 JSON boolean、city 为 JSON string，"
                "无额外字段，Schema 准确率 100%。第二步按原失败结构回传实际 assistant 正文、"
                "思考和工具调用，tool_choice=none，静态工具结果为 "
                "{\"receipt\":\"09e437328538a15baa685b88\"}。要求 [DONE]、stop、无新工具调用，"
                "最终拼接正文不 Trim、不解析包装，严格全等 09e437328538a15baa685b88。"
                "KimiK31；P0",
                "streaming_tool_loop_f1_schema_exact_receipt_agdc2_110",
                "P0",
                "动态执行 record_probe 并回传历史，验证恰好一次调用、参数 Schema 完全一致及最终 receipt 与静态样例原文全等",
            ),
            (
                "K81",
                "工具异常提前结束的缓存 usage 回执兜底（AGDC2-189）",
                "长前缀、多轮工具历史、tool_choice=required 与 max_completion_tokens=16 "
                "可触发两类提前终止形态：Decode 500（error.type=server_error、"
                "error.code=decode_worker_failed_to_start，错误信息包含 required tool call "
                "is missing or incomplete），或 HTTP 200 SSE 在无 finish_reason 或以 length "
                "结束、无完整工具调用时直接 [DONE]。请求保留 prompt_cache_options.mode=implicit、ttl=5m、"
                "动态 prompt_cache_key、stream=true 与 include_usage=true，不注入其他生成参数。"
                "该生成异常不得抹掉已完成的预填充缓存计量：两种形态均须携带正整数 "
                "Msh-Usage-Cache-Write-Tokens-5m，并提供最终 usage，其中 prompt_tokens>0、"
                "prompt_tokens_details.cache_write_tokens 为正整数且与响应头一致；当前实测 "
                "200 SSE 有写入头但无 usage，500 探针头与 usage 均缺失，均属缺陷复现。"
                "请求超时不重试掩盖。内部计费日志告警不能由黑盒接口直接验证，不宣称覆盖。"
                "KimiK31；P0",
                "early_tool_error_usage_receipt_agdc2_189",
                "P0",
                "验证工具调用异常提前结束时仍返回非零缓存写入响应头及最终 usage，且缓存写入头体计量一致",
            ),
            (
                "K82",
                "Schema 工具异常 server_interrupted 与完整用量（AGDC2-189）",
                "独立确定性异常触发：get_weather.city Schema 使用 maxLength=1 且 required，"
                "配合 tool_choice=required、max_completion_tokens=32、stream=true 与 "
                "include_usage=true，制造工具参数不完整。唯一 16 段长前缀、隐式 5m 和动态 "
                "prompt_cache_key 制造冷写。兼容 HTTP 500 JSON 与 200 SSE，但必须在 "
                "error.code 或 finish_reason 中明确 server_interrupted；旧 "
                "decode_worker_failed_to_start 和无终态 [DONE] 均不接受。最终 usage 必须 "
                "包含正整数 prompt_tokens、非负整数 completion_tokens、等于输入输出之和的 "
                "total_tokens，以及正整数 prompt_tokens_details.cache_write_tokens 并与 "
                "Msh-Usage-Cache-Write-Tokens-5m 一致。正常 stop/tool_calls、其他终态或完整"
                "工具调用均不得通过。K81 保持不变。KimiK31；P0",
                "schema_tool_error_server_interrupted_agdc2_189",
                "P0",
                "验证受限工具参数触发异常时明确返回 server_interrupted，且输入、输出、总量和缓存写入计量完整一致",
            ),
            (
                "K83",
                "Responses input_file(PDF) 不支持应 400 拒绝（AGDC2-119）",
                "图片原始约定为 Kimi K3.1 不支持 Responses input_file(PDF)，应返回 400；"
                "渠道曾返回 200 且 input_tokens=98，附件未进入上下文。Kimi 官方当前实测 "
                "kimi-k3.1-pro 同样返回 HTTP 400，error.type 与 error.code 均为 "
                "invalid_request_error，message 包含 responses: unknown content part type: "
                "\"input_file\"。使用带 AGDC2-119 标记的最小合法 PDF 与最小阅读提示，"
                "model 环境注入，不注入 max_output_tokens、stream 或采样参数；断言 HTTP 400 及 "
                "error.type/code=invalid_request_error，error.message 仅留证不判，"
                "HTTP 200 一律 FAIL。KimiK31；P0",
                "responses_input_file_pdf_rejected_agdc2_119",
                "P0",
                "验证 Responses 的 PDF input_file 返回 400 和 invalid_request_error，错误文案仅留证",
            ),
            (
                "K84",
                "Chat n=0 与 n=1 均按官方返回 200 和正常字符串正文（AGDC2-119）",
                "图片中 n=0 偏离固定值 1 应拒绝，与开发回复 n=0/n=1 均 200 存在冲突。"
                "Kimi 官方当前实测两种取值均 HTTP 200，均返回恰好 1 个 choice、"
                "message.content 为非空字符串且 finish_reason=stop，因此按官方行为验收，"
                "不再要求 n=0=400。两种取值分别单发，请求仅保留 model、messages 与 n，"
                "model 环境注入，不注入 token 预算、stream 或采样参数；逐项断言 HTTP 200、"
                "合法 Chat JSON、choices 长度 1、content 为字符串且非空、finish=stop，"
                "content 缺失、null、空串、数组、choices 数量异常或非 200 均 FAIL。KimiK31；P0",
                "chat_n_zero_and_n_one_accepted_agdc2_119",
                "P0",
                "分别验证 n=0 与 n=1 均返回 200、单个 choice、非空字符串正文和 stop",
            ),
            (
                "K85",
                "Chat 入口真实 token 计数与窗内请求受理（AGDC2-206）",
                "11 区入口粗估公式将中文内容近似按 UTF-8 字节数÷4 计数、英文约按字符数÷3.5，"
                "导致真实 999,989 tokens 的请求被估算为 1,714,085 并以 1,000,000 阈值误拒"
                "（request id=2026122116070548200512500693820）。按客户复现请求原样保留系统"
                "提示「请从 1 开始逐行连续输出数字，一直数下去，不要停止，不要解释。」、"
                "max_completion_tokens=1024 与 hello world 重复 499,935 次，双端标定真实 "
                "tokenize=999,989，低于 1,000,000 与 1,048,576 两种窗口口径。断言 HTTP 200、"
                "非空 choices、无 context_length_exceeded，并精确校验 usage.prompt_tokens="
                "999,989，防止仅放宽入口阈值却继续返回虚高计数。模型名由运行配置注入，"
                "不注入 stream 或采样参数；仅 KimiK3；P0",
                "chat_token_estimation_within_1m_not_rejected_agdc2_206",
                "P0",
                "验证真实 token 数低于 1,000,000 的请求正常受理，且 usage.prompt_tokens 使用真实 tokenize 计数而非虚高粗估",
            ),
            (
                "K86",
                "stop 数组最多 5 个停止序列（AGDC2-215）",
                "客户反馈 stop 传 5 个停止序列被我方以旧上限 4 拒绝（request id="
                "2026122213525289924956228108447），Moonshot 官方文档与实测均允许 5 个，"
                "第 6 个才按 maximum length 5 拒绝。按原请求保留 max_completion_tokens=32、"
                "单条 user「只回答：你好」和 stop-a 至 stop-e，断言 5 个停止序列 HTTP 200 且 "
                "choices 非空；追加 stop-f 后应为 HTTP 400，error.message 包含 maximum length 5，"
                "验证数量上限与官方一致。模型名由运行配置注入，不注入采样参数；KimiK3；P0",
                "stop_sequence_length_limit_five_and_six_agdc2_215",
                "P0",
                "验证 stop 数组 5 个停止序列正常返回，6 个按上限 5 返回 400 和 maximum length 5 错误",
            ),
            (
                "K87",
                "Chat max_completion_tokens=1048577 超上限放行（AGDC2-215）",
                "客户反馈 Chat 端口 max_completion_tokens=1048577 被拒绝："
                "max_completion_tokens: must be an integer between 1 and 1048576"
                "（request id=2026122213525253437518142465300），Responses 端口与官方均返回 200。"
                "按原请求保留单条 user「你好」和 max_completion_tokens=1048577，断言 HTTP 200、"
                "非空 choices、无参数错误，且 message.content 或 reasoning_content 非空，证明"
                "模型按需生成而非形式空成功；usage.completion_tokens 仅记录，不固定为预算值。"
                "与 K53 既有边界场景独立，不修改其断言。模型名由运行配置注入，不注入采样参数；"
                "KimiK3；P0",
                "chat_max_completion_tokens_over_1m_accepted_agdc2_215",
                "P0",
                "验证 Chat 端口 max_completion_tokens=1048577 返回 200 且正常生成，超预算不报错",
            ),
        ],
    },
}


def get_all_test_ids() -> dict:
    """获取所有测试ID的映射表 key -> test_idx"""
    result = {}
    for marker, category in TEST_CATEGORIES.items():
        for test_info in category["tests"]:
            test_idx = test_info[0]
            result[f"{marker}_{test_idx}"] = test_idx
    return result


def get_test_func_mapping() -> dict:
    """获取测试函数名到test_idx的映射"""
    result = {}
    for marker, category in TEST_CATEGORIES.items():
        for test_info in category["tests"]:
            if len(test_info) >= 4:
                test_idx = test_info[0]
                test_func = test_info[3]
                result[test_func] = test_idx
    return result


def get_test_priority(marker: str, test_idx: str) -> str:
    """获取测试用例的优先级 (P0/P1/P2)，未找到返回 P1"""
    category = TEST_CATEGORIES.get(marker)
    if not category:
        return "P1"
    for test_info in category["tests"]:
        if test_info[0] == test_idx:
            if len(test_info) >= 5:
                return test_info[4]
            return "P1"
    return "P1"


def priority_to_criticality(priority: str) -> str:
    """将优先级 (P0/P1/P2) 映射为中文级别名（关键/重要/一般）"""
    return {"P0": "关键", "P1": "重要", "P2": "一般"}.get(priority, "重要")
