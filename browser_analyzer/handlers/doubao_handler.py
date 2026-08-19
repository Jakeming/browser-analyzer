"""
豆包 — 独立处理器
"""
import time
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from selenium.common.exceptions import StaleElementReferenceException
from .base import BaseHandler


class DoubaoHandler(BaseHandler):

    def input_text(self, driver, prompt) -> bool:
        el = self._input_el
        try:
            driver.execute_script("""
                var el=arguments[0],txt=arguments[1],tag=el.tagName.toLowerCase();
                el.focus();
                if(tag==='textarea'){
                    var s=Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype,'value').set;
                    if(s){s.call(el,'');s.call(el,txt);el.dispatchEvent(new Event('input',{bubbles:true}));return true;}
                    el.value=txt;el.dispatchEvent(new Event('input',{bubbles:true}));return true;
                }
                el.textContent=txt;el.dispatchEvent(new Event('input',{bubbles:true}));return true;
            """, el, prompt)
            return True
        except:
            try: el.send_keys(prompt); return True
            except: return False

    def upload_file(self, driver, file_path) -> bool:
        """豆包上传：+ 按钮 → 上传文件或图片 → input[type=file]"""
        import time as _time
        from selenium.webdriver.common.by import By

        # 1) 输入框可能已存在
        if self._fill_file_input(driver, "input[type='file']", file_path):
            return True

        # 2) 点击 + 上传按钮（下拉触发器）
        try:
            btn = driver.find_element(
                By.CSS_SELECTOR, "button[data-slot='dropdown-menu-trigger']")
            driver.execute_script(
                "arguments[0].scrollIntoView({block:'center'}); arguments[0].click();", btn)
            _time.sleep(1.5)
        except Exception as e:
            print(f" [WARN] {self.display_name} 点击上传按钮失败: {e}")
            return False

        # 3) 点击 "上传文件或图片"
        try:
            item = driver.find_element(
                By.XPATH, "//div[@role='menuitem'][contains(., '上传文件或图片')]")
            driver.execute_script(
                "arguments[0].scrollIntoView({block:'center'}); arguments[0].click();", item)
            _time.sleep(2)
        except Exception as e:
            print(f" [WARN] {self.display_name} 点击上传文件或图片失败: {e}")
            return False

        return self._fill_file_input(driver, "input[type='file']", file_path)

    def submit(self, driver) -> bool:
        self._input_el.send_keys(Keys.RETURN); time.sleep(3)
        try:
            el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
            if len(el.text) > 20: return True
        except: pass
        for sel in [s.strip() for s in self.config.submit_selector.split(",")]:
            try:
                driver.find_element(By.CSS_SELECTOR, sel).click(); time.sleep(2)
                el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
                if len(el.text) > 20: return True
            except: continue
        return False

    def get_response(self, driver, timeout=60) -> str:
        """豆包独立回复等待"""
        import time as _time
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.common.exceptions import StaleElementReferenceException

        # 检测豆包图片验证码
        try:
            captcha_el = driver.find_element(By.CSS_SELECTOR, "#captcha_container")
            if captcha_el.is_displayed():
                print("\n [验证码] " + self.display_name + " 遇到图片验证码，请手动完成")
                print(" 请在浏览器中完成图片选择验证，系统将等待 60 秒...")
                for _ in range(30):
                    _time.sleep(2)
                    try:
                        if not driver.find_element(By.CSS_SELECTOR, "#captcha_container").is_displayed():
                            print(" [OK] " + self.display_name + " 验证码已处理")
                            break
                    except:
                        print(" [OK] " + self.display_name + " 验证码已处理")
                        break
                else:
                    print(" [SKIP] " + self.display_name + " 验证码超时")
        except:
            pass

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
                    if len(txt) >= 80: return txt
            except: pass
            return None

        MIN_LENGTH = 1

        if self._is_response_finished(driver):
            _time.sleep(5)
            try:
                txt = resp_el.text.strip()
                if len(txt) >= MIN_LENGTH: return txt
            except: pass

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
                        print(f" [OK] {self.display_name} 按钮完成({len(cur)}字符)")
                        return cur
                except: pass

            try:
                current_html = resp_el.get_attribute("outerHTML")
                current_text = resp_el.text.strip()
            except StaleElementReferenceException:
                try:
                    resp_el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
                    current_html = resp_el.get_attribute("outerHTML")
                    current_text = resp_el.text.strip()
                    last_html = ""; stable_count = 0
                    continue
                except: continue
            except:
                try:
                    resp_el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
                    current_html = resp_el.get_attribute("outerHTML")
                    current_text = resp_el.text.strip()
                except: continue

            if len(current_text) < MIN_LENGTH:
                last_html = current_html; stable_count = 0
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
            final = resp_el.text.strip()
            if len(final) >= MIN_LENGTH:
                print(f" [超时] {self.display_name} 超时({len(final)}字符)")
                return final
        except: pass
        return None
