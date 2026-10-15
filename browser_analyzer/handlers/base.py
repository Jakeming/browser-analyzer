""" AI 平台处理器基类 — Template Method 模式 """
import os
from abc import ABC, abstractmethod
from typing import Optional
from dataclasses import dataclass
from selenium.webdriver.common.by import By

@dataclass
class HandlerResult:
    platform: str
    success: bool
    opinion: Optional[object] = None
    error: str = ""
    raw_text: str = ""

class BaseHandler(ABC):
    def __init__(self, config):
        self.config = config
        self.name = config.name
        self.display_name = config.display_name
        # 从 name 推断 platform_type，用于 _is_response_finished 按钮状态检测
        name_to_type = {"deepseek":"deepseek", "kimi":"kimi", "tongyi":"qwen",
                        "yiyan":"wenxin", "doubao":"doubao", "zhipu":"zhipu"}
        self.platform_type = name_to_type.get(self.name)

    @abstractmethod
    def input_text(self, driver, prompt) -> bool:
        ...

    @abstractmethod
    def submit(self, driver) -> bool:
        ...

    @abstractmethod
    def get_response(self, driver, timeout=60) -> str:
        ...

    # ================== 回复结束状态检测（依据实际 HTML） ==================
    def _is_response_finished(self, driver):
        """检测 AI 是否回复结束。True=已完成, False=仍在生成"""
        if not self.platform_type:
            return False

        try:
            # ---------- Kimi ----------
            if self.platform_type == 'kimi':
                elem = driver.find_element(By.CSS_SELECTOR, 'div.send-button-container')
                class_name = elem.get_attribute('class') or ''
                if 'disabled' not in class_name:
                    return True
                return 'stop' not in class_name

            # ---------- 通义千问 ----------
            elif self.platform_type == 'qwen':
                # 生成中：存在可见的"停止回答"按钮 → 未完成；否则视为完成
                try:
                    stops = driver.find_elements(By.CSS_SELECTOR,
                        'button[aria-label*="停止"], button[aria-label*="stop"], button[aria-label*="Stop"]')
                    for s in stops:
                        if s.is_displayed():
                            return False
                except:
                    pass
                return True

            # ---------- DeepSeek ----------
            elif self.platform_type == 'deepseek':
                elem = driver.find_element(By.CSS_SELECTOR, 'div.ds-button')
                class_name = elem.get_attribute('class') or ''
                return 'ds-button--disabled' in class_name

            # ---------- 豆包 ----------
            elif self.platform_type == 'doubao':
                try:
                    elem = driver.find_element(By.CSS_SELECTOR, 'button#flow-end-msg-send')
                    disabled_attr = elem.get_attribute('data-disabled')
                    return disabled_attr == 'false'
                except:
                    return True

            # ---------- 智谱清言 ----------
            elif self.platform_type == 'zhipu':
                try:
                    # 检测发送按钮状态
                    send_btn = driver.find_element(By.CSS_SELECTOR, '.enter.is-main-chat')
                    class_name = send_btn.get_attribute('class') or ''
                    # 如果包含 'searching' 说明正在生成中
                    if 'searching' in class_name:
                        return False
                    # 检查是否有停止按钮（生成中常见）
                    try:
                        stop_btn = driver.find_element(By.CSS_SELECTOR, '.enter.is-main-chat .stop')
                        if stop_btn.is_displayed():
                            return False
                    except:
                        pass
                    return True
                except:
                    return True

            # ---------- 文心一言 ----------
            elif self.platform_type == 'wenxin':
                # 用发送按钮状态：生成中按钮禁用/无 active，完成时可点击
                for sel in [s.strip() for s in (self.config.submit_selector or "").split(",") if s.strip()]:
                    try:
                        btns = driver.find_elements(By.CSS_SELECTOR, sel)
                        for b in btns:
                            if not b.is_displayed():
                                continue
                            disabled = b.get_attribute('disabled') or b.get_attribute('aria-disabled')
                            cls = b.get_attribute('class') or ''
                            if disabled in (None, 'false') and 'disabled' not in cls and 'cursor-not-allowed' not in cls:
                                return True
                    except:
                        continue
                # 兼容旧版 btnContainer 检测
                try:
                    elem = driver.find_element(By.CSS_SELECTOR, 'div.btnContainer__sFTJytvZ')
                    style = elem.get_attribute('style') or ''
                    return 'display: none' not in style
                except:
                    pass
                return False

        except Exception:
            return False

        return False

    # =======================================================

    def validate_response(self, text):
        if not text or len(text.strip()) < 1:
            return False
        lower_text = text[:500].lower()
        error_patterns = [
            ("验证", ["请完成", "需要", "进行", "图片", "拖动", "拼图", "安全"]),
            ("captcha", ["please complete", "verify", "verification", "required"]),
            ("安全验证", []),
            ("请求失败", []),
            ("系统繁忙", []),
        ]
        for keyword, contexts in error_patterns:
            if keyword in lower_text:
                if not contexts:
                    return False
                for ctx in contexts:
                    if ctx in lower_text:
                        return False
        return True

    @staticmethod
    def _check_login_state(driver, config) -> bool:
        """检查登录状态。返回 True 表示需要登录，False 表示已登录"""
        try:
            # ========== 1. 优先检测明确的"已登录"标志 ==========
            logged_in_indicators = [
                ".user-avatar", ".avatar", "[data-testid='user-avatar']",
                ".user-name", ".nickname", ".username",
                "img[alt*='avatar']", "img[src*='avatar']",
                ".user-info", ".profile-icon", ".logged-in",
                # 智谱清言特定
                ".user-avatar-container", ".userinfo",
                # 其他平台
                "._9d8da05", ".userNickname__oha5tbKm",
                ".font-600", ".sidebar-user", ".botHeaderUserImgLeft",
            ]
            for sel in logged_in_indicators:
                try:
                    el = driver.find_element(By.CSS_SELECTOR, sel)
                    if el.is_displayed():
                        return False  # 已登录
                except:
                    pass

            # ========== 2. 检测登录按钮（智谱清言特殊处理） ==========
            if config.name == "zhipu":
                # 智谱清言的登录状态检测
                try:
                    # 检测右上角的"登录"按钮 - 如果存在且可见，说明未登录
                    login_btns = driver.find_elements(By.XPATH, "//button[contains(text(), '登录')]")
                    for btn in login_btns:
                        if btn.is_displayed() and btn.is_enabled():
                            # 检查是否在顶部导航栏（智谱清言的登录按钮通常在右上角）
                            parent_class = btn.find_element(By.XPATH, "..").get_attribute('class') or ''
                            if 'header' in parent_class.lower() or 'nav' in parent_class.lower():
                                return True
                except:
                    pass

            # ========== 3. 通用登录按钮检测 ==========
            login_texts = ["登录", "Sign In", "Log In", "Login", "登录/注册"]
            xpath_conditions = " or ".join([f"contains(text(),'{t}')" for t in login_texts])
            try:
                login_btns = driver.find_elements(By.XPATH, f"//button[{xpath_conditions}] | //a[{xpath_conditions}]")
                for btn in login_btns:
                    if btn.is_displayed() and btn.is_enabled():
                        return True
            except:
                pass

            # ========== 4. 检测登录弹窗/模态框 ==========
            login_modal_selectors = [
                ".login-modal", ".auth-modal", ".signin-modal", "[role='dialog']",
                ".ant-modal", ".ds-sign-in-form-wrapper", ".login-container",
                ".signin-container", ".auth-wrapper", ".passMod_dialog-wrapper",
            ]
            for sel in login_modal_selectors:
                try:
                    modal = driver.find_element(By.CSS_SELECTOR, sel)
                    if modal.is_displayed():
                        return True
                except:
                    pass

            # ========== 5. 检测密码输入框 ==========
            try:
                pwd_inputs = driver.find_elements(By.CSS_SELECTOR, "input[type='password']")
                for inp in pwd_inputs:
                    if inp.is_displayed():
                        return True
            except:
                pass

            # ========== 6. 检测输入框是否可用 ==========
            try:
                el = driver.find_element(By.CSS_SELECTOR, config.prompt_selector)
                if el.is_displayed() and el.is_enabled():
                    return False  # 输入框可用，可能已登录
            except:
                pass

            return False  # 默认假设已登录

        except Exception as e:
            print(f" [WARN] 登录检测异常: {e}")
            return False

    def _wait_login_loop(self, driver) -> bool:
        """登录等待循环，最多 180 秒"""
        import time as _time
        print("\n [!!!!] " + self.display_name + " 需要登录")
        print(" 请在浏览器中完成登录")
        print(" 平台: " + self.display_name + " | " + self.config.url)
        print(" 系统将等待 180 秒，每 5 秒检测一次...")

        waited = 0
        step = 5
        while waited < 180:
            _time.sleep(step)
            waited += step
            if not self._check_login_state(driver, self.config):
                print(" [OK] " + self.display_name + " 登录成功 (" + str(waited) + "s)")
                return True
            if waited % 20 == 0:
                print(" [等待] " + self.display_name + " 已等 " + str(waited) + " 秒...")
        print(" [SKIP] " + self.display_name + " 登录超时 180s")
        return False

    # ================== 文件/图片上传 ==================

    def upload_file(self, driver, file_path) -> bool:
        """默认上传实现：直接查找页面中已有的 input[type='file'] 填入路径。

        各平台若需要点击按钮/菜单打开上传入口，请在子类中覆盖此方法。
        """
        return self._fill_file_input(driver, "input[type='file']", file_path)

    def _fill_file_input(self, driver, selector, file_path) -> bool:
        """向指定 CSS 选择器对应的文件输入框填入本地文件路径（send_keys）。

        优先填写可见输入框，其次隐藏输入框（WebDriver 对 file input 支持隐藏写入）。
        成功判据是 send_keys 不抛异常：多数框架在上传开始后会把 input.value 清空，
        因此不能依赖 value 是否非空来判断，否则会把"已上传"误判为失败而重复上传。
        """
        import time as _time
        from selenium.webdriver.common.by import By

        abs_path = os.path.abspath(file_path)
        base_name = os.path.basename(abs_path)
        try:
            els = driver.find_elements(By.CSS_SELECTOR, selector)
        except Exception as e:
            print(f" [WARN] {self.display_name} 查找文件输入框失败({selector}): {e}")
            return False

        if not els:
            print(f" [WARN] {self.display_name} 未找到文件输入框: {selector}")
            return False

        # 可见的优先，隐藏的兜底
        targets = sorted(els, key=lambda e: 0 if e.is_displayed() else 1)
        for el in targets:
            try:
                el.send_keys(abs_path)
                # send_keys 成功设置文件后不会抛异常；成功一次立即返回，避免重复上传
                _time.sleep(1)
                print(f" [OK] {self.display_name} 文件已写入输入框: {base_name}")
                return True
            except Exception as e:
                print(f" [WARN] {self.display_name} send_keys 失败: {e}")
        return False

    @staticmethod
    def _is_image_file(file_path) -> bool:
        """根据扩展名判断是否为图片文件"""
        return os.path.splitext(file_path or "")[1].lower() in {
            ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".avif",
        }

    def _set_file_via_cdp(self, driver, selector, file_path) -> bool:
        """通过 Chrome DevTools Protocol 直接给 file input 设置文件。

        当普通 send_keys 失效（例如 Radix 动态创建的 file input 定位不到、或系统
        文件选择对话框已弹出）时，用 DOM.setFileInputFiles 从浏览器底层写入文件，
        可关闭系统对话框并触发上传。
        """
        abs_path = os.path.abspath(file_path)
        try:
            doc = driver.execute_cdp_cmd("DOM.getDocument", {"depth": -1})
            root = doc["root"]["nodeId"]
            q = driver.execute_cdp_cmd(
                "DOM.querySelector", {"nodeId": root, "selector": selector})
            node_id = q.get("nodeId")
            if not node_id:
                print(f" [WARN] {self.display_name} CDP 未找到元素: {selector}")
                return False
            driver.execute_cdp_cmd("DOM.setFileInputFiles", {
                "files": [abs_path],
                "nodeId": node_id,
            })
            print(f" [OK] {self.display_name} CDP 设置文件成功: {os.path.basename(abs_path)}")
            return True
        except Exception as e:
            print(f" [WARN] {self.display_name} CDP 设置文件失败: {e}")
            return False

    def _enable_file_chooser_intercept(self, driver) -> bool:
        """启用 Chrome DevTools 文件选择器拦截：点上传时不再弹出系统文件对话框，
        改由 WebDriver/CDP 在浏览器底层处理文件选择（对 Shadow DOM 同样有效）。"""
        try:
            driver.execute_cdp_cmd("Page.setInterceptFileChooserDialog", {"enabled": True})
            print(f" [OK] {self.display_name} 已启用文件选择器拦截")
            return True
        except Exception as e:
            print(f" [WARN] {self.display_name} 启用文件选择器拦截失败: {e}")
            return False

    def _set_file_via_cdp_deep(self, driver, file_path) -> bool:
        """穿透 Shadow DOM，用 CDP 直接给 file input 设置文件（终极兜底）。

        部分 AI 平台把 file input 放在 Shadow DOM 里，普通选择器（含 CDP
        querySelector）找不到，且 DOM 事件拦截对其无效。该方法在页面里递归
        遍历（含 shadowRoot），拿到 file input 引用后调用 DOM.setFileInputFiles
        写入文件，可关闭系统对话框并触发上传。
        """
        abs_path = os.path.abspath(file_path)
        try:
            driver.execute_cdp_cmd("Runtime.evaluate", {"expression": """
                window.__baFindFileInput = function(){
                    var results = [];
                    function walk(root){
                        try {
                            var nodes = root.querySelectorAll ? root.querySelectorAll('input[type="file"]') : [];
                            for (var i = 0; i < nodes.length; i++){ if (nodes[i]) results.push(nodes[i]); }
                            var all = root.querySelectorAll ? root.querySelectorAll('*') : [];
                            for (var j = 0; j < all.length; j++){ if (all[j] && all[j].shadowRoot) walk(all[j].shadowRoot); }
                        } catch(e){}
                    }
                    walk(document);
                    return results.length ? results[results.length - 1] : null;
                };
            """})
            res = driver.execute_cdp_cmd("Runtime.evaluate", {
                "expression": "window.__baFindFileInput()",
            })
            obj = res.get("result", {}).get("objectId")
            if not obj:
                print(f" [WARN] {self.display_name} CDP 深层未找到 file input")
                return False
            node = driver.execute_cdp_cmd("DOM.requestNode", {"objectId": obj})
            node_id = node.get("nodeId")
            if not node_id:
                print(f" [WARN] {self.display_name} CDP 深层无法取得 nodeId")
                return False
            driver.execute_cdp_cmd("DOM.setFileInputFiles", {
                "files": [abs_path],
                "nodeId": node_id,
            })
            print(f" [OK] {self.display_name} CDP(深层) 设置文件成功: {os.path.basename(abs_path)}")
            return True
        except Exception as e:
            print(f" [WARN] {self.display_name} CDP(深层) 设置文件失败: {e}")
            return False

    def _wait_upload_finished(self, driver, timeout=30):
        """等待文件上传完成：发送按钮从禁用变为可用。

        上传模式中 send_keys/CDP 写入文件后，平台要异步上传文件，上传完成前
        发送按钮是禁用的，此时回车/点击无效。这里轮询等待发送按钮可点击。
        """
        import time as _time
        from selenium.webdriver.common.by import By

        _time.sleep(2)  # 先等上传启动

        submit_cfg = (self.config.submit_selector or "").split(",")
        defaults = {
            "deepseek": [".ds-button--primary.ds-button--filled"],
            "kimi": [".send-button-container:not(.disabled)"],
            "tongyi": ["button[aria-label='发送消息']"],
            "yiyan": [".ci-submit-button-ai-active", "#ci-submit-button-ai"],
            "doubao": ["button[type='submit']"],
            "zhipu": [".enter.is-main-chat:not(.searching) .enter-icon-container:not(.empty)"],
        }
        all_sels = [s.strip() for s in submit_cfg if s.strip()] + defaults.get(self.name, [])

        deadline = _time.time() + timeout
        while _time.time() < deadline:
            for sel in all_sels:
                try:
                    btns = driver.find_elements(By.CSS_SELECTOR, sel)
                    for b in btns:
                        if not b.is_displayed():
                            continue
                        disabled = b.get_attribute('disabled')
                        aria_dis = b.get_attribute('aria-disabled')
                        cls = b.get_attribute('class') or ''
                        if disabled in (None, 'false') and aria_dis in (None, 'false') \
                                and 'disabled' not in cls and 'cursor-not-allowed' not in cls:
                            print(f" [OK] {self.display_name} 上传完成，发送按钮可用")
                            return True
                except Exception:
                    continue
            _time.sleep(1)

        print(f" [WARN] {self.display_name} 等待上传完成超时({timeout}s)，尝试直接提交")
        return False

    def _inject_upload_capture(self, driver) -> bool:
        """注入 JS：捕获页面所有 file input（含动态创建、Shadow DOM），拦截其
        click 并记录到 window.__baInputs，供后续 send_keys / CDP 使用。"""
        try:
            driver.execute_script("""
                window.__baInputs = window.__baInputs || [];
                function __baBlock(e){ e.preventDefault(); e.stopPropagation(); }
                function __baReg(el){
                    if (!el || el.__baReg) return;
                    el.__baReg = true;
                    try { el.addEventListener('click', __baBlock, true); } catch(e){}
                    window.__baInputs.push(el);
                }
                function __baScan(root){
                    try {
                        var nodes = root.querySelectorAll ? root.querySelectorAll('input[type="file"]') : [];
                        for (var i = 0; i < nodes.length; i++) __baReg(nodes[i]);
                        var all = root.querySelectorAll ? root.querySelectorAll('*') : [];
                        for (var j = 0; j < all.length; j++){ if (all[j].shadowRoot) __baScan(all[j].shadowRoot); }
                    } catch(e){}
                }
                __baScan(document);
                if (!window.__baObs) {
                    window.__baObs = new MutationObserver(function(muts){
                        muts.forEach(function(m){
                            m.addedNodes.forEach(function(n){
                                if (n.nodeType !== 1) return;
                                if (n.matches && n.matches('input[type="file"]')) __baReg(n);
                                try {
                                    var sub = n.querySelectorAll ? n.querySelectorAll('input[type="file"]') : [];
                                    for (var i = 0; i < sub.length; i++) __baReg(sub[i]);
                                    if (n.shadowRoot) __baScan(n.shadowRoot);
                                } catch(e){}
                            });
                        });
                    });
                    window.__baObs.observe(document.body, {childList: true, subtree: true});
                }
            """)
            return True
        except Exception as e:
            print(f" [WARN] {self.display_name} 注入上传捕获失败: {e}")
            return False

    def _upload_via_pyautogui(self, file_path, wait=2, tabs=3) -> bool:
        """通用系统级文件上传：操作系统文件对话框，用地址栏输入完整路径并回车。

        适用于不使用 HTML file input 的平台（如 showOpenFilePicker）。方案：
        Ctrl+L 聚焦文件对话框地址栏（Windows 原生与 Chrome 选择器均支持），
        输入完整路径 + 回车即可打开文件，不依赖"文件名"输入框焦点。
        """
        import os as _os
        import time as _time
        try:
            import pyautogui
        except ImportError:
            print(f" [WARN] {self.display_name} 未安装 pyautogui，无法系统级上传")
            print(f" [提示] 请运行: pip install pyautogui")
            return False
        try:
            abs_path = _os.path.abspath(file_path)
            _time.sleep(wait)  # 等系统对话框弹出并获得焦点

            # 方案1：Ctrl+L 聚焦地址栏 → 输入完整路径 → 回车
            pyautogui.hotkey('ctrl', 'l')
            _time.sleep(0.3)
            pyautogui.hotkey('ctrl', 'a')
            _time.sleep(0.1)
            pyautogui.write(abs_path, interval=0.01)
            _time.sleep(0.3)
            pyautogui.press('enter')
            _time.sleep(2)

            print(f" [OK] {self.display_name} 系统级上传完成(地址栏): {_os.path.basename(abs_path)}")
            return True
        except Exception as e:
            print(f" [WARN] {self.display_name} 系统级上传失败: {e}")
            return False

    def execute(self, driver, prompt, timeout=90, file_path=None, mode="concat"):
        from browser_analyzer.decision_maker import AiOpinion, extract_suggestion_from_text
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.common.by import By
        import time as _time

        _time.sleep(5)
        try:
            el = WebDriverWait(driver, 20).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, self.config.prompt_selector)))
        except Exception:
            el = None

        # ========== 登录状态检测 ==========
        if el is None or self._check_login_state(driver, self.config):
            print(" [检测] " + self.display_name + " 未登录，进入等待...")
            if not self._wait_login_loop(driver):
                return HandlerResult(self.name, False, error="登录超时")
            try:
                el = driver.find_element(By.CSS_SELECTOR, self.config.prompt_selector)
            except Exception:
                return HandlerResult(self.name, False, error="登录后找不到输入框")
        else:
            print(" [检测] " + self.display_name + " 已登录，直接开始分析")

        # ========== 输入文本 ==========
        self._input_el = el
        try:
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'}); arguments[0].click();", el)
        except Exception:
            try:
                el.click()
            except Exception as e:
                return HandlerResult(self.name, False, error="点击输入框失败: " + str(e))

        # ========== 上传文件/图片（upload 模式） ==========
        upload_ok = False
        if mode == "upload" and file_path and os.path.exists(file_path):
            print(f" [上传] {self.display_name} 开始上传文件: {file_path}")
            upload_ok = self.upload_file(driver, file_path)
            if not upload_ok:
                print(f" [警告] {self.display_name} 文件上传失败，继续尝试直接提问")
        elif mode == "upload" and file_path:
            print(f" [警告] {self.display_name} 文件不存在: {file_path}")

        if not self.input_text(driver, prompt):
            return HandlerResult(self.name, False, error="输入失败")

        # ========== 等待上传完成（文件还在上传时无法提交） ==========
        if upload_ok:
            self._wait_upload_finished(driver, timeout=30)

        # ========== 提交 ==========
        if not self.submit(driver):
            # submit 失败不一定是错误，可能按钮状态变了
            print(" [继续] " + self.display_name + " 提交处理中...")

        # ========== 等待回复 ==========
        text = self.get_response(driver, timeout)
        if text is None:
            return HandlerResult(self.name, False, error="无回复")

        if not self.validate_response(text):
            return HandlerResult(self.name, False, error="回复异常", raw_text=text[:500])

        op = AiOpinion(
            platform=self.name,
            stock_code="",
            suggestion=extract_suggestion_from_text(text),
            score=0,
            reason=text,
            raw_response=text
        )
        return HandlerResult(self.name, True, opinion=op, raw_text=text)

    # def _get_response_with_captcha_check(self, driver, timeout=90):
    #     """等待 AI 回复：按钮状态检测优先，DOM 稳定性兜底"""
    #     import time as _time
    #     from selenium.webdriver.common.by import By
    #     from selenium.webdriver.support.ui import WebDriverWait
    #     from selenium.webdriver.support import expected_conditions as EC
    #     from selenium.common.exceptions import StaleElementReferenceException
    #
    #     # 尝试定位回复元素
    #     try:
    #         resp_el = WebDriverWait(driver, self.config.wait_seconds).until(
    #             EC.presence_of_element_located((By.CSS_SELECTOR, self.config.response_selector)))
    #     except Exception:
    #         resp_el = None
    #
    #     if resp_el is None:
    #         print(" [等待] " + self.display_name + " response元素未出现，进入轮询等待...")
    #
    #     # 合并所有段落元素
    #     if resp_el is not None:
    #         try:
    #             all_els = driver.find_elements(By.CSS_SELECTOR, self.config.response_selector)
    #             if len(all_els) > 1:
    #                 combined = " ".join([el.text.strip() for el in all_els if el.text.strip()])
    #                 if len(combined) > len(resp_el.text.strip()):
    #                     class CombinedText:
    #                         def __init__(self, txt):
    #                             self._txt = txt
    #                         def get_attribute(self, name): return ""
    #                         @property
    #                         def text(self): return self._txt
    #                     resp_el = CombinedText(combined)
    #                     print(" [OK] " + self.display_name + " 合并 " + str(len(all_els)) + " 个段落 (" + str(len(combined)) + " 字符)")
    #         except:
    #             pass
    #
    #     MIN_LENGTH = 1
    #
    #     # 快速检查是否已完成
    #     if self._is_response_finished(driver):
    #         try:
    #             text = resp_el.text.strip()
    #             if len(text) >= MIN_LENGTH:
    #                 _time.sleep(5)
    #                 vtext = resp_el.text.strip()
    #                 if len(vtext) >= len(text):
    #                     print(" [OK] " + self.display_name + " 初始+等待5秒：回复完成 (" + str(len(vtext)) + " 字符)")
    #                     return vtext
    #         except:
    #             pass
    #
    #     _time.sleep(3)
    #     last_html = ""
    #     stable_count = 0
    #     MIN_STABLE = 4
    #
    #     for i in range(timeout // 2):
    #         _time.sleep(2)
    #
    #         if resp_el is None:
    #             try:
    #                 els = driver.find_elements(By.CSS_SELECTOR, self.config.response_selector)
    #                 if els:
    #                     last = els[-1].text.strip()
    #                     if len(last) >= 80:
    #                         resp_el = els[-1]
    #                         print(" [OK] " + self.display_name + " 取末元素(" + str(len(last)) + "字符)")
    #                     else:
    #                         all_text = chr(10).join([e.text.strip() for e in els if e.text.strip()])
    #                         if len(all_text) > len(last):
    #                             class W:
    #                                 def __init__(s, t): s._t = t
    #                                 def get_attribute(s, n): return ""
    #                                 @property
    #                                 def text(s): return s._t
    #                             resp_el = W(all_text)
    #                             print(" [OK] " + self.display_name + " 合并" + str(len(els)) + "段(" + str(len(all_text)) + "字符)")
    #                         else:
    #                             resp_el = els[-1]
    #             except:
    #                 pass
    #             if resp_el is None:
    #                 if self._is_response_finished(driver):
    #                     print(" [等待] " + self.display_name + " 按钮已完成但无response元素，继续等待...")
    #                 continue
    #
    #         if self._is_response_finished(driver):
    #             _time.sleep(5)
    #             try:
    #                 current_text = resp_el.text.strip()
    #                 if len(current_text) >= MIN_LENGTH:
    #                     print(" [OK] " + self.display_name + " 按钮+等待5秒：回复完成 (" + str(len(current_text)) + " 字符)")
    #                     return current_text
    #                 print(" [DBG] " + self.display_name + " 按钮完成但文本仅" + str(len(current_text)) + "字，重新查找元素")
    #                 try:
    #                     els = driver.find_elements(By.CSS_SELECTOR, self.config.response_selector)
    #                     if els:
    #                         parts = [e.text.strip() for e in els if e.text.strip()]
    #                         combined = chr(10).join(parts)
    #                         if len(combined) >= MIN_LENGTH or len(combined) > len(current_text):
    #                             class W:
    #                                 def __init__(s, t): s._t = t
    #                                 def get_attribute(s, n): return ''
    #                                 @property
    #                                 def text(s): return s._t
    #                             resp_el = W(combined)
    #                             print(" [OK] " + self.display_name + " 重合并" + str(len(parts)) + "段(" + str(len(combined)) + "字符)")
    #                             if len(combined) >= MIN_LENGTH:
    #                                 return combined
    #                 except:
    #                     pass
    #                 continue
    #             except:
    #                 pass
    #         else:
    #             stable_count = 0
    #             last_html = ""
    #
    #         try:
    #             current_html = resp_el.get_attribute("outerHTML")
    #             current_text = resp_el.text.strip()
    #         except StaleElementReferenceException:
    #             try:
    #                 resp_el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
    #                 current_html = resp_el.get_attribute("outerHTML")
    #                 current_text = resp_el.text.strip()
    #                 last_html = ""
    #                 stable_count = 0
    #                 continue
    #             except Exception:
    #                 continue
    #         except Exception:
    #             try:
    #                 resp_el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
    #                 current_html = resp_el.get_attribute("outerHTML")
    #                 current_text = resp_el.text.strip()
    #             except Exception:
    #                 continue
    #
    #         if len(current_text) < MIN_LENGTH:
    #             last_html = current_html
    #             stable_count = 0
    #             continue
    #
    #         if current_html == last_html:
    #             stable_count += 1
    #             if stable_count >= MIN_STABLE:
    #                 print(f" [OK] {self.display_name} DOM稳定({len(current_text)}字符)")
    #                 return current_text
    #         else:
    #             stable_count = 0
    #         last_html = current_html
    #
    #     try:
    #         final = resp_el.text.strip()
    #         if len(final) >= MIN_LENGTH:
    #             print(f" [超时] {self.display_name} 超时({len(final)}字符)")
    #             return final
    #     except:
    #         pass
    #     return None
    def _get_response_with_captcha_check(self, driver, timeout=90):
        """等待 AI 回复：按钮状态检测 + 文本稳定性（防误判）"""
        import time as _time
        from selenium.webdriver.common.by import By

        # ---------- 可调参数 ----------
        MIN_VALID_LENGTH = 30  # 最低有效字符数，低于此值不判定结束
        STABLE_THRESHOLD = 4  # 连续稳定次数（每次间隔2秒，共8秒稳定）
        INTERVAL = 2  # 轮询间隔（秒）

        last_text = ""
        stable_count = 0
        start_time = _time.time()

        while _time.time() - start_time < timeout:
            _time.sleep(INTERVAL)

            # 1. 【硬性条件】检测“停止生成”按钮状态
            try:
                if not self._is_response_finished(driver):  # False → 仍在生成
                    stable_count = 0
                    # 更新 last_text 为当前文本，但保持计数归零
                    current = self._get_response_text(driver)
                    if current is not None:
                        last_text = current
                    continue
            except Exception:
                # 检测异常时视为未完成，重置计数
                stable_count = 0
                continue

            # 2. 获取当前回复完整文本（自动合并多个段落）
            current_text = self._get_response_text(driver)
            if current_text is None:
                stable_count = 0
                continue

            # 3. 【硬性条件】内容长度必须 ≥ 最小值
            if len(current_text) < MIN_VALID_LENGTH:
                stable_count = 0
                last_text = current_text
                continue

            # 4. 【稳定性判定】文本内容是否连续不变
            if current_text == last_text:
                stable_count += 1
                if stable_count >= STABLE_THRESHOLD:
                    print(f" [OK] {self.display_name} 回复结束（{len(current_text)} 字符）")
                    return current_text
            else:
                stable_count = 0
                last_text = current_text

        # 超时兜底：返回已有文本（若长度达标）
        final_text = self._get_response_text(driver)
        if final_text and len(final_text) >= MIN_VALID_LENGTH:
            print(f" [超时] {self.display_name} 返回当前文本（{len(final_text)} 字符）")
            return final_text
        return None

    def _get_response_text(self, driver):
        """获取当前回复的完整文本（合并所有匹配选择器的元素）"""
        from selenium.webdriver.common.by import By
        try:
            els = driver.find_elements(By.CSS_SELECTOR, self.config.response_selector)
            if not els:
                return None
            parts = [el.text.strip() for el in els if el.text and el.text.strip()]
            return "\n".join(parts) if parts else None
        except Exception:
            return None