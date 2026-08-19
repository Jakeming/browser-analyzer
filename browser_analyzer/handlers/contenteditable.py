"""
ContentEditable 处理器
"""
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
import time
from .base import BaseHandler


class ContentEditableHandler(BaseHandler):

    def input_text(self, driver, prompt) -> bool:
        el = self._input_el
        try:
            # 1. 聚焦并清空（确保激活编辑器）
            driver.execute_script("""
                var el = arguments[0];
                el.focus();
                el.click();
                // 彻底清空（包括占位符）
                while (el.firstChild) el.removeChild(el.firstChild);
            """, el)
            time.sleep(0.2)

            # 2. 设置内容并触发完整事件序列
            driver.execute_script("""
                var el = arguments[0];
                var txt = arguments[1];
                
                // 设置文本内容（保留换行等）
                el.innerText = txt;
                
                // 触发各类事件，模拟真实用户输入
                el.dispatchEvent(new FocusEvent('focus', {bubbles: true}));
                el.dispatchEvent(new InputEvent('beforeinput', {
                    bubbles: true,
                    data: txt,
                    inputType: 'insertText'
                }));
                el.dispatchEvent(new InputEvent('input', {
                    bubbles: true,
                    data: txt,
                    inputType: 'insertText'
                }));
                // 模拟输入法结束（composition 事件）
                el.dispatchEvent(new CompositionEvent('compositionstart', {bubbles: true}));
                el.dispatchEvent(new CompositionEvent('compositionend', {
                    bubbles: true,
                    data: txt
                }));
                el.dispatchEvent(new Event('change', {bubbles: true}));
                el.dispatchEvent(new FocusEvent('blur', {bubbles: true}));
                
                // 确保光标位于文本末尾
                var range = document.createRange();
                var sel = window.getSelection();
                if (el.lastChild) {
                    range.setStartAfter(el.lastChild);
                    range.collapse(true);
                } else {
                    range.selectNodeContents(el);
                }
                sel.removeAllRanges();
                sel.addRange(range);
            """, el, prompt)
            time.sleep(0.3)

            # 3. 验证内容是否真正写入
            actual = driver.execute_script("return arguments[0].innerText || arguments[0].textContent;", el)
            if prompt.strip() not in actual:
                print(f"  [WARN] {self.display_name} JS 写入失败，实际内容: '{actual[:50]}'，尝试 send_keys")
                el.clear()
                el.send_keys(prompt)
                time.sleep(0.3)

            return True
        except Exception as e:
            print(f"  [ERROR] {self.display_name} 输入失败: {e}，尝试剪贴板粘贴")
            # 备选方案：剪贴板粘贴
            try:
                driver.execute_script("navigator.clipboard.writeText(arguments[0])", prompt)
                el.click()
                ActionChains(driver).key_down("\ue03d").send_keys("v").key_up("\ue03d").perform()
                time.sleep(0.5)
                return True
            except Exception as e2:
                print(f"  [ERROR] {self.display_name} 剪贴板粘贴失败: {e2}，尝试 send_keys")
                try:
                    el.clear()
                    el.send_keys(prompt)
                    return True
                except:
                    return False

    def submit(self, driver) -> bool:
        # 优先尝试回车提交（对 contenteditable 通常有效）
        try:
            self._input_el.send_keys("\n")
            time.sleep(2)
            el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
            if len(el.text) > 20:
                return True
        except Exception:
            pass

        # 遍历配置的提交选择器
        submit_selectors = [s.strip() for s in self.config.submit_selector.split(",") if s.strip()]
        if not submit_selectors:
            print(f"  [WARN] {self.display_name} 未配置 submit_selector")
            return False

        for sel in submit_selectors:
            try:
                btn = driver.find_element(By.CSS_SELECTOR, sel)
                if not btn.is_displayed() or not btn.is_enabled():
                    continue
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'}); arguments[0].click();", btn)
                time.sleep(2)
                try:
                    el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
                    if len(el.text) > 20:
                        return True
                except Exception:
                    continue
            except Exception:
                continue
        return False

    def get_response(self, driver, timeout=60) -> str:
        """使用基类提供的 DOM 稳定性检测 + 验证码检查"""
        return self._get_response_with_captcha_check(driver, timeout)
