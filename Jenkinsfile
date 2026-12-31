def selectedMarkerList() {
    def markerEntries = [
        ['MARKER_A_BASIC', 'a_basic'],
        ['MARKER_B_ADVANCED', 'b_advanced'],
        ['MARKER_C_MULTIMODAL', 'c_multimodal'],
        ['MARKER_D_LONG_CONTEXT', 'd_long_context'],
        ['MARKER_E_STABILITY', 'e_stability'],
        ['MARKER_F_API', 'f_api'],
        ['MARKER_G_QUALITY_CHAT_COMPLETIONS', 'g_quality_chat_completions'],
        ['MARKER_H_CLEAR_THINKING', 'h_clear_thinking'],
        ['MARKER_K_CUSTOMER_ISSUE', 'k_customer_issue'],
        ['MARKER_CACHE_TTL', 'cache_ttl'],
        ['MARKER_QUICK_TTL', 'quick_ttl'],
        ['MARKER_VIDEO_UNDERSTANDING_K31', 'video_understanding_k31'],
        ['MARKER_K31_FILES_UPLOAD', 'k31_files_upload'],
        ['MARKER_GLM52', 'GLM52'],
        ['MARKER_GLM53', 'GLM53'],
        ['MARKER_KIMIK3', 'KimiK3'],
        ['MARKER_KIMIK31', 'KimiK31'],
        ['MARKER_GLM53FLASH', 'GLM53FLASH'],
        ['MARKER_P0', 'p0'],
        ['MARKER_P1', 'p1'],
        ['MARKER_P2', 'p2'],
        ['MARKER_SLOW', 'slow'],
        ['MARKER_SMOKE', 'smoke'],
        ['MARKER_SKSN_AGDC2_57', 'sksn_agdc2_57'],
        ['MARKER_JSCM_AGDC2_59', 'jscm_agdc2_59'],
        ['MARKER_ZJXM_AGDC2_61', 'zjxm_agdc2_61'],
        ['MARKER_LEXIN_AGDC2_65', 'lexin_agdc2_65'],
        ['MARKER_AIYI_AGDC2_74', 'aiyi_agdc2_74'],
        ['MARKER_YQZL_AGDC2_75', 'yqzl_agdc2_75'],
        ['MARKER_SHJB_K31_AGDC2_87', 'shjb_k31_agdc2_87'],
        ['MARKER_SHJB_K3_AGDC2_87', 'shjb_k3_agdc2_87'],
        ['MARKER_GJKJ_AGDC2_93', 'gjkj_agdc2_93'],
        ['MARKER_SJTW_AGDC2_97', 'sjtw_agdc2_97'],
        ['MARKER_CYTS_AGDC2_98', 'cyts_agdc2_98'],
        ['MARKER_JYWL_AGDC2_99', 'jywl_agdc2_99'],
        ['MARKER_CXKJ_AGDC2_101', 'cxkj_agdc2_101'],
        ['MARKER_SKSN_AGDC2_112', 'sksn_agdc2_112'],
        ['MARKER_KIMI_THINKING_AGDC2_114', 'kimi_thinking_agdc2_114'],
        ['MARKER_JYWL_AGDC2_123', 'jywl_agdc2_123'],
        ['MARKER_SHSH_AGDC2_139', 'shsh_agdc2_139'],
        ['MARKER_XGYJ_AGDC2_140', 'xgyj_agdc2_140'],
        ['MARKER_WEIY_AGDC2_141', 'weiy_agdc2_141'],
        ['MARKER_PANH_AGDC2_143', 'panh_agdc2_143'],
        ['MARKER_BAIZ_AGDC2_145', 'baiz_agdc2_145'],
        ['MARKER_PIOY_AGDC2_148', 'pioy_agdc2_148'],
        ['MARKER_GJKJ_AGDC2_151', 'gjkj_agdc2_151'],
        ['MARKER_CYTS_AGDC2_154', 'cyts_agdc2_154'],
        ['MARKER_YLKJ_AGDC2_155', 'ylkj_agdc2_155'],
        ['MARKER_YMKJ_AGDC2_156', 'ymkj_agdc2_156'],
        ['MARKER_LXY_AGDC2_158', 'lxy_agdc2_158'],
        ['MARKER_FSZS_AGDC2_160_XMJY_AGDC2_161', 'fszs_agdc2_160_xmjy_agdc2_161'],
        ['MARKER_CYB_AGDC2_165', 'cyb_agdc2_165'],
        ['MARKER_WEIY_AGDC2_169', 'weiy_agdc2_169'],
        ['MARKER_SKSN_AGDC2_171', 'sksn_agdc2_171'],
        ['MARKER_XMJH_AGDC2_174', 'xmjh_agdc2_174'],
        ['MARKER_WHAF_AGDC2_175', 'whaf_agdc2_175'],
        ['MARKER_LTY_AGDC2_177', 'lty_agdc2_177'],
        ['MARKER_CYTS_AGDC2_178', 'cyts_agdc2_178'],
        ['MARKER_HXCT_AGDC2_182', 'hxct_agdc2_182'],
        ['MARKER_ZJXM_AGDC2_183', 'zjxm_agdc2_183'],
        ['MARKER_XYGF_AGDC2_184', 'xygf_agdc2_184'],
        ['MARKER_ZJXM_AGDC2_185', 'zjxm_agdc2_185'],
        ['MARKER_ALTX_AGDC2_186', 'altx_agdc2_186'],
        ['MARKER_WEIY_AGDC2_187', 'weiy_agdc2_187'],
        ['MARKER_LONGH_AGDC2_188', 'longh_agdc2_188'],
        ['MARKER_CHXI_AGDC2_196', 'chxi_agdc2_196'],
        ['MARKER_JTZS_AGDC2_198', 'jtzs_agdc2_198'],
        ['MARKER_ZGYF_AGDC2_199', 'zgyf_agdc2_199'],
        ['MARKER_XYGF_AGDC2_204', 'xygf_agdc2_204'],
        ['MARKER_ZXWL_AGDC2_205', 'zxwl_agdc2_205'],
        ['MARKER_JYWL_AGDC2_207', 'jywl_agdc2_207'],
        ['MARKER_PIOY_AGDC2_209', 'pioy_agdc2_209'],
        ['MARKER_SKSN_AGDC2_211', 'sksn_agdc2_211'],
        ['MARKER_WEIY_AGDC2_216', 'weiy_agdc2_216'],
        ['MARKER_HUOS_AGDC2_218', 'huos_agdc2_218'],
        ['MARKER_JYWL_AGDC2_220', 'jywl_agdc2_220'],
        ['MARKER_SHUS_AGDC2_224', 'shus_agdc2_224'],
        ['MARKER_ZYKJ_AGDC2_225', 'zykj_agdc2_225'],
        ['MARKER_QINGA_AGDC2_229', 'qinga_agdc2_229'],
        ['MARKER_PIOY_AGDC2_230', 'pioy_agdc2_230']
    ]
    def selected = []
    for (entry in markerEntries) {
        if (params[entry[0]]) {
            selected.add(entry[1])
        }
    }
    return selected
}

def markerDisplayText() {
    def selected = selectedMarkerList()
    if (params.MARKER_ALL || selected.isEmpty()) {
        return 'all (全部测试，不含 L 类 lexin_agdc2_65、Z 类 zjxm_agdc2_61、S 类 sksn_agdc2_57、S171 类 sksn_agdc2_171、Y 类 yqzl_agdc2_75、AY 类 aiyi_agdc2_74、JB 类 shjb_k31_agdc2_87/shjb_k3_agdc2_87、CYB 类 cyb_agdc2_165、FSZS160/XMJY161 类 fszs_agdc2_160_xmjy_agdc2_161、LXY158 类 lxy_agdc2_158、YMKJ156 类 ymkj_agdc2_156、YLKJ155 类 ylkj_agdc2_155、CY 类 cyts_agdc2_98/cyts_agdc2_154/cyts_agdc2_178、ZXWL205 类 zxwl_agdc2_205、ZGYF199 类 zgyf_agdc2_199、HUOS218 类 huos_agdc2_218、JTZS198 类 jtzs_agdc2_198、WEIY216 类 weiy_agdc2_216、HXCT182 类 hxct_agdc2_182、GJ93 类 gjkj_agdc2_93、GJ 类 gjkj_agdc2_151、CX 类 cxkj_agdc2_101、SKSN211 类 sksn_agdc2_211、BAIZ145 类 baiz_agdc2_145、JYWL99 类 jywl_agdc2_99、JYWL207 类 jywl_agdc2_207、JYWL220 类 jywl_agdc2_220、ZYKJ225 类 zykj_agdc2_225、SHUS224 类 agdc_shus_agdc2_224、K31FILES 类 test_k31_files_upload、SKSN112 类 sksn_agdc2_112、SJ 类 sjtw_agdc2_97、VM 类 video_understanding_k31、JW 类 jywl_agdc2_123、WHAF 类 whaf_agdc2_175、LTY177 类 lty_agdc2_177、Z183 类 zjxm_agdc2_183、XYG184 类 xygf_agdc2_184、W187 类 weiy_agdc2_187、LH188 类 longh_agdc2_188、CHXI196 类 chxi_agdc2_196、XYG204 类 xygf_agdc2_204、Z185 类 zjxm_agdc2_185、ALTX186 类 altx_agdc2_186、W169 类 weiy_agdc2_169、WY 类 weiy_agdc2_141、PH 类 panh_agdc2_143、PO 类 pioy_agdc2_148、XMJH 类 xmjh_agdc2_174、XG 类 xgyj_agdc2_140、SH 类 shsh_agdc2_139 、PO209 类 pioy_agdc2_209 与 CT 类 cache_ttl)'
    }
    return selected.join(', ')
}

pipeline {
    agent {
        label 'master'
    }

    parameters {
        string(name: 'TESTER', defaultValue: 'liwt', description: '测试人员名称（必填）')
        string(name: 'CHIP', defaultValue: 'nvidia-b300', description: '芯片平台名称（必填）')
        choice(name: 'ENGINE', choices: ['sglang', 'vllm'], description: '推理框架（必填）')
        choice(name: 'PD', choices: ['agg', 'disagg'], description: 'PD分离模式（agg表示非PD分离，disagg表示PD分离）')
        string(name: 'MODEL', defaultValue: 'kimi-k3.1', description: '模型服务名称 (必填)')
        string(name: 'BASE_URL', defaultValue: 'http://10.220.75.84:19090', description: 'API 地址（必填）；非 /v1 网关需带版本号段，如智谱官方 https://open.bigmodel.cn/api/paas/v4')
        password(name: 'API_KEY', defaultValue: '', description: 'API Key (可选，无需认证时留空)')
        password(name: 'TTL_API_KEY', defaultValue: '', description: '缓存 TTL 多用户隔离 key2，仅 test_cache_ttl.py 多用户隔离场景读取，其他用例不得使用；调用方须保证各 Key 属于不同租户，缺失或与 API_KEY 相同时相关场景跳过')
        password(name: 'TTL_API_KEY_3', defaultValue: '', description: '缓存 TTL 三用户隔离 key3，仅 test_cache_ttl.py 第 17 场景读取；调用方须保证三把 Key 属于不同租户且互不相同，缺失或重复时该场景跳过')
        password(name: 'K31_FILES_SECONDARY_API_KEY', defaultValue: '', description: 'K31 Files API test07 第二账号 Key（必须是同一 BASE_URL 下与 API_KEY 不同账号/租户的有效 Key；仅选择该套件时注入同名环境变量；留空则跨账号场景 SKIP）')
        password(name: 'K31_FILES_QUOTA_API_KEY', defaultValue: '', description: 'K31 Files API 配额/并发/上传超时场景专用空账号 Key（同一 BASE_URL，须与主账号/第二账号/限流账号隔离且不得有存量文件；仅选择该套件时注入；留空则这些场景 SKIP）')
        booleanParam(name: 'THINKING_MODE', defaultValue: true, description: '启用思考模式')
        choice(name: 'REASONING_EFFORT', choices: ['', 'max', 'high', 'low'], description: '全局 reasoning_effort 参数（空值表示不传该参数；选择 max/high/low 时所有对话请求均携带该参数）')
        string(name: 'REF_MODEL_NAME', defaultValue: 'minimax-h3-ref2va', description: '参考图工作流（ref2va）模型名称（AGDC2-74 T9 用例透传；留空回退 minimax-h3-ref2va；设为 none/skip/- 跳过 T9 用例）')
        booleanParam(name: 'AGDC2_74_LINK_EXPIRY', defaultValue: false, description: '开启 AGDC2-74 T11 直链 15 分钟过期慢用例（等待约 15 分钟；默认关闭按需触发）')
        booleanParam(name: 'XYGF204_DFKV_L3_INTEGRATION', defaultValue: false, description: '开启 AGDC2-204 A07 独立 DFKV L3 集成场景（HTTP POST /flush_cache 仅清 L1，非200/非JSON判FAIL，模糊JSON判REVIEW，验证单节点 L3 读取与连续变尾自愈；会影响共享 L1 缓存，默认关闭并仅记 REVIEW，不宣称物理清除或跨节点验收）')
        string(name: 'JYWL99_MEDIA_BASE_URL', defaultValue: '', description: 'AGDC2-99 可控图片服务根地址（必须由被测模型服务可达，提供 /fast.png、/slow-body-4.png、/slow-body-7.png、/trickle-7.png、/slow-connect-7.png、/slow-headers-7.png、/status-404.png、/status-500.png、/reset.png；透传 JYWL_AGDC2_99_MEDIA_BASE_URL；留空则可控场景 SKIP，真实境外 URL 仍执行）')
        string(name: 'SHUS224_FILE_URL', defaultValue: '', description: 'AGDC2-224 file_url 正向样本文档 URL（必须由被测模型服务可达，内容含 TANK WARS 的 PDF；透传 SHUS_AGDC2_224_FILE_URL；留空则 file_url 正向场景 SKIP，其余 file_data/file_id/错误码场景照常执行）')
        booleanParam(name: 'K31_FILES_RUN_LIMIT', defaultValue: false, description: '启用 Files API 30次/分钟功能边界（需执行节点安全注入独立账号 K31_FILES_RATE_API_KEY；只验证第31次429，不做压力/性能测试；未配置独立Key仍SKIP）')
        booleanParam(name: 'K31_FILES_RUN_LONG_TESTS', defaultValue: false, description: '启用 Files API 单次上传总时长290秒边界（需 K31_FILES_QUOTA_API_KEY；持续分块约300秒、块间10秒，预期408；默认关闭并SKIP，不是性能压测）')
        string(name: 'K31_FILES_EXPIRED_FILE_ID', defaultValue: '', description: 'K31 Files API 自然过期文件 ID（由平台预先构造且确已过期，用于查询404及引用400 file_not_found；仅选择该套件时透传；留空则过期场景SKIP，不伪造30天等待）')
        string(name: 'SAMPLING_PARAMS', defaultValue: '{"temperature": "", "top_p": "", "seed": ""}', description: '全局采样参数(JSON)。三字段默认均为空——不覆盖（用例未显式指定则请求不带采样参数）；字段设为数值即全局覆盖；null/空串表示不覆盖该字段；整体留空表示全部不覆盖。参数行为用例(A6/A7/A10/E3/G2)与 test_k 全部用例（K1-K56，整套件保持原始测试参数——工单/原始请求含采样参数的原样保留，未含参数的不注入）、test_lexin_agdc2_65 全部 72 用例（run-432「测试结果报文详情」全量导出的请求体原样发送，不注入采样参数）、test_zjxm_agdc2_61 全部 45 用例（九章功能对比报告 20261110「实际传参」原始报文 + 20261116 复测报告补入 3 条，原样发送，不注入采样参数）、test_sksn_agdc2_57 全部 38 用例（kimi-k3 能力确认请求含缓存/TTL 参数原样发送，不注入采样参数）、test_yqzl_agdc2_75 全部 239 用例（九章 kimi-k3 测试报告「实际请求参数」原样重放，不注入采样参数）、test_aiyi_agdc2_74 全部 11 用例（minimax-h3 视频生成接口，无采样参数概念，不注入）始终按自身参数执行；其余 a-h 用例设值时走全局参数值')
        booleanParam(name: 'MARKER_ALL', defaultValue: false, description: '执行全部测试（勾选后忽略下方具体标记；不勾选任何标记时同样执行全部测试；当SPECIFIC_TEST不为none时所有标记均被忽略；全部测试不含 L 类 test_lexin_agdc2_65、Z 类 test_zjxm_agdc2_61、S 类 test_sksn_agdc2_57、S171 类 test_sksn_agdc2_171、SKSN211 类 test_sksn_agdc2_211、BAIZ145 类 test_baiz_agdc2_145、JYWL99 类 test_jywl_agdc2_99、JYWL207 类 test_jywl_agdc2_207、JYWL220 类 test_jywl_agdc2_220、ZYKJ225 类 test_zykj_agdc2_225、SHUS224 类 agdc_shus_agdc2_224、K31FILES 类 test_k31_files_upload、SKSN112 类 test_sksn_agdc2_112、Y 类 test_yqzl_agdc2_75、AY 类 test_aiyi_agdc2_74、CYB 类 test_cyb_agdc2_165、FSZS160/XMJY161 类 test_fszs_agdc2_160_xmjy_agdc2_161、LXY158 类 test_lxy_agdc2_158、YMKJ156 类 test_ymkj_agdc2_156、YLKJ155 类 test_ylkj_agdc2_155、CY 类 test_cyts_agdc2_98/test_cyts_agdc2_154/test_cyts_agdc2_178、ZXWL205 类 test_zxwl_agdc2_205、ZGYF199 类 test_zgyf_agdc2_199、HUOS218 类 test_huos_agdc2_218、JTZS198 类 test_jtzs_agdc2_198、WEIY216 类 test_weiy_agdc2_216、HXCT182 类 test_hxct_agdc2_182、GJ93 类 test_gjkj_agdc2_93、GJ 类 test_gjkj_agdc2_151、SJ 类 test_sjtw_agdc2_97、JW 类 test_jywl_agdc2_123、WHAF 类 test_whaf_agdc2_175、LTY177 类 test_lty_agdc2_177、Z183 类 test_zjxm_agdc2_183、XYG184 类 test_xygf_agdc2_184、W187 类 test_weiy_agdc2_187、LH188 类 test_longh_agdc2_188、CHXI196 类 test_chxi_agdc2_196、XYG204 类 test_xygf_agdc2_204、Z185 类 test_zjxm_agdc2_185、ALTX186 类 test_altx_agdc2_186、W169 类 test_weiy_agdc2_169、WY 类 test_weiy_agdc2_141、PH 类 test_panh_agdc2_143、PO 类 test_pioy_agdc2_148、XMJH 类 test_xmjh_agdc2_174、XG 类 test_xgyj_agdc2_140、SH 类 test_shsh_agdc2_139 与 PO209 类 test_pioy_agdc2_209 与 CT 类 test_cache_ttl——L/Z/S/S171/SKSN211/BAIZ145/JYWL99/JYWL207/JYWL220/ZYKJ225/SHUS224/K31FILES/SKSN112/Y/AY/CYB/FSZS160/XMJY161/LXY158/YMKJ156/YLKJ155/CY/CY178/ZXWL205/ZGYF199/HUOS218/JTZS198/WEIY216/HXCT182/GJ93/GJ/SJ/JW/WHAF/W169/WY/PH/PO/XMJH/XG/SH/CT 类仅勾选对应 MARKER 或 SPECIFIC_TEST 点名（Z/S/S171/SKSN211/BAIZ145/JYWL99/JYWL207/JYWL220/ZYKJ225/SHUS224/K31FILES/SKSN112/Y/CYB/FSZS160/XMJY161/LXY158/YMKJ156/YLKJ155/CY/CY178/ZXWL205/ZGYF199/HUOS218/JTZS198/WEIY216/HXCT182/GJ93/GJ/SJ/JW/WHAF/LTY177/Z183/XYG184/W187/LH188/CHXI196/XYG204/Z185/ALTX186/W169/WY/PH/PO/PO209/XMJH/XG/SH 类暂不进 SPECIFIC_TEST；CT 类 3 个 AGDC2-108 分类、27 个专项及 2 个热读回放节点支持 SPECIFIC_TEST，87 个报告检查项仅 MARKER_CACHE_TTL）时执行）')
        booleanParam(name: 'MARKER_A_BASIC', defaultValue: false, description: 'A类测试 - 基础推理能力')
        booleanParam(name: 'MARKER_B_ADVANCED', defaultValue: false, description: 'B类测试 - 高级生成功能')
        booleanParam(name: 'MARKER_C_MULTIMODAL', defaultValue: false, description: 'C类测试 - 多模态能力')
        booleanParam(name: 'MARKER_D_LONG_CONTEXT', defaultValue: false, description: 'D类测试 - 长上下文处理')
        booleanParam(name: 'MARKER_E_STABILITY', defaultValue: false, description: 'E类测试 - 稳定性与边界')
        booleanParam(name: 'MARKER_F_API', defaultValue: false, description: 'F类测试 - API兼容性')
        booleanParam(name: 'MARKER_G_QUALITY_CHAT_COMPLETIONS', defaultValue: false, description: 'G类测试 - Chat Completions API质量评估')
        booleanParam(name: 'MARKER_H_CLEAR_THINKING', defaultValue: false, description: 'H类测试 - clear_thinking 参数行为')
        booleanParam(name: 'MARKER_K_CUSTOMER_ISSUE', defaultValue: false, description: 'K类测试 - 反馈问题验证')
        booleanParam(name: 'MARKER_CACHE_TTL', defaultValue: false, description: 'CT类测试 - 缓存 TTL 专项套件（3 个 AGDC2-108 请求体分类 + 87 个 AGDC2-75 报告检查项 + 2 个热读响应头回放 + 27 个计时/隔离场景，共 119 个 pytest 节点：AGDC2-108 每类原请求体 5 轮校验 cache_creation 双分档字段；5m 存活期命中、恰好 300s 过期不命中、301s 过期不命中、310s/420s 失效、Responses/Messages 360s 过期、Responses 非法 mode/ttl 400、多用户 311s TTL 隔离、180s/360s/540s 三次续期命中后再空闲 310s 过期、1h 超 5m 命中、续期后 3611s 超期失效、3630s 冷写绝对过期（30s 抖动缓冲）、双/三 Key 租户隔离（独立 TTL、反向写入、部分前缀、并发、流式、无效 Key、跨协议）及同 Key Chat/Responses/Messages 跨协议命中、跨会话共享续期（1h 直接读不重复写入，311s 仍命中）、同会话切锁禁止、续期后 1h+10s 过期、省略 ttl 默认 5m（命中后 320s 过期）、空 ttl="" 默认 5m（命中后 320s 过期）、热读双 Msh 写入头=0 且正文写入=0；CYTS 同款专属 HTML+MD 邮件附件；TTL_API_KEY/TTL_API_KEY_3 仅供多用户隔离场景使用；27 个专项及 2 个热读回放节点支持 SPECIFIC_TEST 单独执行，3 个 AGDC2-108 分类与 87 个报告检查项仅经本 MARKER 全量回放，用户指定）')
        booleanParam(name: 'MARKER_QUICK_TTL', defaultValue: false, description: 'QT类测试 - 快速缓存 TTL 选择器（仅执行 cache_ttl 中不含 ttl=1h 的节点；所有纯 1h 及 5m/1h 混合场景均排除；不改变 MARKER_CACHE_TTL 全量 119 节点口径；沿用 cache_ttl 专属 HTML+MD 报告与 TTL_API_KEY/TTL_API_KEY_3 隔离参数）')
        booleanParam(name: 'MARKER_K31_FILES_UPLOAD', defaultValue: false, description: 'K31 Files API 功能验收 48 用例（独立媒体/上传校验/大小/时长/引用安全场景；基础117轮，配额/限流/长时/过期场景全启用最多430轮；含错误体/type/param/code、SSE、配额与删除释放、2并发及290秒上传超时；专属全轮次HTML+MD邮件附件，默认收集排除，不进SPECIFIC_TEST；可选账号/长时/过期文件未配置时分别SKIP）')
        booleanParam(name: 'MARKER_VIDEO_UNDERSTANDING_K31', defaultValue: false, description: 'VM类测试 - kimi-k3.1 视频理解能力核验 41 用例（按自部署视频理解开发文档：V1 base64/V2 公网 URL/V3 单请求双视频/V6 流式理解正向断言（200+正文非空+无不支持自述）；V4 文件上传/V5 非法内容负向 4xx；V7-V17 共 11 种视频格式逐一真实文件校验（mp4/mpeg/mov/avi/x-flv/mpg/webm/wmv/3gpp/x-matroska/ogg）；V19-V24 mountain 30s 与 V25-V30 water-15 5.2s 各 6 格式校验；V31 抽帧定量口径/V32 超预算全片减采样/V33 观测指标探测（第四五章覆盖）；V34-V37 H.265 MP4/MKV、VP9 WebM、H.265 MOV 编码组合正向扩展（官方不支持项亦按应支持判定，以失败暴露）；V38/V39 单请求16/17条视频数量边界；V40/V41 water-15恰好100MiB/100MiB+1视频理解边界（400错误体逐项校验）；cyts 四要素报告；不进 SPECIFIC_TEST，用户指定）')
        booleanParam(name: 'MARKER_GLM52', defaultValue: false, description: 'GLM-5.2 模型缺陷相关用例（K套件按模型分组标记）')
        booleanParam(name: 'MARKER_GLM53', defaultValue: false, description: 'GLM-5.3 模型缺陷相关用例（K套件按模型分组标记）')
        booleanParam(name: 'MARKER_KIMIK3', defaultValue: false, description: 'Kimi K3 模型缺陷相关用例（K套件按模型分组标记）')
        booleanParam(name: 'MARKER_KIMIK31', defaultValue: false, description: 'Kimi K3.1 模型缺陷相关用例（K套件按模型分组标记）')
        booleanParam(name: 'MARKER_GLM53FLASH', defaultValue: false, description: 'GLM-5.3-Flash 模型缺陷相关用例（K套件按模型分组标记）')
        booleanParam(name: 'MARKER_P0', defaultValue: false, description: 'P0优先级测试')
        booleanParam(name: 'MARKER_P1', defaultValue: false, description: 'P1优先级测试')
        booleanParam(name: 'MARKER_P2', defaultValue: false, description: 'P2优先级测试')
        booleanParam(name: 'MARKER_SLOW', defaultValue: false, description: '慢速测试')
        booleanParam(name: 'MARKER_SMOKE', defaultValue: false, description: '冒烟测试 - 核心功能快速验证')
        booleanParam(name: 'MARKER_SKSN_AGDC2_57', defaultValue: false, description: 'S类测试 - 深空数能工单 AGDC2-57 kimi-k3 能力确认 38 用例（缓存写入/TTL/usage/响应头/OpenAI/Anthropic 六域；协议层硬断言 FAIL、能力层软断言记录差异；#17 TTL 过期验证为 slow_ttl 慢速用例约 5.5 分钟；不进 SPECIFIC_TEST，用户指定 2026-11-17）')
        booleanParam(name: 'MARKER_JSCM_AGDC2_59', defaultValue: false, description: 'JSCM59类测试 - 京视传媒 AGDC2-59 原始失败场景复验 53用例83轮（45个原请求状态场景+8个语义场景；top_p收敛、seed复现、长文本错误类型、非法采样、消息结构、内置工具、集群信息防泄露及request_id精确回显；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_ZJXM_AGDC2_61', defaultValue: false, description: 'Z类测试 - 浙江讯盟工单 AGDC2-61 glm-5.3 功能对比报告失败场景 45 用例复现（42 失败场景预期遵循智谱官方行为；3 条官方基线异常守护预期遵循九章复测基线，20261116 复测报告补入；不进 SPECIFIC_TEST，用户指定）')
        booleanParam(name: 'MARKER_LEXIN_AGDC2_65', defaultValue: false, description: 'L类测试 - 河南乐信工单 AGDC2-62/65 glm-5.3 客户卷子 72 用例复现')
        booleanParam(name: 'MARKER_AIYI_AGDC2_74', defaultValue: false, description: 'AY类测试 - API易工单 AGDC2-74 minimax-h3 视频生成接口 11 用例（multipart 提交/任务轮询/400 非法矩阵修复验证/并发限流 429/直链行为与过期；T11 直链过期慢用例经 AGDC2_74_LINK_EXPIRY 参数开启；生成任务成本约 8 个、典型时长 25-45 分钟）')
        booleanParam(name: 'MARKER_YQZL_AGDC2_75', defaultValue: false, description: 'Y类测试 - 杭州耘擎智联工单 AGDC2-75 kimi-k3 功能测试报告 239 用例重放（按报告实际请求参数原样重放，断言基准=报告场景期望与逐项判定；记录式判定项只记录不判，无期望/不适用项 skip；不进 SPECIFIC_TEST，同 Z/S 套件口径）')
        booleanParam(name: 'MARKER_SHJB_K31_AGDC2_87', defaultValue: false, description: 'JB类测试 - 数据宝工单 AGDC2-87 北京九章 kimi-k3.1-pro 报告 47 用例回放（报告请求体原文重放；通过项按实测响应断言、失败项按原因正向断言=缺陷复现；缓存 TTL 回读命中减前置命中==写入；403 无可用渠道即失败；6 评估条目 skip；会话结束生成源格式 MD 回放报告；不进 SPECIFIC_TEST，同 Y 套件口径）')
        booleanParam(name: 'MARKER_SHJB_K3_AGDC2_87', defaultValue: false, description: 'JB类测试 - 数据宝工单 AGDC2-87 北京九章 kimi-k3 报告 46 用例回放（同 shjb_k31 规格：报告请求体原文重放；通过项按实测响应断言、失败项按原因正向断言=缺陷复现；缓存 TTL 回读命中减前置命中==写入；403/400 参数被拒即失败；3 评估条目 skip；会话结束生成源格式 MD 回放报告；不进 SPECIFIC_TEST，同 Y 套件口径）')
        booleanParam(name: 'MARKER_GJKJ_AGDC2_93', defaultValue: false, description: 'GJ93类测试 - 共济科技 AGDC2-93 问题1/4/5/6/7 全场景复验 75 用例 79 轮（不同请求形态独立参数化节点；三协议流式双Write头、tool_choice仅auto、TTL仅5m/1h及跨档不命中、思考temperature仅1/top_p仅0.95、Messages thinking_tokens；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_SJTW_AGDC2_97', defaultValue: false, description: 'SJ类测试 - 世捷通网络工单 AGDC2-97 kimi-k3.1-pro 全量用例回放 70 用例（xlsx 35 用例 62 步骤行 + 未通过项报告探测表 8 行每行一用例：缓存 #3/#4/#5 全步/输出长度/思考行为/工具调用/连通性/结构化输出/思考开关/多模态全覆盖，断言严格按 xlsx 断言明细；含三项缺陷复现面：①64 token 模板头恒计入 cached_tokens ②prompt_cache_options 不参与缓存键切档不重写 ③流式 include_usage=false 末块 usage 缺失；不进 SPECIFIC_TEST，用户指定）')
        booleanParam(name: 'MARKER_CYTS_AGDC2_98', defaultValue: false, description: 'CY类测试 - 词元探索工单 AGDC2-98 kimi-k3.1-pro 问题总结回放 13 失败用例（A 长文 504 超时/B 关闭思考契约/thinking 参数对齐/C 工具选择官号对齐/D 缓存 TTL 计量减前置命中+流式响应头/E 视频理解；预期行为按失败原因推断；不进 SPECIFIC_TEST，用户指定）')
        booleanParam(name: 'MARKER_JYWL_AGDC2_99', defaultValue: false, description: 'JYWL99类测试 - 界云网络 AGDC2-99 图片URL下载时限与422复验 7 用例 10 轮（4秒响应体成功证明3s→6s；7秒及分块累计超时、连接/响应头延迟、404/500/连接重置均422不得500；真实境外URL必须422；JYWL99_MEDIA_BASE_URL未配置时可控场景SKIP；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_CXKJ_AGDC2_101', defaultValue: false, description: 'CX类测试 - 辰希科技工单 AGDC2-101 P0 测试异常结果回放 17 用例（#81 必填缺失应 4xx/#82 类型错误/#31 非法 thinking 枚举/#35 budget 阈值/#37 temperature 越界/#42 max_tokens=0/#84 首条 assistant/#44 Responses stop 截断/Partial 前缀续写/TTL-1 1h 档生效/TTL-4 观察/#99-103 多模态容错；yqzl 逻辑与样式，期望结果正向断言；不进 SPECIFIC_TEST，用户指定）')
        booleanParam(name: 'MARKER_SKSN_AGDC2_112', defaultValue: false, description: 'SKSN112类测试 - 深空数能 AGDC2-112 强制工具、Partial Mode 与 Responses 校验 9 节点（排除视频输入；Chat 标准 tools/system.tools、Messages any 各覆盖流式/非流式并连续 3 轮，精确参数、无控制符/空转/丢参，计量字段为非负整数且思考量≤总量、精确差值仅软提示；partial 两种前缀仅返回后缀且关闭思考；Responses reasoning.summary=none 返回 400，文案仅留证；不设置 P0/P1；专属全轮次 HTML+MD 邮件附件，默认收集排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_KIMI_THINKING_AGDC2_114', defaultValue: false, description: 'KT类测试 - Kimi K3.1 思考模式规则核验 AGDC2-114 66 用例（开发使用说明 4 条款 × Chat/Messages/Responses 三接口全交叉：1 开启思考默认开启/enabled 优先于 none 档；2 关闭思考 disabled+0.6/顶层 reasoning_effort=none/关闭时档位校验后忽略；3 档位枚举/Messages 原生 output_config.effort 含 xhigh/Responses 原生 reasoning.effort/原生档位优先/双档均须合法；4 温度省略/开启只接受 1.0/关闭只接受 0.6/不匹配或非法 400；Messages thinking.type=auto 双端实测 200 无思考；不进 SPECIFIC_TEST，用户指定）')
        booleanParam(name: 'MARKER_JYWL_AGDC2_123', defaultValue: false, description: 'JW类测试 - 界云网络工单 AGDC2-123 kimi-k3.1-pro 未通过节点回放 36 用例（P25 错误语义 4 项+max_token 兼容规则 9 项（奇数 7 返回 200 且不按 7 截断，object/array/true/false 均返回 200 并忽略正常生成）+max_tokens=0 双协议 2 项（本例含文案校验）/P31 缓存写法 8 项（断点 400+块内 cache_control 写 5m 桶）/P33 message_start 一致性 4 项/P35 尾部变化矩阵 5 项/P38 回显 1 项/客户补充 2026-12-07 3 项：n=0 拒绝 chat（n 仅 Chat Completions 协议参数）+input_file PDF 附件拒绝 responses（base64 内存构造）+输入 Token 官基比对（5 官基样本 ±1%+空串与约 475 token 长文留证不判）；P09 思考参数已由 KT 套件闭环不重复覆盖；不进 SPECIFIC_TEST，用户指定）')
        booleanParam(name: 'MARKER_SHSH_AGDC2_139', defaultValue: false, description: 'SH类测试 - 数式工单 AGDC2-139 官 key 行为核验 5 用例（Chat 流式截断仍发 write 工具/动态 record_probe 参数严格 city=Beijing,count=0,enabled=false/Responses 无效鉴权 HTTP+body code 双 401/空 input 400 且无模型输出消耗/PDF Chat+Responses 流式 200 且正文含 TANK WARS；CYTS 同款专属 HTML+MD 报告并作为邮件附件；不进 SPECIFIC_TEST，用户指定）')
        booleanParam(name: 'MARKER_XGYJ_AGDC2_140', defaultValue: false, description: 'XG类测试 - 香港云杰工单 AGDC2-140 全部断言失败场景回放 10 用例（非 TTL 3 + TTL 7：Messages tool_choice=none 应 200 且无 tool_use/Chat assistant BEGIN: 前缀后正文严格为 OK/Chat system.tools 动态 Calculator 应 200，Messages/Chat 1h 写入暖读、Messages/Chat 非法 TTL/mode 400、三协议流式 5m 响应头非负；CYTS 同风格 HTML+MD 报告并作为邮件附件；不进 SPECIFIC_TEST，用户指定）')
        booleanParam(name: 'MARKER_WEIY_AGDC2_141', defaultValue: false, description: 'WY类测试 - 唯元工单 AGDC2-141 协议工具与缓存 TTL 问题核验 25 用例（Messages/Chat tool_choice 官方语义 5 项：Messages 非法 type 400 与 none 不调用、Chat 对象 none 非法 400 与字符串 none 不调用；TTL/mode/type 校验 11 项；Messages 非流式 5m/1h 双字段与写入回读 2 项；Messages/Chat 流式 5m/1h 缓存头与写入回读 4 项；5m/1h 两档缓存池隔离 2 项；Messages 5m 无活动 390 秒过期 1 项带 slow_ttl，可用 not slow_ttl 排除；Responses 原报告通过不重复覆盖；专属全轮次 HTML+MD 报告；不进 SPECIFIC_TEST，用户指定）')
        booleanParam(name: 'MARKER_PANH_AGDC2_143', defaultValue: false, description: 'PH类测试 - 磐桓工单 AGDC2-143 官号行为一致性核验 24 个独立用例（每用例仅归属一个问题；BILL009/010、FUNC010/011 count_tokens、FUNC012 12端点（空body400/images404/模型子路径HTTP200+body.code404）、FUNC040/041越界200、FUNC044 stop空正文、FUNC045单候选、FUNC046 logprobs支持返回对数概率、FUNC065 max_tokens=64、FUNC067 1s内400 code=1261；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_BAIZ_AGDC2_145', defaultValue: false, description: 'BAIZ145类测试 - 白泽 AGDC2-145 MiniMax-H3 视频生成协议复验 23 场景（每用例仅归属一个客户问题且标题含问题编号；P1 V2端点/P2独立usage/P3 generate_audio/P4 Base64/P5 frame_indices/P6双协议状态枚举；P7共8场景按开发暂不处理全部SKIP且不请求；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_PIOY_AGDC2_148', defaultValue: false, description: 'PO类测试 - 派欧云工单 AGDC2-148 全量 37 用例 67 请求步骤（vendor HTML 全量提取 35 用例 65 步骤 + 非客户原始报告的补充工单 P36/P37：工具调用/缓存/参数/推理/思考行为/基础协议/异常/连通性/协议完整性/结构化输出/边界/图像/视频；按原断言执行，含原报告 4 个失败场景；专属 vendor 同风格 HTML+MD 报告；不进 SPECIFIC_TEST，用户指定）')
        booleanParam(name: 'MARKER_GJKJ_AGDC2_151', defaultValue: false, description: 'GJ类测试 - 共济科技工单 AGDC2-151 产品经理修复口径验证 5 用例（Responses created/completed 文档属性且保留扩展字段、Messages 首尾 cache_creation、Chat 流式 usage 拆帧且不新增 system_fingerprint、video_url 400、allowed_tools 200+tool_calls；CYTS 同风格专属 HTML+MD 邮件附件；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_CYTS_AGDC2_154', defaultValue: false, description: 'CY类测试 - 词元探索工单 AGDC2-154 kimi-k3.1 对接问题回放 6 用例（assistant/system 非法 content list 与 developer 角色应 400/422、tool_calls 缺工具结果应 400/422、Messages output_config.format json_schema 非流式/流式严格生效；CYTS 同风格专属 HTML+MD 邮件附件；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_YLKJ_AGDC2_155', defaultValue: false, description: '云岭科技 AGDC2-155 独立套件 19 用例（非法 thinking.type 与官方一致不再复测；专属全轮次 HTML+MD 邮件附件；默认收集排除，仅显式点名执行；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_YMKJ_AGDC2_156', defaultValue: false, description: '永沐科技 AGDC2-156 26 场景独立套件（10 个非 TTL + 16 个 TTL：Messages tools 8 项 + Messages cache 命中率 2 项 + 双协议 TTL 16 项；专属全轮次 HTML+MD 邮件附件；默认收集排除；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_LXY_AGDC2_158', defaultValue: false, description: '杭州灵通云 AGDC2-158 三场景独立套件 3 用例（RESP-014/HS1E-031/HS1E-048；专属全轮次 HTML+MD 邮件附件；默认收集排除；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_FSZS_AGDC2_160_XMJY_AGDC2_161', defaultValue: false, description: '梵数智算 AGDC2-160 与星冕聚元 AGDC2-161 合并独立套件 25 用例（新增 max_tokens=1048577 返回 400；仅 Messages 默认 5m 360s 过期，其他 TTL 过期排除；专属全轮次 HTML+MD 邮件附件；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_CYB_AGDC2_165', defaultValue: false, description: 'CYB类测试 - 词元宝工单 AGDC2-165 渠道准入问题复验 35 用例（previous_response_id 官方400纳入；G01=1048577供应商400及G02-G04参数契约、Responses input_audio 400、Chat 独立 choices=[] usage 帧、三协议启用/未启用 json_schema、Messages 用量一致、三协议流式及非流式缓存热读；F9 SSE响应头/字段（W19/W43/W44客户强制charset=utf-8）及F10键序/块序按官方断言；专属全轮次 HTML+MD 邮件附件；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_WEIY_AGDC2_169', defaultValue: false, description: 'W169类测试 - 唯元工单 AGDC2-169 参数与媒体 URL 整改核验 5 用例（Messages top_p=2 改为 200；zqx_bogus_thinking 按 2026-12-21 官方当前实测返回 200+end_turn+OK；Chat 两个 data:video/mp4 及一个公网 MP4 URL 均改为 400，W03 使用完整 Big_Buck_Bunny_360_10s_1MB.mp4 Base64，W05 使用完整 seaanimals.mp4 Base64；其余官 key 一致和告知项不添加；专属全轮次 HTML+MD 邮件附件；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_SKSN_AGDC2_171', defaultValue: false, description: 'S171类测试 - 深空数能工单 AGDC2-171 prediction 参数校验兼容性核验 17 用例（11 个整改场景：非法 prediction 非流式/流式及边界均 400、已知字段新文案；6 个官 key 实测补充：null/foo/unknownparam 200 正常生成、模型不存在 404、合法 prediction 与无 prediction 对照均 200 正常复述且无 accepted/rejected_prediction_tokens；专属全轮次 HTML+MD 邮件附件；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_XMJH_AGDC2_174', defaultValue: false, description: 'XMJH类测试 - 厦门嘉恒工单 AGDC2-174 参数校验与缓存 TTL 兼容性核验 5 用例（thinking.keep/prediction.type/text.format/background 均按客户要求 HTTP 400+invalid_request_error+官方错误含义；Messages 内容块 ttl=1h 按官方计入 5m，首次写入>0、立即重发命中==首次写入且不重复写入，512 仅追溯不硬编码；专属全轮次 HTML+MD 邮件附件；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_WHAF_AGDC2_175', defaultValue: false, description: 'WHAF类测试 - 武汉阿尔法工单 AGDC2-175 接口整改与复验 19 用例（明确排除 JZ-07 全部缓存 TTL；Responses 动态工具真实历史三轮闭环、输出预算与 Schema、Messages 五条/六条/32/33 字节停止序列及 SSE 元数据、Chat 动态声明 content 互斥与合法对照、Responses 公网图片与 Chat SVG 入口 400、Chat 公网图片/thinking disabled/medium 非门禁观测；专属全轮次 HTML+MD 邮件附件；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_LTY_AGDC2_177', defaultValue: false, description: 'LTY类测试 - 杭州灵通云 AGDC2-177 整改核验 14 用例（R2/R4 流式 usage 与键序、R03流式tool_calls首帧id/name+至少2段arguments可拼接JSON、Chat/Responses 非流式 prompt_cache_options 清理、Responses流式以response.completed结束、官方键序、usage唯一且无prompt_cache_options/cache_creation、R05 Responses纯文本200/input_audio400 invalid_request_error、Files POST 400/GET 200、1M 字符非流式/流式各一次均200+content=OK且总耗时<=70s并记录首字节/完成/分块间隔，流式需正常[DONE]、默认 5m 在 390s 后 cached_tokens缺失/0且重写>0、prompt_cache_key仅观测（官方两发未回显） slow_ttl、R09 ttl=1h应生效且1h写入>0、5m=0、usage写入>0、R10工具错误后按官方再次调用get_weather(city=上海)、system仅tools无content按官方两发200（1081或合法calculate）；R1 与官 key 一致或暂不修改不添加；专属全轮次 HTML+MD 邮件附件；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_CYTS_AGDC2_178', defaultValue: false, description: 'CY178类测试 - 词元探索 AGDC2-178 协议兼容性 18 项失败场景复验（专属 CYTS 风格全轮次 HTML+MD 邮件附件，默认收集排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_HXCT_AGDC2_182', defaultValue: false, description: 'HXCT182类测试 - 华信创天 AGDC2-182 Responses developer 官方行为复验 6 用例（Responses接受developer、Messages按/anthropic/v1/messages官方400拒绝、Chat官方400拒绝、Responses+tools/function_call_output/auto；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_ZJXM_AGDC2_183', defaultValue: false, description: 'Z183类测试 - 浙江讯盟 AGDC2-183 XTML 整改复验 5 用例 16 轮（Z01 流式 4 轮保持官方工具/正文分支与 usage 断言；Z02-Z05 为 20261221 新增生产抓包非流式各 3 轮，覆盖 netwrangle 24 消息、Rust 36/17/72 消息及并行乱序 tool_call_id，仅移除三个 bootstrap 内部字段；auto 工具按各自 Schema 校验完整参数，auto 正文 stop 非空，不固定下一工具；专属全轮次 HTML+MD 邮件附件，默认收集排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_XYGF_AGDC2_184', defaultValue: false, description: 'XYG184类测试 - 象元工坊 AGDC2-184 function name 入口校验 14 节点（10/128 合法名 200，129/1000 超长 400+function name too long (max 128)，9abc/_xxx/@/./中文格式非法 400+官方格式说明，auto/required 均不得落入 decode 500；legacy functions[] 仅在支持时执行同规则校验，明确不支持时 SKIP；不设置 P0/P1；专属全轮次 HTML+MD 邮件附件，默认收集排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_ZJXM_AGDC2_185', defaultValue: false, description: 'Z185类测试 - AGDC2-185 缓存计量官方行为复验 4 用例（5m/1h 使用独立完整前缀，覆盖冷写、二次请求、跨块追加和头体分桶一致；Chat 按 prompt_tokens 动态 floor 校验第3/4块，Messages 校验官方第3/4块且1h冷写与官方一样归5m；前置无效记REVIEW，不冒充产品FAIL，不设置P0/P1；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_ALTX_AGDC2_186', defaultValue: false, description: 'ALTX186类测试 - 安通联讯 AGDC2-186 图片、OpenClaw 消息与缓存命中复验 21 节点（16 个字符串图片 URL 必须支持；2 个 HEIF 对象解码并输出 red；OpenClaw-006/021 assistant/tool 空 content 宽容接受并保留工具关系；流式隐式缓存第二次请求顶层及 prompt_tokens_details.cached_tokens 一致命中且不写死 9728；不设置 P0/P1；专属全轮次 HTML+MD 邮件附件，默认收集排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_WEIY_AGDC2_187', defaultValue: false, description: 'W187类测试 - 唯元工单 AGDC2-187 required 工具调用与函数名整改核验 25 用例（多轮工具历史预算 16/32/48/64/96/128/192/256/512 均 200，16/32 为 length+tool_calls=None；推理历史 32 同口径、96 正常返回；strict:true 为 200+length；无 parameters/空对象/anyOf/get-weather 均 200；get.weather、获取天气、9abc、get@weather、129 个 a 均 400+invalid_request_error+官方文案；10 个 a、128 个 a、get_weather、get-weather 均 200；专属全轮次 HTML+MD 邮件附件；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_LONGH_AGDC2_188', defaultValue: false, description: 'LH188类测试 - 珑琥工单 AGDC2-188 图片输入兼容性官方行为复验 14 用例（仅 OpenAI Chat：user/tool 的 PNG/JPEG/GIF/BMP/WEBP/HEIC 字符串 image_url 与 HEIC 对象输入；统一按官方行为要求 HTTP 200、finish_reason=stop、无推理且输出 red；不设置 P0/P1；专属全轮次 HTML+MD 邮件附件，默认收集排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_CHXI_AGDC2_196', defaultValue: false, description: 'CHXI196类测试 - 辰希科技 AGDC2-196 平台差异官方行为复验 6 用例（Messages 同名工具 400 duplicate/duplicated、Responses prompt_cache_key 回显与官方 10 字段默认值、Chat 非流式无 prompt_cache_options/logprobs、Messages thinking 无空 signature 且 usage 为官方 12 字段、380 秒缓存过期后命中=0且重新写入>0；不固定缓存绝对数值，不设置 P0/P1；专属全轮次 HTML+MD 邮件附件，默认收集排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_JTZS_AGDC2_198', defaultValue: false, description: 'JTZS198类测试 - 九天智算 AGDC2-198 官方行为复验 11 个失败场景（stream 三形态、Messages 流式、空 content 400/1213、超上限 token 200、effort 400/1210、缺 model 保留 4xx、无效 Token 401；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_ZGYF_AGDC2_199', defaultValue: false, description: 'ZGYF199类测试 - 中工宇飞 AGDC2-199 Chat/Messages/Responses TTL 缓存复验 6 用例 12 轮（Chat 5m/1h各非流式冷写热读+流式冷写热读；Chat/Messages text cache_control两种TTL按官方均写5m桶且头体一致，热读双桶写0且body cached>0；官方未返回的Cached/Prompt/Ttl/Template头不作门禁；Chat/Responses prompt_cache_options 1h均写1h桶，Chat cached缺失或0、Responses=0；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_XYGF_AGDC2_204', defaultValue: false, description: 'XYG204类测试 - 象元工坊 AGDC2-204 Prompt Cache 变尾与恢复复验 56常规节点+1个A07独立集成节点（A01 identical基线；A02-A04正式R1精确cache_write=3072且尾部变化10 tokens，A03逐轮判定R2-R5，A04在R6前等待2秒并验证R6-R8完整重发；A05含r=0的4种mod64落点×4-16全部整数余量共52项且同前缀校准，变尾cached>0且禁止全量重写，A02-A04净命中==3072，identical写入=0；A07默认REVIEW，XYGF204_DFKV_L3_INTEGRATION=1时执行flush_cache并校验响应（非200/非JSON FAIL，模糊JSON REVIEW），仅覆盖单节点L3读取与变尾自愈，跨节点/本地主动驱逐/Mamba state共享未覆盖；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_ZXWL_AGDC2_205', defaultValue: false, description: 'ZXWL205/221类测试 - 智象未来 AGDC2-205/AGDC2-221 兼容性复验 5 用例 12 轮（原3个Messages工具用例各2轮保持原判据；新增Responses带instructions原文回显+功能注入3轮、不带值回显空字符串3轮，字段缺失或null均FAIL；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_JYWL_AGDC2_207', defaultValue: false, description: 'JYWL207类测试 - 界云网络 AGDC2-207 上下文边界复验 3 用例 3 轮（输入窗内但输入+输出超窗须200钳制；窗内mct4须180s内200不得prefill挂起；输入自身1048653 tokens超窗须400+invalid_request_error且无choices，错误须含输入1048653及总窗1048576且不得再报输入帽1048570；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_PIOY_AGDC2_209', defaultValue: false, description: 'PO209类测试 - 派欧云工单 AGDC2-209 工具结果 content 兼容性复验 6 用例（P209-01空串在原256预算下仅验证HTTP200，P209-01B将预算提高到4096并验证正文非空；null/缺 content 字段均 HTTP 200 并续写，纯空白说明无数据且建议重试，正常非空结果保留北京/晴/23；专属 CYTS 风格全轮次 HTML+MD 邮件附件，默认收集排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_SKSN_AGDC2_211', defaultValue: false, description: 'SKSN211类测试 - 深空数能 AGDC2-211 客户原始框架复验 10用例54轮（L20 top20、TN/TF原始HTML完整且contents至少2帧、IO/IA/IL/IH仅协议不评颜色、S6/K6各15轮disabled仅允许reasoning_content缺失/null/空串、L0对照；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_WEIY_AGDC2_216', defaultValue: false, description: 'W216类测试 - 唯元 AGDC2-216 Responses namespace 工具兼容性复验 3 用例（非流式/流式 namespace、混合普通 function；name 不带前缀、独立 namespace 字段、slot=alpha；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_HUOS_AGDC2_218', defaultValue: false, description: 'HUOS218类测试 - 火山 AGDC2-218 第三、第四整改项复验 8 用例 63 轮（JSON+tools auto 12、仅tools+auto 3、仅JSON 2、强制函数 2；low/high 简单题各20、思考题各2；每轮校验结构化工具调用或思考token对应关系，任一轮不满足即FAIL；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_JYWL_AGDC2_220', defaultValue: false, description: 'JYWL220类测试 - 界云网络 AGDC2-220 三协议零写入缓存计量复验 3 用例 66 轮（Chat/Responses/Messages各冷写1次+同请求热读20次+短输入1次；热读和短输入双Write头及正文写入量必须存在且为0，Messages的cache_creation双分档同步校验；冷写5m>0且头体一致；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_SHUS_AGDC2_224', defaultValue: false, description: 'SHUS224类测试 - 数式 AGDC2-224 GLM-5.4五类客户问题复验 30用例（P1三协议七格式+file_id/file_url+错误码1214/1215/1210、P2 assistant content=[]/空串/null/缺字段、P3 Messages工单/中文json_schema+json_object+stream+无参数基线、P4 48万token缓存、P5指定get_weather+Chat auto+required/none；file_url需配置否则SKIP；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_ZYKJ_AGDC2_225', defaultValue: false, description: 'ZYKJ225类测试 - 掌映科技 AGDC2-225 Chat缓存写入响应头复验 2用例20轮（流式/非流式各5组首次写入+重复命中；max_tokens=128且流式include_usage；冷写5m=body实际写入、1h=0，热读cached>0且双Write头显式为0，缺头不得按0；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_QINGA_AGDC2_229', defaultValue: false, description: 'QINGA229类测试 - 清昴 AGDC2-229 GLM-5.3渠道验收复验 26用例112轮（11条目独立场景；max_tokens/mct/max_output官方拒绝与宽容、clear_thinking相对token计量、audio参数级1214、大写模型三面200、file_data拒收、top_p/temperature放行；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        booleanParam(name: 'MARKER_PIOY_AGDC2_230', defaultValue: false, description: 'PIOY230类测试 - 派欧云 AGDC2-230 缓存键构成矩阵复验 4用例158轮（主矩阵30组150轮+日志序列5轮+1768大前缀2轮+短输入1轮（每组R1-R4 cached=0/write>800，R5尾部零头扰动必须cached>=800且write=0；完整哈希前缀首字符/首个词/正文均不重复，失败继续后续组并统计失败率；小于256 token为正常双零对照；日志R2→R3间隔2.33秒、R3→R5间隔9.39秒、R5→R6间隔8.71秒、R6→1768第二例间隔5秒；TTL=5m，R1→R2间隔0.8秒、R4→R5等待9秒且组间sleep60；专属全轮次HTML+MD邮件附件，默认收集排除，仅显式marker/文件/节点执行；不进SPECIFIC_TEST）')
        choice(name: 'SPECIFIC_TEST', choices: [
            'none',
            'tests/test_a_basic_reasoning.py::TestBasicReasoning::test_single_turn_conversation',
            'tests/test_a_basic_reasoning.py::TestBasicReasoning::test_multi_turn_conversation',
            'tests/test_a_basic_reasoning.py::TestBasicReasoning::test_system_prompt',
            'tests/test_a_basic_reasoning.py::TestBasicReasoning::test_streaming_output',
            'tests/test_a_basic_reasoning.py::TestBasicReasoning::test_non_streaming_output',
            'tests/test_a_basic_reasoning.py::TestBasicReasoning::test_temperature_control',
            'tests/test_a_basic_reasoning.py::TestBasicReasoning::test_top_p_top_k_sampling',
            'tests/test_a_basic_reasoning.py::TestBasicReasoning::test_max_tokens_limit',
            'tests/test_a_basic_reasoning.py::TestBasicReasoning::test_stop_sequences',
            'tests/test_a_basic_reasoning.py::TestBasicReasoning::test_seed_reproducibility',
            'tests/test_a_basic_reasoning.py::TestBasicReasoning::test_multilingual_capability',
            'tests/test_a_basic_reasoning.py::TestBasicReasoning::test_special_tokens_handling',
            'tests/test_b_advanced_generation.py::TestAdvancedGeneration::test_thinking_mode',
            'tests/test_b_advanced_generation.py::TestAdvancedGeneration::test_non_thinking_mode',
            'tests/test_b_advanced_generation.py::TestAdvancedGeneration::test_thinking_mode_switch',
            'tests/test_b_advanced_generation.py::TestAdvancedGeneration::test_single_tool_call',
            'tests/test_b_advanced_generation.py::TestAdvancedGeneration::test_multiple_tool_call',
            'tests/test_b_advanced_generation.py::TestAdvancedGeneration::test_parallel_tool_calls',
            'tests/test_b_advanced_generation.py::TestAdvancedGeneration::test_multi_step_tool_chain',
            'tests/test_b_advanced_generation.py::TestAdvancedGeneration::test_json_mode',
            'tests/test_b_advanced_generation.py::TestAdvancedGeneration::test_structured_output',
            'tests/test_b_advanced_generation.py::TestAdvancedGeneration::test_prefix_suffix_constraint',
            'tests/test_b_advanced_generation.py::TestAdvancedGeneration::test_reasoning_effort',
            'tests/test_c_multimodal.py::TestMultimodal::test_single_image_understanding',
            'tests/test_c_multimodal.py::TestMultimodal::test_real_image_understanding',
            'tests/test_c_multimodal.py::TestMultimodal::test_multi_image_comparison',
            'tests/test_c_multimodal.py::TestMultimodal::test_high_resolution_image',
            'tests/test_c_multimodal.py::TestMultimodal::test_synthetic_4k_image',
            'tests/test_c_multimodal.py::TestMultimodal::test_chart_ocr',
            'tests/test_c_multimodal.py::TestMultimodal::test_table_ocr',
            'tests/test_c_multimodal.py::TestMultimodal::test_video_understanding',
            'tests/test_c_multimodal.py::TestMultimodal::test_screenshot_to_code_flask',
            'tests/test_c_multimodal.py::TestMultimodal::test_screenshot_to_code_ui',
            'tests/test_c_multimodal.py::TestMultimodal::test_multimodal_tool_call',
            'tests/test_c_multimodal.py::TestMultimodal::test_image_format_compatibility',
            'tests/test_d_long_context.py::TestLongContext::test_short_context_baseline',
            'tests/test_d_long_context.py::TestLongContext::test_medium_context',
            'tests/test_d_long_context.py::TestLongContext::test_long_context',
            'tests/test_d_long_context.py::TestLongContext::test_super_long_context',
            'tests/test_d_long_context.py::TestLongContext::test_niah_needle_in_a_haystack',
            'tests/test_d_long_context.py::TestLongContext::test_context_boundary_behavior',
            'tests/test_d_long_context.py::TestLongContext::test_context_truncation',
            'tests/test_d_long_context.py::TestLongContext::test_long_output_generation',
            'tests/test_d_long_context.py::TestLongContext::test_super_long_context_create',
            'tests/test_d_long_context.py::TestLongContext::test_super_long_context_stream',
            'tests/test_d_long_context.py::TestLongContext::test_context_boundary_exact_limit',
            'tests/test_d_long_context.py::TestLongContext::test_reasoning_content_in_long_context',
            'tests/test_e_stability.py::TestStabilityAndBoundary::test_empty_input',
            'tests/test_e_stability.py::TestStabilityAndBoundary::test_oversized_input',
            'tests/test_e_stability.py::TestStabilityAndBoundary::test_invalid_parameters',
            'tests/test_e_stability.py::TestStabilityAndBoundary::test_special_character_injection',
            'tests/test_e_stability.py::TestStabilityAndBoundary::test_concurrent_stability',
            'tests/test_e_stability.py::TestStabilityAndBoundary::test_oom_recovery',
            'tests/test_e_stability.py::TestStabilityAndBoundary::test_long_running_service',
            'tests/test_e_stability.py::TestStabilityAndBoundary::test_request_timeout_handling',
            'tests/test_f_api_compatibility.py::TestAPICompatibility::test_chat_completions_api',
            'tests/test_f_api_compatibility.py::TestAPICompatibility::test_completions_api',
            'tests/test_f_api_compatibility.py::TestAPICompatibility::test_models_list',
            'tests/test_f_api_compatibility.py::TestAPICompatibility::test_usage_statistics',
            'tests/test_f_api_compatibility.py::TestAPICompatibility::test_error_codes',
            'tests/test_f_api_compatibility.py::TestAPICompatibility::test_client_sdk_compatibility',
            'tests/test_f_api_compatibility.py::TestAPICompatibility::test_responses_api',
            'tests/test_g_quality_chat_completions.py::TestQualityChatCompletions::test_generation_quality',
            'tests/test_g_quality_chat_completions.py::TestQualityChatCompletions::test_generation_consistency',
            'tests/test_g_quality_chat_completions.py::TestQualityChatCompletions::test_hallucination_detection',
            'tests/test_g_quality_chat_completions.py::TestQualityChatCompletions::test_instruction_following',
            'tests/test_g_quality_chat_completions.py::TestQualityChatCompletions::test_response_relevance',
            'tests/test_g_quality_chat_completions.py::TestQualityChatCompletions::test_response_relevance_programming',
            'tests/test_g_quality_chat_completions.py::TestQualityChatCompletions::test_response_relevance_math',
            'tests/test_g_quality_chat_completions.py::TestQualityChatCompletions::test_response_relevance_science',
            'tests/test_g_quality_chat_completions.py::TestQualityChatCompletions::test_garbled_text_detection',
            'tests/test_g_quality_chat_completions.py::TestQualityChatCompletions::test_nonsensical_response_detection',
            'tests/test_g_quality_chat_completions.py::TestQualityChatCompletions::test_cross_domain_relevance',
            'tests/test_g_quality_chat_completions.py::TestQualityChatCompletions::test_conversation_context_consistency',
            'tests/test_g_quality_chat_completions.py::TestQualityChatCompletions::test_response_specificity_check',
            'tests/test_h_clear_thinking.py::TestClearThinking::test_clear_thinking_true_multi_turn',
            'tests/test_h_clear_thinking.py::TestClearThinking::test_clear_thinking_false_multi_turn',
            'tests/test_h_clear_thinking.py::TestClearThinking::test_clear_thinking_prompt_tokens_difference',
            'tests/test_h_clear_thinking.py::TestClearThinking::test_clear_thinking_enable_combinations',
            'tests/test_h_clear_thinking.py::TestClearThinking::test_clear_thinking_deployment_probe',
            'tests/test_h_clear_thinking.py::TestClearThinking::test_clear_thinking_reasoning_field',
            'tests/test_h_clear_thinking.py::TestClearThinking::test_clear_thinking_with_reasoning_effort',
            'tests/test_h_clear_thinking.py::TestClearThinking::test_clear_thinking_multi_assistant_boundary',
            'tests/test_h_clear_thinking.py::TestClearThinking::test_clear_thinking_default_behavior',
            'tests/test_h_clear_thinking.py::TestClearThinking::test_clear_thinking_behavioral_verification',
            'tests/test_h_clear_thinking.py::TestClearThinking::test_clear_thinking_after_last_user_boundary',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_pydantic_schema_tool_call_stream_agdc2_2',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_repeated_request_stability_agdc2_3',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_anthropic_prompt_cache_creation_agdc2_4',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_negative_frequency_penalty_treated_as_zero_agdc2_13',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_thinking_disabled_suppresses_reasoning_agdc2_7',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_thinking_temperature_tier_agdc2_8',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_thinking_effort_reasoning_length_agdc2_8',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_required_chitchat_calls_tool_agdc2_9',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_required_chitchat_official_behavior_agdc2_11',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_tool_choice_four_modes_support_agdc2_15',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_response_format_three_modes_support_agdc2_16',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_reasoning_effort_levels_support_agdc2_17',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_stop_sequence_prefix_leak_agdc2_21',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_orphan_tool_message_rejected_agdc2_21',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_short_input_prefix_cache_threshold_agdc2_21',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_prefix_cache_hit_rate_threshold_agdc2_39',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_stop_newline_in_reasoning_agdc2_12',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_output_json_as_input_context_agdc2_28',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_over_image_limit_rejected_agdc2_35',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_1m_context_request_supported',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_system_message_embedded_tools_accepted_agdc2_20',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_cross_protocol_prefix_cache_parity_agdc2_14',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_orphan_tool_message_accepted_agdc2_43',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_dual_request_response_with_effort_fallback_agdc2_18',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_duplicate_reasoning_content_history_accepted_agdc2_28',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_negative_lookahead_tool_pattern_accepted_agdc2_40',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_invalid_arguments_history_tolerated_agdc2_19',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_output_fields_think_tag_probe_agdc2_24',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_dual_protocol_zero_delta_tool_call_agdc2_25',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_api_marker_output_usage_agdc2_44',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_json_object_nested_empty_content_agdc2_48',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_temperature_range_validation_agdc2_48',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_top_logprobs_stable_support_agdc2_48',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_multimodal_rejection_error_detail_agdc2_48',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_enable_thinking_param_rejection_agdc2_48',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_finish_reason_stop_semantics_agdc2_46',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_n2_request_hang_timeout_agdc2_48',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_max_completion_tokens_alias_single_token_agdc2_48',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_reasoning_dual_field_history_accepted_agdc2_47',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_anthropic_thinking_block_stable_cross_protocol_agdc2_54',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_empty_stop_array_normal_response_agdc2_53',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_kimik3_long_tool_args_stream_no_stall_agdc2_45',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_empty_input_rejected_agdc2_55',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_reasoning_effort_none_rejected_agdc2_55',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_reasoning_tokens_counted',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_user_content_control_word_escape_agdc2_58',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_kimik3_thinking_switch_contract',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_stream_chunk_include_usage_agdc2_63',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_kimi_video_base64_stream_agdc2_70',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_kimik3_message_level_tools_agdc2_71',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_pdf_base64_text_mixed_content_support_agdc2_76',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_image_url_empty_value_agdc2_77',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_kimik31_max_completion_tokens_over_limit_agdc2_78',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_cache_cold_write_ttl5m_header_agdc2_68',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_messages_unsupported_block_reject_agdc2_80',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_messages_thinking_block_returned_agdc2_80',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_messages_thinking_token_reported_agdc2_88',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_chat_thinking_token_reported_agdc2_88',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_stream_cache_write_header_agdc2_88',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_glm53_assistant_marker_leak_agdc2_89',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_presence_penalty_error_model_name_agdc2_90',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_stop_sequences_empty_array_agdc2_121',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_tool_choice_allowed_tools_subset_agdc2_138',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_response_consistency_input_token_baseline_agdc2_124',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_short_request_input_token_per_sample_agdc2_124',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_max_context_700k_1m_agdc2_144',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_negative_request_contract_agdc2_144',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_developer_role_returns_400_agdc2_142',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_tool_choice_specified_function_thinking_matrix_agdc2_147',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_incomplete_on_max_output_tokens_agdc2_159',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_messages_json_schema_nested_integer_nonstream_agdc2_150',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_messages_json_schema_nested_integer_stream_agdc2_150',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_apply_patch_custom_tool_call_agdc2_150',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_input_audio_rejected_agdc2_168',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_chat_json_schema_stream_agdc2_164',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_messages_json_schema_nonstream_agdc2_164',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_messages_json_schema_stream_agdc2_164',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_clear_preserve_thinking_rejection_probability_agdc2_163',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_usage_top_level_cached_tokens_agdc2_181',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_streaming_tool_loop_f1_schema_exact_receipt_agdc2_110',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_early_tool_error_usage_receipt_agdc2_189',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_schema_tool_error_server_interrupted_agdc2_189',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_responses_input_file_pdf_rejected_agdc2_119',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_chat_n_zero_and_n_one_accepted_agdc2_119',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_chat_token_estimation_within_1m_not_rejected_agdc2_206',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_stop_sequence_length_limit_five_and_six_agdc2_215',
            'tests/test_k_customer_issue.py::TestCustomerIssue::test_chat_max_completion_tokens_over_1m_accepted_agdc2_215',
            'tests/test_cache_ttl.py::TestCacheTTL::test_agdc2_108_cache_creation_body_groups[AGDC2-108-BODY-001]',
            'tests/test_cache_ttl.py::TestCacheTTL::test_agdc2_108_cache_creation_body_groups[AGDC2-108-BODY-002]',
            'tests/test_cache_ttl.py::TestCacheTTL::test_agdc2_108_cache_creation_body_groups[AGDC2-108-BODY-003]',
            'tests/test_cache_ttl.py::TestCacheTTL::test_01_ttl_5m_hit_within_lifetime',
            'tests/test_cache_ttl.py::TestCacheTTL::test_02_ttl_5m_expires_at_300s',
            'tests/test_cache_ttl.py::TestCacheTTL::test_03_ttl_5m_expires_at_301s',
            'tests/test_cache_ttl.py::TestCacheTTL::test_04_ttl_5m_expires_at_420s',
            'tests/test_cache_ttl.py::TestCacheTTL::test_05_ttl_5m_renewed_twice_hit_at_540s',
            'tests/test_cache_ttl.py::TestCacheTTL::test_06_ttl_1h_hit_after_360s',
            'tests/test_cache_ttl.py::TestCacheTTL::test_07_ttl_1h_hit_within_and_expired_after_renewal_3611s',
            'tests/test_cache_ttl.py::TestCacheTTL::test_08_ttl_1h_hit_within_and_expired_after_3630s',
            'tests/test_cache_ttl.py::TestCacheTTL::test_09_cache_tenant_isolation_with_ttl_api_key',
            'tests/test_cache_ttl.py::TestCacheTTL::test_10_cache_tenant_ttl_not_renewed_by_other_user',
            'tests/test_cache_ttl.py::TestCacheTTL::test_11_cache_tenant_isolation_reverse_write_order',
            'tests/test_cache_ttl.py::TestCacheTTL::test_12_cache_tenant_partial_prefix_isolation',
            'tests/test_cache_ttl.py::TestCacheTTL::test_13_cache_tenant_independent_ttl_lifetimes',
            'tests/test_cache_ttl.py::TestCacheTTL::test_14_cache_tenant_concurrent_cold_write_isolation',
            'tests/test_cache_ttl.py::TestCacheTTL::test_15_cache_tenant_stream_nonstream_isolation',
            'tests/test_cache_ttl.py::TestCacheTTL::test_16_cache_tenant_invalid_key_cannot_use_cache',
            'tests/test_cache_ttl.py::TestCacheTTL::test_17_cache_three_tenant_isolation_matrix',
            'tests/test_cache_ttl.py::TestCacheTTL::test_18_cache_cross_protocol_tenant_isolation',
            'tests/test_cache_ttl.py::TestCacheTTL::test_19_same_key_cross_protocol_cache_hit_within_ttl',
            'tests/test_cache_ttl.py::TestCacheTTL::test_20_cross_session_ttl_pool_isolated',
            'tests/test_cache_ttl.py::TestCacheTTL::test_21_default_ttl_5m_expires_at_320s',
            'tests/test_cache_ttl.py::TestCacheTTL::test_22_empty_ttl_defaults_to_5m_expires_at_320s',
            'tests/test_cache_ttl.py::TestCacheTTL::test_23_same_session_ttl_switch_isolated',
            'tests/test_cache_ttl.py::TestCacheTTL::test_24_cross_session_reverse_ttl_pool_isolated',
            'tests/test_cache_ttl.py::TestCacheTTL::test_25_responses_ttl_5m_expires_at_360s',
            'tests/test_cache_ttl.py::TestCacheTTL::test_26_messages_ttl_5m_expires_at_360s',
            'tests/test_cache_ttl.py::TestCacheTTL::test_27_responses_invalid_mode_and_ttl',
            'tests/test_cache_ttl.py::TestCacheTTL::test_replay_hot_cache_write_headers_zero[HOT-HEADER-ZERO-chat-False-5m]',
            'tests/test_cache_ttl.py::TestCacheTTL::test_replay_hot_cache_write_headers_zero[HOT-HEADER-ZERO-chat-False-1h]',
        ], description: '指定单个测试用例执行（选择none则使用MARKER参数；选择具体用例后仅执行该用例，忽略MARKER参数）')
        string(name: 'DESCRIPTION', defaultValue: '', description: '模型服务的描述信息')
        text(name: 'RECIPIENTS', defaultValue: 'liwt@zetyun.com', description: '测试报告邮件接收者（逗号分隔）')
        string(name: 'WORK_DIR', defaultValue: '/dingofs/data2/userdata/liwt/maas-image/model-test', description: '测试仓库目录，请不要改动')
    }

    environment {
        SSH_CREDENTIALS = 'HOST_SSH_KEY'
        REMOTE_HOST = '10.201.132.50'
        REMOTE_USER = 'root'
        BUILD_OUTPUT_DIR = "builds/${params.TESTER}/${BUILD_NUMBER}"
    }

    stages {
        stage('打印测试参数') {
            steps {
                script {
                    println("========================================")
                    println("=== 测试参数信息 ===")
                    println("========================================")
                    println("测试人员:     ${params.TESTER}")
                    println("芯片平台:     ${params.CHIP}")
                    println("推理框架:     ${params.ENGINE}")
                    println("PD分离模式:   ${params.PD}")
                    println("模型服务名称: ${params.MODEL}")
                    println("BASE_URL:     ${params.BASE_URL}")
                println("思考模式:     ${params.THINKING_MODE}")
                println("ReasoningEffort: ${params.REASONING_EFFORT ?: '(空)'}")
                println("参考工作流模型(AGDC2-74): ${params.REF_MODEL_NAME ?: '(空)'}")
                println("直链过期慢用例(AGDC2-74): ${params.AGDC2_74_LINK_EXPIRY}")
                println("DFKV L3集成(A07): ${params.XYGF204_DFKV_L3_INTEGRATION}")
                println("AGDC2-99可控图片服务: ${params.JYWL99_MEDIA_BASE_URL ?: '(未配置，可控场景SKIP)'}")
                    println("采样参数:     ${params.SAMPLING_PARAMS ?: '(空, 不覆盖)'}")
                    def markerDisplay = markerDisplayText()
                    println("测试标记:     ${markerDisplay}")
                    println("指定用例:     ${params.SPECIFIC_TEST}")
                    println("模型描述:     ${params.DESCRIPTION}")
                    println("邮件接收者:   ${params.RECIPIENTS}")
                    println("工作目录:     ${params.WORK_DIR}")
                    println("构建编号:     #${BUILD_NUMBER}")
                    println("========================================")
                }
            }
        }

        stage('环境检查') {
            steps {
                sshagent(credentials: ["${SSH_CREDENTIALS}"]) {
                    sh """
ssh -o StrictHostKeyChecking=no ${REMOTE_USER}@${REMOTE_HOST} << 'ENDSSH'
set -e
cd ${params.WORK_DIR}
echo "工作目录: \$(pwd)"
ls -la

# 恢复工作区并拉取最新代码
echo "=== 同步代码 ==="
export https_proxy=http://10.201.136.68:1080
export http_proxy=http://10.201.136.68:1080
git restore .
git pull
unset https_proxy
unset http_proxy

#echo "=== 设置权限 ==="
#chmod -R 755 ./*
if [ ! -d "${params.WORK_DIR}/.venv" ]; then
    echo "创建虚拟环境..."
    cd ${params.WORK_DIR}
    uv venv
fi
cd ${params.WORK_DIR}
source .venv/bin/activate
uv pip install -r requirements.txt
ENDSSH"""
                }
            }
        }

        stage('运行测试') {
            steps {
                script {
                    def apiKey = params.API_KEY ? params.API_KEY.toString().trim() : ''
                    def thinkingFlag = params.THINKING_MODE ? '--thinking-mode' : '--no-thinking-mode'
                    def reasoningEffortFlag = params.REASONING_EFFORT ? "--reasoning-effort ${params.REASONING_EFFORT}" : ''
                    def samplingParamsValue = params.SAMPLING_PARAMS ? params.SAMPLING_PARAMS.toString().trim() : ''
                    def samplingParamsFlag = samplingParamsValue ? "--sampling-params '${samplingParamsValue}'" : ''
                    def refModelFlag = params.REF_MODEL_NAME ? "--ref-model-name '${params.REF_MODEL_NAME}'" : ''
                    def linkExpiryFlag = params.AGDC2_74_LINK_EXPIRY ? '--link-expiry-test' : ''
                    def selectedMarkers = selectedMarkerList()
                    def ttlApiKey = params.TTL_API_KEY ? params.TTL_API_KEY.toString().trim() : ''
                    def ttlApiKey3 = params.TTL_API_KEY_3 ? params.TTL_API_KEY_3.toString().trim() : ''
                    def k31FilesSelected = selectedMarkers.contains('k31_files_upload') || params.SPECIFIC_TEST.contains('test_k31_files_upload.py')
                    def k31SecondaryApiKey = params.K31_FILES_SECONDARY_API_KEY ? params.K31_FILES_SECONDARY_API_KEY.toString().trim() : ''
                    def k31QuotaApiKey = params.K31_FILES_QUOTA_API_KEY ? params.K31_FILES_QUOTA_API_KEY.toString().trim() : ''
                    def k31ExpiredFileId = params.K31_FILES_EXPIRED_FILE_ID ? params.K31_FILES_EXPIRED_FILE_ID.toString().trim() : ''
                    def cacheTtlSelected = selectedMarkers.contains('cache_ttl') || selectedMarkers.contains('quick_ttl') || params.SPECIFIC_TEST.contains('test_cache_ttl.py')
                    def markerFlag = (params.MARKER_ALL || selectedMarkers.isEmpty()) ? "-m 'not lexin_agdc2_65'" : "-m '${selectedMarkers.join(' or ')}'"
                    sshagent(credentials: ["${SSH_CREDENTIALS}"]) {
                        catchError(buildResult: 'UNSTABLE', stageResult: 'FAILURE') {
                            sh """
ssh -o StrictHostKeyChecking=no ${REMOTE_USER}@${REMOTE_HOST} << 'ENDSSH'
set -e
cd ${params.WORK_DIR}
source .venv/bin/activate
mkdir -p ${BUILD_OUTPUT_DIR}

# 清理上一次可能残留的连通性检查失败标记
rm -f ${BUILD_OUTPUT_DIR}/.connectivity_check_failed

export CONNECTIVITY_FAILED_FLAG="${BUILD_OUTPUT_DIR}/.connectivity_check_failed"

if [ "${cacheTtlSelected}" = "true" ]; then
    # 仅缓存 TTL 租户隔离场景读取第二/第三把 Key；不打印、不写入报告
    export TTL_API_KEY='${ttlApiKey}'
    export TTL_API_KEY_3='${ttlApiKey3}'
fi

if [ "${params.XYGF204_DFKV_L3_INTEGRATION}" = "true" ]; then
    # 仅 AGDC2-204 A07 读取；默认不执行 flush_cache
    export XYGF204_DFKV_L3_INTEGRATION=1
fi

if [ -n "${params.JYWL99_MEDIA_BASE_URL}" ]; then
    # 仅 AGDC2-99 可控图片场景读取；不打印密钥或认证信息
    export JYWL_AGDC2_99_MEDIA_BASE_URL='${params.JYWL99_MEDIA_BASE_URL}'
fi

if [ -n "${params.SHUS224_FILE_URL}" ]; then
    # 仅 AGDC2-224 file_url 正向场景读取；不打印 URL 或认证信息
    export SHUS_AGDC2_224_FILE_URL='${params.SHUS224_FILE_URL}'
fi

if [ "${params.K31_FILES_RUN_LIMIT}" = "true" ]; then
    # 独立账号 Key 仅由执行节点环境注入；不打印、不写入报告
    export K31_FILES_RUN_LIMIT_TESTS=1
fi

if [ "${k31FilesSelected}" = "true" ] && [ -n "${k31SecondaryApiKey}" ]; then
    # 仅 K31 Files 套件使用第二账号 Key；不打印、不写入报告
    export K31_FILES_SECONDARY_API_KEY='${k31SecondaryApiKey}'
fi

if [ "${k31FilesSelected}" = "true" ] && [ -n "${k31QuotaApiKey}" ]; then
    # 配额/并发/长上传仅使用独立空账号 Key；不打印、不写入报告
    export K31_FILES_QUOTA_API_KEY='${k31QuotaApiKey}'
fi

if [ "${k31FilesSelected}" = "true" ] && [ "${params.K31_FILES_RUN_LONG_TESTS}" = "true" ]; then
    export K31_FILES_RUN_LONG_TESTS=1
fi

if [ "${k31FilesSelected}" = "true" ] && [ -n "${k31ExpiredFileId}" ]; then
    export K31_FILES_EXPIRED_FILE_ID='${k31ExpiredFileId}'
fi

if [ -n "${params.SPECIFIC_TEST}" ] && [ "${params.SPECIFIC_TEST}" != "none" ]; then
    pytest -v "${params.SPECIFIC_TEST}" \\
        --base-url "${params.BASE_URL}" \\
        --api-key "${apiKey}" \\
        --model-name "${params.MODEL}" \\
        --chip "${params.CHIP}" \\
        --engine "${params.ENGINE}" \\
        --pd-mode "${params.PD}" \\
        --tester "${params.TESTER}" \\
        --build-number "${BUILD_NUMBER}" \\
        --alluredir="${BUILD_OUTPUT_DIR}/allure-results" \\
        --summary-report-dir="${BUILD_OUTPUT_DIR}/allure-report" \\
        ${thinkingFlag} ${reasoningEffortFlag} ${samplingParamsFlag} ${refModelFlag} ${linkExpiryFlag}
else
    pytest -v ${markerFlag} \\
        --base-url "${params.BASE_URL}" \\
        --api-key "${apiKey}" \\
        --model-name "${params.MODEL}" \\
        --chip "${params.CHIP}" \\
        --engine "${params.ENGINE}" \\
        --pd-mode "${params.PD}" \\
        --tester "${params.TESTER}" \\
        --build-number "${BUILD_NUMBER}" \\
        --alluredir="${BUILD_OUTPUT_DIR}/allure-results" \\
        --summary-report-dir="${BUILD_OUTPUT_DIR}/allure-report" \\
        ${thinkingFlag} ${reasoningEffortFlag} ${samplingParamsFlag} ${refModelFlag} ${linkExpiryFlag}
fi
ENDSSH"""
                        }
                    }
                }
            }
        }

        stage('生成Allure报告') {
            steps {
                sshagent(credentials: ["${SSH_CREDENTIALS}"]) {
                    sh """
ssh -o StrictHostKeyChecking=no ${REMOTE_USER}@${REMOTE_HOST} << 'ENDSSH'
set -e
cd ${params.WORK_DIR}
# 生成 Allure HTML 报告
if [ -d "${BUILD_OUTPUT_DIR}/allure-results" ] && [ -n "\$(ls -A ${BUILD_OUTPUT_DIR}/allure-results 2>/dev/null)" ]; then
    if command -v allure >/dev/null 2>&1; then
        echo "生成 Allure HTML 报告..."
        allure generate "${BUILD_OUTPUT_DIR}/allure-results" -o "${BUILD_OUTPUT_DIR}/allure-html" --clean || echo "警告: allure generate 执行失败, 跳过远端 HTML 报告"
        echo "Allure HTML 报告已生成: ${BUILD_OUTPUT_DIR}/allure-html"
    else
        echo "远端未安装 allure CLI, 跳过 HTML 生成（Jenkins 侧 Allure 插件仍会生成报告）"
    fi
else
    echo "警告: allure-results 目录不存在或为空"
fi
ENDSSH"""
                }
            }
        }

        stage('拉取报告到Jenkins') {
            steps {
                catchError(buildResult: 'UNSTABLE', stageResult: 'FAILURE') {
                    sshagent(credentials: ["${SSH_CREDENTIALS}"]) {
                        sh """
mkdir -p reports/${BUILD_NUMBER}

# 拉取 Markdown 汇总报告与乐信 HTML 报告
ssh -o StrictHostKeyChecking=no ${REMOTE_USER}@${REMOTE_HOST} "find ${params.WORK_DIR}/${BUILD_OUTPUT_DIR}/allure-report -name '*.md' -exec cp {} ${params.WORK_DIR}/${BUILD_OUTPUT_DIR}/ \\; 2>/dev/null || true"
scp -o StrictHostKeyChecking=no \\
    ${REMOTE_USER}@${REMOTE_HOST}:${params.WORK_DIR}/${BUILD_OUTPUT_DIR}/*.md \\
    ./reports/${BUILD_NUMBER}/ 2>/dev/null || echo "未找到汇总报告"
ssh -o StrictHostKeyChecking=no ${REMOTE_USER}@${REMOTE_HOST} "find ${params.WORK_DIR}/${BUILD_OUTPUT_DIR}/allure-report -name '*.html' -exec cp {} ${params.WORK_DIR}/${BUILD_OUTPUT_DIR}/ \\; 2>/dev/null || true"
scp -o StrictHostKeyChecking=no \\
    ${REMOTE_USER}@${REMOTE_HOST}:${params.WORK_DIR}/${BUILD_OUTPUT_DIR}/*.html \\
    ./reports/${BUILD_NUMBER}/ 2>/dev/null || echo "未找到 HTML 报告"

# 拉取 allure-results（用于 Jenkins Allure 插件）
if ssh -o StrictHostKeyChecking=no ${REMOTE_USER}@${REMOTE_HOST} "[ -d ${params.WORK_DIR}/${BUILD_OUTPUT_DIR}/allure-results ]"; then
    ssh -o StrictHostKeyChecking=no ${REMOTE_USER}@${REMOTE_HOST} "cd ${params.WORK_DIR}/${BUILD_OUTPUT_DIR} && tar -czvf allure-results.tar.gz allure-results"
    scp -o StrictHostKeyChecking=no \\
        ${REMOTE_USER}@${REMOTE_HOST}:${params.WORK_DIR}/${BUILD_OUTPUT_DIR}/allure-results.tar.gz \\
        ./reports/${BUILD_NUMBER}/
    tar -xzf ./reports/${BUILD_NUMBER}/allure-results.tar.gz -C ./reports/${BUILD_NUMBER}/
fi

# 拉取 Allure HTML 报告
if ssh -o StrictHostKeyChecking=no ${REMOTE_USER}@${REMOTE_HOST} "[ -d ${params.WORK_DIR}/${BUILD_OUTPUT_DIR}/allure-html ]"; then
    ssh -o StrictHostKeyChecking=no ${REMOTE_USER}@${REMOTE_HOST} "cd ${params.WORK_DIR}/${BUILD_OUTPUT_DIR} && tar -czvf allure-html.tar.gz allure-html"
    scp -o StrictHostKeyChecking=no \\
        ${REMOTE_USER}@${REMOTE_HOST}:${params.WORK_DIR}/${BUILD_OUTPUT_DIR}/allure-html.tar.gz \\
        ./reports/${BUILD_NUMBER}/

    mkdir -p reports/${BUILD_NUMBER}/allure-html
    tar -xzf ./reports/${BUILD_NUMBER}/allure-html.tar.gz -C ./reports/${BUILD_NUMBER}/
fi
"""
                    }
                }
            }
        }

        stage('发送邮件') {
            steps {
                catchError(buildResult: 'UNSTABLE', stageResult: 'FAILURE') {
                    script {
                        // Markdown 转 HTML 辅助函数
                        def convertMarkdownTableToHtml = { String mdContent ->
                            def html = '<table>'
                            def lines = mdContent.trim().split('\n')
                            def isHeader = true
                            for (line in lines) {
                                line = line.trim()
                                if (!line || line == '|' || line.startsWith('|--')) continue
                                if (line.startsWith('|')) {
                                    line = line.replaceAll(/^\||\|$/, '')
                                    def cells = line.split('\\|').collect { it.trim() }
                                    if (isHeader) {
                                        html += '<thead><tr>'
                                        cells.each { html += "<th>${it}</th>" }
                                        html += '</tr></thead><tbody>'
                                        isHeader = false
                                    } else {
                                        html += '<tr>'
                                        cells.each { html += "<td>${it}</td>" }
                                        html += '</tr>'
                                    }
                                }
                            }
                            html += '</tbody></table>'
                            return html
                        }

                        // 处理模型名中的路径分隔符
                        def modelDisplayName = params.MODEL.contains('/') ? params.MODEL.split('/')[-1] : params.MODEL
                        def markerDisplay = markerDisplayText()

                        // 检查 API 连通性是否失败（通过 conftest.py 写入的标记文件）
                        def connectivityCheckFailed = false
                        def connectivityFailureReason = ""
                        try {
                            def flagFile = "${params.WORK_DIR}/${BUILD_OUTPUT_DIR}/.connectivity_check_failed"
                            def flagContent = sh(
                                script: "ssh -o StrictHostKeyChecking=no ${REMOTE_USER}@${REMOTE_HOST} \"cat ${flagFile} 2>/dev/null || true\"",
                                returnStdout: true
                            ).trim()
                            if (flagContent) {
                                connectivityCheckFailed = true
                                connectivityFailureReason = flagContent
                            } else {
                                echo "API 连通性检查通过（无失败标记文件）"
                            }
                        } catch (Exception e) {
                            echo "检查连通性标记文件失败: ${e.message}"
                        }

                        // 读取 Markdown 报告，提取统计信息
                        // 优先取通用报告 test_report_*.md（混合运行时 lexin 汇总
                        // 不得顶替通用报告正文）；纯 lexin 运行无通用报告，回落
                        // 首个 .md（即 lexin 汇总——章节结构与通用报告一致）
                        def reportFile = sh(script: "ls reports/${BUILD_NUMBER}/test_report_*.md 2>/dev/null | head -1", returnStdout: true).trim()
                        if (!reportFile) {
                            reportFile = sh(script: "ls reports/${BUILD_NUMBER}/*.md 2>/dev/null | head -1", returnStdout: true).trim()
                        }
                        def summaryHtml = ""
                        def categoryHtml = ""
                        def conclusionHtml = ""
                        def skipSummaryHtml = ""

                        if (reportFile && fileExists(reportFile)) {
                            def content = readFile(reportFile)

                            // 提取统计汇总 section
                            def summaryMatch = content =~ /(?s)## 统计汇总\n(.*?)(?=\n##|\Z)/
                            if (summaryMatch) {
                                def summaryMd = summaryMatch.group(1).trim()
                                summaryHtml = convertMarkdownTableToHtml(summaryMd)
                            }

                            // 提取分类统计 section
                            def categoryMatch = content =~ /(?s)## 分类统计\n(.*?)(?=\n##|\n---|\Z)/
                            if (categoryMatch) {
                                def categoryMd = categoryMatch.group(1).trim()
                                categoryHtml = convertMarkdownTableToHtml(categoryMd)
                            }

                            // 提取跳过用例说明 section
                            def skipMatch = content =~ /(?s)## 跳过用例说明\n(.*?)(?=\n##\s+\S|\Z)/
                            if (skipMatch) {
                                def skipMd = skipMatch.group(1).trim()
                                if (skipMd) {
                                    def skipConverted = skipMd
                                        .replaceAll(/\*\*(.+?)\*\*/, '<strong>$1</strong>')
                                        .replaceAll(/(?m)^  - (.+)$/, '<div style="padding-left:30px;color:#757575;font-size:13px;margin:2px 0;">$1</div>')
                                        .replaceAll(/(?m)^- (.+)$/, '<div style="margin:4px 0;">$1</div>')
                                        .replaceAll(/\n\n/, '<br/>')
                                        .replaceAll(/\n/, '')
                                    skipSummaryHtml = """<div style="background-color: #fff8e1; border-left: 4px solid #ff9800; padding: 12px 15px; margin-top: 15px; border-radius: 3px;">
    <h4 style="margin-top: 0; color: #e65100;">跳过用例说明</h4>
    ${skipConverted}
</div>"""
                                }
                            }

                            // 提取测试结论 section
                            def conclusionMatch = content =~ /(?s)## 测试结论\n(.*?)(?=\n##\s+\S|\Z)/
                            if (conclusionMatch) {
                                def conclusionMd = conclusionMatch.group(1).trim()
                                conclusionHtml = conclusionMd
                                    .replaceAll(/>\s*\*\*结论：/, '> <strong>结论：')
                                    .replaceAll(/\*\*/, '</strong>')
                                    .replaceAll(/###\s+(.+)/, '<h4>$1</h4>')
                                    .replaceAll(/(?m)^- ❌\s+(.+)$/, '<div style="color:#d32f2f;padding-left:15px;">❌ $1</div>')
                                    .replaceAll(/(?m)^- ⚠️?\s+(.+)$/, '<div style="color:#f57c00;padding-left:15px;">⚠️ $1</div>')
                                    .replaceAll(/^- ❌/, '<div style="color:#d32f2f;padding-left:15px;">❌ ')
                                    .replaceAll(/^- ⚠️?/, '<div style="color:#f57c00;padding-left:15px;">⚠️ ')
                                    .replaceAll(/(?m)^\*\*(.+?)\*\*[：:](.*)$/, '<strong>$1</strong>$2')
                                    .replaceAll(/\n\n/, '<br/><br/>')
                                    .replaceAll(/\n/, '<br/>')
                            }
                        }

                        // 构建连通性检查失败的提示 HTML（HTML 转义）
                        def connectivityFailureHtml = ""
                        if (connectivityCheckFailed) {
                            def escapedReason = connectivityFailureReason
                                .replace('&', '&amp;')
                                .replace('<', '&lt;')
                                .replace('>', '&gt;')
                                .replace('\n', '<br/>')
                            connectivityFailureHtml = """
    <div style="background-color: #ffebee; border-left: 4px solid #d32f2f; padding: 12px 15px; margin-top: 15px; border-radius: 3px;">
        <h3 style="color: #d32f2f; margin-top: 0; margin-bottom: 8px;">⚠️ 连通性检查未通过</h3>
        <p style="margin-top: 0; margin-bottom: 8px;">本次测试未能正常执行用例，原因是 API 连通性检查失败：</p>
        <pre style="background-color: #fff; padding: 10px; border-radius: 3px; overflow-x: auto; white-space: pre-wrap; margin: 0; font-family: Menlo, Consolas, monospace; font-size: 12px;">${escapedReason}</pre>
    </div>"""
                        }

                        // 检测本次是否生成 HTML 报告（乐信 L 套件）——有则
                        // 追加为邮件附件并调整措辞；纯 generic 运行无 HTML，
                        // 附件 pattern 与正文措辞均与原逻辑完全一致
                        def htmlAttach = ''
                        try {
                            def htmlCount = sh(script: "ls reports/${BUILD_NUMBER}/*.html 2>/dev/null | wc -l", returnStdout: true).trim()
                            if (htmlCount && htmlCount != '0') {
                                htmlAttach = ", reports/${BUILD_NUMBER}/*.html"
                                echo "检测到 HTML 报告 ${htmlCount} 个，将追加为邮件附件"
                            }
                        } catch (Exception e) {
                            echo "检测 HTML 报告失败: ${e.message}"
                        }
                        def attachText = htmlAttach ? 'Markdown / HTML' : 'Markdown'

                        def emailBody = """
<html>
<head>
    <style>
        body { font-family: Arial, sans-serif; margin: 0; padding: 20px; background-color: #f5f5f5; }
        .container { max-width: 900px; margin: 0 auto; background-color: #fff; border-radius: 5px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }
        .header { background-color: ${currentBuild.currentResult == 'SUCCESS' ? '#4CAF50' : '#f44336'}; color: white; padding: 20px; border-radius: 5px 5px 0 0; }
        .content { padding: 20px; }
        table { border-collapse: collapse; width: 100%; margin-top: 15px; }
        th, td { border: 1px solid #ddd; padding: 10px; text-align: left; }
        th { background-color: #f2f2f2; }
        .summary-table th { background-color: #e3f2fd; }
        .category-table th { background-color: #fff3e0; }
        .conclusion { background-color: #f5f5f5; border-left: 4px solid #ff9800; padding: 12px 15px; margin-top: 10px; border-radius: 3px; }
        .conclusion h4 { margin: 8px 0 4px 0; color: #333; }
        .footer { margin-top: 20px; padding: 15px; background-color: #f9f9f9; border-radius: 0 0 5px 5px; color: #666; font-size: 12px; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h2 style="margin: 0;">模型推理功能测试报告 - 构建 #${BUILD_NUMBER}</h2>
        </div>
        <div class="content">
            <h3>测试概要</h3>
            <table>
                <tr><th>项目</th><td>值</td></tr>
                <tr><th>构建编号</th><td>#${BUILD_NUMBER}</td></tr>
                <tr><th>模型服务描述</th><td>${params.DESCRIPTION}</td></tr>
                <tr><th>测试人员</th><td>${params.TESTER}</td></tr>
                <tr><th>芯片平台</th><td>${params.CHIP}</td></tr>
                <tr><th>推理框架</th><td>${params.ENGINE}</td></tr>
                <tr><th>模型名称</th><td>${modelDisplayName}</td></tr>
                <tr><th>API 地址</th><td>${params.BASE_URL}</td></tr>
                <tr><th>PD模式</th><td>${params.PD}</td></tr>
                <tr><th>测试标记</th><td>${markerDisplay}</td></tr>
                <tr><th>指定用例</th><td>${params.SPECIFIC_TEST}</td></tr>
                <tr><th>思考模式</th><td>${params.THINKING_MODE}</td></tr>
                <tr><th>ReasoningEffort</th><td>${params.REASONING_EFFORT ?: '(空)'}</td></tr>
                <tr><th>SamplingParams</th><td>${params.SAMPLING_PARAMS ?: '(空, 不覆盖)'}</td></tr>
                <tr><th>执行时间</th><td>${currentBuild.durationString}</td></tr>
                <tr><th>构建状态</th><td>${currentBuild.currentResult}</td></tr>
            </table>
            ${connectivityFailureHtml}

            ${summaryHtml ? "<h3>统计汇总</h3>" + summaryHtml : ""}
            ${categoryHtml ? "<h3>分类统计</h3>" + categoryHtml : ""}
            ${skipSummaryHtml ?: ""}
            ${conclusionHtml ? "<h3>测试结论</h3><div class=\"conclusion\">" + conclusionHtml + "</div>" : ""}

            <p style="margin-top: 20px;">详细测试报告请查看附件中的 ${attachText} 文件。</p>
            <p>Jenkins 构建地址: <a href="${env.BUILD_URL}">${env.BUILD_URL}</a></p>
        </div>
        <div class="footer">
            此邮件由 Jenkins 自动发送，请勿回复。
        </div>
    </div>
</body>
</html>"""

                        emailext(
                            subject: "[模型推理 - 功能测试报告] ${params.CHIP} - ${modelDisplayName} - 构建 #${BUILD_NUMBER} - ${currentBuild.currentResult}",
                            body: emailBody,
                            to: "${params.RECIPIENTS}",
                            attachmentsPattern: "reports/${BUILD_NUMBER}/*.md${htmlAttach}",
                            mimeType: 'text/html'
                        )
                    }
                }
            }
        }

        stage('清理旧构建') {
            steps {
                sshagent(credentials: ["${SSH_CREDENTIALS}"]) {
                    sh """
ssh -o StrictHostKeyChecking=no ${REMOTE_USER}@${REMOTE_HOST} << 'ENDSSH'
cd ${params.WORK_DIR}/builds/${params.TESTER} 2>/dev/null || exit 0
ls -t | tail -n +21 | xargs -r rm -rf
ENDSSH"""
                }
            }
        }
    }

    post {
        always {
            script {
                archiveArtifacts artifacts: "reports/${env.BUILD_NUMBER}/**", allowEmptyArchive: true, fingerprint: true
                try {
                    allure includeProperties: false,
                           jdk: '',
                           results: [[path: "reports/${env.BUILD_NUMBER}/allure-results"]]
                } catch (Exception e) {
                    echo "Allure 报告生成失败: ${e.message}"
                }
            }
        }
        cleanup {
            cleanWs()
        }
    }
}