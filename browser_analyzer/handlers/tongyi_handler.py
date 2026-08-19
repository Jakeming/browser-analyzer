"""
通义千问 — 最终可用版本
只使用可靠的方法
"""
import time
import os
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
from .base import BaseHandler


class TongyiHandler(BaseHandler):

    def input_text(self, driver, prompt) -> bool:
        el = self._input_el
        try:
            driver.execute_script("""
                var el=arguments[0],txt=arguments[1];
                el.focus();
                el.innerHTML = '<div><br></div>' + txt;
                var evt = new Event('input', {bubbles:true, cancelable:true});
                el.dispatchEvent(evt);
                var compEnd = new CompositionEvent('compositionend', {bubbles:true, data:txt});
                el.dispatchEvent(compEnd);
                return true;
            """, el, prompt)
            return True
        except:
            try:
                el.send_keys(prompt)
                return True
            except:
                return False

    def upload_file(self, driver, file_path) -> bool:
        """通义千问上传文件（稳定可靠版本）"""
        import time as _time
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.common.action_chains import ActionChains

        print(f"\n{'='*60}")
        print(f" [上传] 文件: {file_path}")
        print(f"{'='*60}")

        # ========== 步骤1: 转换为绝对路径（关键！） ==========
        abs_file_path = self._get_absolute_path(file_path)
        print(f" [路径] 绝对路径: {abs_file_path}")

        # 检查文件是否存在
        if not os.path.exists(abs_file_path):
            print(f" [ERROR] 文件不存在: {abs_file_path}")
            return False

        # 菜单项XPath
        MENU_ITEM_DOC = "//div[@role='menuitem']//span[normalize-space()='上传文档']"
        MENU_ITEM_IMG = "//div[@role='menuitem']//span[normalize-space()='上传图片']"
        MENU_CONTAINER = "div[data-radix-menu-content][data-state='open'][role='menu']"

        # ========== 步骤2: 打开上传菜单 ==========
        try:
            btn = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "button[aria-label='添加附件']"))
            )
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)

            # 检查菜单是否已打开
            menu = None
            try:
                menu = driver.find_element(By.CSS_SELECTOR, MENU_CONTAINER)
            except:
                pass

            if not menu or menu.get_attribute("data-state") != "open":
                ActionChains(driver).move_to_element(btn).click().perform()
                print(" [上传] 点击附件按钮")

            WebDriverWait(driver, 6).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, MENU_CONTAINER))
            )
            _time.sleep(0.5)
            print(" [上传] 菜单已打开")

        except Exception as e:
            print(f" [ERROR] 打开菜单失败: {e}")
            return False

        # ========== 步骤2.5: 拦截 file input 的 click ==========
        # 通义点菜单项时 Radix 会动态创建隐藏的 input[type=file] 并 .click()
        # 弹出 Windows 系统文件选择对话框（原生窗口，Selenium 无法操作）。
        # 用 document 级捕获事件拦截，无论 file input 何时创建，click 都被
        # preventDefault，从根上避免系统对话框弹出。
        try:
            driver.execute_script("""
                (function(){
                    function block(e){ e.preventDefault(); e.stopPropagation(); }
                    document.addEventListener('click', function(e){
                        var t = e.target;
                        if (t && t.tagName === 'INPUT' && t.type === 'file') { block(e); }
                    }, true);
                    var ins = document.querySelectorAll('input[type=file]');
                    for (var i = 0; i < ins.length; i++) {
                        if (!ins[i].__uploadBlocked) {
                            ins[i].__uploadBlocked = true;
                            ins[i].addEventListener('click', block, true);
                        }
                    }
                })();
            """)
        except Exception as e:
            print(f" [WARN] 注入 click 拦截失败: {e}")

        # 启用 Chrome 级文件选择器拦截（从浏览器底层防止系统对话框弹出）
        self._enable_file_chooser_intercept(driver)

        # ========== 步骤3: 点击菜单项 ==========
        is_image = self._is_image_file(file_path)
        menu_text = "上传图片" if is_image else "上传文档"
        menu_xpath = MENU_ITEM_IMG if is_image else MENU_ITEM_DOC

        try:
            item = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, menu_xpath))
            )
            item.click()
            print(f" [上传] 已点击菜单项: {menu_text}")
            _time.sleep(1.0)

        except Exception as e:
            print(f" [ERROR] 点击菜单项失败: {e}")
            return False

        # ========== 步骤4: 上传文件（多策略） ==========
        upload_success = False

        # 策略1: 使用slot选择器
        print(" [策略1] 尝试slot选择器...")
        slot_selectors = [
            "[data-slot='slot:input:addMenu'] input[type='file']",
            "div[data-radix-menu-content] input[type='file']"
        ]

        for selector in slot_selectors:
            try:
                file_input = WebDriverWait(driver, 3).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, selector))
                )
                file_input.send_keys(abs_file_path)
                print(f" [成功] slot选择器: {selector}")
                upload_success = True
                break
            except Exception as e:
                print(f" [失败] {selector}: {str(e)[:100]}")
                continue

        # 策略2: 如果策略1失败，尝试所有file input
        if not upload_success:
            print(" [策略2] 尝试所有file input...")
            try:
                all_inputs = driver.find_elements(By.CSS_SELECTOR, "input[type='file']")
                print(f" [策略2] 找到 {len(all_inputs)} 个file input")

                for idx, file_input in enumerate(all_inputs):
                    try:
                        file_input.send_keys(abs_file_path)
                        print(f" [成功] 第{idx}个input")
                        upload_success = True
                        break
                    except Exception as e:
                        print(f" [失败] input[{idx}]: {str(e)[:100]}")
                        continue

            except Exception as e:
                print(f" [异常] 查找所有input失败: {e}")

        # 策略3: CDP 直接设置文件（普通 DOM）
        if not upload_success:
            print(" [策略3] CDP 设置文件...")
            upload_success = self._set_file_via_cdp(driver, "input[type='file']", abs_file_path)

        # 策略4: CDP 穿透 Shadow DOM 设置文件（终极兜底）
        if not upload_success:
            print(" [策略4] CDP 穿透 Shadow DOM...")
            upload_success = self._set_file_via_cdp_deep(driver, abs_file_path)

        # 策略5: 系统级自动化（pyautogui）——通用兜底，适用于弹系统文件对话框的场景
        if not upload_success:
            print(" [策略5] 系统级自动化 (pyautogui)...")
            upload_success = self._upload_via_pyautogui(abs_file_path, wait=2, tabs=3)

        # 等待上传处理
        if upload_success:
            _time.sleep(2)
            print(f" [完成] 文件已发送")
            return True

        print(f" [ERROR] 上传失败")
        return False

    def _get_absolute_path(self, file_path) -> str:
        """获取绝对路径（Windows兼容）"""
        # 规范化路径
        normalized = os.path.normpath(file_path)

        # 如果已经是绝对路径，直接返回
        if os.path.isabs(normalized):
            return normalized

        # Windows系统：处理 \ 开头的路径
        if file_path.startswith('\\'):
            # 获取当前工作目录的盘符
            cwd = os.getcwd()
            drive = os.path.splitdrive(cwd)[0]  # 如 'C:'

            # 构建绝对路径
            # \tmp\... -> C:\tmp\...
            absolute = drive + normalized
            return absolute

        # 其他情况：转换为绝对路径
        return os.path.abspath(normalized)

    def submit(self, driver) -> bool:
        """提交"""
        try:
            self._input_el.send_keys(Keys.RETURN)
            print(" [提交] 回车提交")
            return True
        except:
            pass

        for sel in [s.strip() for s in self.config.submit_selector.split(",") if s.strip()]:
            try:
                btn = driver.find_element(By.CSS_SELECTOR, sel)
                if btn.is_displayed():
                    driver.execute_script("""
                        var btn = arguments[0];
                        btn.removeAttribute('disabled');
                        btn.classList.remove('cursor-not-allowed');
                        btn.click();
                    """, btn)
                    print(f" [提交] 点击按钮提交: {sel}")
                    return True
            except:
                continue
        return False

    def get_response(self, driver, timeout=60) -> str:
        """获取响应"""
        import time as _time
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.common.exceptions import StaleElementReferenceException

        resp_el = None
        for sel in [s.strip() for s in self.config.response_selector.split(",") if s.strip()]:
            try:
                resp_el = WebDriverWait(driver, self.config.wait_seconds).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, sel)))
                if resp_el:
                    break
            except:
                continue

        if resp_el is None:
            try:
                els = driver.find_elements(By.CSS_SELECTOR, ".qk-md-paragraph .qk-md-text.complete")
                if els:
                    txt = "\n".join([e.text.strip() for e in els if e.text.strip()])
                    if len(txt) >= 80:
                        return txt
            except:
                pass
            return None

        MIN_LENGTH = 1

        if self._is_response_finished(driver):
            _time.sleep(5)
            try:
                txt = resp_el.text.strip()
                if len(txt) >= MIN_LENGTH:
                    return txt
            except:
                pass

        _time.sleep(3)
        last_html = ""
        stable_count = 0
        MIN_STABLE = 4

        for i in range(timeout // 2):
            _time.sleep(2)

            if self._is_response_finished(driver):
                _time.sleep(5)
                try:
                    cur = resp_el.text.strip()
                    if len(cur) >= MIN_LENGTH:
                        print(f" [OK] 响应完成({len(cur)}字符)")
                        return cur
                except:
                    pass

            try:
                current_html = resp_el.get_attribute("outerHTML")
                current_text = resp_el.text.strip()
            except StaleElementReferenceException:
                try:
                    resp_el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
                    current_html = resp_el.get_attribute("outerHTML")
                    current_text = resp_el.text.strip()
                    last_html = ""
                    stable_count = 0
                    continue
                except:
                    continue
            except:
                try:
                    resp_el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
                    current_html = resp_el.get_attribute("outerHTML")
                    current_text = resp_el.text.strip()
                except:
                    continue

            if len(current_text) < MIN_LENGTH:
                last_html = current_html
                stable_count = 0
                continue

            if current_html == last_html:
                stable_count += 1
                if stable_count >= MIN_STABLE:
                    print(f" [OK] DOM稳定({len(current_text)}字符)")
                    return current_text
            else:
                stable_count = 0
            last_html = current_html

        return None

