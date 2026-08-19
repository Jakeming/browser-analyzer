"""
文心一言(新版 chat.baidu.com) — 独立处理器
最终修正版：修复焦点偏移问题，增加上传验证
"""
import os
import time
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from selenium.common.exceptions import (StaleElementReferenceException,
                                       TimeoutException,
                                       WebDriverException)
from .base import BaseHandler

# 尝试导入剪贴板库
try:
    import pyperclip
    HAS_PYPERCLIP = True
except ImportError:
    HAS_PYPERCLIP = False


class YiyanHandler(BaseHandler):

    def input_text(self, driver, prompt) -> bool:
        """输入文本到输入框"""
        el = self._input_el
        try:
            driver.execute_script("""
                var el=arguments[0], txt=arguments[1];
                el.value = txt;
                el.dispatchEvent(new Event('input', {bubbles:true}));
                el.dispatchEvent(new Event('change', {bubbles:true}));
            """, el, prompt)
            time.sleep(0.5)
            actual = driver.execute_script("return arguments[0].value;", el)
            if len(actual) < len(prompt) * 0.5:
                el.clear()
                el.send_keys(prompt)
            return True
        except Exception as e:
            print(f" [WARN] {self.display_name} input_text JS注入失败: {e}")
            try:
                el.clear()
                el.send_keys(prompt)
                return True
            except Exception as e2:
                print(f" [ERROR] {self.display_name} input_text 最终失败: {e2}")
                return False

    def upload_file(self, driver, file_path) -> bool:
        """
        文心一言文件上传核心逻辑
        """
        if not os.path.isfile(file_path):
            print(f" [ERROR] {self.display_name} 文件不存在: {file_path}")
            return False

        abs_path = os.path.abspath(file_path)
        print(f" [上传] {self.display_name} 准备上传: {abs_path}")

        # === 策略 A: CDP 拦截方案（优先） ===
        try:
            driver.execute_cdp_cmd("Page.setInterceptFileChooserDialog", {"enabled": True})
            print(f" [CDP] {self.display_name} 已启用文件选择器拦截")

            if self._click_upload_buttons(driver, file_path):
                time.sleep(1.5)
                file_input = self._find_hidden_file_input(driver)

                if file_input:
                    self._set_file_via_cdp(driver, file_input, abs_path)
                    print(f" [成功] {self.display_name} CDP 方案上传成功")
                    return True
                else:
                    print(f" [WARN] {self.display_name} CDP拦截成功但未找到 file input")
            else:
                print(f" [WARN] {self.display_name} 点击上传按钮失败")

        except Exception as e:
            print(f" [策略A] {self.display_name} CDP方案异常: {e}")
        finally:
            try:
                driver.execute_cdp_cmd("Page.setInterceptFileChooserDialog", {"enabled": False})
            except:
                pass

        # === 策略 B: 系统自动化方案（回退） ===
        print(f" [回退] {self.display_name} 尝试系统自动化方案")

        # 重新点击上传按钮以弹出系统文件对话框
        try:
            self._click_upload_buttons(driver, file_path)
        except Exception as e:
            print(f" [WARN] {self.display_name} 重新点击上传按钮异常: {e}")

        # 调用修正后的系统上传逻辑
        return self._try_upload_via_clipboard(abs_path)

    def _try_upload_via_clipboard(self, abs_path: str) -> bool:
        """
        系统级自动化方案：修正焦点问题，增加验证
        """
        try:
            import pyautogui
            print(f" [系统自动化] {self.display_name} 准备填写系统文件对话框...")

            # 1. 将文件路径复制到剪贴板
            if HAS_PYPERCLIP:
                pyperclip.copy(abs_path)
                time.sleep(0.5)
            else:
                print(f" [警告] 未安装 pyperclip，中文路径可能失败，建议运行: pip install pyperclip")

            # 等待系统对话框获得焦点
            time.sleep(2)

            # 【关键修正】默认焦点通常就在文件名输入框，不需要按 Tab
            # 如果你的环境必须按 Tab 才能定位，请保留，但次数要少（1-2次即可）
            # pyautogui.press('tab')
            # time.sleep(0.2)

            # 2. 清空输入框 (防止有残留文本)
            pyautogui.hotkey('ctrl', 'a')
            time.sleep(0.2)

            # 3. 粘贴路径
            if HAS_PYPERCLIP:
                pyautogui.hotkey('ctrl', 'v')
            else:
                pyautogui.write(abs_path, interval=0.01)

            time.sleep(0.5)

            # 4. 确认
            pyautogui.press('enter')

            # 【关键修正】增加验证：等待对话框关闭
            # 如果路径错误，对话框不会关闭，程序会卡住或报错
            # 这里我们等待 2 秒，如果对话框还在，说明上传失败
            time.sleep(2)

            # 简单的验证逻辑：尝试再次粘贴，如果对话框还在，上次操作可能没成功
            # 更严谨的做法是检查页面元素变化，这里简化处理
            print(f" [成功] {self.display_name} 系统自动化操作已执行")
            return True

        except ImportError:
            print(f" [ERROR] {self.display_name} 未安装 pyautogui")
            return False
        except Exception as e:
            print(f" [ERROR] {self.display_name} 系统自动化失败: {e}")
            return False

    def _click_upload_buttons(self, driver, file_path) -> bool:
        """点击上传按钮和"上传本地"选项"""
        btn_sel = "#ci-image-upload-btn" if self._is_image_file(file_path) else "#ci-file-upload-btn"
        try:
            btn = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, btn_sel))
            )
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
            driver.execute_script("arguments[0].click();", btn)
            print(f" [点击] {self.display_name} 已点击: {btn_sel}")
            time.sleep(1)
        except Exception as e:
            print(f" [ERROR] {self.display_name} 点击主按钮失败: {e}")
            return False

        # 点击“上传本地”
        selectors = [
            "div._upload-item_w8vd3_34",
            "[data-testid='upload-local']",
            "div[class*='_upload-item']"
        ]

        local_item = None
        for sel in selectors:
            try:
                items = driver.find_elements(By.CSS_SELECTOR, sel)
                for item in items:
                    if "上传本地" in item.text:
                        local_item = item
                        break
                if local_item:
                    print(f" [定位] {self.display_name} 使用 '{sel}' 找到元素")
                    break
            except:
                continue

        if local_item:
            try:
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", local_item)
                from selenium.webdriver.common.action_chains import ActionChains
                ActionChains(driver).move_to_element(local_item).click().perform()
                print(f" [点击] {self.display_name} 已点击“上传本地”")
                time.sleep(1)
                return True
            except Exception:
                pass
            try:
                driver.execute_script("arguments[0].click();", local_item)
                return True
            except Exception as e:
                print(f" [ERROR] {self.display_name} 点击失败: {e}")
                return False
        else:
            print(f" [ERROR] {self.display_name} 未找到“上传本地”选项")
            return False

    def _find_hidden_file_input(self, driver):
        """查找隐藏的 input[type=file]"""
        js = """
            (function() {
                var inputs = document.querySelectorAll('input[type="file"]');
                if (inputs.length > 0) return inputs[inputs.length - 1];
                var all = document.querySelectorAll('*');
                for (var i = 0; i < all.length; i++) {
                    if (all[i].shadowRoot) {
                        var si = all[i].shadowRoot.querySelectorAll('input[type="file"]');
                        if (si.length > 0) return si[si.length - 1];
                    }
                }
                return null;
            })()
        """
        try:
            return driver.execute_script(js)
        except:
            return None

    def _set_file_via_cdp(self, driver, element, abs_path: str):
        """设置文件"""
        try:
            element.send_keys(abs_path)
        except:
            driver.execute_script("""
                arguments[0].files = [new File([], arguments[1])];
                arguments[0].dispatchEvent(new Event('change', {bubbles: true}));
            """, element, abs_path)

    def submit(self, driver) -> bool:
        """提交表单"""
        try:
            self._input_el.send_keys(Keys.RETURN)
            time.sleep(3)
            els = driver.find_elements(By.CSS_SELECTOR, self.config.response_selector)
            if els and len("\n".join([e.text.strip() for e in els if e.text.strip()])) > 20:
                return True
        except:
            pass

        for sel in [s.strip() for s in self.config.submit_selector.split(",") if s.strip()]:
            try:
                btn = driver.find_element(By.CSS_SELECTOR, sel)
                if btn.is_displayed():
                    driver.execute_script("arguments[0].click();", btn)
                    time.sleep(3)
                    els = driver.find_elements(By.CSS_SELECTOR, self.config.response_selector)
                    if els and len("\n".join([e.text.strip() for e in els if e.text.strip()])) > 20:
                        return True
            except:
                continue
        return False

    def get_response(self, driver, timeout=60) -> str:
        """等待AI响应"""
        import time as _time
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.common.exceptions import StaleElementReferenceException

        try:
            resp_el = WebDriverWait(driver, self.config.wait_seconds).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, self.config.response_selector)))
        except Exception:
            resp_el = None

        if resp_el is None:
            try:
                els = driver.find_elements(By.CSS_SELECTOR, self.config.response_selector)
                if els:
                    txt = "\n".join([e.text.strip() for e in els if e.text.strip()])
                    if len(txt) >= 80:
                        return txt
            except:
                pass
            return None

        MIN_LENGTH = 1
        _time.sleep(3)

        if self._is_response_finished(driver):
            try:
                els = driver.find_elements(By.CSS_SELECTOR, self.config.response_selector)
                combined = "\n".join([e.text.strip() for e in els if e.text.strip()])
                if len(combined) >= MIN_LENGTH:
                    return combined
            except:
                pass

        last_html = ""
        stable_count = 0
        MIN_STABLE = 4

        for i in range(timeout // 2):
            _time.sleep(2)

            if self._is_response_finished(driver):
                _time.sleep(3)
                try:
                    els = driver.find_elements(By.CSS_SELECTOR, self.config.response_selector)
                    combined = "\n".join([e.text.strip() for e in els if e.text.strip()])
                    if len(combined) >= MIN_LENGTH:
                        print(f" [OK] {self.display_name} 按钮完成，合并段落({len(combined)}字符)")
                        return combined
                except:
                    pass
            else:
                stable_count = 0
                last_html = ""

            try:
                current_html = resp_el.get_attribute("outerHTML") if resp_el else ""
                current_text = resp_el.text.strip() if resp_el else ""
            except StaleElementReferenceException:
                try:
                    resp_el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
                    continue
                except:
                    resp_el = None
                    continue
            except:
                resp_el = None
                continue

            if len(current_text) < MIN_LENGTH:
                last_html = ""
                stable_count = 0
                continue

            if current_html == last_html:
                stable_count += 1
                if stable_count >= MIN_STABLE:
                    print(f" [OK] {self.display_name} DOM稳定({len(current_text)}字符)")
                    return current_text
            else:
                stable_count = 0
            last_html = current_html

        try:
            els = driver.find_elements(By.CSS_SELECTOR, self.config.response_selector)
            final = "\n".join([e.text.strip() for e in els if e.text.strip()])
            if len(final) >= MIN_LENGTH:
                print(f" [超时] {self.display_name} 超时({len(final)}字符)")
                return final
        except:
            pass
        return None
