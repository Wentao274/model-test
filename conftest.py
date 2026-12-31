"""
pytest全局配置和共享fixture
"""

import os
import sys
import json
from datetime import datetime
from pathlib import Path
import pytest
import requests
import yaml
from typing import Dict, Any, List, Optional, Tuple

from base.api_client import ModelAPIClient, split_base_url
from base.logger import TestLogger
from base.test_definitions import TEST_CATEGORIES
from base.report_generator import TestReportGenerator
from base.allure_reporter import (
    get_test_category_info,
    generate_allure_summary_report,
    clean_allure_results,
)

import allure
from allure_commons.types import AttachmentType


# 测试结果收集器
_test_results = {}
_failure_reasons = {}
_test_warnings = {}


def sanitize_model_name(name: str) -> str:
    """处理模型名中的路径分隔符，取最后一段作为模型名"""
    if not name:
        return name
    return name.rsplit("/", 1)[-1]


def load_config() -> Dict[str, Any]:
    """加载配置文件"""
    config_path = os.path.join(os.path.dirname(__file__), "config.yaml")
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    return expand_env_vars(config)


def expand_env_vars(config: Any) -> Any:
    """递归处理配置文件中的环境变量"""
    if isinstance(config, dict):
        return {k: expand_env_vars(v) for k, v in config.items()}
    elif isinstance(config, list):
        return [expand_env_vars(item) for item in config]
    elif isinstance(config, str) and config.startswith("${") and config.endswith("}"):
        env_var = config[2:-1]
        return os.getenv(env_var, "")
    return config


# 参数行为类测试用例豁免名单（a-h 套件）：
# 这些用例显式指定 temperature/top_p/seed——或其测试点即采样参数行为，
# 全局采样参数覆盖对其不生效，始终按用例自身参数执行。
# 默认规则（用户口径）：未明确指定加入豁免的 a-h 用例一律不豁免——全局采样覆盖生效。
RAW_SAMPLING_PARAM_TESTS = {
    "test_temperature_control",      # A6: temperature 控制（temp=0/1.0 对比断言）
    "test_top_p_top_k_sampling",     # A7: top_p/top_k 采样（参数化显式传参）
    "test_seed_reproducibility",    # A10: seed 可复现性（seed=42 一致性断言）
    "test_invalid_parameters",       # E3: 非法参数校验（temperature=-1/5.0）
    "test_generation_consistency",  # G2: temperature=0 生成一致性断言
}

# test_k 套件整体不参与全局采样覆盖（用户口径）：所有 K 用例保持原始
# 测试参数——工单/原始请求含采样参数的原样保留（K1 temperature=0.1、
# K2 temperature=1+top_p=0.95、K5-K9 思考档契约温度、K10/K11/K12 脚本
# temperature=0、K24 temperature=0.0），其余未含参数的用例一律不注入
# （无全局注入口）。新增 K 用例自动适用本规则，无需登记。
# 河南乐信 L 套件（test_lexin_agdc2_65.py）同样整模块豁免（用户口径
# 2026-11-13）：run-432「测试结果报文详情」全量导出的请求体原样发送
# （官方基准复现），不注入采样参数；新增 L 用例自动适用。
# 浙江讯盟 Z 套件（test_zjxm_agdc2_61.py）同样整模块豁免（用户口径
# 2026-11-16）：九章功能对比报告 20261110「实际传参」原始报文原样
# 发送（官方行为复现），不注入采样参数；新增 Z 用例自动适用。
# 深空数能 sksn 套件（test_sksn_agdc2_57.py）同样整模块豁免（用户口径
# 2026-11-17）：能力确认请求（含缓存/TTL 参数）原样发送，不注入采样
# 参数；新增 sksn 用例自动适用。AGDC2-171 同样整模块豁免：非法 prediction
# 与已知字段校验必须保留原始请求，不允许全局采样参数改变触发条件。
# 厦门嘉恒 AGDC2-174 同样整模块豁免：参数校验及缓存内容块请求原样发送。
# 武汉阿尔法 AGDC2-175 同样整模块豁免：协议校验、动态工具与媒体请求原样发送。
# 唯元 AGDC2-169 同样整模块豁免：top_p、非法 thinking 与媒体 URL 原样发送。
# 词元宝 AGDC2-165 同样整模块豁免：非法参数、媒体、缓存及流式请求原样发送。
# 梵数智算 AGDC2-160 与星冕聚元 AGDC2-161 合并套件同样整模块豁免：原始请求不注入采样参数。
# 杭州耘擎智联 yqzl 套件（test_yqzl_agdc2_75.py）同样整模块豁免（用户
# 口径 2026-11-23）：九章 kimi-k3 测试报告「实际请求参数」原样重放，
# 不注入采样参数；报告用例变更自动适用。
# API易 aiyi 套件（test_aiyi_agdc2_74.py）同样整模块豁免（用户口径
# 2026-11-25）：minimax-h3 视频生成接口（multipart 异步任务）无采样
# 参数概念，不注入 temperature/top_p/seed；新增 aiyi 用例自动适用。
# 杭州灵通云 AGDC2-158 三场景同样整模块豁免：原始请求的 temperature/top_p/seed
# 等采样参数保持原样，不覆盖、不注入。
# 永沐科技 AGDC2-156 同样整模块豁免：Messages tools 与 cache 命中率
# 原始请求不覆盖、不注入采样参数。
# 云岭科技 AGDC2-155 同样整模块豁免：20 用例原始请求不覆盖、不注入采样参数。
RAW_SAMPLING_EXEMPT_FILES = {"test_k_customer_issue.py", "test_lexin_agdc2_65.py", "test_zjxm_agdc2_61.py", "test_sksn_agdc2_57.py", "test_jscm_agdc2_59.py", "test_sksn_agdc2_171.py", "test_sksn_agdc2_112.py", "test_xmjh_agdc2_174.py", "test_whaf_agdc2_175.py", "test_weiy_agdc2_169.py", "test_weiy_agdc2_187.py", "test_lty_agdc2_177.py", "test_cyb_agdc2_165.py", "test_fszs_agdc2_160_xmjy_agdc2_161.py", "test_yqzl_agdc2_75.py", "test_aiyi_agdc2_74.py", "test_lxy_agdc2_158.py", "test_ymkj_agdc2_156.py", "test_ylkj_agdc2_155.py", "test_longh_agdc2_188.py", "test_chxi_agdc2_196.py", "test_zjxm_agdc2_183.py", "test_zjxm_agdc2_185.py", "test_altx_agdc2_186.py", "test_xygf_agdc2_184.py", "test_xygf_agdc2_204.py", "test_pioy_agdc2_209.py", "test_cyts_agdc2_178.py", "test_hxct_agdc2_182.py", "test_weiy_agdc2_216.py", "test_jtzs_agdc2_198.py", "test_huos_agdc2_218.py", "test_zgyf_agdc2_199.py", "test_zxwl_agdc2_205.py", "test_sksn_agdc2_211.py", "test_jywl_agdc2_220.py", "test_jywl_agdc2_207.py", "test_jywl_agdc2_99.py", "test_gjkj_agdc2_93.py", "test_baiz_agdc2_145.py", "test_zykj_agdc2_225.py", "agdc_shus_agdc2_224.py", "test_qinga_agdc2_229.py", "test_pioy_agdc2_230.py", "test_k31_files_upload.py"}


def _parse_sampling_params(raw: str) -> Optional[Dict[str, Any]]:
    """解析 --sampling-params JSON 配置（全局采样参数覆盖）

    三态语义（未给值 = 不覆盖该参数，请求不携带）：
    - 整个参数留空 → 返回 None（不启用任何全局覆盖）
    - 字段省略、为 null 或空串 → 该字段不覆盖（不注入）

    Returns:
        {"temperature": Optional[float], "top_p": Optional[float],
         "seed": Optional[str]}，None 表示未启用
    """
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise pytest.UsageError(f"--sampling-params 不是合法 JSON: {e}")
    if not isinstance(data, dict):
        raise pytest.UsageError(
            '--sampling-params 必须是 JSON 对象，'
            '如 {"temperature": 1.0, "top_p": 0.95, "seed": ""}'
        )

    def _num(key: str) -> Optional[float]:
        value = data.get(key)
        if value is None or value == "":
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            raise pytest.UsageError(
                f"--sampling-params 中 {key} 不是数值: {value!r}"
            )

    seed = data.get("seed")
    if seed is not None:
        seed = str(seed).strip() or None
    return {
        "temperature": _num("temperature"),
        "top_p": _num("top_p"),
        "seed": seed,
    }


def _resolve_global_sampling_params(request) -> Tuple[Optional[float], Optional[float], Optional[str]]:
    """解析当前用例适用的全局采样参数 (temperature, top_p, seed)

    豁免名单内的用例与 test_k 套件用例（整套件保持原始测试参数——
    不参与全局采样覆盖）返回 (None, None, None)，按用例自身参数执行。
    --sampling-params 与旧 --seed 同时给出时，--sampling-params 优先。
    """
    if request.node.name.split("[")[0] in RAW_SAMPLING_PARAM_TESTS:
        return None, None, None
    # test_k 套件整体豁免：保持原始测试参数，不注入全局采样值
    fspath = getattr(request.node, "fspath", None)
    if fspath is not None and os.path.basename(str(fspath)) in RAW_SAMPLING_EXEMPT_FILES:
        return None, None, None
    sampling = _parse_sampling_params(
        request.config.getoption("--sampling-params", default=None)
    )
    if sampling is not None:
        return sampling["temperature"], sampling["top_p"], sampling["seed"]
    # 兼容旧 --seed 参数（仅在未提供 --sampling-params 时生效）
    cmd_seed = request.config.getoption("--seed", default=None)
    cmd_seed = cmd_seed.strip() if cmd_seed else None
    return None, None, cmd_seed


@pytest.fixture(scope="session")
def config() -> Dict[str, Any]:
    """全局配置fixture"""
    return load_config()


@pytest.fixture(scope="session")
def enabled_models(config: Dict[str, Any]) -> List[str]:
    """获取所有启用的模型列表"""
    models = config.get("models", {})
    return [name for name, cfg in models.items() if cfg.get("enabled", True)]


@pytest.fixture(scope="session")
def default_model(config: Dict[str, Any]) -> str:
    """默认测试模型"""
    return config.get("default_model", "qwen35")


@pytest.fixture(scope="session", autouse=True)
def cleanup_loggers():
    """测试会话开始时清理旧的日志记录器"""
    from base.logger import TestLogger

    TestLogger._loggers.clear()
    yield
    TestLogger._loggers.clear()


@pytest.fixture(scope="function")
def record_warning(request):
    """记录测试警告信息，用于在报告中展示"""

    def _record(warning_msg: str):
        test_func = request.node.name.split("[")[0]
        test_func_base = (
            test_func.replace("test_", "")
            if test_func.startswith("test_")
            else test_func
        )
        for marker, category in TEST_CATEGORIES.items():
            for test_info in category["tests"]:
                if len(test_info) >= 4:
                    test_idx, test_name, test_desc, test_func_name = test_info[:4]
                else:
                    test_idx, test_name, test_desc = test_info
                    test_func_name = test_name.replace("-", "_").replace(" ", "_")
                if test_func_base == test_func_name:
                    key = f"{marker}_{test_idx}"
                    if key not in _test_warnings:
                        _test_warnings[key] = []
                    _test_warnings[key].append(warning_msg)
                    break

    return _record


@pytest.fixture(scope="function")
def api_client(
    config: Dict[str, Any], enabled_models: List[str], request
) -> ModelAPIClient:
    """
    为每个测试创建API客户端

    优先级：
    1. 命令行参数 (--chip, --base-url, --model-name, --api-key, --thinking-mode)
    2. 环境变量 (BASE_URL, API_KEY, MODEL_NAME, CHIP, THINKING_MODE)
    3. config.yaml 中的配置

    全局采样参数覆盖 (--sampling-params)：非豁免用例注入全局
    temperature/top_p/seed；豁免用例（RAW_SAMPLING_PARAM_TESTS）
    与 test_k 套件用例（整套件保持原始测试参数）不注入。
    """
    # 检查命令行参数
    cmd_chip = request.config.getoption("--chip", default=None)
    cmd_base_url = request.config.getoption("--base-url", default=None)
    cmd_api_key = request.config.getoption("--api-key", default=None)
    cmd_model_name = request.config.getoption("--model-name", default=None)
    cmd_thinking_mode = request.config.getoption("--thinking-mode", default=None)
    cmd_model_key = request.config.getoption("--model", default=None)
    # 全局 reasoning_effort（空字符串归一为 None，表示不传该参数）
    cmd_reasoning_effort = request.config.getoption("--reasoning-effort", default=None)
    cmd_reasoning_effort = cmd_reasoning_effort.strip() if cmd_reasoning_effort else None
    # 全局采样参数（temperature/top_p/seed，--sampling-params JSON 解析），
    # 豁免名单与 test_k 套件用例不注入
    global_temperature, global_top_p, global_seed = (
        _resolve_global_sampling_params(request)
    )

    # 如果有命令行参数，使用命令行参数
    if cmd_base_url:
        chip_name = (cmd_chip or "cli").lower()
        api_key = cmd_api_key if cmd_api_key is not None else "cli-api-key"
        model_name = (
            cmd_model_name or cmd_model_key or config.get("default_model", "qwen35")
        )
        model_name = sanitize_model_name(model_name)

        # thinking_mode 优先级：命令行 > 环境变量 > config.yaml（默认启用）
        cmd_no_thinking = request.config.getoption("--no-thinking-mode", default=None)

        thinking_mode = cmd_thinking_mode
        if cmd_no_thinking:
            thinking_mode = False
        elif thinking_mode is None:
            thinking_mode = os.environ.get("THINKING_MODE", "").lower() == "true"
        elif thinking_mode is None:
            model_cfg = config.get("models", {}).get(
                cmd_model_key or cmd_model_name, {}
            )
            thinking_mode = model_cfg.get("thinking_mode", True)

        model_config = {
            "name": model_name,
            "api_key": api_key,
            "thinking_mode": bool(thinking_mode),
            "thinking_key": "enable_thinking",
        }

        return ModelAPIClient(
            api_key=api_key,
            base_url=cmd_base_url,
            model_name=model_name,
            timeout=config["global"]["timeout"],
            config=model_config,
            reasoning_effort=cmd_reasoning_effort,
            temperature=global_temperature,
            top_p=global_top_p,
            seed=global_seed,
            retry_times=config["global"].get("retry_times", 3),
        )

    # 检查环境变量
    env_base_url = os.environ.get("BASE_URL")
    env_api_key = os.environ.get("API_KEY")
    env_model_name = os.environ.get("MODEL_NAME")
    env_chip = os.environ.get("CHIP")
    env_thinking_mode = os.environ.get("THINKING_MODE", "").lower() == "true"

    # 使用环境变量
    if env_base_url:
        chip_name = (env_chip or "env").lower()
        api_key = env_api_key if env_api_key is not None else "env-api-key"
        model_name = env_model_name or config.get("default_model", "qwen35")
        model_name = sanitize_model_name(model_name)

        # thinking_mode 优先级：环境变量 > config.yaml
        thinking_mode = env_thinking_mode
        if thinking_mode is None:
            model_cfg = config.get("models", {}).get(model_name, {})
            thinking_mode = model_cfg.get("thinking_mode", True)

        model_config = {
            "name": model_name,
            "api_key": api_key,
            "thinking_mode": bool(thinking_mode),
            "thinking_key": "enable_thinking",
        }

        return ModelAPIClient(
            api_key=api_key,
            base_url=env_base_url,
            model_name=model_name,
            timeout=config["global"]["timeout"],
            config=model_config,
            reasoning_effort=cmd_reasoning_effort,
            temperature=global_temperature,
            top_p=global_top_p,
            seed=global_seed,
            retry_times=config["global"].get("retry_times", 3),
        )

    # 回退到 config.yaml 配置
    chip_name = None
    chip_config = None
    for name, cfg in config.get("chips", {}).items():
        if isinstance(cfg, dict) and cfg.get("enabled", False):
            chip_name = name.lower()
            chip_config = cfg
            break
        elif cfg is True:
            chip_name = name.lower()
            chip_config = {"base_url": ""}
            break

    if not chip_name or not chip_config:
        raise ValueError("No enabled chip found in config")

    if enabled_models:
        model_name = enabled_models[0]
    else:
        model_name = config.get("default_model", "qwen35")
    model_name = sanitize_model_name(model_name)

    model_config = config["models"][model_name]
    if model_config.get("thinking_mode") is None:
        model_config["thinking_mode"] = True
    return ModelAPIClient(
        api_key=model_config["api_key"],
        base_url=chip_config["base_url"],
        model_name=model_config["name"],
        timeout=config["global"]["timeout"],
        config=model_config,
        reasoning_effort=cmd_reasoning_effort,
        temperature=global_temperature,
        top_p=global_top_p,
        seed=global_seed,
        retry_times=config["global"].get("retry_times", 3),
    )


@pytest.fixture(scope="function")
def api_client_for_model(config: Dict[str, Any], request) -> ModelAPIClient:
    """
    根据命令行参数或marker指定模型返回API客户端

    Usage:
        # 指定模型运行测试
        pytest --model=qwen35

        # 或在测试函数中标记
        @pytest.mark.model("qwen35")
        def test_something():
            ...
    """
    # 获取激活的芯片平台
    chip_name = None
    chip_config = None
    for name, cfg in config.get("chips", {}).items():
        if isinstance(cfg, dict) and cfg.get("enabled", False):
            chip_name = name
            chip_config = cfg
            break
        elif cfg is True:  # 兼容旧格式
            chip_name = name
            chip_config = {"base_url": ""}
            break

    if not chip_name or not chip_config:
        raise ValueError("No enabled chip found in config")

    # 优先从命令行参数获取模型
    model_name = request.config.getoption("--model", default=None)
    if not model_name:
        # 使用默认模型
        model_name = config.get("default_model", "qwen35")

    model_config = config["models"].get(model_name)
    if not model_config:
        pytest.skip(f"Model '{model_name}' not found in config")

    cmd_reasoning_effort = request.config.getoption("--reasoning-effort", default=None)
    cmd_reasoning_effort = cmd_reasoning_effort.strip() if cmd_reasoning_effort else None
    # 全局采样参数（temperature/top_p/seed），豁免名单与 test_k 套件
    # 用例不注入
    global_temperature, global_top_p, global_seed = (
        _resolve_global_sampling_params(request)
    )

    return ModelAPIClient(
        api_key=model_config["api_key"],
        base_url=chip_config["base_url"],
        model_name=model_config["name"],
        timeout=config["global"]["timeout"],
        config=model_config,
        reasoning_effort=cmd_reasoning_effort,
        temperature=global_temperature,
        top_p=global_top_p,
        seed=global_seed,
        retry_times=config["global"].get("retry_times", 3),
    )


_last_test_name = {}


@pytest.fixture(scope="function")
def test_logger(request, config):
    """
    为每个测试类创建独立的日志器

    Usage:
        def test_something(self, test_logger):
            test_logger.info("测试开始")
            response = api_client.chat(...)
            TestLogger.log_response(test_logger, response)
    """
    test_class = request.node.cls
    if test_class:
        logger_name = test_class.__name__
    else:
        logger_name = request.node.module.__name__.split(".")[-1]

    # 获取当前使用的模型名称（优先级：命令行 > 环境变量 > config.yaml）
    cmd_model = request.config.getoption(
        "--model-name", default=None
    ) or request.config.getoption("--model", default=None)
    env_model = os.environ.get("MODEL_NAME")

    if cmd_model:
        model_name = cmd_model
    elif env_model:
        model_name = env_model
    else:
        model_name = None
        try:
            enabled_models = config.get("models", {})
            for name, model_cfg in enabled_models.items():
                if model_cfg.get("enabled", False):
                    model_name = name
                    break
            if not model_name:
                model_name = config.get("default_model")
        except:
            pass

    if model_name:
        model_name = sanitize_model_name(model_name)

    # 获取当前使用的芯片平台名称（优先级：命令行 > 环境变量 > config.yaml）
    cmd_chip = request.config.getoption("--chip", default=None)
    env_chip = os.environ.get("CHIP")

    if cmd_chip:
        chip_name = cmd_chip
    elif env_chip:
        chip_name = env_chip
    else:
        chip_name = None
        try:
            chips = config.get("chips", {})
            for name, chip_cfg in chips.items():
                if isinstance(chip_cfg, dict) and chip_cfg.get("enabled", False):
                    chip_name = name
                    break
                elif chip_cfg is True:
                    chip_name = name
                    break
        except:
            pass

    logger = TestLogger.get_logger(
        logger_name, model_name=model_name, chip_name=chip_name
    )

    test_name = request.node.name

    if logger_name not in _last_test_name:
        _last_test_name[logger_name] = test_name
    elif _last_test_name[logger_name] != test_name:
        logger.info("\n" + "=" * 50)
        _last_test_name[logger_name] = test_name

    logger.info(f"\n>>> 测试: {test_name}")

    # 清空日志缓冲区，确保每个测试独立
    TestLogger.clear_allure_log(logger_name)

    yield logger

    # 测试结束后将日志刷新到 Allure
    TestLogger.flush_to_allure(logger_name, f"测试日志: {test_name}")


def pytest_addoption(parser):
    """添加命令行选项"""
    parser.addoption(
        "--model",
        action="store",
        default=None,
        help="Specify model to test (qwen35, kimi_k25, glm5, minimax21, minimax25)",
    )
    parser.addoption(
        "--all-models",
        action="store_true",
        default=False,
        help="Run tests on all enabled models",
    )
    parser.addoption(
        "--chip",
        action="store",
        default=None,
        help="Chip platform name (e.g., nvidia-h100, hygon-bw1000, metax-c550, kunlun-p800)",
    )
    parser.addoption(
        "--base-url",
        action="store",
        default=None,
        help="API base URL, optional version suffix (e.g., http://127.0.0.1:8080/v1, "
        "Zhipu official: https://open.bigmodel.cn/api/paas/v4)",
    )
    parser.addoption(
        "--api-key",
        action="store",
        default=None,
        help="API key for authentication",
    )
    parser.addoption(
        "--model-name",
        action="store",
        default=None,
        help="Model name in the API (e.g., qwen35, glm5, minimax-m2.5)",
    )
    parser.addoption(
        "--thinking-mode",
        action="store_true",
        default=None,
        help="Enable thinking mode (if not specified, use config.yaml setting)",
    )
    parser.addoption(
        "--no-thinking-mode",
        action="store_true",
        default=None,
        help="Disable thinking mode",
    )
    parser.addoption(
        "--reasoning-effort",
        action="store",
        default=None,
        help="Global reasoning_effort param (low/high/max); empty means not sent",
    )
    parser.addoption(
        "--seed",
        action="store",
        default=None,
        help="Global seed param (integer string); deprecated, use --sampling-params instead; "
        "only effective when --sampling-params is not provided",
    )
    parser.addoption(
        "--sampling-params",
        action="store",
        default=None,
        help=(
            'Global sampling params as JSON, e.g. '
            '{"temperature": 0.7, "top_p": 0.9, "seed": "42"}. '
            "Numeric field means global override; "
            "omitted/null/empty field means no override "
            "(param not sent unless a test explicitly sets it); "
            "empty value disables all overrides; "
            "exempt tests (RAW_SAMPLING_PARAM_TESTS) and the whole "
            "test_k suite (original ticket params) are never overridden"
        ),
    )
    parser.addoption(
        "--engine",
        action="store",
        default=None,
        help="Inference framework (e.g., vllm, sglang)",
    )
    parser.addoption(
        "--pd-mode",
        action="store",
        default=None,
        help="PD disaggregation mode (e.g., agg, disagg)",
    )
    parser.addoption(
        "--tester",
        action="store",
        default=None,
        help="Tester name",
    )
    parser.addoption(
        "--build-number",
        action="store",
        default=None,
        help="Jenkins build number (Jenkinsfile passes BUILD_NUMBER "
        "through for K28/K29 raw output routing; empty in manual runs)",
    )
    parser.addoption(
        "--summary-report-dir",
        action="store",
        default=None,
        help="Directory for summary report output (default: allure-report)",
    )
    parser.addoption(
        "--ref-model-name",
        action="store",
        default="",
        help="AGDC2-74 T9 参考图工作流（ref2va）模型名（Jenkins "
        "REF_MODEL_NAME 透传；本地缺省回退 env REF_MODEL_NAME，再缺省 "
        "minimax-h3-ref2va；显式 none/skip/- 表示跳过 T9 用例）",
    )
    parser.addoption(
        "--link-expiry-test",
        action="store_true",
        default=False,
        help="开启 AGDC2-74 T11 直链 15 分钟过期慢用例（Jenkins "
        "AGDC2_74_LINK_EXPIRY 透传；本地回退 env "
        "AIYI_LINK_EXPIRY_TEST=1/true/yes/on）",
    )


def _payload_contains_1h_ttl(value) -> bool:
    """递归识别请求 payload 中任意 ttl=1h（含嵌套 cache_control）。"""
    if isinstance(value, dict):
        return any(
            (str(key).lower() == "ttl" and str(item).lower() == "1h")
            or _payload_contains_1h_ttl(item)
            for key, item in value.items()
        )
    if isinstance(value, (list, tuple)):
        return any(_payload_contains_1h_ttl(item) for item in value)
    return False


def _cache_ttl_item_uses_1h(item) -> bool:
    """quick_ttl 排除所有 1h 及混合 1h 的 cache_ttl 节点。"""
    if "test_cache_ttl" not in item.nodeid:
        return False
    one_hour_scenarios = (
        "test_06_ttl_1h_hit_after_360s",
        "test_07_ttl_1h_hit_within_and_expired_after_renewal_3611s",
        "test_08_ttl_1h_hit_within_and_expired_after_3630s",
        "test_13_cache_tenant_independent_ttl_lifetimes",
        "test_20_cross_session_ttl_pool_isolated",
        "test_23_same_session_ttl_switch_isolated",
        "test_24_cross_session_reverse_ttl_pool_isolated",
    )
    if any(name in item.nodeid for name in one_hour_scenarios):
        return True
    callspec = getattr(item, "callspec", None)
    params = getattr(callspec, "params", {}) or {}
    case = params.get("case") or {}
    customer_case = params.get("customer_case") or {}
    replay_case = params.get("replay_case") or {}
    if customer_case:
        return _payload_contains_1h_ttl(customer_case.get("payload") or {})
    if replay_case:
        return str(replay_case.get("ttl") or "").lower() == "1h"
    return any(
        _payload_contains_1h_ttl((request or {}).get("payload") or {})
        for request in case.get("requests", [])
    )


def pytest_collection_modifyitems(config, items):
    """修改测试项，添加marker"""
    for item in items:
        # aiyi 分支必须先于 test_a_ 判定：test_a_ 是 test_aiyi_ 的子串，
        # 先判 test_a_ 会把 aiyi 用例错标为 a_basic（用户口径 2026-11-25）
        if "test_aiyi_" in item.nodeid:
            item.add_marker(pytest.mark.aiyi_agdc2_74)
        elif "test_a_" in item.nodeid:
            item.add_marker(pytest.mark.a_basic)
        elif "test_b_" in item.nodeid:
            item.add_marker(pytest.mark.b_advanced)
        elif "test_c_" in item.nodeid:
            item.add_marker(pytest.mark.c_multimodal)
        elif "test_d_" in item.nodeid:
            item.add_marker(pytest.mark.d_long_context)
        elif "test_e_" in item.nodeid:
            item.add_marker(pytest.mark.e_stability)
        elif "test_f_" in item.nodeid:
            item.add_marker(pytest.mark.f_api)
        elif "test_g_" in item.nodeid:
            item.add_marker(pytest.mark.g_quality_chat_completions)
        elif "test_h_" in item.nodeid:
            item.add_marker(pytest.mark.h_clear_thinking)
        elif "test_k_customer_" in item.nodeid:
            item.add_marker(pytest.mark.k_customer_issue)
        elif "test_k31_files_upload" in item.nodeid:
            item.add_marker(pytest.mark.k31_files_upload)
        elif "test_lexin_" in item.nodeid:
            item.add_marker(pytest.mark.lexin_agdc2_65)
        elif "test_zjxm_agdc2_183" in item.nodeid:
            item.add_marker(pytest.mark.zjxm_agdc2_183)
        elif "test_zjxm_" in item.nodeid:
            item.add_marker(pytest.mark.zjxm_agdc2_61)
        elif "test_sksn_agdc2_211" in item.nodeid:
            item.add_marker(pytest.mark.sksn_agdc2_211)
        elif "test_baiz_agdc2_145" in item.nodeid:
            item.add_marker(pytest.mark.baiz_agdc2_145)
        elif "test_jywl_agdc2_220" in item.nodeid:
            item.add_marker(pytest.mark.jywl_agdc2_220)
        elif "test_zykj_agdc2_225" in item.nodeid:
            item.add_marker(pytest.mark.zykj_agdc2_225)
        elif "test_qinga_agdc2_229" in item.nodeid:
            item.add_marker(pytest.mark.qinga_agdc2_229)
        elif "test_pioy_agdc2_230" in item.nodeid:
            item.add_marker(pytest.mark.pioy_agdc2_230)
        elif "agdc_shus_agdc2_224" in item.nodeid:
            item.add_marker(pytest.mark.shus_agdc2_224)
        elif "test_jywl_agdc2_207" in item.nodeid:
            item.add_marker(pytest.mark.jywl_agdc2_207)
        elif "test_jywl_agdc2_99" in item.nodeid:
            item.add_marker(pytest.mark.jywl_agdc2_99)
        elif "test_sksn_agdc2_112" in item.nodeid:
            item.add_marker(pytest.mark.sksn_agdc2_112)
        elif "test_sksn_agdc2_171" in item.nodeid:
            item.add_marker(pytest.mark.sksn_agdc2_171)
        elif "test_sksn_" in item.nodeid:
            item.add_marker(pytest.mark.sksn_agdc2_57)
        elif "test_jscm_agdc2_59" in item.nodeid:
            item.add_marker(pytest.mark.jscm_agdc2_59)
        elif "test_yqzl_" in item.nodeid:
            item.add_marker(pytest.mark.yqzl_agdc2_75)
        elif "test_shjb_k3_" in item.nodeid:
            item.add_marker(pytest.mark.shjb_k3_agdc2_87)
        elif "test_shjb_" in item.nodeid:
            item.add_marker(pytest.mark.shjb_k31_agdc2_87)
        elif "test_cyb_" in item.nodeid:
            item.add_marker(pytest.mark.cyb_agdc2_165)
        elif "test_fszs_agdc2_160_xmjy_agdc2_161" in item.nodeid:
            item.add_marker(pytest.mark.fszs_agdc2_160_xmjy_agdc2_161)
        elif "test_lty_agdc2_177" in item.nodeid:
            item.add_marker(pytest.mark.lty_agdc2_177)
        elif "test_lxy_agdc2_158" in item.nodeid:
            item.add_marker(pytest.mark.lxy_agdc2_158)
        elif "test_longh_agdc2_188" in item.nodeid:
            item.add_marker(pytest.mark.longh_agdc2_188)
        elif "test_chxi_agdc2_196" in item.nodeid:
            item.add_marker(pytest.mark.chxi_agdc2_196)
        elif "test_zjxm_agdc2_185" in item.nodeid:
            item.add_marker(pytest.mark.zjxm_agdc2_185)
        elif "test_altx_agdc2_186" in item.nodeid:
            item.add_marker(pytest.mark.altx_agdc2_186)
        elif "test_xygf_agdc2_204" in item.nodeid:
            item.add_marker(pytest.mark.xygf_agdc2_204)
        elif "test_xygf_agdc2_184" in item.nodeid:
            item.add_marker(pytest.mark.xygf_agdc2_184)
        elif "test_ymkj_agdc2_156" in item.nodeid:
            item.add_marker(pytest.mark.ymkj_agdc2_156)
        elif "test_ylkj_agdc2_155" in item.nodeid:
            item.add_marker(pytest.mark.ylkj_agdc2_155)
        elif "test_zxwl_agdc2_205" in item.nodeid:
            item.add_marker(pytest.mark.zxwl_agdc2_205)
        elif "test_zgyf_agdc2_199" in item.nodeid:
            item.add_marker(pytest.mark.zgyf_agdc2_199)
        elif "test_huos_agdc2_218" in item.nodeid:
            item.add_marker(pytest.mark.huos_agdc2_218)
        elif "test_jtzs_agdc2_198" in item.nodeid:
            item.add_marker(pytest.mark.jtzs_agdc2_198)
        elif "test_weiy_agdc2_216" in item.nodeid:
            item.add_marker(pytest.mark.weiy_agdc2_216)
        elif "test_hxct_agdc2_182" in item.nodeid:
            item.add_marker(pytest.mark.hxct_agdc2_182)
        elif "test_cyts_agdc2_178" in item.nodeid:
            item.add_marker(pytest.mark.cyts_agdc2_178)
        elif "test_cyts_agdc2_154" in item.nodeid:
            item.add_marker(pytest.mark.cyts_agdc2_154)
        elif "test_gjkj_agdc2_93" in item.nodeid:
            item.add_marker(pytest.mark.gjkj_agdc2_93)
        elif "test_gjkj_agdc2_151" in item.nodeid:
            item.add_marker(pytest.mark.gjkj_agdc2_151)
        elif "test_cyts_agdc2_98" in item.nodeid:
            item.add_marker(pytest.mark.cyts_agdc2_98)
        elif "test_cxkj_" in item.nodeid:
            item.add_marker(pytest.mark.cxkj_agdc2_101)
        elif "test_kimi_thinking_" in item.nodeid:
            item.add_marker(pytest.mark.kimi_thinking_agdc2_114)
        elif "test_sjtw_" in item.nodeid:
            item.add_marker(pytest.mark.sjtw_agdc2_97)
        elif "test_jywl_" in item.nodeid:
            item.add_marker(pytest.mark.jywl_agdc2_123)
        elif "test_whaf_" in item.nodeid:
            item.add_marker(pytest.mark.whaf_agdc2_175)
        elif "test_weiy_agdc2_187" in item.nodeid:
            item.add_marker(pytest.mark.weiy_agdc2_187)
        elif "test_weiy_agdc2_169" in item.nodeid:
            item.add_marker(pytest.mark.weiy_agdc2_169)
        elif "test_weiy_" in item.nodeid:
            item.add_marker(pytest.mark.weiy_agdc2_141)
        elif "test_panh_" in item.nodeid:
            item.add_marker(pytest.mark.panh_agdc2_143)
        elif "test_pioy_agdc2_209" in item.nodeid:
            item.add_marker(pytest.mark.pioy_agdc2_209)
        elif "test_pioy_" in item.nodeid:
            item.add_marker(pytest.mark.pioy_agdc2_148)
        elif "test_xmjh_" in item.nodeid:
            item.add_marker(pytest.mark.xmjh_agdc2_174)
        elif "test_xgyj_" in item.nodeid:
            item.add_marker(pytest.mark.xgyj_agdc2_140)
        elif "test_shsh_" in item.nodeid:
            item.add_marker(pytest.mark.shsh_agdc2_139)
        elif "test_cache_ttl" in item.nodeid:
            item.add_marker(pytest.mark.cache_ttl)
            callspec = getattr(item, "callspec", None)
            params = getattr(callspec, "params", {}) or {}
            case = params.get("case") or {}
            if str(case.get("id") or "").startswith("TTL-"):
                item.add_marker(pytest.mark.slow_ttl)
            if not _cache_ttl_item_uses_1h(item):
                item.add_marker(pytest.mark.quick_ttl)
        elif "test_video_understanding_" in item.nodeid:
            item.add_marker(pytest.mark.video_understanding_k31)

    # L 套件（test_lexin_agdc2_65）默认排除口径（用户指定 2026-11-13，
    # 与 Jenkinsfile MARKER_ALL 排除互为双保险）：无显式点名时不收集
    # L 用例——仅当 -m 表达式含 lexin_agdc2_65 或命令行显式指定该
    # 文件/节点时收集（Jenkins 勾选 MARKER_LEXIN_AGDC2_65、
    # SPECIFIC_TEST 点名、本地 -m lexin_agdc2_65/指定路径均属显式）。
    markexpr = getattr(config.option, "markexpr", "") or ""
    lexin_explicit = "lexin_agdc2_65" in markexpr or any(
        "test_lexin_agdc2_65" in str(a) for a in (config.args or [])
    )
    if not lexin_explicit:
        items[:] = [i for i in items if "test_lexin_agdc2_65" not in i.nodeid]

    # Z 套件（test_zjxm_agdc2_61）默认排除口径（用户指定 2026-11-16，
    # 同 L 套件双保险）：无显式点名时不收集 Z 用例——仅当 -m 表达式
    # 含 zjxm_agdc2_61 或命令行显式指定该文件/节点时收集（Jenkins
    # 勾选 MARKER_ZJXM_AGDC2_61、本地 -m zjxm_agdc2_61/指定路径均属
    # 显式；Z 用例不进 SPECIFIC_TEST，用户指定）。
    zjxm_explicit = "zjxm_agdc2_61" in markexpr or any(
        "test_zjxm_agdc2_61" in str(a) for a in (config.args or [])
    )
    if not zjxm_explicit:
        items[:] = [i for i in items if "test_zjxm_agdc2_61" not in i.nodeid]

    # sksn 套件（test_sksn_agdc2_57）默认排除口径（用户指定 2026-11-17，
    # 同 L/Z 套件双保险）：无显式点名时不收集 sksn 用例——仅当 -m 表达式
    # 含 sksn_agdc2_57 或命令行显式指定该文件/节点时收集（Jenkins 勾选
    # MARKER_SKSN_AGDC2_57、本地 -m sksn_agdc2_57/指定路径均属显式；
    # sksn 用例不进 SPECIFIC_TEST，用户指定）。
    sksn_explicit = "sksn_agdc2_57" in markexpr or any(
        "test_sksn_agdc2_57" in str(a) for a in (config.args or [])
    )
    if not sksn_explicit:
        items[:] = [i for i in items if "test_sksn_agdc2_57" not in i.nodeid]

    # 京视传媒 AGDC2-59 独立套件默认排除：仅显式 marker/文件/节点执行。
    jscm59_explicit = "jscm_agdc2_59" in markexpr or any(
        "test_jscm_agdc2_59" in str(a) for a in (config.args or [])
    )
    if not jscm59_explicit:
        items[:] = [i for i in items if "test_jscm_agdc2_59" not in i.nodeid]

    # AGDC2-171 独立套件默认排除：仅显式 marker/文件/节点执行；与
    # test_sksn_agdc2_57 分别识别，避免互相误标或误纳入 MARKER_ALL。
    sksn171_explicit = "sksn_agdc2_171" in markexpr or any(
        "test_sksn_agdc2_171" in str(a) for a in (config.args or [])
    )
    if not sksn171_explicit:
        items[:] = [i for i in items if "test_sksn_agdc2_171" not in i.nodeid]

    # 深空数能 AGDC2-211 独立套件默认排除：仅显式 marker/文件/节点执行。
    sksn211_explicit = "sksn_agdc2_211" in markexpr or any(
        "test_sksn_agdc2_211" in str(a) for a in (config.args or [])
    )
    if not sksn211_explicit:
        items[:] = [i for i in items if "test_sksn_agdc2_211" not in i.nodeid]

    # 白泽 AGDC2-145 视频生成独立套件默认排除：仅显式 marker/文件/节点执行。
    baiz145_explicit = "baiz_agdc2_145" in markexpr or any(
        "test_baiz_agdc2_145" in str(a) for a in (config.args or [])
    )
    if not baiz145_explicit:
        items[:] = [i for i in items if "test_baiz_agdc2_145" not in i.nodeid]

    # 界云网络 AGDC2-220 独立套件默认排除：仅显式 marker/文件/节点执行。
    jywl220_explicit = "jywl_agdc2_220" in markexpr or any(
        "test_jywl_agdc2_220" in str(a) for a in (config.args or [])
    )
    if not jywl220_explicit:
        items[:] = [i for i in items if "test_jywl_agdc2_220" not in i.nodeid]

    # 掌映科技 AGDC2-225 独立套件默认排除：仅显式 marker/文件/节点执行。
    zykj225_explicit = "zykj_agdc2_225" in markexpr or any(
        "test_zykj_agdc2_225" in str(a) for a in (config.args or [])
    )
    if not zykj225_explicit:
        items[:] = [i for i in items if "test_zykj_agdc2_225" not in i.nodeid]

    # 清昴 AGDC2-229 独立套件默认排除：仅显式 marker/文件/节点执行。
    qinga229_explicit = "qinga_agdc2_229" in markexpr or any(
        "test_qinga_agdc2_229" in str(a) for a in (config.args or [])
    )
    if not qinga229_explicit:
        items[:] = [i for i in items if "test_qinga_agdc2_229" not in i.nodeid]

    # 派欧云 AGDC2-230 独立套件默认排除：仅显式 marker/文件/节点执行。
    pioy230_explicit = "pioy_agdc2_230" in markexpr or any(
        "test_pioy_agdc2_230" in str(a) for a in (config.args or [])
    )
    if not pioy230_explicit:
        items[:] = [i for i in items if "test_pioy_agdc2_230" not in i.nodeid]

    # Kimi Files API 独立套件默认排除：仅显式 marker/文件/节点执行。
    k31_files_explicit = "k31_files_upload" in markexpr or any(
        "test_k31_files_upload" in str(a) for a in (config.args or [])
    )
    if not k31_files_explicit:
        items[:] = [i for i in items if "test_k31_files_upload" not in i.nodeid]

    # 数式 AGDC2-224 独立套件默认排除：仅显式 marker/文件/节点执行。
    shus224_explicit = "shus_agdc2_224" in markexpr or any(
        "agdc_shus_agdc2_224" in str(a) for a in (config.args or [])
    )
    if not shus224_explicit:
        items[:] = [i for i in items if "agdc_shus_agdc2_224" not in i.nodeid]

    # 界云网络 AGDC2-207 独立套件默认排除：仅显式 marker/文件/节点执行。
    jywl207_explicit = "jywl_agdc2_207" in markexpr or any(
        "test_jywl_agdc2_207" in str(a) for a in (config.args or [])
    )
    if not jywl207_explicit:
        items[:] = [i for i in items if "test_jywl_agdc2_207" not in i.nodeid]

    # 界云网络 AGDC2-99 独立套件默认排除：仅显式 marker/文件/节点执行。
    jywl99_explicit = "jywl_agdc2_99" in markexpr or any(
        "test_jywl_agdc2_99" in str(a) for a in (config.args or [])
    )
    if not jywl99_explicit:
        items[:] = [i for i in items if "test_jywl_agdc2_99" not in i.nodeid]

    # 深空数能 AGDC2-112 独立套件默认排除：仅显式 marker/文件/节点执行，
    # 不进 SPECIFIC_TEST；与 sksn_agdc2_57/171 分别识别。
    sksn112_explicit = "sksn_agdc2_112" in markexpr or any(
        "test_sksn_agdc2_112" in str(a) for a in (config.args or [])
    )
    if not sksn112_explicit:
        items[:] = [i for i in items if "test_sksn_agdc2_112" not in i.nodeid]

    # yqzl 套件（test_yqzl_agdc2_75）默认排除口径（用户指定 2026-11-23，
    # 同 L/Z/S 套件双保险）：无显式点名时不收集 yqzl 用例——仅当 -m 表达式
    # 含 yqzl_agdc2_75 或命令行显式指定该文件/节点时收集（Jenkins 勾选
    # MARKER_YQZL_AGDC2_75、本地 -m yqzl_agdc2_75/指定路径均属显式；
    # yqzl 用例不进 SPECIFIC_TEST，同 Z/S 套件口径）。
    yqzl_explicit = "yqzl_agdc2_75" in markexpr or any(
        "test_yqzl_agdc2_75" in str(a) for a in (config.args or [])
    )
    if not yqzl_explicit:
        items[:] = [i for i in items if "test_yqzl_agdc2_75" not in i.nodeid]

    # aiyi 套件（test_aiyi_agdc2_74）默认排除口径（用户口径 2026-11-25，
    # 同 L/Z/S/Y 套件双保险）：无显式点名时不收集 aiyi 用例——仅当
    # -m 表达式含 aiyi_agdc2_74 或命令行显式指定该文件/节点时收集
    # （Jenkins 勾选 MARKER_AIYI_AGDC2_74、SPECIFIC_TEST 点名、本地
    # -m aiyi_agdc2_74/指定路径均属显式）。视频生成套件任务分钟级、
    # 有生成成本，默认不进 all。
    aiyi_explicit = "aiyi_agdc2_74" in markexpr or any(
        "test_aiyi_agdc2_74" in str(a) for a in (config.args or [])
    )
    if not aiyi_explicit:
        items[:] = [i for i in items if "test_aiyi_agdc2_74" not in i.nodeid]

    # shjb 套件（test_shjb_k31_agdc2_87.py）默认排除口径（用户指定
    # 2026-11-30，同 L/Z/S/Y 套件双保险）：无显式点名时不收集 shjb
    # 用例——仅当 -m 表达式含 shjb_k31_agdc2_87 或命令行显式指定该
    # 文件/节点时收集（Jenkins 勾选 MARKER_SHJB_K31_AGDC2_87、本地
    # -m shjb_k31_agdc2_87/指定路径均属显式；shjb 用例不进
    # SPECIFIC_TEST，用户确认）。
    shjb_explicit = "shjb_k31_agdc2_87" in markexpr or any(
        "test_shjb_k31_agdc2_87" in str(a) for a in (config.args or [])
    )
    if not shjb_explicit:
        items[:] = [i for i in items if "test_shjb_k31_agdc2_87" not in i.nodeid]

    # shjb_k3 套件（test_shjb_k3_agdc2_87.py）默认排除口径（用户指定
    # 2026-11-30，同 JB 套件双保险）：无显式点名时不收集——仅当 -m
    # 表达式含 shjb_k3_agdc2_87 或命令行显式指定该文件/节点时收集
    # （Jenkins 勾选 MARKER_SHJB_K3_AGDC2_87、本地 -m shjb_k3_agdc2_87/
    # 指定路径均属显式；不进 SPECIFIC_TEST）。
    shjb_k3_explicit = "shjb_k3_agdc2_87" in markexpr or any(
        "test_shjb_k3_agdc2_87" in str(a) for a in (config.args or [])
    )
    if not shjb_k3_explicit:
        items[:] = [i for i in items if "test_shjb_k3_agdc2_87" not in i.nodeid]

    # cyts 套件（test_cyts_agdc2_98.py）默认排除口径（用户指定
    # 2026-11-30，同 JB 套件双保险）：无显式点名时不收集——仅当 -m
    # 表达式含 cyts_agdc2_98 或命令行显式指定该文件/节点时收集
    # （Jenkins 勾选 MARKER_CYTS_AGDC2_98、本地 -m cyts_agdc2_98/指定
    # 路径均属显式；不进 SPECIFIC_TEST，用户指定）。
    cyts_explicit = "cyts_agdc2_98" in markexpr or any(
        "test_cyts_agdc2_98" in str(a) for a in (config.args or [])
    )
    if not cyts_explicit:
        items[:] = [i for i in items if "test_cyts_agdc2_98" not in i.nodeid]

    # 词元宝 AGDC2-165 独立套件默认排除：仅显式 marker/文件/节点执行。
    cyb_explicit = "cyb_agdc2_165" in markexpr or any(
        "test_cyb_agdc2_165" in str(a) for a in (config.args or [])
    )
    if not cyb_explicit:
        items[:] = [i for i in items if "test_cyb_agdc2_165" not in i.nodeid]

    # 梵数智算 AGDC2-160 与星冕聚元 AGDC2-161 合并套件默认排除：
    # 仅显式 marker/文件/节点执行。
    fszs160_xmjy161_explicit = "fszs_agdc2_160_xmjy_agdc2_161" in markexpr or any(
        "test_fszs_agdc2_160_xmjy_agdc2_161" in str(a)
        for a in (config.args or [])
    )
    if not fszs160_xmjy161_explicit:
        items[:] = [
            i for i in items
            if "test_fszs_agdc2_160_xmjy_agdc2_161" not in i.nodeid
        ]

    # 智象未来 AGDC2-205/AGDC2-221 独立套件默认排除：仅显式 marker/文件/节点执行。
    zxwl205_explicit = "zxwl_agdc2_205" in markexpr or any(
        "test_zxwl_agdc2_205" in str(a) for a in (config.args or [])
    )
    if not zxwl205_explicit:
        items[:] = [i for i in items if "test_zxwl_agdc2_205" not in i.nodeid]

    # 中工宇飞 AGDC2-199 独立套件默认排除：仅显式 marker/文件/节点执行。
    zgyf199_explicit = "zgyf_agdc2_199" in markexpr or any(
        "test_zgyf_agdc2_199" in str(a) for a in (config.args or [])
    )
    if not zgyf199_explicit:
        items[:] = [i for i in items if "test_zgyf_agdc2_199" not in i.nodeid]

    # 火山 AGDC2-218 独立套件默认排除：仅显式 marker/文件/节点执行。
    huos218_explicit = "huos_agdc2_218" in markexpr or any(
        "test_huos_agdc2_218" in str(a) for a in (config.args or [])
    )
    if not huos218_explicit:
        items[:] = [i for i in items if "test_huos_agdc2_218" not in i.nodeid]

    # 九天智算 AGDC2-198 独立套件默认排除：仅显式 marker/文件/节点执行。
    jtzs198_explicit = "jtzs_agdc2_198" in markexpr or any(
        "test_jtzs_agdc2_198" in str(a) for a in (config.args or [])
    )
    if not jtzs198_explicit:
        items[:] = [i for i in items if "test_jtzs_agdc2_198" not in i.nodeid]

    # 唯元 AGDC2-216 独立套件默认排除：仅显式 marker/文件/节点执行。
    weiy216_explicit = "weiy_agdc2_216" in markexpr or any(
        "test_weiy_agdc2_216" in str(a) for a in (config.args or [])
    )
    if not weiy216_explicit:
        items[:] = [i for i in items if "test_weiy_agdc2_216" not in i.nodeid]

    # 华信创天 AGDC2-182 独立套件默认排除：仅显式 marker/文件/节点执行。
    hxct182_explicit = "hxct_agdc2_182" in markexpr or any(
        "test_hxct_agdc2_182" in str(a) for a in (config.args or [])
    )
    if not hxct182_explicit:
        items[:] = [i for i in items if "test_hxct_agdc2_182" not in i.nodeid]

    # 杭州灵通云 AGDC2-177 独立套件默认排除：仅显式 marker/文件/节点执行。
    lty177_explicit = "lty_agdc2_177" in markexpr or any(
        "test_lty_agdc2_177" in str(a) for a in (config.args or [])
    )
    if not lty177_explicit:
        items[:] = [i for i in items if "test_lty_agdc2_177" not in i.nodeid]

    # 杭州灵通云 AGDC2-158 三场景独立套件默认排除：
    # 仅显式 marker/文件/节点执行，不进 SPECIFIC_TEST。
    lxy158_explicit = "lxy_agdc2_158" in markexpr or any(
        "test_lxy_agdc2_158" in str(a) for a in (config.args or [])
    )
    if not lxy158_explicit:
        items[:] = [
            i for i in items if "test_lxy_agdc2_158" not in i.nodeid
        ]

    # 珑琥 AGDC2-188 图片输入独立套件默认排除：
    # 仅显式 marker/文件/节点执行，不进 SPECIFIC_TEST。
    longh188_explicit = "longh_agdc2_188" in markexpr or any(
        "test_longh_agdc2_188" in str(a) for a in (config.args or [])
    )
    if not longh188_explicit:
        items[:] = [
            i for i in items if "test_longh_agdc2_188" not in i.nodeid
        ]

    # 辰希科技 AGDC2-196 平台差异独立套件默认排除：
    # 仅显式 marker/文件/节点执行，不进 SPECIFIC_TEST。
    chxi196_explicit = "chxi_agdc2_196" in markexpr or any(
        "test_chxi_agdc2_196" in str(a) for a in (config.args or [])
    )
    if not chxi196_explicit:
        items[:] = [
            i for i in items if "test_chxi_agdc2_196" not in i.nodeid
        ]

    # 浙江讯盟 AGDC2-183 XTML 独立套件默认排除：
    # 仅显式 marker/文件/节点执行，不进 SPECIFIC_TEST。
    zj183_explicit = "zjxm_agdc2_183" in markexpr or any(
        "test_zjxm_agdc2_183" in str(a) for a in (config.args or [])
    )
    if not zj183_explicit:
        items[:] = [
            i for i in items if "test_zjxm_agdc2_183" not in i.nodeid
        ]

    # AGDC2-185 缓存写入计量独立套件默认排除：
    # 仅显式 marker/文件/节点执行，不进 SPECIFIC_TEST。
    zj185_explicit = "zjxm_agdc2_185" in markexpr or any(
        "test_zjxm_agdc2_185" in str(a) for a in (config.args or [])
    )
    if not zj185_explicit:
        items[:] = [
            i for i in items if "test_zjxm_agdc2_185" not in i.nodeid
        ]

    # 安通联讯 AGDC2-186 独立套件默认排除：
    # 仅显式 marker/文件/节点执行，不进 SPECIFIC_TEST。
    altx186_explicit = "altx_agdc2_186" in markexpr or any(
        "test_altx_agdc2_186" in str(a) for a in (config.args or [])
    )
    if not altx186_explicit:
        items[:] = [
            i for i in items if "test_altx_agdc2_186" not in i.nodeid
        ]

    # 象元工坊 AGDC2-184 函数名入口校验独立套件默认排除：
    # 仅显式 marker/文件/节点执行，不进 SPECIFIC_TEST。
    xyg184_explicit = "xygf_agdc2_184" in markexpr or any(
        "test_xygf_agdc2_184" in str(a) for a in (config.args or [])
    )
    if not xyg184_explicit:
        items[:] = [
            i for i in items if "test_xygf_agdc2_184" not in i.nodeid
        ]

    # 象元工坊 AGDC2-204 缓存变尾与恢复独立套件默认排除：
    # 仅显式 marker/文件/节点执行，不进 SPECIFIC_TEST。
    xyg204_explicit = "xygf_agdc2_204" in markexpr or any(
        "test_xygf_agdc2_204" in str(a) for a in (config.args or [])
    )
    if not xyg204_explicit:
        items[:] = [
            i for i in items if "test_xygf_agdc2_204" not in i.nodeid
        ]

    # 永沐科技 AGDC2-156 非 TTL 独立套件默认排除：
    # 仅显式 marker/文件/节点执行，不进 SPECIFIC_TEST。
    ymkj156_explicit = "ymkj_agdc2_156" in markexpr or any(
        "test_ymkj_agdc2_156" in str(a) for a in (config.args or [])
    )
    if not ymkj156_explicit:
        items[:] = [
            i for i in items if "test_ymkj_agdc2_156" not in i.nodeid
        ]

    # 云岭科技 AGDC2-155 独立套件默认排除：
    # 仅显式 marker/文件/节点执行，不进 SPECIFIC_TEST。
    ylkj155_explicit = "ylkj_agdc2_155" in markexpr or any(
        "test_ylkj_agdc2_155" in str(a) for a in (config.args or [])
    )
    if not ylkj155_explicit:
        items[:] = [
            i for i in items if "test_ylkj_agdc2_155" not in i.nodeid
        ]

    # cyts AGDC2-154 套件默认排除：仅当 -m 表达式含 cyts_agdc2_154
    # 或命令行显式指定该文件/节点时收集（Jenkins 勾选
    # MARKER_CYTS_AGDC2_154、本地 -m cyts_agdc2_154/指定路径均属显式；
    # 不进 SPECIFIC_TEST，与 AGDC2-98 口径一致）。
    cyts_154_explicit = "cyts_agdc2_154" in markexpr or any(
        "test_cyts_agdc2_154" in str(a) for a in (config.args or [])
    )
    if not cyts_154_explicit:
        items[:] = [i for i in items if "test_cyts_agdc2_154" not in i.nodeid]

    # 词元探索 AGDC2-178 独立套件默认排除：仅显式 marker/文件/节点执行，
    # 不进 SPECIFIC_TEST；与 98/154 使用独立识别，避免互相误标。
    cyts_178_explicit = "cyts_agdc2_178" in markexpr or any(
        "test_cyts_agdc2_178" in str(a) for a in (config.args or [])
    )
    if not cyts_178_explicit:
        items[:] = [i for i in items if "test_cyts_agdc2_178" not in i.nodeid]

    # 共济科技 AGDC2-93 独立套件默认排除：仅显式 marker/文件/节点执行。
    gjkj93_explicit = "gjkj_agdc2_93" in markexpr or any(
        "test_gjkj_agdc2_93" in str(a) for a in (config.args or [])
    )
    if not gjkj93_explicit:
        items[:] = [i for i in items if "test_gjkj_agdc2_93" not in i.nodeid]

    # gjkj AGDC2-151 套件默认排除：仅当 -m 表达式含 gjkj_agdc2_151
    # 或命令行显式指定该文件/节点时收集（Jenkins 勾选
    # MARKER_GJKJ_AGDC2_151、本地 -m gjkj_agdc2_151/指定路径均属显式；
    # 不进 SPECIFIC_TEST，与其他独立客户工单套件口径一致）。
    gjkj_151_explicit = "gjkj_agdc2_151" in markexpr or any(
        "test_gjkj_agdc2_151" in str(a) for a in (config.args or [])
    )
    if not gjkj_151_explicit:
        items[:] = [i for i in items if "test_gjkj_agdc2_151" not in i.nodeid]

    # cxkj 套件（test_cxkj_agdc2_101.py）默认排除口径（用户指定
    # 2026-11-30，同 CY 套件双保险）：无显式点名时不收集——仅当 -m
    # 表达式含 cxkj_agdc2_101 或命令行显式指定该文件/节点时收集
    # （Jenkins 勾选 MARKER_CXKJ_AGDC2_101、本地 -m cxkj_agdc2_101/指
    # 定路径均属显式；不进 SPECIFIC_TEST，用户指定）。
    cxkj_explicit = "cxkj_agdc2_101" in markexpr or any(
        "test_cxkj_agdc2_101" in str(a) for a in (config.args or [])
    )
    if not cxkj_explicit:
        items[:] = [i for i in items if "test_cxkj_agdc2_101" not in i.nodeid]

    # kimi_thinking 套件（test_kimi_thinking_agdc2_114.py）默认排除口径
    # （用户指定 2026-12-01，同 CX 套件双保险）：无显式点名时不收集——
    # 仅当 -m 表达式含 kimi_thinking_agdc2_114 或命令行显式指定该文件/
    # 节点时收集（Jenkins 勾选 MARKER_KIMI_THINKING_AGDC2_114、本地
    # -m kimi_thinking_agdc2_114/指定路径均属显式；不进 SPECIFIC_TEST，
    # 用户指定）。
    kimi_thinking_explicit = "kimi_thinking_agdc2_114" in markexpr or any(
        "test_kimi_thinking_agdc2_114" in str(a) for a in (config.args or [])
    )
    if not kimi_thinking_explicit:
        items[:] = [i for i in items
                    if "test_kimi_thinking_agdc2_114" not in i.nodeid]

    # sjtw 套件（test_sjtw_agdc2_97.py）默认排除口径（用户指定
    # 2026-12-02，同 cyts 套件双保险）：无显式点名时不收集——仅当 -m
    # 表达式含 sjtw_agdc2_97 或命令行显式指定该文件/节点时收集
    # （Jenkins 勾选 MARKER_SJTW_AGDC2_97、本地 -m sjtw_agdc2_97/指定
    # 路径均属显式；不进 SPECIFIC_TEST，用户指定）。
    sjtw_explicit = "sjtw_agdc2_97" in markexpr or any(
        "test_sjtw_agdc2_97" in str(a) for a in (config.args or [])
    )
    if not sjtw_explicit:
        items[:] = [i for i in items if "test_sjtw_agdc2_97" not in i.nodeid]

    # jywl 套件（test_jywl_agdc2_123.py）默认排除口径（用户指定
    # 2026-12-03，同 sjtw 套件双保险）：无显式点名时不收集——仅当 -m
    # 表达式含 jywl_agdc2_123 或命令行显式指定该文件/节点时收集
    # （Jenkins 勾选 MARKER_JYWL_AGDC2_123、本地 -m jywl_agdc2_123/指定
    # 路径均属显式；不进 SPECIFIC_TEST，用户指定）。
    jywl_explicit = "jywl_agdc2_123" in markexpr or any(
        "test_jywl_agdc2_123" in str(a) for a in (config.args or [])
    )
    if not jywl_explicit:
        items[:] = [i for i in items if "test_jywl_agdc2_123" not in i.nodeid]

    # 武汉阿尔法 AGDC2-175 独立套件默认排除：仅显式 marker/文件/节点执行。
    whaf_explicit = "whaf_agdc2_175" in markexpr or any(
        "test_whaf_agdc2_175" in str(a) for a in (config.args or [])
    )
    if not whaf_explicit:
        items[:] = [i for i in items if "test_whaf_agdc2_175" not in i.nodeid]

    # 唯元 AGDC2-187 独立套件默认排除：仅显式 marker/文件/节点执行。
    weiy187_explicit = "weiy_agdc2_187" in markexpr or any(
        "test_weiy_agdc2_187" in str(a) for a in (config.args or [])
    )
    if not weiy187_explicit:
        items[:] = [i for i in items if "test_weiy_agdc2_187" not in i.nodeid]

    # 唯元 AGDC2-169 独立套件默认排除：仅显式 marker/文件/节点执行；
    # 与 test_weiy_agdc2_141 分开识别，避免共用 marker。
    weiy169_explicit = "weiy_agdc2_169" in markexpr or any(
        "test_weiy_agdc2_169" in str(a) for a in (config.args or [])
    )
    if not weiy169_explicit:
        items[:] = [i for i in items if "test_weiy_agdc2_169" not in i.nodeid]

    # weiy 套件（test_weiy_agdc2_141.py）默认排除口径（用户指定
    # 2026-12-07，同 KT/jywl 套件双保险）：无显式点名时不收集——仅当
    # -m 表达式含 weiy_agdc2_141 或命令行显式指定该文件/节点时收集
    # （Jenkins 勾选 MARKER_WEIY_AGDC2_141、本地 -m weiy_agdc2_141/指定
    # 路径均属显式；不进 SPECIFIC_TEST，用户指定）。
    weiy_explicit = "weiy_agdc2_141" in markexpr or any(
        "test_weiy_agdc2_141" in str(a) for a in (config.args or [])
    )
    if not weiy_explicit:
        items[:] = [i for i in items if "test_weiy_agdc2_141" not in i.nodeid]

    # panh 套件（test_panh_agdc2_143.py）默认排除口径（用户指定
    # 2026-12-07，同 weiy 套件双保险）：无显式点名时不收集——仅当 -m
    # 表达式含 panh_agdc2_143 或命令行显式指定该文件/节点时收集
    # （Jenkins 勾选 MARKER_PANH_AGDC2_143、本地 -m panh_agdc2_143/指定
    # 路径均属显式；不进 SPECIFIC_TEST，用户指定）。
    panh_explicit = "panh_agdc2_143" in markexpr or any(
        "test_panh_agdc2_143" in str(a) for a in (config.args or [])
    )
    if not panh_explicit:
        items[:] = [i for i in items if "test_panh_agdc2_143" not in i.nodeid]

    # pioy 套件（test_pioy_agdc2_148.py）默认排除口径（用户指定
    # 2026-12-08，同 panh 套件双保险）：无显式点名时不收集——仅当 -m
    # 表达式含 pioy_agdc2_148 或命令行显式指定该文件/节点时收集
    # （Jenkins 勾选 MARKER_PIOY_AGDC2_148、本地 -m pioy_agdc2_148/指定
    # 路径均属显式；不进 SPECIFIC_TEST，用户指定）。
    pioy_explicit = "pioy_agdc2_148" in markexpr or any(
        "test_pioy_agdc2_148" in str(a) for a in (config.args or [])
    )
    if not pioy_explicit:
        items[:] = [i for i in items if "test_pioy_agdc2_148" not in i.nodeid]

    # 厦门嘉恒 AGDC2-174 独立套件默认排除：仅显式 marker/文件/节点执行。
    xmjh_explicit = "xmjh_agdc2_174" in markexpr or any(
        "test_xmjh_agdc2_174" in str(a) for a in (config.args or [])
    )
    if not xmjh_explicit:
        items[:] = [i for i in items if "test_xmjh_agdc2_174" not in i.nodeid]

    # xgyj 套件（test_xgyj_agdc2_140.py）默认排除：仅当 -m 表达式含
    # xgyj_agdc2_140 或命令行显式指定该文件/节点时收集（Jenkins 勾选
    # MARKER_XGYJ_AGDC2_140、本地 -m xgyj_agdc2_140/指定路径均属显式；
    # 不进 SPECIFIC_TEST）。
    xgyj_explicit = "xgyj_agdc2_140" in markexpr or any(
        "test_xgyj_agdc2_140" in str(a) for a in (config.args or [])
    )
    if not xgyj_explicit:
        items[:] = [i for i in items if "test_xgyj_agdc2_140" not in i.nodeid]

    # 派欧云 AGDC2-209 独立套件默认排除：仅显式 marker/文件/节点执行。
    pioy209_explicit = "pioy_agdc2_209" in markexpr or any(
        "test_pioy_agdc2_209" in str(a) for a in (config.args or [])
    )
    if not pioy209_explicit:
        items[:] = [i for i in items if "test_pioy_agdc2_209" not in i.nodeid]

    # shsh 套件（test_shsh_agdc2_139.py）默认排除：仅当 -m 表达式含
    # shsh_agdc2_139 或命令行显式指定该文件/节点时收集（Jenkins 勾选
    # MARKER_SHSH_AGDC2_139、本地 -m shsh_agdc2_139/指定路径均属显式；
    # 不进 SPECIFIC_TEST）。
    shsh_explicit = "shsh_agdc2_139" in markexpr or any(
        "test_shsh_agdc2_139" in str(a) for a in (config.args or [])
    )
    if not shsh_explicit:
        items[:] = [i for i in items if "test_shsh_agdc2_139" not in i.nodeid]

    # cache_ttl 专项套件默认排除：仅当 -m 表达式含 cache_ttl/quick_ttl
    # 或命令行显式指定该文件/节点时收集（Jenkins 勾选 MARKER_CACHE_TTL/
    # MARKER_QUICK_TTL 或在 SPECIFIC_TEST 点名 3 个 AGDC2-108 分类、27 个专项
    # 及 2 个热读回放、本地 -m cache_ttl/quick_ttl/指定路径均属显式；87 个
    # 报告检查项仍仅 MARKER_CACHE_TTL 全量执行）。quick_ttl 仅给不含 1h 的节点加标，混合 1h 也排除。
    cache_ttl_explicit = any(name in markexpr for name in ("cache_ttl", "quick_ttl")) or any(
        "test_cache_ttl" in str(a) for a in (config.args or [])
    )
    if not cache_ttl_explicit:
        items[:] = [i for i in items if "test_cache_ttl" not in i.nodeid]

    # video_k31 套件（test_video_understanding_k31.py）默认排除口径
    # （用户指定 2026-12-02，同 cyts/sjtw 套件双保险）：无显式点名时不
    # 收集——仅当 -m 表达式含 video_understanding_k31 或命令行显式指定
    # 该文件/节点时收集（Jenkins 勾选 MARKER_VIDEO_UNDERSTANDING_K31、
    # 本地 -m video_understanding_k31/指定路径均属显式；不进
    # SPECIFIC_TEST，用户指定）。
    video_k31_explicit = "video_understanding_k31" in markexpr or any(
        "test_video_understanding_k31" in str(a) for a in (config.args or [])
    )
    if not video_k31_explicit:
        items[:] = [i for i in items
                    if "test_video_understanding_k31" not in i.nodeid]


def pytest_configure(config):
    """注册自定义marker"""
    # 启动时校验 --sampling-params，非法配置 fail-fast，避免测试跑到一半才失败
    _parse_sampling_params(config.getoption("--sampling-params", default=None))

    config.addinivalue_line("markers", "a_basic: A类测试 - 基础推理能力")
    config.addinivalue_line("markers", "b_advanced: B类测试 - 高级生成功能")
    config.addinivalue_line("markers", "c_multimodal: C类测试 - 多模态能力")
    config.addinivalue_line("markers", "d_long_context: D类测试 - 长上下文处理")
    config.addinivalue_line("markers", "e_stability: E类测试 - 稳定性与边界")
    config.addinivalue_line("markers", "f_api: F类测试 - API兼容性")
    config.addinivalue_line(
        "markers",
        "g_quality_chat_completions: G类测试 - Chat Completions API质量评估与回答相关性",
    )
    config.addinivalue_line(
        "markers",
        "h_clear_thinking: H类测试 - clear_thinking 参数行为",
    )
    config.addinivalue_line(
        "markers",
        "k_customer_issue: K类测试 - 反馈问题验证",
    )
    config.addinivalue_line(
        "markers",
        "lexin_agdc2_65: L类测试 - 河南乐信工单 AGDC2-62/65 glm-5.3 客户卷子 72 用例复现",
    )
    config.addinivalue_line(
        "markers",
        "zjxm_agdc2_61: Z类测试 - 浙江讯盟工单 AGDC2-61 glm-5.3 功能对比报告失败场景 45 用例复现（42 失败场景 + 3 条官方基线异常守护）",
    )
    config.addinivalue_line(
        "markers",
        "sksn_agdc2_57: S类测试 - 深空数能工单 AGDC2-57 kimi-k3 能力确认 38 用例（协议层硬断言 + 能力层差异记录）",
    )
    config.addinivalue_line(
        "markers",
        "jscm_agdc2_59: JSCM59类测试 - 京视传媒 AGDC2-59 原始失败场景复验 53用例83轮（45个原请求状态场景+8个语义场景；top_p收敛、seed复现、长文本错误类型、非法采样、消息结构、内置工具、集群信息防泄露及request_id精确回显；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "sksn_agdc2_171: S171类测试 - 深空数能工单 AGDC2-171 prediction 参数校验 17 用例（11 个整改场景 + 6 个官 key 实测补充：null/未知字段 200、模型不存在 404、合法 prediction 与对照 200 无预测计量；专属 HTML+MD，不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "sksn_agdc2_211: SKSN211类测试 - 深空数能 AGDC2-211 客户原始框架复验 10用例54轮（L20 top20、TN/TF原始HTML完整且contents至少2帧、IO/IA/IL/IH仅协议不评颜色、S6/K6各15轮disabled仅允许reasoning_content缺失/null/空串、L0对照；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "baiz_agdc2_145: BAIZ145类测试 - 白泽 AGDC2-145 MiniMax-H3 视频生成协议复验 23 场景（每用例仅归属一个客户问题且标题含问题编号；P1 V2端点/P2独立usage/P3 generate_audio/P4 Base64/P5 frame_indices/P6双协议状态枚举；P7共8场景按开发暂不处理全部SKIP且不请求；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "jywl_agdc2_220: JYWL220类测试 - 界云网络 AGDC2-220 三协议零写入缓存计量复验 3 用例 66 轮（每协议冷写1+热读20+短输入1；双Write头与正文写入量齐全，Messages双分档同步校验；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "zykj_agdc2_225: ZYKJ225类测试 - 掌映科技 AGDC2-225 Chat缓存写入响应头复验 2用例20轮（流式/非流式各5组首次写入+重复命中；max_tokens=128且流式include_usage；冷写5m=body实际写入、1h=0，热读cached>0且双Write头显式为0，缺头不得按0；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "qinga_agdc2_229: QINGA229类测试 - 清昴 AGDC2-229 GLM-5.3渠道验收复验 26用例112轮（11条目独立场景；max_tokens/mct/max_output官方拒绝与宽容、clear_thinking相对token计量、audio参数级1214、大写模型三面200、file_data拒收、top_p/temperature放行；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "pioy_agdc2_230: PIOY230类测试 - 派欧云 AGDC2-230 缓存键构成矩阵复验 4用例158轮（主矩阵30组150轮+日志序列5轮+1768大前缀2轮+短输入1轮；R1-R4 cached=0/write>800，R3/R5正常命中cached>=800/write=0；完整哈希前缀唯一，失败继续后续组并统计失败率；小于256 token为正常双零对照；日志R2→R3间隔2.33秒、R3→R5间隔9.39秒、R5→R6间隔8.71秒、R6→1768第二例间隔5秒；TTL=5m，R1→R2间隔0.8秒、R4→R5等待9秒且组间sleep60；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "k31_files_upload: Kimi Files API 功能验收 48 用例（独立媒体/上传校验/大小/时长/引用安全场景；基础117轮，配额/限流/长时/过期场景全启用最多430轮；含错误体/type/param/code校验、SSE、配额与删除释放、2并发及290秒上传超时；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "shus_agdc2_224: SHUS224类测试 - 数式 AGDC2-224 GLM-5.4五类客户问题复验 30用例（P1三协议七格式+file_id/file_url+错误码1214/1215/1210、P2 assistant content=[]/空串/null/缺字段、P3 Messages工单/中文json_schema+json_object+stream+无参数基线、P4 48万token缓存、P5指定get_weather+Chat auto+required/none；file_url需配置否则SKIP；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "jywl_agdc2_207: JYWL207类测试 - 界云网络 AGDC2-207 上下文边界复验 3 用例 3 轮（输入窗内但输入+输出超窗须200钳制；窗内mct4须180s内200不得prefill挂起；输入自身1048653 tokens超窗须400+invalid_request_error且无choices，错误须含输入1048653及总窗1048576且不得再报输入帽1048570；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "jywl_agdc2_99: JYWL99类测试 - 界云网络 AGDC2-99 图片URL下载时限与422复验 7 用例 10 轮（4秒成功、7秒及分块累计超时422、连接/响应头延迟、404/500/重置及真实境外URL；JYWL_AGDC2_99_MEDIA_BASE_URL未配置时可控场景SKIP；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "sksn_agdc2_112: SKSN112类测试 - 深空数能 AGDC2-112 强制工具、Partial Mode 与 Responses 校验 9 节点（6 个强制场景各 3 轮、2 个 partial 后缀、1 个非法 summary 400；排除视频输入；专属全轮次 HTML+MD 邮件附件，默认收集排除，仅显式点名执行；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "yqzl_agdc2_75: Y类测试 - 杭州耘擎智联工单 AGDC2-75 kimi-k3 功能测试报告 239 用例重放（断言基准=报告场景期望与逐项判定）",
    )
    config.addinivalue_line(
        "markers",
        "shjb_k31_agdc2_87: JB类测试 - 数据宝工单 AGDC2-87 北京九章 kimi-k3.1-pro 报告 47 用例回放（通过项按实测断言、失败项正向断言缺陷复现、缓存 TTL 减前置命中口径）",
    )
    config.addinivalue_line(
        "markers",
        "shjb_k3_agdc2_87: JB类测试 - 数据宝工单 AGDC2-87 北京九章 kimi-k3 报告 46 用例回放（同 shjb_k31 规格：通过项按实测断言、失败项正向断言缺陷复现、缓存 TTL 减前置命中口径）",
    )
    config.addinivalue_line(
        "markers",
        "cyts_agdc2_98: CY类测试 - 词元探索工单 AGDC2-98 kimi-k3.1-pro 问题总结回放 13 失败用例（预期行为按失败原因推断：504 超时/关闭思考契约/工具契约/缓存计量减前置命中/流式头/视频输入）",
    )
    config.addinivalue_line(
        "markers",
        "cyb_agdc2_165: CYB类测试 - 词元宝工单 AGDC2-165 渠道准入问题复验 35 用例（previous_response_id 官方400纳入；G01=1048577供应商400及G02-G04参数契约、input_audio、独立 usage 帧、三协议结构化输出（启用/未启用 json_schema）、Messages 用量一致、流式/非流式缓存热读、F9 SSE响应头/字段（W19/W43/W44强制charset=utf-8）及F10键序/块序；专属 HTML+MD，不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "fszs_agdc2_160_xmjy_agdc2_161: 梵数智算 AGDC2-160 与星冕聚元 AGDC2-161 合并独立套件 25 节点（U10 客户侧 SKIP；U26 Responses 与 U24 Messages 默认 5m 各等待 360s；S8/F6 按官方流式样本断言（U22 charset 缺失仅软提示）；专属 HTML+MD，默认收集排除，仅显式点名执行；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "lty_agdc2_177: LTY类测试 - 杭州灵通云 AGDC2-177 整改核验 14 用例（R2/R4 流式 usage 与键序（Responses以response.completed结束）、R03流式tool_calls首帧id/name+至少2段arguments可拼接JSON、Chat/Responses 非流式扩展清理、R05 Responses纯文本200/input_audio400 invalid_request_error、Files POST 400/GET 200、1M 非流式/流式各一次均200+OK且总耗时<=70s并记录首字节/分块计时、5m 390s后cached缺失/0且重写>0、prompt_cache_key仅观测（官方两发未回显） slow_ttl、R09 ttl=1h应生效且1h写入>0、5m=0、usage写入>0、R10工具错误后按官方再次调用get_weather(city=上海)、system仅tools无content按官方两发200（1081或合法calculate）；专属 HTML+MD，默认收集排除，不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "lxy_agdc2_158: 杭州灵通云 AGDC2-158 三场景独立套件 3 用例（RESP-014/HS1E-031/HS1E-048；专属 HTML+MD 邮件附件，默认收集排除，仅显式点名执行；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "longh_agdc2_188: 珑琥 AGDC2-188 图片输入兼容性官方行为复验 14 用例（OpenAI Chat user/tool 字符串及 HEIC 对象输入；专属 HTML+MD 邮件附件，默认收集排除，仅显式点名执行；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "chxi_agdc2_196: 辰希科技 AGDC2-196 平台差异官方行为复验 6 用例（Messages 同名工具/Responses 缓存键与字段/Chat 字段/Messages thinking+usage/380s 缓存过期重建；专属 HTML+MD，默认收集排除，仅显式点名执行；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "zjxm_agdc2_183: 浙江讯盟 AGDC2-183 XTML 整改复验 5 用例 16 轮（Z01 流式 4 轮；Z02-Z05 真实非流式各 3 轮，覆盖 24/36/17/72 消息、auto 工具 Schema 与正文分支；专属 HTML+MD，默认收集排除，仅显式点名执行；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "zjxm_agdc2_185: AGDC2-185 缓存计量官方行为复验 4 用例（5m/1h 独立前缀，冷写/二次请求/跨块追加，Chat 按 prompt_tokens 动态 floor 校验第3/4块，Messages 官方1h归5m且全量输入留证，前置不满足记REVIEW；专属 HTML+MD，默认收集排除，仅显式点名执行；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "altx_agdc2_186: 安通联讯 AGDC2-186 图片、OpenClaw 消息与缓存命中复验 21 节点（16 个字符串图片 URL、2 个 HEIF 对象红色识别、OpenClaw-006/021 空 content、流式隐式缓存双处 cached_tokens 命中；专属 HTML+MD，默认收集排除，仅显式点名执行；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "xygf_agdc2_184: 象元工坊 AGDC2-184 function name 入口校验 14 节点（128 边界、129/1000 超长、数字/下划线开头、非法字符、auto/required 400、legacy functions[] 条件兼容；专属 HTML+MD，默认收集排除，仅显式点名执行；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "xygf_agdc2_204: 象元工坊 AGDC2-204 Prompt Cache 变尾与恢复复验 56常规节点+1个A07独立集成节点（精确3072+10-token R1-R8、R6前2秒、4种mod64落点×4-16全余量52项；A05同前缀校准，变尾cached>0且禁止全量重写，A02-A04净命中==3072；A07默认REVIEW，XYGF204_DFKV_L3_INTEGRATION=1时执行flush_cache并校验响应（非200/非JSON FAIL，模糊JSON REVIEW），仅覆盖单节点L3读取与变尾自愈；专属全轮次HTML+MD，默认收集排除；不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "ymkj_agdc2_156: 永沐科技 AGDC2-156 26 场景独立套件（10 个非 TTL + 16 个 TTL：Messages tools 8 项 + Messages cache 命中率 2 项 + 双协议 TTL 16 项；专属 HTML+MD 邮件附件，默认收集排除，仅显式点名执行；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "ylkj_agdc2_155: 云岭科技 AGDC2-155 独立套件 19 用例（非法 thinking.type 与官方一致不再复测；专属全轮次 HTML+MD 邮件附件；默认收集排除，仅显式点名执行；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "cyts_agdc2_154: CY类测试 - 词元探索工单 AGDC2-154 kimi-k3.1 对接问题回放 6 用例（非法 content list/developer 角色/tool_calls 缺工具结果应 400/422；Messages json_schema 非流式与流式严格生效；专属 HTML+MD 邮件附件；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "zxwl_agdc2_205: 智象未来 AGDC2-205/AGDC2-221 兼容性复验 5 用例 12 轮（原3个Messages工具用例各2轮保持原判据；新增Responses带instructions原文回显+功能注入3轮、不带值回显空字符串3轮，缺失或null均FAIL；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "zgyf_agdc2_199: 中工宇飞 AGDC2-199 Chat/Messages/Responses TTL 缓存复验 6 用例 12 轮（Chat 5m/1h各非流式冷写热读+流式冷写热读；Chat/Messages text cache_control两种TTL按官方均写5m桶且头体一致，Chat热读双桶写0且body cached>0；官方未返回的Cached/Prompt/Ttl/Template头不作门禁；Chat/Responses prompt_cache_options 1h均写1h桶，Chat cached缺失或0、Responses=0；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "huos_agdc2_218: 火山 AGDC2-218 第三、第四整改项复验 8 用例 63 轮（JSON+tools auto 12、仅tools+auto 3、仅JSON 2、强制函数 2；low/high 简单题各20、思考题各2；任一轮不满足即FAIL；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "jtzs_agdc2_198: 九天智算 AGDC2-198 官方行为复验 11 个失败场景（stream 三形态、Messages 流式、空 content 400/1213、超上限 token 200、effort 400/1210、缺 model 保留 4xx、无效 Token 401；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "weiy_agdc2_216: 唯元 AGDC2-216 Responses namespace 工具兼容性复验 3 用例（非流式/流式 namespace、混合普通 function；name 不带前缀、独立 namespace 字段、slot=alpha；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "hxct_agdc2_182: 华信创天 AGDC2-182 Responses developer 官方行为复验 6 用例（Responses接受developer、Messages按/anthropic/v1/messages官方400拒绝、Chat官方400拒绝、Responses+tools/function_call_output/auto；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "cyts_agdc2_178: 词元探索AGDC2-178协议兼容性18项失败场景复验（专属 HTML+MD，默认收集排除，仅显式 marker/文件/节点执行；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "gjkj_agdc2_93: GJ93类测试 - 共济科技 AGDC2-93 问题1/4/5/6/7 全场景复验 75 用例 79 轮（不同请求形态独立参数化节点；三协议流式双Write头、tool_choice仅auto、TTL仅5m/1h及跨档不命中、思考temperature仅1/top_p仅0.95、Messages thinking_tokens；专属全轮次HTML+MD，默认收集排除，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "gjkj_agdc2_151: GJ类测试 - 共济科技工单 AGDC2-151 产品经理修复口径验证 5 用例（Responses 文档属性/Messages 首尾 cache_creation/Chat 流式 usage 拆帧/video_url 400/allowed_tools 工具调用；CYTS 同风格专属 HTML+MD 邮件附件；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "cxkj_agdc2_101: CX类测试 - 辰希科技工单 AGDC2-101 P0 测试异常结果回放 17 用例（期望结果正向断言：4xx 校验/拒绝形态/Responses stop 截断/Partial 续写/TTL 语义/多模态容错——yqzl 逻辑与样式）",
    )
    config.addinivalue_line(
        "markers",
        "kimi_thinking_agdc2_114: KT类测试 - Kimi K3.1 思考模式规则核验 AGDC2-114 66 用例（开发使用说明 4 条款×Chat/Messages/Responses 三接口全交叉：开启/关闭/档位/温度契约正向断言；Messages thinking.type=auto 双端实测 200 无思考）",
    )
    config.addinivalue_line(
        "markers",
        "aiyi_agdc2_74: AY类测试 - API易工单 AGDC2-74 minimax-h3 视频生成接口 11 用例（multipart 提交/任务轮询/400 非法矩阵/并发限流 429/直链行为与过期）",
    )
    config.addinivalue_line(
        "markers",
        "sjtw_agdc2_97: SJ类测试 - 世捷通网络工单 AGDC2-97 kimi-k3.1-pro 全量用例回放 70 用例（xlsx 35 用例 62 步骤行+未通过项报告探测表 8 行每行一用例，断言严格按 xlsx 断言明细；含 64 token 模板头/切档不重写/流式 usage 缺失三项缺陷复现面）",
    )
    config.addinivalue_line(
        "markers",
        "jywl_agdc2_123: JW类测试 - 界云网络工单 AGDC2-123 kimi-k3.1-pro 未通过节点回放 36 用例（P25 错误语义与 max_token 兼容规则含奇数与非法类型忽略及 max_tokens=0 双协议/P31 缓存写法矩阵/P33 message_start 一致性/P35 尾部变化矩阵/P38 响应参数回显/客户补充 n=0 拒绝与 input_file PDF 附件拒绝与输入 Token 官基比对；P09 思考参数已由 KT 套件闭环不重复覆盖）",
    )
    config.addinivalue_line(
        "markers",
        "whaf_agdc2_175: WHAF类测试 - 武汉阿尔法 AGDC2-175 接口整改与复验 19 用例（不含缓存 TTL；Responses 动态工具三轮闭环、输出预算/Schema、Messages 停止序列、Chat 动态声明互斥、媒体输入及两项非门禁观测；专属 HTML+MD，不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "weiy_agdc2_187: W187类测试 - 唯元工单 AGDC2-187 required 工具调用与函数名整改核验 25 用例（多轮历史预算 9 档+推理历史 2 档、Schema 变体 5 项、非法名称 5 项、合法名称 4 项；专属 HTML+MD，默认收集排除，不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "weiy_agdc2_169: W169类测试 - 唯元工单 AGDC2-169 参数与媒体 URL 整改核验 5 用例（Messages top_p=2 返回 200、zqx_bogus_thinking 按当前官方行为返回 200+end_turn+OK、Chat 三项视频 URL 返回 400；其余官 key 一致和告知项不添加；专属 HTML+MD，不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "weiy_agdc2_141: WY类测试 - 唯元工单 AGDC2-141 协议工具与缓存 TTL 问题核验 25 用例（Messages/Chat tool_choice 官方语义、TTL/mode/type 400 矩阵、Messages cache_creation 双字段与分档响应头、双协议流式写入回读、5m/1h 两档缓存池隔离、5m 真实过期 slow_ttl；不进 SPECIFIC_TEST，用户指定）",
    )
    config.addinivalue_line(
        "markers",
        "panh_agdc2_143: PH类测试 - 磐桓工单 AGDC2-143 官号行为一致性核验 24 个独立用例（每用例仅归属一个问题；BILL009/010、FUNC010/011 count_tokens、FUNC012 12端点、FUNC040/041越界200、FUNC044 stop空正文、FUNC045单候选、FUNC046 logprobs支持返回对数概率、FUNC065 max_tokens=64、FUNC067 1s内400 code=1261；专属全轮次HTML+MD，不进SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "pioy_agdc2_148: PO类测试 - 派欧云工单 AGDC2-148 全量 37 用例 67 请求步骤（原报告 35 用例 65 步骤 + 非客户原始报告的补充工单 P36/P37；vendor 同风格 HTML/MD 报告；不进 SPECIFIC_TEST，用户指定）",
    )
    config.addinivalue_line(
        "markers",
        "xmjh_agdc2_174: XMJH类测试 - 厦门嘉恒 AGDC2-174 参数校验与缓存 TTL 兼容性核验 5 用例（thinking.keep/prediction.type/text.format/background 均 400+官方错误类型与文案；Messages ttl=1h 按官方计入 5m 并立即命中；专属 HTML+MD，不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "xgyj_agdc2_140: XG类测试 - 香港云杰 AGDC2-140 全部断言失败场景回放 10 用例（非 TTL 3 + TTL 7：Messages tool_choice=none 禁调用/Chat assistant 前缀严格续写/Chat system.tools 动态 Calculator 应 200，三协议 TTL 写入回读、非法参数及流式 5m 响应头；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "pioy_agdc2_209: 派欧云 AGDC2-209 工具结果 content 兼容性复验 6 用例（P209-01空串256预算仅验HTTP200，P209-01B预算4096验证续写非空；null/缺字段续写，纯空白说明无数据并建议重试，正常非空结果保留关键数据；专属全轮次 HTML+MD，默认收集排除，仅显式点名执行；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "shsh_agdc2_139: SH类测试 - 数式 AGDC2-139 官 key 行为核验 5 用例（Chat 截断工具调用/动态 record_probe 精确参数/Responses 鉴权双 401/空 input 400 无模型消耗/PDF Chat+Responses 200 读取；CYTS 同款专属 HTML+MD 邮件附件；不进 SPECIFIC_TEST）",
    )
    config.addinivalue_line(
        "markers",
        "cache_ttl: 缓存 TTL 专项套件（3 个 AGDC2-108 请求体分类 + 87 个 AGDC2-75 报告检查项 + 2 个热读响应头回放 + 27 个计时/隔离场景，共 119 个 pytest 节点；AGDC2-108 每类原请求体 5 轮校验 cache_creation 双分档字段；5m/1h 命中、301s 过期不命中、310s/420s 失效、Responses/Messages 360s 过期、Responses 非法 mode/ttl 400、多用户 311s TTL 隔离、540s 三次续期后 310s 过期、1h 续期后 3611s 超期失效、3630s 冷写绝对过期（30s 抖动缓冲）、双/三 Key 租户隔离（独立 TTL、反向写入、部分前缀、并发、流式、无效 Key、跨协议）、同 Key Chat/Responses/Messages 跨协议命中、跨会话共享续期（1h 直接读不重复写入，311s 仍命中）、同会话切锁禁止、续期后 1h+10s 过期、省略 ttl 默认 5m（命中后 320s 过期）、空 ttl="" 默认 5m（命中后 320s 过期）、热读双 Msh 写入头=0 且正文写入=0；CYTS 同款专属 HTML+MD，默认收集排除，仅显式点名执行）",
    )
    config.addinivalue_line(
        "markers",
        "quick_ttl: 快速缓存 TTL 选择器（仅选择 cache_ttl 中不含 ttl=1h 的节点；所有纯 1h 及混合 1h 用例均排除，cache_ttl 全量口径不变）",
    )
    config.addinivalue_line(
        "markers",
        "video_understanding_k31: VM类测试 - kimi-k3.1 视频理解能力核验 41 用例（按自部署视频理解开发文档：base64/公网 URL/单请求双视频/流式理解正向断言；文件上传与非法内容负向 4xx；11 种视频格式逐一校验+H.265 MP4/MKV、VP9 WebM、H.265 MOV 4 个编码组合正向扩展+mountain 30s/water-15 5.2s 各 6 格式校验+抽帧定量/超预算全片减采样/观测指标探测+单请求视频数量 16/17 边界+water-15 恰好100MiB/100MiB+1视频理解边界（400错误体逐项校验）；不进 SPECIFIC_TEST，用户指定）",
    )
    config.addinivalue_line(
        "markers",
        "slow_ttl: 慢速 TTL 过期验证（真实等待 TTL 边界/超期，含 5m/1h 长等待，-m 可排除）",
    )
    config.addinivalue_line("markers", "slow: 慢速测试")
    config.addinivalue_line("markers", "integration: 集成测试")

    # 注册报告生成hook
    config.addinivalue_line("markers", "report: 测试完成后自动生成报告 (默认开启)")

    # 获取当前芯片和模型，创建对应的 allure-results 目录
    chip_name = "default"
    model_name = "default"
    try:
        cfg = load_config()
        # 从命令行获取
        cmd_chip = config.getoption("--chip", default=None)
        cmd_model = config.getoption("--model-name", default=None) or config.getoption(
            "--model", default=None
        )

        # 从环境变量获取
        env_chip = os.environ.get("CHIP")
        env_model = os.environ.get("MODEL_NAME")

        # 优先级：命令行 > 环境变量 > config.yaml
        if cmd_chip:
            chip_name = cmd_chip.lower()
        elif env_chip:
            chip_name = env_chip.lower()
        else:
            for name, chip_cfg in cfg.get("chips", {}).items():
                if isinstance(chip_cfg, dict) and chip_cfg.get("enabled", False):
                    chip_name = name.lower()
                    break

        if cmd_model:
            model_name = cmd_model
        elif env_model:
            model_name = env_model
        else:
            model_name = cfg.get("default_model", "default")

        model_name = sanitize_model_name(model_name)
    except:
        pass

    # 设置 allure-results 目录
    # 优先级：命令行 --alluredir > 自动生成时间戳目录
    # 注意：allure-pytest 2.14+ 将 --alluredir 存入 config.option.allure_report_dir，
    # 旧版本为 config.option.alluredir，两者都检查以保持兼容
    alluredir = (
        getattr(config.option, "allure_report_dir", None)
        or getattr(config.option, "alluredir", None)
    )
    if alluredir:
        # 已通过 --alluredir 指定，直接使用
        allure_results_dir = alluredir
    else:
        # 自动生成时间戳目录
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        allure_results_dir = f"allure-results/{chip_name}/{model_name}/{timestamp}"

    # 同时写回两个属性：allure_report_dir 是 allure-pytest 2.14+ 实际读取的
    # 属性（决定结果文件写到哪里）；alluredir 供汇总提示逻辑使用
    config.option.allure_report_dir = allure_results_dir
    config.option.alluredir = allure_results_dir


_last_test_file = None
_last_test_func = None


def _extract_failure_reason(report) -> str:
    """从失败报告中提取简明的失败原因，格式: 短摘要|详细描述"""
    if not hasattr(report, "longrepr") or report.longrepr is None:
        return "未知错误|未知错误"
    longrepr = report.longrepr
    if hasattr(longrepr, "reprcrash") and longrepr.reprcrash:
        message = longrepr.reprcrash.message
    elif isinstance(longrepr, str):
        message = longrepr
    elif hasattr(longrepr, "reprtraceback") and longrepr.reprtraceback:
        entries = longrepr.reprtraceback.reprentries
        if entries:
            message = str(entries[-1].reprfileloc)
        else:
            message = str(longrepr)
    else:
        message = str(longrepr)
    short, detail = _summarize_error(message)
    detail = detail[:300] if len(detail) > 300 else detail
    return f"{short}|{detail}"


def _summarize_error(message: str):
    """将错误信息总结为(短摘要, 详细描述)"""
    msg = message.strip()
    error_rules = [
        ("IndexError: list index out of range", "索引越界"),
        ("IndexError", "索引越界"),
        ("TypeError: object of type 'NoneType' has no len()", "返回值为None"),
        ("TypeError", "类型错误"),
        ("ValueError: empty separator", "空分隔符"),
        ("ValueError", "值错误"),
        ("NameError", "变量未定义"),
        ("AssertionError", "断言失败"),
        ("json_parse_error", "JSON解析错误"),
        ("missing field `type`", "缺少type字段"),
        ("missing field", "缺少必填字段"),
        ("TimeoutError", "请求超时"),
        ("ConnectionError", "连接错误"),
        ("API request failed", "API请求失败"),
    ]
    for pattern, short in error_rules:
        if pattern in msg:
            detail = msg.replace("\n", " ").strip()
            if len(detail) > 200:
                detail = detail[:197] + "..."
            return short, detail
    last_line = msg.split("\n")[-1].strip() if "\n" in msg else msg
    short = last_line[:15] + "..." if len(last_line) > 15 else last_line
    detail = msg.replace("\n", " ").strip()
    if len(detail) > 200:
        detail = detail[:197] + "..."
    return short or "未知错误", detail or "未知错误"


def _get_skip_reason(report) -> str:
    """获取跳过原因

    对于 pytest.skip() 调用，report.longrepr 是一个三元组 (path, lineno, reason)。
    对于 @pytest.mark.skip(reason=...) 标记，格式相同。
    对于 xfail 预期失败，report.wasxfail 存储原因字符串。
    """
    wasxfail = getattr(report, "wasxfail", None)
    if wasxfail:
        detail = wasxfail[:300]
        return f"预期失败|{detail}"
    longrepr = getattr(report, "longrepr", None)
    if longrepr is not None:
        if isinstance(longrepr, (tuple, list)) and len(longrepr) >= 3:
            reason = str(longrepr[2])
            # 去掉 pytest 自动添加的 "Skipped: " 前缀
            if reason.startswith("Skipped: "):
                reason = reason[len("Skipped: "):]
            return f"跳过|{reason[:300]}"
        if isinstance(longrepr, str):
            return f"跳过|{longrepr[:300]}"
    return "跳过|未知原因"


def _match_test_category(report):
    """将测试报告匹配到测试分类和测试编号。

    Returns:
        (marker, test_idx) 或 None
    """
    test_id = report.nodeid
    test_file = test_id.split("::")[0]
    test_func = test_id.split("::")[-1].split("[")[0]

    marker_from_file = None
    test_file_basename = test_file.replace("\\", "/").split("/")[-1]
    if test_file_basename.startswith("test_g_"):
        marker_from_file = "g_quality_chat_completions"
    elif test_file_basename.startswith("test_h_"):
        marker_from_file = "h_clear_thinking"
    elif test_file_basename.startswith("test_k_customer_"):
        marker_from_file = "k_customer_issue"

    test_func_base = (
        test_func.replace("test_", "")
        if test_func.startswith("test_")
        else test_func
    )

    for marker, category in TEST_CATEGORIES.items():
        if marker_from_file and marker != marker_from_file:
            continue
        for test_info in category["tests"]:
            if len(test_info) >= 4:
                test_idx, test_name, test_desc, test_func_name = test_info[:4]
            else:
                test_idx, test_name, test_desc = test_info
                test_func_name = test_name.replace("-", "_").replace(" ", "_")
            if test_func_base == test_func_name:
                return marker, test_idx
    return None


def pytest_runtest_logreport(report):
    """收集测试结果并输出分隔线，同时记录到 Allure"""
    global _test_results, _last_test_file, _last_test_func

    # 处理 setup 阶段的跳过（@pytest.mark.skip 标记、fixture 中的 pytest.skip）
    # 这类跳过不会产生 call 阶段报告，需要在此捕获
    if report.when == "setup" and report.skipped:
        matched = _match_test_category(report)
        if matched:
            marker, test_idx = matched
            key = f"{marker}_{test_idx}"
            # 仅在尚未记录时写入，避免覆盖 call 阶段的结果
            if key not in _test_results:
                _test_results[key] = "SKIPPED"
                _failure_reasons[key] = _get_skip_reason(report)
        return

    if report.when != "call":
        return

    test_id = report.nodeid
    test_file = test_id.split("::")[0]
    test_func = test_id.split("::")[-1].split("[")[0]

    if _last_test_file and _last_test_file != test_file:
        print("\n" + "=" * 60)

    if _last_test_func and _last_test_func != test_func:
        print("-" * 40)

    _last_test_file = test_file
    _last_test_func = test_func

    matched = _match_test_category(report)
    if matched:
        marker, test_idx = matched
        key = f"{marker}_{test_idx}"
        if report.passed:
            _test_results[key] = "PASSED"
        elif report.failed:
            _test_results[key] = "FAILED"
            _failure_reasons[key] = _extract_failure_reason(report)
        else:
            _test_results[key] = "SKIPPED"
            skip_reason = _get_skip_reason(report)
            if skip_reason:
                _failure_reasons[key] = skip_reason


def pytest_runtest_setup(item):
    """在每个测试函数运行前检查文件变化并输出分隔线"""
    # 仅清除当前测试的警告记录，保留其他测试已记录的警告。
    # 之前使用 _test_warnings.clear() 会清除所有测试的警告，
    # 导致非最后一个测试的警告在最终报告中丢失。
    category_info = get_test_category_info(item.nodeid)
    if category_info:
        marker, test_idx = category_info[0], category_info[1]
        _test_warnings.pop(f"{marker}_{test_idx}", None)
    global _last_test_file
    try:
        from _pytest.config import get_plugin_manager

        terminalreporter = item.config.pluginmanager.getplugin("terminalreporter")
        if terminalreporter and _last_test_file:
            test_file = item.nodeid.split("::")[0]
            if _last_test_file != test_file:
                terminalreporter.write_sep("-", " ", cyan=True, bold=True)
        _last_test_file = item.nodeid.split("::")[0]
    except:
        pass


_last_test_file = None


def _generate_lexin_reports(terminalreporter, config, cfg, chip_name,
                            model_name):
    """乐信 L 套件报告：导出请求录制记录 JSON 并生成 HTML + 汇总 MD。

    隔离口径（用户确认 2026-11-15）：本次运行无任何 test_lexin 节点时
    直接返回 None——不导入 lexin 模块、不产生任何输出，通用报告流程
    与未改动前完全一致；仅 lexin 实际运行时才生成。
    返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_lexin_agdc2_65")
        for r in ran
    ):
        return None
    from tests.test_lexin_agdc2_65 import _LEXIN_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    # 导出录制记录（供离线重生成与追溯）
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "lexin_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_LEXIN_RECORDER, f, ensure_ascii=False, indent=1)
    from base.lexin_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_zjxm_reports(terminalreporter, config, cfg, chip_name,
                           model_name):
    """浙江讯盟 Z 套件报告：导出请求录制记录 JSON 并生成 HTML + 汇总 MD。

    隔离口径（同 L 套件，用户确认 2026-11-16）：本次运行无任何
    test_zjxm 节点时直接返回 None——不导入 zjxm 模块、不产生任何输出，
    通用报告流程与未改动前完全一致；仅 zjxm 实际运行时才生成。
    返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_zjxm_agdc2_61")
        for r in ran
    ):
        return None
    from tests.test_zjxm_agdc2_61 import _ZJXM_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    # 导出录制记录（供离线重生成与追溯）
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "zjxm_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_ZJXM_RECORDER, f, ensure_ascii=False, indent=1)
    from base.zjxm_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_sksn_reports(terminalreporter, config, cfg, chip_name,
                           model_name):
    """深空数能 sksn 套件报告：导出请求录制记录+能力观察 JSON 并生成
    HTML + 汇总 MD。

    隔离口径（同 L/Z 套件，用户确认 2026-11-17）：本次运行无任何
    test_sksn 节点时直接返回 None——不导入 sksn 模块、不产生任何输出，
    通用报告流程与未改动前完全一致；仅 sksn 实际运行时才生成。
    返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_sksn_agdc2_57")
        for r in ran
    ):
        return None
    from tests.test_sksn_agdc2_57 import _SKSN_RECORDER, _SKSN_OBS
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    # 导出录制记录+能力观察（供离线重生成与追溯）
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "sksn_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump({"records": _SKSN_RECORDER, "obs": _SKSN_OBS},
                  f, ensure_ascii=False, indent=1)
    from base.sksn_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_sksn171_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """AGDC2-171 专属报告：仅实际运行该套件时导出记录并生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_sksn_agdc2_171")
        for r in ran
    ):
        return None
    from tests.test_sksn_agdc2_171 import _SKSN171_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "sksn_agdc2_171_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_SKSN171_RECORDER, file, ensure_ascii=False, indent=1)
    from base.sksn_agdc2_171_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_jscm59_reports(terminalreporter, config, cfg, chip_name,
                             model_name):
    """京视传媒 AGDC2-59 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_jscm_agdc2_59")
        for r in ran
    ):
        return None
    from tests.test_jscm_agdc2_59 import _JSCM59_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "jscm_agdc2_59_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_JSCM59_RECORDER, file, ensure_ascii=False, indent=1)
    from base.jscm_agdc2_59_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_sksn211_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """深空数能 AGDC2-211 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_sksn_agdc2_211")
        for r in ran
    ):
        return None
    from tests.test_sksn_agdc2_211 import _SKSN211_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "sksn_agdc2_211_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_SKSN211_RECORDER, file, ensure_ascii=False, indent=1)
    from base.sksn_agdc2_211_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_baiz145_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """白泽 AGDC2-145 视频生成专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_baiz_agdc2_145")
        for r in ran
    ):
        return None
    from tests.test_baiz_agdc2_145 import _BAIZ145_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = getattr(config.option, "alluredir", None) or "allure-results"
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "baiz_agdc2_145_records.json")
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_BAIZ145_RECORDER, file, ensure_ascii=False, indent=1)
    from base.baiz_agdc2_145_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    return generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "")


def _generate_jywl99_reports(terminalreporter, config, cfg, chip_name,
                             model_name):
    """界云网络 AGDC2-99 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_jywl_agdc2_99")
        for r in ran
    ):
        return None
    from tests.test_jywl_agdc2_99 import _JYWL99_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "jywl_agdc2_99_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_JYWL99_RECORDER, file, ensure_ascii=False, indent=1)
    from base.jywl_agdc2_99_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_jywl207_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """界云网络 AGDC2-207 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_jywl_agdc2_207")
        for r in ran
    ):
        return None
    from tests.test_jywl_agdc2_207 import _JYWL207_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "jywl_agdc2_207_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_JYWL207_RECORDER, file, ensure_ascii=False, indent=1)
    from base.jywl_agdc2_207_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_jywl220_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """界云网络 AGDC2-220 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_jywl_agdc2_220")
        for r in ran
    ):
        return None
    from tests.test_jywl_agdc2_220 import _JYWL220_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "jywl_agdc2_220_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_JYWL220_RECORDER, file, ensure_ascii=False, indent=1)
    from base.jywl_agdc2_220_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_zykj225_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """掌映科技 AGDC2-225 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_zykj_agdc2_225")
        for r in ran
    ):
        return None
    from tests.test_zykj_agdc2_225 import _ZYKJ225_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "zykj_agdc2_225_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_ZYKJ225_RECORDER, file, ensure_ascii=False, indent=1)
    from base.zykj_agdc2_225_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_qinga229_reports(terminalreporter, config, cfg, chip_name,
                               model_name):
    """清昴 AGDC2-229 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_qinga_agdc2_229")
        for r in ran
    ):
        return None
    from tests.test_qinga_agdc2_229 import _QA229_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "qinga_agdc2_229_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_QA229_RECORDER, file, ensure_ascii=False, indent=1)
    from base.qinga_agdc2_229_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_pioy230_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """派欧云 AGDC2-230 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_pioy_agdc2_230")
        for r in ran
    ):
        return None
    from tests.test_pioy_agdc2_230 import _PIOY230_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "pioy_agdc2_230_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_PIOY230_RECORDER, file, ensure_ascii=False, indent=1)
    from base.pioy_agdc2_230_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_k31_files_reports(terminalreporter, config, cfg, chip_name,
                                model_name):
    """Kimi Files API 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_k31_files_upload")
        for r in ran
    ):
        return None
    from tests.test_k31_files_upload import _RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = getattr(config.option, "alluredir", None) or "allure-results"
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "k31_files_upload_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_RECORDER, file, ensure_ascii=False, indent=1)
    from base.k31_files_upload_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    return generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )


def _generate_shus224_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """数式 AGDC2-224 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/agdc_shus_agdc2_224")
        for r in ran
    ):
        return None
    from tests.agdc_shus_agdc2_224 import _SHUS224_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "agdc_shus_agdc2_224_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_SHUS224_RECORDER, file, ensure_ascii=False, indent=1)
    from base.agdc_shus_agdc2_224_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_sksn112_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """深空数能 AGDC2-112 独立套件专属 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_sksn_agdc2_112")
        for r in ran
    ):
        return None
    from tests.test_sksn_agdc2_112 import _SKSN112_RECORDER
    if len(_SKSN112_RECORDER) != 9:
        _SKSN112_RECORDER.append({
            "cid": "S00", "rule": "AGDC2-112 报告完整性保护",
            "title": "部分强制工具、Partial 或 Responses 场景未生成有效记录",
            "protocol": "chat", "path": "/v1/chat/completions",
            "expect": "9 个场景均应生成用例记录", "verdict": "FAIL",
            "failures": ["实际执行节点存在，但 recorder 数量不等于 9，可能存在执行异常"],
            "observations": [], "rounds": [], "endpoint": "chat",
            "req_body": None, "resp_body": {}, "status": None, "elapsed": 0,
        })
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "sksn_agdc2_112_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_SKSN112_RECORDER, file, ensure_ascii=False, indent=1)
    from base.sksn_agdc2_112_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_yqzl_reports(terminalreporter, config, cfg, chip_name,
                           model_name):
    """杭州耘擎智联 yqzl 套件报告：导出请求录制记录+观察 JSON 并生成
    HTML + 汇总 MD。

    隔离口径（同 L/Z/S 套件，用户确认 2026-11-23）：本次运行无任何
    test_yqzl 节点时直接返回 None——不导入 yqzl 模块、不产生任何输出，
    通用报告流程与未改动前完全一致；仅 yqzl 实际运行时才生成。
    返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_yqzl_agdc2_75")
        for r in ran
    ):
        return None
    from tests.test_yqzl_agdc2_75 import _YQZL_RECORDER, _YQZL_OBS, _YQZL_EVALS
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    # 导出录制记录+观察+逐项判定（供离线重生成与追溯）
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "yqzl_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump({"records": _YQZL_RECORDER, "obs": _YQZL_OBS,
                   "evals": {k: [[t, ok, d] for t, ok, d in v]
                             for k, v in _YQZL_EVALS.items()}},
                  f, ensure_ascii=False, indent=1)
    from base.yqzl_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_cxkj_reports(terminalreporter, config, cfg, chip_name,
                           model_name):
    """辰希科技 cxkj 套件报告：导出请求录制记录 JSON 并生成 HTML + 汇总 MD。

    隔离口径（同 L/Z/S/Y 套件，用户指定 2026-12-01）：本次运行无任何
    test_cxkj 节点时直接返回 None——不导入 cxkj 模块、不产生任何输出，
    通用报告流程与未改动前完全一致；仅 cxkj 实际运行时才生成。
    返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_cxkj_agdc2_101")
        for r in ran
    ):
        return None
    from tests.test_cxkj_agdc2_101 import _CXKJ_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    # 导出录制记录（供离线重生成与追溯）
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "cxkj_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_CXKJ_RECORDER, f, ensure_ascii=False, indent=1)
    from base.cxkj_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_kimi_thinking_reports(terminalreporter, config, cfg, chip_name,
                                    model_name):
    """Kimi K3.1 思考模式规则核验套件报告：导出请求录制记录 JSON 并生成
    HTML + 汇总 MD。

    隔离口径（同 cxkj 套件，用户指定 2026-12-01）：本次运行无任何
    test_kimi_thinking 节点时直接返回 None——不导入套件模块、不产生
    任何输出，通用报告流程与未改动前完全一致；仅套件实际运行时才
    生成。返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith(
            "tests/test_kimi_thinking_agdc2_114")
        for r in ran
    ):
        return None
    from tests.test_kimi_thinking_agdc2_114 import _KIMI_THINKING_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    # 导出录制记录（供离线重生成与追溯）
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "kimi_thinking_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_KIMI_THINKING_RECORDER, f, ensure_ascii=False, indent=1)
    from base.kimi_thinking_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_cyb165_reports(terminalreporter, config, cfg, chip_name,
                             model_name):
    """词元宝 AGDC2-165 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_cyb_agdc2_165")
        for r in ran
    ):
        return None
    from tests.test_cyb_agdc2_165 import _CYB165_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "cyb_agdc2_165_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_CYB165_RECORDER, file, ensure_ascii=False, indent=1)
    from base.cyb_agdc2_165_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_fszs160_xmjy161_reports(terminalreporter, config, cfg, chip_name,
                                       model_name):
    """梵数智算 AGDC2-160 与星冕聚元 AGDC2-161 合并套件专属 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith(
            "tests/test_fszs_agdc2_160_xmjy_agdc2_161")
        for r in ran
    ):
        return None
    from tests.test_fszs_agdc2_160_xmjy_agdc2_161 import _FSZS160_XMJY161_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "fszs_agdc2_160_xmjy_agdc2_161_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(
            _FSZS160_XMJY161_RECORDER, file, ensure_ascii=False, indent=1)
    from base.fszs_agdc2_160_xmjy_agdc2_161_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_zxwl205_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """智象未来 AGDC2-205/AGDC2-221 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_zxwl_agdc2_205")
        for r in ran
    ):
        return None
    from tests.test_zxwl_agdc2_205 import _ZXWL205_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "zxwl_agdc2_205_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_ZXWL205_RECORDER, file, ensure_ascii=False, indent=1)
    from base.zxwl_agdc2_205_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_zgyf199_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """中工宇飞 AGDC2-199 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_zgyf_agdc2_199")
        for r in ran
    ):
        return None
    from tests.test_zgyf_agdc2_199 import _ZGYF199_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "zgyf_agdc2_199_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_ZGYF199_RECORDER, file, ensure_ascii=False, indent=1)
    from base.zgyf_agdc2_199_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_huos218_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """火山 AGDC2-218 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_huos_agdc2_218")
        for r in ran
    ):
        return None
    from tests.test_huos_agdc2_218 import _HUOS218_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "huos_agdc2_218_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_HUOS218_RECORDER, file, ensure_ascii=False, indent=1)
    from base.huos_agdc2_218_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_jtzs198_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """九天智算 AGDC2-198 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_jtzs_agdc2_198")
        for r in ran
    ):
        return None
    from tests.test_jtzs_agdc2_198 import _JTZS198_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "jtzs_agdc2_198_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_JTZS198_RECORDER, file, ensure_ascii=False, indent=1)
    from base.jtzs_agdc2_198_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_weiy216_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """唯元 AGDC2-216 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_weiy_agdc2_216")
        for r in ran
    ):
        return None
    from tests.test_weiy_agdc2_216 import _WEIY216_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "weiy_agdc2_216_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_WEIY216_RECORDER, file, ensure_ascii=False, indent=1)
    from base.weiy_agdc2_216_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_hxct182_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """华信创天 AGDC2-182 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_hxct_agdc2_182")
        for r in ran
    ):
        return None
    from tests.test_hxct_agdc2_182 import _HXCT182_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "hxct_agdc2_182_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_HXCT182_RECORDER, file, ensure_ascii=False, indent=1)
    from base.hxct_agdc2_182_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_lty177_reports(terminalreporter, config, cfg, chip_name,
                             model_name):
    """杭州灵通云 AGDC2-177 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_lty_agdc2_177")
        for r in ran
    ):
        return None
    from tests.test_lty_agdc2_177 import _LTY177_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "lty_agdc2_177_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_LTY177_RECORDER, file, ensure_ascii=False, indent=1)
    from base.lty_agdc2_177_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_lxy158_reports(terminalreporter, config, cfg, chip_name,
                             model_name):
    """杭州灵通云 AGDC2-158 三场景独立套件专属 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_lxy_agdc2_158")
        for r in ran
    ):
        return None
    from tests.test_lxy_agdc2_158 import _LXY158_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "lxy_agdc2_158_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_LXY158_RECORDER, file, ensure_ascii=False, indent=1)
    from base.lxy_agdc2_158_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_longh188_reports(terminalreporter, config, cfg, chip_name,
                               model_name):
    """珑琥 AGDC2-188 图片输入独立套件专属 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_longh_agdc2_188")
        for r in ran
    ):
        return None
    from tests.test_longh_agdc2_188 import _LONGH188_RECORDER
    if len(_LONGH188_RECORDER) != 14:
        _LONGH188_RECORDER.append({
            "cid": "I00", "rule": "AGDC2-188 报告完整性保护",
            "title": "部分图片场景未生成有效记录",
            "protocol": "chat", "path": "/v1/chat/completions",
            "expect": "14 个场景均应生成用例记录", "verdict": "FAIL",
            "failures": ["实际执行节点存在，但 recorder 数量不等于 14，可能存在执行异常"],
            "observations": [], "rounds": [], "endpoint": "chat",
            "req_body": None, "resp_body": {}, "status": None, "elapsed": 0,
        })
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "longh_agdc2_188_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_LONGH188_RECORDER, file, ensure_ascii=False, indent=1)
    from base.longh_agdc2_188_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_chxi196_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """辰希科技 AGDC2-196 平台差异独立套件专属 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_chxi_agdc2_196")
        for r in ran
    ):
        return None
    from tests.test_chxi_agdc2_196 import _CHXI196_RECORDER
    if len(_CHXI196_RECORDER) != 6:
        _CHXI196_RECORDER.append({
            "cid": "C00", "rule": "AGDC2-196 报告完整性保护",
            "title": "部分平台差异场景未生成有效记录",
            "protocol": "chat", "path": "/v1/chat/completions",
            "expect": "6 个场景均应生成用例记录", "verdict": "FAIL",
            "failures": ["实际执行节点存在，但 recorder 数量不等于 6，可能存在执行异常"],
            "observations": [], "rounds": [], "endpoint": "chat",
            "req_body": None, "resp_body": {}, "status": None, "elapsed": 0,
        })
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "chxi_agdc2_196_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_CHXI196_RECORDER, file, ensure_ascii=False, indent=1)
    from base.chxi_agdc2_196_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_zj183_reports(terminalreporter, config, cfg, chip_name,
                             model_name):
    """浙江讯盟 AGDC2-183 XTML 独立套件专属 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_zjxm_agdc2_183")
        for r in ran
    ):
        return None
    from tests.test_zjxm_agdc2_183 import _ZJ183_RECORDER
    ran_nodeids = {
        getattr(r, "nodeid", "") for r in ran
        if getattr(r, "nodeid", "").startswith("tests/test_zjxm_agdc2_183")
    }
    problems = []
    if len(ran_nodeids) != len(_ZJ183_RECORDER):
        problems.append(
            f"pytest 实际执行 {len(ran_nodeids)} 个节点，但 recorder 有 "
            f"{len(_ZJ183_RECORDER)} 条；可能存在跳过、fixture 异常或用例在记录前中断"
        )
    expected_rounds = {"Z01": 4, "Z02": 3, "Z03": 3, "Z04": 3, "Z05": 3}
    for record in _ZJ183_RECORDER:
        cid = record.get("cid")
        expected = expected_rounds.get(cid)
        actual = len(record.get("rounds") or [])
        if expected is not None and actual != expected:
            problems.append(f"{cid} 应有 {expected} 轮请求记录，实际为 {actual} 轮")
    if problems:
        _ZJ183_RECORDER.append({
            "cid": "Z00", "rule": "AGDC2-183 报告完整性保护",
            "title": "XTML 整改场景未生成完整记录",
            "protocol": "chat", "path": "/v1/chat/completions",
            "expect": "按实际执行节点核对 recorder；Z01 4轮，Z02-Z05各3轮",
            "verdict": "FAIL", "failures": problems,
            "observations": [], "rounds": [], "endpoint": "chat",
            "req_body": None, "resp_body": {}, "status": None, "elapsed": 0,
        })
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "zjxm_agdc2_183_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_ZJ183_RECORDER, file, ensure_ascii=False, indent=1)
    from base.zjxm_agdc2_183_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_zj185_reports(terminalreporter, config, cfg, chip_name,
                            model_name):
    """AGDC2-185 缓存写入计量独立套件专属 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_zjxm_agdc2_185")
        for r in ran
    ):
        return None
    from tests.test_zjxm_agdc2_185 import _ZJ185_RECORDER
    if len(_ZJ185_RECORDER) != 4:
        _ZJ185_RECORDER.append({
            "cid": "Z00", "rule": "AGDC2-185 报告完整性保护",
            "title": "部分缓存计量场景未生成有效记录",
            "protocol": "chat", "path": "/v1/chat/completions",
            "expect": "4 个场景均应生成用例记录", "verdict": "FAIL",
            "failures": ["实际执行节点存在，但 recorder 数量不等于 4，可能存在执行异常"],
            "observations": [], "rounds": [], "endpoint": "chat",
            "req_body": None, "resp_body": {}, "status": None, "elapsed": 0,
        })
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "zjxm_agdc2_185_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_ZJ185_RECORDER, file, ensure_ascii=False, indent=1)
    from base.zjxm_agdc2_185_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_altx186_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """安通联讯 AGDC2-186 独立套件专属 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_altx_agdc2_186")
        for r in ran
    ):
        return None
    from tests.test_altx_agdc2_186 import _ALTX186_RECORDER
    if len(_ALTX186_RECORDER) != 21:
        _ALTX186_RECORDER.append({
            "cid": "A00", "rule": "AGDC2-186 报告完整性保护",
            "title": "部分图片、消息或缓存场景未生成有效记录",
            "protocol": "chat", "path": "/v1/chat/completions",
            "expect": "21 个场景均应生成用例记录", "verdict": "FAIL",
            "failures": ["实际执行节点存在，但 recorder 数量不等于 21，可能存在执行异常"],
            "observations": [], "rounds": [], "endpoint": "chat",
            "req_body": None, "resp_body": {}, "status": None, "elapsed": 0,
        })
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "altx_agdc2_186_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_ALTX186_RECORDER, file, ensure_ascii=False, indent=1)
    from base.altx_agdc2_186_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_xyg184_reports(terminalreporter, config, cfg, chip_name,
                             model_name):
    """象元工坊 AGDC2-184 函数名入口校验专属 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_xygf_agdc2_184")
        for r in ran
    ):
        return None
    from tests.test_xygf_agdc2_184 import _XYG184_RECORDER
    if len(_XYG184_RECORDER) != 14:
        _XYG184_RECORDER.append({
            "cid": "X00", "rule": "AGDC2-184 报告完整性保护",
            "title": "部分函数名入口校验场景未生成有效记录",
            "protocol": "chat", "path": "/v1/chat/completions",
            "expect": "14 个场景均应生成用例记录", "verdict": "FAIL",
            "failures": ["实际执行节点存在，但 recorder 数量不等于 14，可能存在执行异常"],
            "observations": [], "rounds": [], "endpoint": "chat",
            "req_body": None, "resp_body": {}, "status": None, "elapsed": 0,
        })
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "xygf_agdc2_184_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_XYG184_RECORDER, file, ensure_ascii=False, indent=1)
    from base.xygf_agdc2_184_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_xygf204_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """象元工坊 AGDC2-204 缓存变尾与恢复专属 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_xygf_agdc2_204")
        for r in ran
    ):
        return None
    from tests.test_xygf_agdc2_204 import _XYGF204_RECORDER
    ran_nodeids = {
        getattr(r, "nodeid", "") for r in ran
        if getattr(r, "nodeid", "").startswith("tests/test_xygf_agdc2_204")
    }
    if len(ran_nodeids) != len(_XYGF204_RECORDER):
        _XYGF204_RECORDER.append({
            "title": "AGDC2-204 套件执行结果不完整",
            "ref": "pytest terminal stats / recorder 数量核对",
            "expect": "每个实际执行的套件节点均应有对应 recorder 结果",
            "verdict": "FAIL",
            "failures": [
                f"pytest 实际执行 {len(ran_nodeids)} 个节点，但 recorder 仅有 "
                f"{len(_XYGF204_RECORDER)} 条；可能存在跳过、fixture 异常或用例在记录前中断"
            ],
            "rounds": [],
            "endpoint": "chat",
            "req_body": None,
            "resp_body": {},
            "status": None,
            "elapsed": 0,
        })
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "xygf_agdc2_204_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_XYGF204_RECORDER, file, ensure_ascii=False, indent=1)
    from base.xygf_agdc2_204_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_ymkj156_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """永沐科技 AGDC2-156 非 TTL 独立套件专属 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_ymkj_agdc2_156")
        for r in ran
    ):
        return None
    from tests.test_ymkj_agdc2_156 import _YMKJ156_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "ymkj_agdc2_156_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_YMKJ156_RECORDER, file, ensure_ascii=False, indent=1)
    from base.ymkj_agdc2_156_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_ylkj155_reports(terminalreporter, config, cfg, chip_name,
                               model_name):
    """云岭科技 AGDC2-155 独立套件专属 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_ylkj_agdc2_155")
        for r in ran
    ):
        return None
    from tests.test_ylkj_agdc2_155 import _YLKJ155_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "ylkj_agdc2_155_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_YLKJ155_RECORDER, file, ensure_ascii=False, indent=1)
    from base.ylkj_agdc2_155_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_cyts_reports(terminalreporter, config, cfg, chip_name,
                           model_name):
    """词元探索 cyts 套件报告：导出请求录制记录 JSON 并生成 HTML + 汇总 MD。

    隔离口径（同 L/Z/S/Y 套件，用户指定 2026-12-01）：本次运行无任何
    test_cyts_agdc2_98 节点时直接返回 None——不导入 98 模块、不产生输出，
    通用报告流程与未改动前完全一致；仅 98 套件实际运行时才生成。
    返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_cyts_agdc2_98")
        for r in ran
    ):
        return None
    from tests.test_cyts_agdc2_98 import _CYTS_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    # 导出录制记录（供离线重生成与追溯）
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "cyts_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_CYTS_RECORDER, f, ensure_ascii=False, indent=1)
    from base.cyts_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_cyts_agdc2_154_reports(terminalreporter, config, cfg, chip_name,
                                     model_name):
    """词元探索 AGDC2-154 套件专属 HTML + MD 与全轮次录制 JSON。

    仅实际运行 test_cyts_agdc2_154 节点时生成；与 98 使用独立 recorder、
    records JSON 和报告文件名，支持两个套件混合运行且互不覆盖。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_cyts_agdc2_154")
        for r in ran
    ):
        return None
    from tests.test_cyts_agdc2_154 import _CYTS_AGDC2_154_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "cyts_agdc2_154_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_CYTS_AGDC2_154_RECORDER, f, ensure_ascii=False, indent=1)
    from base.cyts_agdc2_154_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_cyts_agdc2_178_reports(terminalreporter, config, cfg, chip_name,
                                     model_name):
    """词元探索 AGDC2-178 专属 HTML + MD 与全轮次录制 JSON。

    仅实际运行 test_cyts_agdc2_178 节点时生成； recorder 数量按本次实际
    执行节点数核对，完整套件为 18 项，同时兼容单节点或部分节点运行。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    ran_nodeids = {
        getattr(r, "nodeid", "") for r in ran
        if getattr(r, "nodeid", "").startswith("tests/test_cyts_agdc2_178")
    }
    if not ran_nodeids:
        return None
    from tests.test_cyts_agdc2_178 import _CYTS178_RECORDER
    recorder_count = len(_CYTS178_RECORDER)
    if len(ran_nodeids) != recorder_count:
        _CYTS178_RECORDER.append({
            "title": "AGDC2-178 套件执行结果不完整",
            "ref": "pytest terminal stats / recorder 数量核对",
            "expect": "每个实际执行的套件节点均应有对应 recorder 结果（完整套件共 18 项）",
            "verdict": "FAIL",
            "failures": [
                f"pytest 实际执行 {len(ran_nodeids)} 个节点，但 recorder 仅有 "
                f"{recorder_count} 条；可能存在跳过、fixture 异常或用例在记录前中断"
            ],
            "rounds": [],
            "endpoint": "chat",
            "req_body": None,
            "resp_body": {},
            "status": None,
            "elapsed": None,
        })
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "cyts_agdc2_178_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as file_obj:
        json.dump(_CYTS178_RECORDER, file_obj, ensure_ascii=False, indent=1)
    from base.cyts_agdc2_178_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_gjkj93_reports(terminalreporter, config, cfg, chip_name,
                             model_name):
    """共济科技 AGDC2-93 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_gjkj_agdc2_93")
        for r in ran
    ):
        return None
    from tests.test_gjkj_agdc2_93 import _GJKJ93_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = getattr(config.option, "alluredir", None) or "allure-results"
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "gjkj_agdc2_93_records.json")
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_GJKJ93_RECORDER, file, ensure_ascii=False, indent=1)
    from base.gjkj_agdc2_93_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    return generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "")


def _generate_gjkj_agdc2_151_reports(terminalreporter, config, cfg, chip_name,
                                     model_name):
    """共济科技 AGDC2-151 套件专属 HTML + MD 与全轮次录制 JSON。

    仅实际运行 test_gjkj_agdc2_151 节点时生成；其他套件运行不导入本模块、
    不产生 records 或报告输出。返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_gjkj_agdc2_151")
        for r in ran
    ):
        return None
    from tests.test_gjkj_agdc2_151 import _GJKJ_AGDC2_151_RECORDER
    ran_nodeids = {
        getattr(r, "nodeid", "") for r in ran
        if getattr(r, "nodeid", "").startswith("tests/test_gjkj_agdc2_151")
    }
    if len(ran_nodeids) != len(_GJKJ_AGDC2_151_RECORDER):
        _GJKJ_AGDC2_151_RECORDER.append({
            "title": "AGDC2-151 套件执行结果不完整",
            "ref": "pytest terminal stats / recorder 数量核对",
            "expect": "每个实际执行的套件节点均应有对应 recorder 结果",
            "verdict": "FAIL",
            "failures": [
                f"pytest 实际执行 {len(ran_nodeids)} 个节点，但 recorder 仅有 "
                f"{len(_GJKJ_AGDC2_151_RECORDER)} 条；可能存在跳过、fixture "
                "异常或用例在记录前中断"
            ],
            "rounds": [],
            "endpoint": None,
            "req_body": None,
            "resp_body": None,
            "status": None,
            "elapsed": None,
        })
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "gjkj_agdc2_151_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_GJKJ_AGDC2_151_RECORDER, f, ensure_ascii=False, indent=1)
    from base.gjkj_agdc2_151_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_xmjh174_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """厦门嘉恒 AGDC2-174 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_xmjh_agdc2_174")
        for r in ran
    ):
        return None
    from tests.test_xmjh_agdc2_174 import _XMJH174_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "xmjh_agdc2_174_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_XMJH174_RECORDER, file, ensure_ascii=False, indent=1)
    from base.xmjh_agdc2_174_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_xgyj_reports(terminalreporter, config, cfg, chip_name,
                           model_name):
    """香港云杰 xgyj 套件报告：导出录制 JSON 并生成 HTML + 汇总 MD。

    仅实际运行 test_xgyj_agdc2_140 节点时生成；其他套件运行不导入
    xgyj 模块、不产生任何 xgyj 输出。返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_xgyj_agdc2_140")
        for r in ran
    ):
        return None
    from tests.test_xgyj_agdc2_140 import _XGYJ_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "xgyj_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_XGYJ_RECORDER, f, ensure_ascii=False, indent=1)
    from base.xgyj_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_pioy209_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """派欧云 AGDC2-209 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_pioy_agdc2_209")
        for r in ran
    ):
        return None
    from tests.test_pioy_agdc2_209 import _PIOY209_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "pioy_agdc2_209_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_PIOY209_RECORDER, file, ensure_ascii=False, indent=1)
    from base.pioy_agdc2_209_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_shsh_reports(terminalreporter, config, cfg, chip_name,
                           model_name):
    """数式 shsh 套件报告：导出录制 JSON 并生成专属 HTML + 汇总 MD。

    仅实际运行 test_shsh_agdc2_139 节点时生成；其他套件运行不导入
    shsh 模块、不产生任何 shsh 输出。返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_shsh_agdc2_139")
        for r in ran
    ):
        return None
    from tests.test_shsh_agdc2_139 import _SHSH_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "shsh_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_SHSH_RECORDER, f, ensure_ascii=False, indent=1)
    from base.shsh_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_cache_ttl_reports(terminalreporter, config, cfg, chip_name,
                                model_name):
    """缓存 TTL 专项报告：导出录制 JSON 并生成专属 HTML + 汇总 MD。

    仅实际运行 test_cache_ttl 节点时生成；其他套件运行不导入该模块、
    不产生 cache_ttl 输出。返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_cache_ttl")
        for r in ran
    ):
        return None
    from tests.test_cache_ttl import _RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "cache_ttl_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_RECORDER, f, ensure_ascii=False, indent=1)
    from base.cache_ttl_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_sjtw_reports(terminalreporter, config, cfg, chip_name,
                           model_name):
    """世捷通网络 sjtw 套件报告：导出请求录制记录 JSON 并生成 HTML +
    汇总 MD。

    隔离口径（同 cyts 套件，用户指定 2026-12-02）：本次运行无任何
    test_sjtw 节点时直接返回 None——不导入 sjtw 模块、不产生任何输出，
    通用报告流程与未改动前完全一致；仅 sjtw 实际运行时才生成。
    返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_sjtw_agdc2_97")
        for r in ran
    ):
        return None
    from tests.test_sjtw_agdc2_97 import _SJTW_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    # 导出录制记录（供离线重生成与追溯）
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "sjtw_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_SJTW_RECORDER, f, ensure_ascii=False, indent=1)
    from base.sjtw_agdc2_97_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_jywl_reports(terminalreporter, config, cfg, chip_name,
                           model_name):
    """界云网络 jywl 套件报告：导出请求录制记录 JSON 并生成 HTML +
    汇总 MD。

    隔离口径（同 sjtw 套件，用户指定 2026-12-03）：本次运行无任何
    test_jywl 节点时直接返回 None——不导入 jywl 模块、不产生任何输出，
    通用报告流程与未改动前完全一致；仅 jywl 实际运行时才生成。
    返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_jywl_agdc2_123")
        for r in ran
    ):
        return None
    from tests.test_jywl_agdc2_123 import _JYWL_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    # 导出录制记录（供离线重生成与追溯）
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "jywl_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_JYWL_RECORDER, f, ensure_ascii=False, indent=1)
    from base.jywl_agdc2_123_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_whaf175_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """武汉阿尔法 AGDC2-175 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_whaf_agdc2_175")
        for r in ran
    ):
        return None
    from tests.test_whaf_agdc2_175 import _WHAF175_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "whaf_agdc2_175_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_WHAF175_RECORDER, file, ensure_ascii=False, indent=1)
    from base.whaf_agdc2_175_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_weiy187_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """唯元 AGDC2-187 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_weiy_agdc2_187")
        for r in ran
    ):
        return None
    from tests.test_weiy_agdc2_187 import _WEIY187_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "weiy_agdc2_187_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_WEIY187_RECORDER, file, ensure_ascii=False, indent=1)
    from base.weiy_agdc2_187_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_weiy169_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """唯元 AGDC2-169 专属报告：仅实际运行该套件时生成 HTML+MD。"""
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_weiy_agdc2_169")
        for r in ran
    ):
        return None
    from tests.test_weiy_agdc2_169 import _WEIY169_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "weiy_agdc2_169_records.json",
    )
    with open(records_path, "w", encoding="utf-8") as file:
        json.dump(_WEIY169_RECORDER, file, ensure_ascii=False, indent=1)
    from base.weiy_agdc2_169_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url, chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_weiy_reports(terminalreporter, config, cfg, chip_name,
                           model_name):
    """唯元 weiy 套件报告：导出全轮次请求录制 JSON 并生成 HTML + 汇总 MD。

    隔离口径（同 KT/jywl 套件，用户指定 2026-12-07）：本次运行无任何
    test_weiy 节点时直接返回 None——不导入套件模块、不产生任何输出；
    纯套件运行顶替通用报告，混合运行时通用报告照旧、weiy 报告追加。
    返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_weiy_agdc2_141")
        for r in ran
    ):
        return None
    from tests.test_weiy_agdc2_141 import _WEIY_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "weiy_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_WEIY_RECORDER, f, ensure_ascii=False, indent=1)
    from base.weiy_agdc2_141_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_panh_reports(terminalreporter, config, cfg, chip_name,
                           model_name):
    """磐桓 panh 套件报告：导出全轮次录制 JSON 并生成 HTML + 汇总 MD。

    隔离口径（同 weiy 套件，用户指定 2026-12-07）：本次运行无任何
    test_panh 节点时直接返回 None——不导入套件模块、不产生任何输出；
    纯套件运行顶替通用报告，混合运行时通用报告照旧、panh 报告追加。
    返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_panh_agdc2_143")
        for r in ran
    ):
        return None
    from tests.test_panh_agdc2_143 import _PANH_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "panh_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_PANH_RECORDER, f, ensure_ascii=False, indent=1)
    from base.panh_agdc2_143_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_pioy_reports(terminalreporter, config, cfg, chip_name,
                           model_name):
    """派欧云 pioy 套件报告：导出全轮次录制 JSON 并生成 vendor 同风格
    HTML + 汇总 MD。无 test_pioy 节点时直接返回 None，不导入套件模块、
    不产生任何输出；纯套件运行顶替通用报告，混合运行通用报告照旧、
    pioy 报告追加。返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_pioy_agdc2_148")
        for r in ran
    ):
        return None
    from tests.test_pioy_agdc2_148 import _PIOY_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)), "pioy_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_PIOY_RECORDER, f, ensure_ascii=False, indent=1)
    from base.pioy_agdc2_148_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_video_k31_reports(terminalreporter, config, cfg, chip_name,
                                model_name):
    """VM 类视频理解核验套件报告：导出请求录制记录 JSON 并生成 HTML +
    汇总 MD。

    隔离口径（同 cyts/sjtw 套件，用户指定 2026-12-02）：本次运行无任
    何 test_video_understanding 节点时直接返回 None——不导入套件模块、
    不产生任何输出，通用报告流程与未改动前完全一致；仅套件实际运行
    时才生成。返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_video_understanding_k31")
        for r in ran
    ):
        return None
    from tests.test_video_understanding_k31 import _VIDEO_K31_RECORDER
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    # 导出录制记录（供离线重生成与追溯）
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "video_k31_records.json")
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump(_VIDEO_K31_RECORDER, f, ensure_ascii=False, indent=1)
    from base.video_k31_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_shjb_k31_reports(terminalreporter, config, cfg, chip_name,
                               model_name):
    """北京九章 shjb_k31 套件报告：导出请求录制记录 JSON 并生成 HTML +
    汇总 MD。

    隔离口径（同 L/Z/S/Y 套件，用户指定 2026-12-01）：本次运行无任何
    test_shjb_k31 节点时直接返回 None——不导入 shjb_k31 模块、不产生
    任何输出，通用报告流程与未改动前完全一致；仅 shjb_k31 实际运行时
    才生成。返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_shjb_k31_agdc2_87")
        for r in ran
    ):
        return None
    from tests.test_shjb_k31_agdc2_87 import _SHJB_K31_RECORDER, _SKIP_IDX
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    # 导出录制记录+跳过计数（供离线重生成与追溯）
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "shjb_k31_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump({"records": _SHJB_K31_RECORDER,
                   "skipped": len(_SKIP_IDX)},
                  f, ensure_ascii=False, indent=1)
    from base.shjb_k31_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path


def _generate_shjb_k3_reports(terminalreporter, config, cfg, chip_name,
                              model_name):
    """北京九章 shjb_k3 套件报告：导出请求录制记录 JSON 并生成 HTML +
    汇总 MD。

    隔离口径（同 L/Z/S/Y 套件，用户指定 2026-12-01）：本次运行无任何
    test_shjb_k3 节点时直接返回 None——不导入 shjb_k3 模块、不产生任
    何输出，通用报告流程与未改动前完全一致；仅 shjb_k3 实际运行时才
    生成。返回 (html_path, md_path)。
    """
    stats = getattr(terminalreporter, "stats", None) or {}
    ran = []
    for key in ("passed", "failed", "skipped", "error"):
        ran.extend(stats.get(key) or [])
    if not any(
        getattr(r, "nodeid", "").startswith("tests/test_shjb_k3_agdc2_87")
        for r in ran
    ):
        return None
    from tests.test_shjb_k3_agdc2_87 import _SHJB_K3_RECORDER, _SKIP_IDX
    summary_report_dir = (
        config.getoption("--summary-report-dir", default=None)
        or "allure-report"
    )
    alluredir = (
        getattr(config.option, "alluredir", None) or "allure-results"
    )
    # 导出录制记录+跳过计数（供离线重生成与追溯）
    os.makedirs(alluredir, exist_ok=True)
    records_path = os.path.join(
        os.path.dirname(os.path.abspath(alluredir)),
        "shjb_k3_records.json"
    )
    with open(records_path, "w", encoding="utf-8") as f:
        json.dump({"records": _SHJB_K3_RECORDER,
                   "skipped": len(_SKIP_IDX)},
                  f, ensure_ascii=False, indent=1)
    from base.shjb_k3_html_report import generate_reports
    base_url = config.getoption("--base-url", default=None) or ""
    html_path, md_path = generate_reports(
        alluredir, records_path, summary_report_dir,
        model_name=model_name, base_url=base_url,
        chip_name=chip_name,
        engine=config.getoption("--engine", default=None) or "",
    )
    return html_path, md_path




def pytest_terminal_summary(terminalreporter, exitstatus, config):
    """测试结束后自动生成报告"""
    global _test_results

    # 获取配置
    cfg = None
    chip_name = "default"
    model_name = "unknown"

    try:
        cfg = load_config()
    except:
        pass

    # 获取芯片名称（优先级：命令行 > 环境变量 > config.yaml）
    cmd_chip = config.getoption("--chip", default=None)
    env_chip = os.environ.get("CHIP")

    if cmd_chip:
        chip_name = cmd_chip.lower()
    elif env_chip:
        chip_name = env_chip.lower()
    elif cfg:
        for name, chip_cfg in cfg.get("chips", {}).items():
            if isinstance(chip_cfg, dict) and chip_cfg.get("enabled", False):
                chip_name = name.lower()
                break

    # 获取模型名称（优先级：命令行 > 环境变量 > config.yaml）
    cmd_model = config.getoption("--model-name", default=None) or config.getoption(
        "--model", default=None
    )
    env_model = os.environ.get("MODEL_NAME")

    if cmd_model:
        model_name = cmd_model
    elif env_model:
        model_name = env_model
    elif cfg:
        for name, model_cfg in cfg.get("models", {}).items():
            if model_cfg.get("enabled", False):
                model_name = model_cfg.get("name", name)
                break
        if not model_name or model_name == "unknown":
            model_name = cfg.get("default_model", "unknown")

    model_name = sanitize_model_name(model_name)

    model = {
        "name": model_name,
        "display_name": model_name,
        "model_name": model_name,
    }

    if not model:
        return

    # 乐信 L 套件报告（HTML + 汇总 MD + 录制记录 JSON）：
    # - 纯 lexin 运行（_test_results 为空——lexin 不注册进
    #   TEST_CATEGORIES、结果不采集）-> 顶替两份通用 MD 报告；
    # - 混合运行 -> 通用 MD 照旧生成，lexin HTML/MD 额外追加。
    # 浙江讯盟 Z 套件报告（2026-11-16）：同 L 套件口径——纯 zjxm 运行
    # 顶替通用报告；混合运行（zjxm+lexin 或 zjxm+通用用例）时通用报告
    # 照旧生成，zjxm HTML/MD 额外追加。
    # 深空数能 sksn 套件报告（2026-11-17）：同 L/Z 套件口径——纯 sksn
    # 运行顶替通用报告；混合运行时通用报告照旧，sksn HTML/MD 额外追加。
    # 辰希科技 cxkj 套件报告（用户指定 2026-12-01，同 zjxm 构造口径）：
    # 纯 cxkj 运行顶替通用报告；混合运行时通用报告照旧，cxkj HTML/MD
    # 额外追加。
    # 词元探索 cyts AGDC2-98/154/178、共济科技 gjkj AGDC2-151 / 北京九章
    # shjb_k31/shjb_k3 套件报告（同口径 2026-12-01）：纯套件运行顶替通用
    # 报告；混合运行时通用报告照旧，各套件 HTML/MD 额外追加。AGDC2-154
    # 与 AGDC2-151 于 2026-12-10 按同风格接入。
    # Kimi K3.1 思考模式规则核验 kimi_thinking 套件报告（用户指定
    # 2026-12-01，同 cxkj 构造口径）：纯套件运行顶替通用报告；混合
    # 运行时通用报告照旧，kimi_thinking HTML/MD 额外追加。
    # 世捷通网络 sjtw 套件报告（用户指定 2026-12-02，同 cyts 构造口
    # 径）：纯套件运行顶替通用报告；混合运行时通用报告照旧，sjtw
    # HTML/MD 额外追加。
    # 界云网络 jywl 套件报告（用户指定 2026-12-03，同 sjtw 构造口
    # 径）：纯套件运行顶替通用报告；混合运行时通用报告照旧，jywl
    # HTML/MD 额外追加。
    lexin_report = None
    try:
        lexin_report = _generate_lexin_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"乐信 L 套件报告生成失败: {e}")

    zjxm_report = None
    try:
        zjxm_report = _generate_zjxm_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"浙江讯盟 Z 套件报告生成失败: {e}")

    sksn_report = None
    try:
        sksn_report = _generate_sksn_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"深空数能 sksn 套件报告生成失败: {e}")

    sksn171_report = None
    try:
        sksn171_report = _generate_sksn171_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"深空数能 AGDC2-171 套件报告生成失败: {e}")

    jscm59_report = None
    try:
        jscm59_report = _generate_jscm59_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"京视传媒 AGDC2-59 套件报告生成失败: {e}")

    sksn211_report = None
    try:
        sksn211_report = _generate_sksn211_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"深空数能 AGDC2-211 套件报告生成失败: {e}")

    baiz145_report = None
    try:
        baiz145_report = _generate_baiz145_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"白泽 AGDC2-145 套件报告生成失败: {e}")

    jywl99_report = None
    try:
        jywl99_report = _generate_jywl99_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"界云网络 AGDC2-99 套件报告生成失败: {e}")

    jywl207_report = None
    try:
        jywl207_report = _generate_jywl207_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"界云网络 AGDC2-207 套件报告生成失败: {e}")

    jywl220_report = None
    try:
        jywl220_report = _generate_jywl220_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"界云网络 AGDC2-220 套件报告生成失败: {e}")

    zykj225_report = None
    try:
        zykj225_report = _generate_zykj225_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"掌映科技 AGDC2-225 套件报告生成失败: {e}")

    qinga229_report = None
    try:
        qinga229_report = _generate_qinga229_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"清昴 AGDC2-229 套件报告生成失败: {e}")

    pioy230_report = None
    try:
        pioy230_report = _generate_pioy230_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"派欧云 AGDC2-230 套件报告生成失败: {e}")

    k31_files_report = None
    try:
        k31_files_report = _generate_k31_files_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"Kimi Files API 套件报告生成失败: {e}")

    shus224_report = None
    try:
        shus224_report = _generate_shus224_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"数式 AGDC2-224 套件报告生成失败: {e}")

    sksn112_report = None
    try:
        sksn112_report = _generate_sksn112_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"深空数能 AGDC2-112 套件报告生成失败: {e}")

    yqzl_report = None
    try:
        yqzl_report = _generate_yqzl_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"杭州耘擎智联 yqzl 套件报告生成失败: {e}")

    cxkj_report = None
    try:
        cxkj_report = _generate_cxkj_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"辰希科技 cxkj 套件报告生成失败: {e}")

    kimi_thinking_report = None
    try:
        kimi_thinking_report = _generate_kimi_thinking_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"Kimi K3.1 思考模式规则核验套件报告生成失败: {e}")

    cyb165_report = None
    try:
        cyb165_report = _generate_cyb165_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"词元宝 AGDC2-165 套件报告生成失败: {e}")

    fszs160_xmjy161_report = None
    try:
        fszs160_xmjy161_report = _generate_fszs160_xmjy161_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"梵数智算 AGDC2-160 与星冕聚元 AGDC2-161 套件报告生成失败: {e}")

    lty177_report = None
    try:
        lty177_report = _generate_lty177_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"杭州灵通云 AGDC2-177 套件报告生成失败: {e}")

    lxy158_report = None
    try:
        lxy158_report = _generate_lxy158_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"杭州灵通云 AGDC2-158 套件报告生成失败: {e}")

    longh188_report = None
    try:
        longh188_report = _generate_longh188_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"珑琥 AGDC2-188 套件报告生成失败: {e}")

    chxi196_report = None
    try:
        chxi196_report = _generate_chxi196_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"辰希科技 AGDC2-196 套件报告生成失败: {e}")

    zj183_report = None
    try:
        zj183_report = _generate_zj183_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"浙江讯盟 AGDC2-183 XTML 套件报告生成失败: {e}")

    zj185_report = None
    try:
        zj185_report = _generate_zj185_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"AGDC2-185 缓存写入计量套件报告生成失败: {e}")

    altx186_report = None
    try:
        altx186_report = _generate_altx186_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"安通联讯 AGDC2-186 套件报告生成失败: {e}")

    xyg184_report = None
    try:
        xyg184_report = _generate_xyg184_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"象元工坊 AGDC2-184 套件报告生成失败: {e}")

    xyg204_report = None
    try:
        xyg204_report = _generate_xygf204_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"象元工坊 AGDC2-204 套件报告生成失败: {e}")

    ymkj156_report = None
    try:
        ymkj156_report = _generate_ymkj156_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"永沐科技 AGDC2-156 套件报告生成失败: {e}")

    ylkj155_report = None
    try:
        ylkj155_report = _generate_ylkj155_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"云岭科技 AGDC2-155 套件报告生成失败: {e}")

    cyts_report = None
    try:
        cyts_report = _generate_cyts_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"词元探索 cyts 套件报告生成失败: {e}")

    cyts_154_report = None
    try:
        cyts_154_report = _generate_cyts_agdc2_154_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"词元探索 AGDC2-154 套件报告生成失败: {e}")

    cyts_178_report = None
    try:
        cyts_178_report = _generate_cyts_agdc2_178_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"词元探索 AGDC2-178 套件报告生成失败: {e}")

    zxwl205_report = None
    try:
        zxwl205_report = _generate_zxwl205_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"智象未来 AGDC2-205/AGDC2-221 套件报告生成失败: {e}")

    zgyf199_report = None
    try:
        zgyf199_report = _generate_zgyf199_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"中工宇飞 AGDC2-199 套件报告生成失败: {e}")

    huos218_report = None
    try:
        huos218_report = _generate_huos218_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"火山 AGDC2-218 套件报告生成失败: {e}")

    jtzs198_report = None
    try:
        jtzs198_report = _generate_jtzs198_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"九天智算 AGDC2-198 套件报告生成失败: {e}")

    weiy216_report = None
    try:
        weiy216_report = _generate_weiy216_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"唯元 AGDC2-216 套件报告生成失败: {e}")

    hxct182_report = None
    try:
        hxct182_report = _generate_hxct182_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"华信创天 AGDC2-182 套件报告生成失败: {e}")

    gjkj93_report = None
    try:
        gjkj93_report = _generate_gjkj93_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"共济科技 AGDC2-93 套件报告生成失败: {e}")

    gjkj_151_report = None
    try:
        gjkj_151_report = _generate_gjkj_agdc2_151_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"共济科技 AGDC2-151 套件报告生成失败: {e}")

    xmjh174_report = None
    try:
        xmjh174_report = _generate_xmjh174_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"厦门嘉恒 AGDC2-174 套件报告生成失败: {e}")

    xgyj_report = None
    try:
        xgyj_report = _generate_xgyj_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"香港云杰 xgyj 套件报告生成失败: {e}")

    pioy209_report = None
    try:
        pioy209_report = _generate_pioy209_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"派欧云 AGDC2-209 套件报告生成失败: {e}")

    shsh_report = None
    try:
        shsh_report = _generate_shsh_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"数式 shsh 套件报告生成失败: {e}")

    cache_ttl_report = None
    try:
        cache_ttl_report = _generate_cache_ttl_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"缓存 TTL 专项报告生成失败: {e}")

    sjtw_report = None
    try:
        sjtw_report = _generate_sjtw_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"世捷通网络 sjtw 套件报告生成失败: {e}")

    jywl_report = None
    try:
        jywl_report = _generate_jywl_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"界云网络 jywl 套件报告生成失败: {e}")

    whaf175_report = None
    try:
        whaf175_report = _generate_whaf175_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"武汉阿尔法 AGDC2-175 套件报告生成失败: {e}")

    weiy187_report = None
    try:
        weiy187_report = _generate_weiy187_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"唯元 AGDC2-187 套件报告生成失败: {e}")

    weiy169_report = None
    try:
        weiy169_report = _generate_weiy169_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(
            f"唯元 AGDC2-169 套件报告生成失败: {e}")

    weiy_report = None
    try:
        weiy_report = _generate_weiy_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"唯元 weiy 套件报告生成失败: {e}")

    panh_report = None
    try:
        panh_report = _generate_panh_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"磐桓 panh 套件报告生成失败: {e}")

    pioy_report = None
    try:
        pioy_report = _generate_pioy_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"派欧云 pioy 套件报告生成失败: {e}")

    shjb_k31_report = None
    try:
        shjb_k31_report = _generate_shjb_k31_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"北京九章 shjb_k31 套件报告生成失败: {e}")

    shjb_k3_report = None
    try:
        shjb_k3_report = _generate_shjb_k3_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"北京九章 shjb_k3 套件报告生成失败: {e}")

    video_k31_report = None
    try:
        video_k31_report = _generate_video_k31_reports(
            terminalreporter, config, cfg, chip_name, model.get("name"))
    except Exception as e:
        terminalreporter.write_line(f"VM 类视频理解核验套件报告生成失败: {e}")

    if not _test_results:
        if lexin_report:
            html_path, md_path = lexin_report
            terminalreporter.write_sep("=", "乐信 L 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if zjxm_report:
            html_path, md_path = zjxm_report
            terminalreporter.write_sep("=", "浙江讯盟 Z 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if sksn_report:
            html_path, md_path = sksn_report
            terminalreporter.write_sep("=", "深空数能 sksn 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if sksn171_report:
            html_path, md_path = sksn171_report
            terminalreporter.write_sep(
                "=", "深空数能 AGDC2-171 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if jscm59_report:
            html_path, md_path = jscm59_report
            terminalreporter.write_sep(
                "=", "京视传媒 AGDC2-59 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if sksn211_report:
            html_path, md_path = sksn211_report
            terminalreporter.write_sep(
                "=", "深空数能 AGDC2-211 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if baiz145_report:
            html_path, md_path = baiz145_report
            terminalreporter.write_sep("=", "白泽 AGDC2-145 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if jywl99_report:
            html_path, md_path = jywl99_report
            terminalreporter.write_sep(
                "=", "界云网络 AGDC2-99 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if jywl207_report:
            html_path, md_path = jywl207_report
            terminalreporter.write_sep(
                "=", "界云网络 AGDC2-207 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if jywl220_report:
            html_path, md_path = jywl220_report
            terminalreporter.write_sep(
                "=", "界云网络 AGDC2-220 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if zykj225_report:
            html_path, md_path = zykj225_report
            terminalreporter.write_sep(
                "=", "掌映科技 AGDC2-225 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if qinga229_report:
            html_path, md_path = qinga229_report
            terminalreporter.write_sep(
                "=", "清昴 AGDC2-229 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if pioy230_report:
            html_path, md_path = pioy230_report
            terminalreporter.write_sep(
                "=", "派欧云 AGDC2-230 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if k31_files_report:
            html_path, md_path = k31_files_report
            terminalreporter.write_sep("=", "Kimi Files API 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if shus224_report:
            html_path, md_path = shus224_report
            terminalreporter.write_sep(
                "=", "数式 AGDC2-224 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if sksn112_report:
            html_path, md_path = sksn112_report
            terminalreporter.write_sep(
                "=", "深空数能 AGDC2-112 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if yqzl_report:
            html_path, md_path = yqzl_report
            terminalreporter.write_sep("=", "杭州耘擎智联 yqzl 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if cxkj_report:
            html_path, md_path = cxkj_report
            terminalreporter.write_sep("=", "辰希科技 cxkj 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if cyb165_report:
            html_path, md_path = cyb165_report
            terminalreporter.write_sep(
                "=", "词元宝 AGDC2-165 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if fszs160_xmjy161_report:
            html_path, md_path = fszs160_xmjy161_report
            terminalreporter.write_sep(
                "=", "梵数智算 AGDC2-160 与星冕聚元 AGDC2-161 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if lty177_report:
            html_path, md_path = lty177_report
            terminalreporter.write_sep(
                "=", "杭州灵通云 AGDC2-177 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if lxy158_report:
            html_path, md_path = lxy158_report
            terminalreporter.write_sep(
                "=", "杭州灵通云 AGDC2-158 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if longh188_report:
            html_path, md_path = longh188_report
            terminalreporter.write_sep(
                "=", "珑琥 AGDC2-188 图片输入套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if chxi196_report:
            html_path, md_path = chxi196_report
            terminalreporter.write_sep(
                "=", "辰希科技 AGDC2-196 平台差异套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if zj183_report:
            html_path, md_path = zj183_report
            terminalreporter.write_sep(
                "=", "浙江讯盟 AGDC2-183 XTML 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if zj185_report:
            html_path, md_path = zj185_report
            terminalreporter.write_sep(
                "=", "AGDC2-185 缓存写入计量套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if altx186_report:
            html_path, md_path = altx186_report
            terminalreporter.write_sep(
                "=", "安通联讯 AGDC2-186 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if xyg184_report:
            html_path, md_path = xyg184_report
            terminalreporter.write_sep(
                "=", "象元工坊 AGDC2-184 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if xyg204_report:
            html_path, md_path = xyg204_report
            terminalreporter.write_sep(
                "=", "象元工坊 AGDC2-204 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if ymkj156_report:
            html_path, md_path = ymkj156_report
            terminalreporter.write_sep(
                "=", "永沐科技 AGDC2-156 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if ylkj155_report:
            html_path, md_path = ylkj155_report
            terminalreporter.write_sep(
                "=", "云岭科技 AGDC2-155 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if cyts_report:
            html_path, md_path = cyts_report
            terminalreporter.write_sep("=", "词元探索 cyts 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if cyts_154_report:
            html_path, md_path = cyts_154_report
            terminalreporter.write_sep(
                "=", "词元探索 AGDC2-154 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if cyts_178_report:
            html_path, md_path = cyts_178_report
            terminalreporter.write_sep(
                "=", "词元探索 AGDC2-178 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if zxwl205_report:
            html_path, md_path = zxwl205_report
            terminalreporter.write_sep(
                "=", "智象未来 AGDC2-205/AGDC2-221 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if zgyf199_report:
            html_path, md_path = zgyf199_report
            terminalreporter.write_sep(
                "=", "中工宇飞 AGDC2-199 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if huos218_report:
            html_path, md_path = huos218_report
            terminalreporter.write_sep(
                "=", "火山 AGDC2-218 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if jtzs198_report:
            html_path, md_path = jtzs198_report
            terminalreporter.write_sep(
                "=", "九天智算 AGDC2-198 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if weiy216_report:
            html_path, md_path = weiy216_report
            terminalreporter.write_sep(
                "=", "唯元 AGDC2-216 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if hxct182_report:
            html_path, md_path = hxct182_report
            terminalreporter.write_sep(
                "=", "华信创天 AGDC2-182 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if gjkj93_report:
            html_path, md_path = gjkj93_report
            terminalreporter.write_sep("=", "共济科技 AGDC2-93 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if gjkj_151_report:
            html_path, md_path = gjkj_151_report
            terminalreporter.write_sep(
                "=", "共济科技 AGDC2-151 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if xmjh174_report:
            html_path, md_path = xmjh174_report
            terminalreporter.write_sep(
                "=", "厦门嘉恒 AGDC2-174 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if xgyj_report:
            html_path, md_path = xgyj_report
            terminalreporter.write_sep("=", "香港云杰 xgyj 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if pioy209_report:
            html_path, md_path = pioy209_report
            terminalreporter.write_sep("=", "派欧云 AGDC2-209 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if shsh_report:
            html_path, md_path = shsh_report
            terminalreporter.write_sep("=", "数式 shsh 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if cache_ttl_report:
            html_path, md_path = cache_ttl_report
            terminalreporter.write_sep("=", "缓存 TTL 专项测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if sjtw_report:
            html_path, md_path = sjtw_report
            terminalreporter.write_sep("=", "世捷通网络 sjtw 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if jywl_report:
            html_path, md_path = jywl_report
            terminalreporter.write_sep("=", "界云网络 jywl 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if whaf175_report:
            html_path, md_path = whaf175_report
            terminalreporter.write_sep(
                "=", "武汉阿尔法 AGDC2-175 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if weiy187_report:
            html_path, md_path = weiy187_report
            terminalreporter.write_sep(
                "=", "唯元 AGDC2-187 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if weiy169_report:
            html_path, md_path = weiy169_report
            terminalreporter.write_sep(
                "=", "唯元 AGDC2-169 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if weiy_report:
            html_path, md_path = weiy_report
            terminalreporter.write_sep("=", "唯元 weiy 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if panh_report:
            html_path, md_path = panh_report
            terminalreporter.write_sep("=", "磐桓 panh 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if pioy_report:
            html_path, md_path = pioy_report
            terminalreporter.write_sep("=", "派欧云 pioy 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if shjb_k31_report:
            html_path, md_path = shjb_k31_report
            terminalreporter.write_sep("=", "北京九章 shjb_k31 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if shjb_k3_report:
            html_path, md_path = shjb_k3_report
            terminalreporter.write_sep("=", "北京九章 shjb_k3 套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if kimi_thinking_report:
            html_path, md_path = kimi_thinking_report
            terminalreporter.write_sep(
                "=", "Kimi K3.1 思考模式规则核验套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if video_k31_report:
            html_path, md_path = video_k31_report
            terminalreporter.write_sep("=", "VM 类视频理解核验套件测试报告已生成")
            terminalreporter.write_line(f"HTML 报告路径: {html_path}")
            terminalreporter.write_line(f"Markdown 汇总路径: {md_path}")
        if (lexin_report or zjxm_report or sksn_report or sksn171_report or sksn211_report or baiz145_report or jywl99_report or jywl207_report or jywl220_report or sksn112_report
                or yqzl_report or cxkj_report or cyb165_report
                or fszs160_xmjy161_report or lty177_report or lxy158_report or longh188_report or chxi196_report or zj183_report or zj185_report or altx186_report or xyg184_report or xyg204_report or ymkj156_report
                or ylkj155_report or zxwl205_report or zgyf199_report or huos218_report or cyts_report or cyts_154_report or cyts_178_report or gjkj93_report or gjkj_151_report
                or xmjh174_report
                or xgyj_report or pioy209_report or shsh_report
                or cache_ttl_report or shjb_k31_report or shjb_k3_report
                or kimi_thinking_report or sjtw_report or jywl_report
                or whaf175_report or weiy187_report or weiy169_report or weiy_report
                or panh_report or pioy_report or k31_files_report):
            return
        # 非 lexin/zjxm/sksn/yqzl/cxkj/cyts/cyts_154/cyts_178/gjkj_151/xgyj/shsh/cache_ttl/shjb/kimi_thinking 且无采集
        # 结果（如空跑）——落到通用流程兜底

    # 使用公共报告生成器 (保留原有的 Markdown 报告)
    test_date = datetime.now().strftime("%Y-%m-%d")
    test_time = datetime.now().strftime("%H:%M:%S")

    generator = TestReportGenerator("test_reports", config=cfg)
    filepath = generator.generate(
        model,
        _test_results,
        test_date,
        test_time,
        chip_name=chip_name,
        failure_reasons=_failure_reasons,
        test_warnings=_test_warnings,
    )

    # 生成 Allure 汇总报告
    allure_summary_path = None
    try:
        summary_report_dir = (
            config.getoption("--summary-report-dir", default=None) or "allure-report"
        )
        allure_summary_path = generate_allure_summary_report(
            _test_results,
            summary_report_dir,
            model.get("name", "unknown"),
            chip_name,
            config.getoption("--engine", default=None),
            config.getoption("--pd-mode", default=None),
            config.getoption("--tester", default=None),
            cfg,
            failure_reasons=_failure_reasons,
            test_warnings=_test_warnings,
        )
    except Exception as e:
        terminalreporter.write_line(f"Allure 汇总报告生成失败: {e}")

    # 获取pytest实际统计
    stats = terminalreporter.stats
    actual_passed = len(stats.get("passed", []))
    actual_failed = len(stats.get("failed", []))
    actual_skipped = len(stats.get("skipped", []))

    # 获取 allure-results 目录（从 pytest 配置获取实际路径）
    allure_results_dir = (
        config.option.alluredir
        or f"allure-results/{chip_name}/{model.get('name', 'unknown')}"
    )
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    allure_report_dir = (
        f"allure-report/{chip_name}/{model.get('name', 'unknown')}/{timestamp}"
    )

    terminalreporter.write_sep("=", "测试报告已生成")
    terminalreporter.write_line(f"Markdown 报告路径: {filepath}")
    if allure_summary_path:
        terminalreporter.write_line(f"Allure 汇总报告: {allure_summary_path}")
    terminalreporter.write_line(
        f"pytest函数级: 通过 {actual_passed}, 失败 {actual_failed}, 跳过 {actual_skipped}"
    )
    terminalreporter.write_line("")
    terminalreporter.write_line(
        f"生成 Allure HTML 报告: allure generate {allure_results_dir} -o {allure_report_dir} --clean"
    )
    terminalreporter.write_line(f"打开 Allure 报告: allure open {allure_report_dir}")


def _resolve_connectivity_config(session) -> Dict[str, Any]:
    """解析连通性检查所需的 base_url / api_key / model_name

    优先级：
    - base_url: 命令行 --base-url > 环境变量 BASE_URL > config.yaml 启用的 chip
    - api_key:  命令行 --api-key > 环境变量 API_KEY（可为空）
    - model_name: 命令行 --model-name/--model > 环境变量 MODEL_NAME > config.yaml default_model
    """
    cfg = {}
    try:
        cfg = load_config()
    except Exception as e:
        print(f"[连通性检查] 警告: 加载 config.yaml 失败: {e}")

    py_config = session.config

    base_url = py_config.getoption("--base-url", default=None) or os.environ.get(
        "BASE_URL"
    )
    if not base_url:
        for name, chip_cfg in cfg.get("chips", {}).items():
            if isinstance(chip_cfg, dict) and chip_cfg.get("enabled", False):
                base_url = chip_cfg.get("base_url")
                break
            elif chip_cfg is True:
                base_url = ""
                break

    cmd_api_key = py_config.getoption("--api-key", default=None)
    api_key = cmd_api_key if cmd_api_key else os.environ.get("API_KEY", "")

    cmd_model = py_config.getoption(
        "--model-name", default=None
    ) or py_config.getoption("--model", default=None)
    env_model = os.environ.get("MODEL_NAME")
    model_name = cmd_model or env_model or cfg.get("default_model", "qwen35")

    normalized_base_url, api_version = split_base_url(base_url)

    return {
        "base_url": normalized_base_url,
        "api_version": api_version,
        "api_key": api_key or "",
        "model_name": model_name,
    }


def _fail_and_exit(msg: str, code: int = 2) -> None:
    """打印错误消息并直接退出 Python

    使用 os._exit() 而非 pytest.exit()，是为了绕过 pytest 在
    pytest_sessionstart 阶段对 Exit 异常的双重 traceback 输出，
    确保错误信息只打印一次。

    同时将失败原因写入标记文件（路径由 CONNECTIVITY_FAILED_FLAG
    环境变量指定），供 Jenkinsfile 检测并在邮件中提示。
    """
    flag_file = os.environ.get("CONNECTIVITY_FAILED_FLAG", "")
    if flag_file:
        try:
            flag_dir = os.path.dirname(flag_file)
            if flag_dir:
                os.makedirs(flag_dir, exist_ok=True)
            with open(flag_file, "w", encoding="utf-8") as f:
                f.write(msg)
        except Exception:
            pass
    print(f"\n{msg}", file=sys.stderr)
    os._exit(code)


def _run_connectivity_check(session) -> None:
    """在测试运行前执行模型 API 连通性检查

    检查项：
      - 普通模型：POST {base_url}/{api_version}/chat/completions
      - MiniMax-H3 纯视频模型：GET {base_url}/{api_version}/videos，
        仅查询任务列表，空列表同样通过，不创建视频任务。

    api_key 为空时不传 Authorization 头，否则自动添加 Bearer 鉴权。
    检查失败直接退出进程（exit code 2），避免无效用例执行。
    """
    info = _resolve_connectivity_config(session)
    base_url = info["base_url"]
    api_version = info.get("api_version", "v1")
    api_key = info["api_key"]
    model_name = info["model_name"]

    if not base_url:
        print(
            "\n[连通性检查] 跳过: 未配置 BASE_URL（命令行、环境变量、config.yaml 均无）"
        )
        return

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    print("\n=== API 连通性检查 ===")
    print(f"  BASE_URL: {base_url} (端点版本号段: /{api_version})")
    print(f"  MODEL: {model_name}")
    if api_key:
        masked = f"***{api_key[-4:]}" if len(api_key) > 4 else "***"
        print(f"  API_KEY: {masked}")
    else:
        print("  API_KEY: (空, 不携带鉴权头)")

    # 1. 检查 /models
    # models_url = f"{base_url}/v1/models"
    # try:
    #     resp = requests.get(models_url, headers=headers, timeout=10)
    # except requests.exceptions.RequestException as e:
    #     _fail_and_exit(f"ERROR: API 连通性检查失败, 无法访问 {models_url}: {e}")
    #
    # if resp.status_code != 200:
    #     _fail_and_exit(
    #         f"ERROR: API 连通性检查失败, HTTP状态码: {resp.status_code}, URL: {models_url}\n"
    #         f"响应内容: {resp.text[:500]}"
    #     )
    # print(f"  [OK] /models 连通性检查通过, HTTP状态码: {resp.status_code}")

    # MiniMax-H3 为纯视频生成模型，使用只读任务列表检查服务与鉴权连通性。
    if model_name.strip().lower() == "minimax-h3":
        videos_url = f"{base_url}/{api_version}/videos"
        try:
            resp = requests.get(videos_url, headers=headers, timeout=30)
        except requests.exceptions.RequestException as e:
            _fail_and_exit(
                f"ERROR: Videos 接口检查失败, 无法访问 {videos_url}: {e}"
            )

        if resp.status_code != 200:
            _fail_and_exit(
                f"ERROR: Videos 接口检查失败, HTTP状态码: {resp.status_code}, "
                f"URL: {videos_url}\n"
                f"响应内容: {resp.text[:500]}"
            )
        print(f"  [OK] /{api_version}/videos 连通性检查通过, "
              f"HTTP状态码: {resp.status_code}")
        print("=== API 连通性检查完成 ===\n")
        return

    # 其他模型继续检查 /chat/completions
    chat_url = f"{base_url}/{api_version}/chat/completions"
    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": "hello"}],
        "max_tokens": 10,
    }
    try:
        resp = requests.post(chat_url, headers=headers, json=payload, timeout=30)
    except requests.exceptions.RequestException as e:
        _fail_and_exit(
            f"ERROR: Chat Completions 接口检查失败, 无法访问 {chat_url}: {e}"
        )

    if resp.status_code != 200:
        _fail_and_exit(
            f"ERROR: Chat Completions 接口检查失败, HTTP状态码: {resp.status_code}\n"
            f"响应内容: {resp.text[:500]}\n"
            f"提示: 目标服务若使用非 /v1 版本路径（如智谱官方 "
            f"https://open.bigmodel.cn/api/paas/v4），BASE_URL 需以版本号段结尾"
        )
    print(f"  [OK] /chat/completions 连通性检查通过, HTTP状态码: {resp.status_code}")
    print("=== API 连通性检查完成 ===\n")


def pytest_sessionstart(session):
    """pytest 会话开始时执行 API 连通性检查

    不在此处捕获异常: pytest.exit 内部抛出的 _pytest.outcomes.Exit 是
    Exception 的子类，外层再包装一次会导致错误信息被打印两次。
    任何真实的异常将由 pytest 自行输出 traceback。
    """
    _run_connectivity_check(session)
