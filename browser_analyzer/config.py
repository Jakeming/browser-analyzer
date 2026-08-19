"""
AI Browser Analyzer - 配置管理

使用 pydantic-settings 实现外部化配置
"""
from dataclasses import dataclass, field
from typing import Optional, List


@dataclass
class AnalyzerConfig:
    """分析器全局配置

    所有配置可通过环境变量或直接传参注入
    """
    # Chrome 配置
    chrome_user_data_dir: str = ""        # 浏览器用户数据目录
    headless: bool = False                # 是否无头模式
    chrome_path: str = ""                 # Chrome 可执行文件路径

    # 各 AI 平台 Cookie 目录
    browser_profile_dir: str = ""         # 浏览器配置文件目录

    # 超时配置
    login_timeout: int = 180              # 登录等待超时（秒）
    response_timeout: int = 300           # 回复等待超时（秒），AI 慢回答一般不超过 5 分钟
    captcha_timeout: int = 60             # 验证码等待超时（秒）

    # NowClipboard JS 路径
    nowclipboard_js: str = ""

    @classmethod
    def from_env(cls) -> "AnalyzerConfig":
        """从环境变量加载配置"""
        import os
        return cls(
            chrome_user_data_dir=os.environ.get("ANALYZER_CHROME_DATA_DIR", ""),
            headless=os.environ.get("ANALYZER_HEADLESS", "0") == "1",
            chrome_path=os.environ.get("ANALYZER_CHROME_PATH", ""),
            browser_profile_dir=os.environ.get("ANALYZER_BROWSER_PROFILE_DIR", ""),
        )
