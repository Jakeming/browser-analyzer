"""
DeepSeek 专用处理器
"""
import time
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from selenium.common.exceptions import StaleElementReferenceException
from .base import BaseHandler


class DeepSeekHandler(BaseHandler):
    """DeepSeek 独立处理器，不受其他平台改动影响"""

    def input_text(self, driver, prompt) -> bool:
        el = self._input_el
        try:
            driver.execute_script("""
                var el=arguments[0],txt=arguments[1];
                el.focus();
                var s=Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype,'value').set;
                if(s){s.call(el,'');s.call(el,txt);el.dispatchEvent(new Event('input',{bubbles:true}));return true;}
                el.value=txt;el.dispatchEvent(new Event('input',{bubbles:true}));return true;
            """, el, prompt)
            return True
        except:
            try:
                el.send_keys(prompt)
                return True
            except:
                return False

    def upload_file(self, driver, file_path) -> bool:
        """DeepSeek 上传：paperclip 上传按钮 → input[type=file]"""
        import time as _time
        from selenium.webdriver.common.by import By

        # 1) 输入框可能已存在
        if self._fill_file_input(driver, "input[type='file']", file_path):
            return True

        # 2) 点击 paperclip 上传按钮（与发送按钮区分：非 .ds-button--primary）
        try:
            btn = driver.find_element(
                By.CSS_SELECTOR, "div.ds-button.ds-button--iconLabelPrimary")
            driver.execute_script(
                "arguments[0].scrollIntoView({block:'center'}); arguments[0].click();", btn)
            _time.sleep(1.5)
        except Exception as e:
            print(f" [WARN] {self.display_name} 点击上传按钮失败: {e}")
            return False

        return self._fill_file_input(driver, "input[type='file']", file_path)

    def submit(self, driver) -> bool:
        self._input_el.send_keys(Keys.RETURN)
        time.sleep(3)
        try:
            el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
            if len(el.text) > 20:
                return True
        except:
            pass
        for sel in [s.strip() for s in self.config.submit_selector.split(",")]:
            try:
                driver.find_element(By.CSS_SELECTOR, sel).click()
                time.sleep(2)
                el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
                if len(el.text) > 20:
                    return True
            except:
                continue
        return False

    def get_response(self, driver, timeout=60) -> str:
        """DeepSeek 专用回复等待：按钮状态 + DOM 稳定性双检测"""
        import time as _time
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.common.exceptions import StaleElementReferenceException

        try:
            resp_el = WebDriverWait(driver, self.config.wait_seconds).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, self.config.response_selector)))
        except Exception:
            print(f" [等待] {self.display_name} 回复元素未出现")
            resp_el = None

        if resp_el is None:
            return None

        MIN_LENGTH = 1
        # 先检查是否已完成
        if self._is_response_finished(driver):
            _time.sleep(5)
            try:
                txt = resp_el.text.strip()
                if len(txt) >= MIN_LENGTH:
                    print(f" [OK] {self.display_name} 初始完成 ({len(txt)}字符)")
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
                        print(f" [回复内容] {self.display_name} {cur}")
                        print(f" [OK] {self.display_name} 按钮完成 ({len(cur)}字符)")
                        return cur
                except:
                    pass

            # DOM 稳定性检测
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
                    print(f" [OK] {self.display_name} DOM稳定 ({len(current_text)}字符)")
                    return current_text
            else:
                stable_count = 0

            last_html = current_html

        try:
            final = resp_el.text.strip()
            if len(final) >= MIN_LENGTH:
                print(f" [超时] {self.display_name} 超时使用 ({len(final)}字符)")
                return final
        except:
            pass
        return None
