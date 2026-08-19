"""
通用 AI 平台处理器
"""
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
import time
from .base import BaseHandler


class TextareaHandler(BaseHandler):

    def input_text(self, driver, prompt) -> bool:
        el = self._input_el
        tag_name = el.tag_name.lower()
        contenteditable = el.get_attribute('contenteditable')

        try:
            if tag_name == 'textarea':
                # 原生 textarea 处理（保留）
                driver.execute_script("""
                    var el=arguments[0],txt=arguments[1];
                    el.focus();
                    var nativeInputValueSetter = Object.getOwnPropertyDescriptor(
                        window.HTMLTextAreaElement.prototype, 'value'
                    ).set;
                    if(nativeInputValueSetter){
                        nativeInputValueSetter.call(el, '');
                        nativeInputValueSetter.call(el, txt);
                    } else {
                        el.value = '';
                        el.value = txt;
                    }
                    el.dispatchEvent(new Event('input', {bubbles: true}));
                    el.dispatchEvent(new Event('change', {bubbles: true}));
                    el.dispatchEvent(new Event('keyup', {bubbles: true}));
                """, el, prompt)
                return True

            elif tag_name == 'input':
                # 原生 input 处理（保留）
                driver.execute_script("""
                    var el=arguments[0],txt=arguments[1];
                    el.focus();
                    var nativeInputValueSetter = Object.getOwnPropertyDescriptor(
                        window.HTMLInputElement.prototype, 'value'
                    ).set;
                    if(nativeInputValueSetter){
                        nativeInputValueSetter.call(el, '');
                        nativeInputValueSetter.call(el, txt);
                    } else {
                        el.value = '';
                        el.value = txt;
                    }
                    el.dispatchEvent(new Event('input', {bubbles: true}));
                    el.dispatchEvent(new Event('change', {bubbles: true}));
                    el.dispatchEvent(new Event('keyup', {bubbles: true}));
                """, el, prompt)
                return True

            elif contenteditable == 'true':
                # 增强的 contenteditable 输入逻辑
                # 1. 聚焦并清空
                driver.execute_script("""
                    var el = arguments[0];
                    el.focus();
                    el.click();
                    while (el.firstChild) el.removeChild(el.firstChild);
                """, el)
                time.sleep(0.2)

                # 2. 设置内容并触发完整事件
                driver.execute_script("""
                    var el = arguments[0];
                    var txt = arguments[1];
                    el.innerText = txt;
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
                    el.dispatchEvent(new CompositionEvent('compositionstart', {bubbles: true}));
                    el.dispatchEvent(new CompositionEvent('compositionend', {
                        bubbles: true,
                        data: txt
                    }));
                    el.dispatchEvent(new Event('change', {bubbles: true}));
                    el.dispatchEvent(new FocusEvent('blur', {bubbles: true}));
                    // 光标置末尾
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

                # 3. 验证
                actual = driver.execute_script("return arguments[0].innerText || arguments[0].textContent;", el)
                if prompt.strip() not in actual:
                    print(f"  [WARN] {self.display_name} contenteditable JS 写入失败，回退到 send_keys")
                    el.clear()
                    el.send_keys(prompt)
                    time.sleep(0.3)
                return True

            else:
                # 其他元素（如普通 div）
                el.clear()
                el.send_keys(prompt)
                return True

        except Exception as e:
            print(f"  [ERROR] {self.display_name} 输入失败: {e}，尝试剪切板或 send_keys")
            # 尝试剪贴板粘贴（对富文本常用）
            try:
                driver.execute_script("navigator.clipboard.writeText(arguments[0])", prompt)
                el.click()
                ActionChains(driver).key_down("\ue03d").send_keys("v").key_up("\ue03d").perform()
                time.sleep(0.5)
                return True
            except:
                try:
                    el.clear()
                    el.send_keys(prompt)
                    return True
                except:
                    return False

    def submit(self, driver) -> bool:
        # 先尝试点击提交按钮（更可靠）
        submit_selectors = [s.strip() for s in self.config.submit_selector.split(",") if s.strip()]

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

        # 如果按钮方式都失败，尝试回车（注意：某些平台回车是换行，不是提交）
        try:
            self._input_el.send_keys(Keys.RETURN)
            time.sleep(3)
            try:
                el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
                if len(el.text) > 20:
                    return True
            except Exception:
                pass
        except Exception:
            pass

        return False

    def get_response(self, driver, timeout=60) -> str:
        """使用基类提供的 DOM 稳定性检测 + 验证码检查"""
        return self._get_response_with_captcha_check(driver, timeout)
