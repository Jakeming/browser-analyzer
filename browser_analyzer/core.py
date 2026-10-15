"""
AI Browser Analyzer - 核心分析引擎

提供标准化的 Analyst 类，支持同步和异步两种调用模式。
"""
import time
import os
import shutil
from typing import Optional, List, Dict
from pathlib import Path

from .config import AnalyzerConfig
from .platforms import AI_PLATFORMS, AiPlatform, get_platform
from .handlers import create_handler
from .decision_maker import AiOpinion, aggregate, extract_suggestion_from_text


class AnalysisResult:
    """单平台分析结果"""
    def __init__(self, platform: str, success: bool, suggestion: str = "",
                 reason: str = "", score: float = 0, error: str = "",
                 raw_text: str = ""):
        self.platform = platform
        self.success = success
        self.suggestion = suggestion
        self.reason = reason
        self.score = score
        self.error = error
        self.raw_text = raw_text

    def to_dict(self) -> dict:
        return {
            "platform": self.platform,
            "success": self.success,
            "suggestion": self.suggestion,
            "reason": self.reason[:200] if self.reason else "",
            "score": self.score,
            "error": self.error,
        }


class Analyst:
    """AI 浏览器分析器主入口

    用法:
        analyst = Analyst()
        result = analyst.ask("deepseek", "分析一下A股走势")
        print(result.suggestion, result.reason)

    批量分析:
        results = analyst.ask_all("分析一下A股走势")
    """

    def __init__(self, config: Optional[AnalyzerConfig] = None, db_path: str = ""):
        self.config = config or AnalyzerConfig.from_env()
        if not db_path:
            db_path = os.environ.get("AI_QUANT_TRADING_DB", "")
            if not db_path:
                for p in ["../ai_quant_trading/data/ai_quant_trading.db",
                          "../ai_quant_trading/data_storage/ai_quant_trading.db"]:
                    if os.path.exists(p):
                        db_path = p
                        break
        self.db_path = db_path
        self._driver = None

    # ==================== 同步接口 ====================

    def ask(self, platform_name: str, prompt: str,
            timeout: Optional[int] = None,
            mode: str = "concat", file_path: Optional[str] = None) -> AnalysisResult:
        """向单个 AI 平台提问，返回分析结果

        mode: "concat"=拼接文件文本提问; "upload"=直接上传文件到 AI 平台
        file_path: 需上传的本地文件路径（mode="upload" 时生效）
        """
        platform = get_platform(platform_name)
        timeout = timeout or self.config.response_timeout
        return self._analyze_platform(platform, prompt, timeout, mode=mode, file_path=file_path)

    def ask_all(self, prompt: str,
                platforms: Optional[List[str]] = None,
                timeout: Optional[int] = None) -> Dict[str, AnalysisResult]:
        """向多个 AI 平台提问，返回 {平台名: 结果}"""
        if platforms is None:
            platforms = [p.name for p in AI_PLATFORMS]
        timeout = timeout or self.config.response_timeout

        results = {}
        for name in platforms:
            try:
                result = self.ask(name, prompt, timeout)
                results[name] = result
            except Exception as e:
                results[name] = AnalysisResult(
                    platform=name, success=False, error=str(e))
        return results

    def ask_with_aggregation(self, prompt: str,
                             platforms: Optional[List[str]] = None,
                             method: str = "weighted") -> dict:
        """向多个 AI 提问并聚合决策"""
        results = self.ask_all(prompt, platforms)

        opinions = []
        for name, r in results.items():
            if r.success:
                opinions.append(AiOpinion(
                    platform=name, stock_code="",
                    suggestion=r.suggestion,
                    score=r.score,
                    reason=r.reason,
                ))

        decision = aggregate(opinions, method=method) if opinions else None

        return {
            "results": {n: r.to_dict() for n, r in results.items()},
            "aggregated": {
                "suggestion": decision.final_suggestion if decision else "N/A",
                "confidence": decision.confidence if decision else "N/A",
                "avg_score": decision.avg_score if decision else 0,
                "positive_count": decision.positive_count if decision else 0,
                "total_count": decision.total_count if decision else 0,
            } if decision else None,
        }

    # ==================== 内部实现 ====================

    def _analyze_platform(self, platform: AiPlatform, prompt: str,
                          timeout: int,
                          mode: str = "concat",
                          file_path: Optional[str] = None) -> AnalysisResult:
        """单平台分析（同步阻塞）"""
        from selenium import webdriver
        from selenium.webdriver.chrome.service import Service
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.common.by import By

        driver = None
        try:
            # 准备浏览器配置
            pdir = self._get_profile_dir(platform.name)
            opts = webdriver.ChromeOptions()
            opts.add_argument("--user-data-dir=" + pdir)
            opts.add_argument("--start-maximized")

            # ========== 反检测配置 ==========
            # 1. 屏蔽自动化提示条和特征
            opts.add_experimental_option("excludeSwitches", ["enable-automation"])
            opts.add_experimental_option("useAutomationExtension", False)

            # 2. 禁用自动化控制标记
            opts.add_argument("--disable-blink-features=AutomationControlled")

            # 3. 模拟真实用户代理
            opts.add_argument(
                "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36"
            )

            # 4. 添加真实浏览器常见的命令行参数
            opts.add_argument("--disable-infobars")
            opts.add_argument("--disable-dev-shm-usage")
            opts.add_argument("--no-sandbox")
            opts.add_argument("--disable-gpu")
            opts.add_argument("--disable-extensions")
            opts.add_argument("--disable-plugins")
            # ========================================

            if self.config.chrome_path:
                opts.binary_location = self.config.chrome_path
            if self.config.headless:
                opts.add_argument("--headless=new")
                opts.add_argument("--window-size=1280,800")

            # ============ ChromeDriver 启动 ============
            # 优先让 Selenium Manager 自动匹配当前 Chrome 版本（避免本地 driver 版本不匹配）
            driver = None
            try:
                print(" [启动] 使用 Selenium Manager 自动匹配 ChromeDriver ...")
                driver = webdriver.Chrome(options=opts)
                print(" [OK] ChromeDriver 自动匹配启动成功")
            except Exception as e:
                print(f" [WARN] 自动匹配失败: {str(e)[:150]}")
                # 回退到本地 / 环境变量指定的 driver
                chromedriver_path = os.environ.get("CHROMEDRIVER_PATH")
                if not chromedriver_path or not os.path.exists(chromedriver_path):
                    project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                    local_driver = os.path.join(project_dir, "chromedriver.exe")
                    if os.path.exists(local_driver):
                        chromedriver_path = local_driver
                if chromedriver_path and os.path.exists(chromedriver_path):
                    service = Service(executable_path=chromedriver_path)
                    driver = webdriver.Chrome(service=service, options=opts)
                    print(f" [OK] 本地 ChromeDriver 启动成功")
                else:
                    raise
            # ========================================

            # ========== 强制最大化窗口 ==========
            # user-data-dir 会让 Chrome 记住上次的窗口位置/大小，--start-maximized
            # 可能被覆盖，这里在启动后强制 maximize（headless 下无需）。
            try:
                if not self.config.headless:
                    driver.maximize_window()
                    print(" [OK] 浏览器窗口已最大化")
            except Exception as e:
                print(f" [WARN] 最大化窗口失败: {e}")
            # ========================================

            # ========== 隐藏自动化特征 ==========
            driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
                "source": """
                    Object.defineProperty(navigator, 'webdriver', {
                        get: () => undefined
                    });
                    Object.defineProperty(navigator, 'plugins', {
                        get: () => [1, 2, 3, 4, 5]
                    });
                    Object.defineProperty(navigator, 'languages', {
                        get: () => ['zh-CN', 'zh', 'en']
                    });
                    window.chrome = { runtime: {} };
                    const originalQuery = window.navigator.permissions.query;
                    window.navigator.permissions.query = (parameters) => (
                        parameters.name === 'notifications' ?
                            Promise.resolve({ state: Notification.permission }) :
                            originalQuery(parameters)
                    );
                """
            })

            # 模拟人类行为（随机鼠标移动和滚动）
            driver.execute_script("""
                function simulateHumanBehavior() {
                    const events = ['mousemove', 'scroll'];
                    const event = events[Math.floor(Math.random() * events.length)];
                    if (event === 'mousemove') {
                        const x = Math.random() * window.innerWidth;
                        const y = Math.random() * window.innerHeight;
                        const mouseEvent = new MouseEvent('mousemove', {
                            view: window,
                            bubbles: true,
                            cancelable: true,
                            clientX: x,
                            clientY: y
                        });
                        document.dispatchEvent(mouseEvent);
                    } else if (event === 'scroll') {
                        window.scrollBy(0, Math.random() * 100 - 50);
                    }
                }
                setInterval(simulateHumanBehavior, Math.random() * 3000 + 2000);
            """)
            # ==========================================

            # 访问目标平台
            print(f" [访问] 正在打开 {platform.display_name} ...")
            driver.get(platform.url)
            time.sleep(5)

            # 等待页面完全加载
            try:
                WebDriverWait(driver, 10).until(
                    lambda d: d.execute_script("return document.readyState") == "complete"
                )
            except:
                pass

            # ============ 注入剪贴板脚本 ============
            if self.config.nowclipboard_js:
                try:
                    driver.execute_script(
                        Path(self.config.nowclipboard_js).read_text(encoding="utf-8"))
                except:
                    pass

            # ============ 创建处理器并执行 ============
            # 注意：验证码检测已移除，完全由 handler.execute() 中的登录检测处理
            handler = create_handler(platform)
            print(f" [检测] 检查 {platform.display_name} 登录状态...")
            r = handler.execute(driver, prompt, timeout=timeout, file_path=file_path, mode=mode)

            if r.success and r.opinion:
                text = r.opinion.reason or r.raw_text or ""
                score = 0
                suggestion = r.opinion.suggestion or extract_suggestion_from_text(text)
                try:
                    from .decision_maker import parse_json_from_response
                    parsed = parse_json_from_response(r.raw_text)
                    if parsed and "candidates" in parsed and len(parsed["candidates"]) > 0:
                        c = parsed["candidates"][0]
                        score = c.get("overall_score", 0)
                        suggestion = c.get("suggestion", suggestion)
                        if c.get("reason"):
                            text = c["reason"]
                except:
                    pass
                return AnalysisResult(
                    platform=platform.name, success=True,
                    suggestion=suggestion, reason=text,
                    score=score, raw_text=r.raw_text,
                )
            else:
                return AnalysisResult(
                    platform=platform.name, success=False,
                    error=r.error or "无回复",
                )

        except Exception as e:
            return AnalysisResult(
                platform=platform.name, success=False,
                error=str(e)[:200],
            )
        finally:
            if driver:
                try:
                    time.sleep(3)
                    driver.quit()
                except:
                    pass

    def _get_profile_dir(self, platform_name: str) -> str:
        """获取浏览器 profile 目录"""
        base = self.config.browser_profile_dir
        if not base:
            base = os.path.join(os.getcwd(), "browser_profile")
        pdir = os.path.join(base, platform_name)
        default_profile = os.path.join(pdir, "Default")
        if not os.path.exists(default_profile):
            src = os.path.join(base, "Default")
            if os.path.exists(src):
                os.makedirs(pdir, exist_ok=True)
                shutil.copytree(src, default_profile,
                    ignore=shutil.ignore_patterns(
                        "Cache", "Code Cache", "GPUCache",
                        "Service Worker", "Crashpad"))
        return pdir
