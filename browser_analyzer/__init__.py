"""
browser-analyzer - AI 浏览器分析引擎

通过 Selenium 控制浏览器，向多个 AI 平台自动提问并聚合结果。

用法:
    from browser_analyzer import Analyst

    analyst = Analyst()
    result = analyst.ask("deepseek", "分析一下A股走势")
    print(result.suggestion, result.reason)

    # 批量分析
    results = analyst.ask_all("分析一下A股走势")
"""

from .core import Analyst, AnalysisResult, AnalyzerConfig
from .platforms import AI_PLATFORMS, get_platform

__version__ = "0.1.0"
__all__ = ["Analyst", "AnalysisResult", "AnalyzerConfig", "AI_PLATFORMS", "get_platform"]
