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
            tag = el.tag_name.lower()
            ce = el.get_attribute('contenteditable')

            if tag == 'textarea':
                driver.execute_script("""
                    var el=arguments[0],txt=arguments[1];
                    var s=Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype,'value').set;
                    if(s){s.call(el,'');s.call(el,txt);}
                    el.dispatchEvent(new Event('input',{bubbles:true}));
                    el.dispatchEvent(new Event('change',{bubbles:true}));
                """, el, prompt)
                return True

            if ce == 'true':
                # 新版豆包用 ProseMirror / contenteditable 输入框
                driver.execute_script("""
                    var el=arguments[0], txt=arguments[1];
                    el.focus(); el.click();
                    while (el.firstChild) el.removeChild(el.firstChild);
                    el.innerText = txt;
                    el.dispatchEvent(new FocusEvent('focus', {bubbles:true}));
                    el.dispatchEvent(new InputEvent('beforeinput', {bubbles:true, data:txt, inputType:'insertText'}));
                    el.dispatchEvent(new InputEvent('input', {bubbles:true, data:txt, inputType:'insertText'}));
                    el.dispatchEvent(new CompositionEvent('compositionstart', {bubbles:true}));
                    el.dispatchEvent(new CompositionEvent('compositionend', {bubbles:true, data:txt}));
                    el.dispatchEvent(new Event('change', {bubbles:true}));
                """, el, prompt)
                time.sleep(0.3)
                actual = driver.execute_script("return arguments[0].innerText || arguments[0].textContent;", el)
                if prompt.strip() in actual:
                    return True
                # 回退：JS 清空后 send_keys
                driver.execute_script("while(arguments[0].firstChild) arguments[0].removeChild(arguments[0].firstChild);", el)
                el.send_keys(prompt)
                return True

            # 其他元素
            driver.execute_script("""
                arguments[0].textContent=arguments[1];
                arguments[0].dispatchEvent(new Event('input',{bubbles:true}));
            """, el, prompt)
            return True
        except:
            try: el.send_keys(prompt); return True
            except: return False

    def upload_file(self, driver, file_path) -> bool:
        """豆包上传：+ 按钮 → 上传文件或图片 → file input / pyautogui 多级兜底"""
        import time as _time
        import os as _os
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC

        # 0) 先启用文件选择器拦截 + 注入捕获（必须在点菜单项之前，避免系统对话框弹出）
        self._enable_file_chooser_intercept(driver)
        self._inject_upload_capture(driver)

        # 1) 定位并点击 + 上传按钮：优先按加号图标找内层 button，外层 trigger 兜底
        btn = None
        try:
            btn = driver.execute_script("""
                var bs = document.querySelectorAll('button[data-dbx-name="button"]');
                for (var i=0;i<bs.length;i++){
                    var b = bs[i];
                    if (b.offsetParent === null) continue;
                    var p = b.querySelector('svg path');
                    if (p && p.getAttribute('d') && p.getAttribute('d').indexOf('M12.0005 2.25') === 0) return b;
                }
                return null;
            """)
            if btn is not None:
                print(f" [上传] {self.display_name} 按加号图标定位到上传按钮")
        except Exception:
            btn = None
        # 兜底：外层 trigger 的可见按钮
        if btn is None:
            try:
                btns = driver.find_elements(By.CSS_SELECTOR, "button[data-slot='dropdown-menu-trigger']")
                print(f" [上传] {self.display_name} 找到 {len(btns)} 个 trigger 按钮")
                for b in btns:
                    if b.is_displayed():
                        btn = b
                        break
            except Exception:
                pass
        if btn is None:
            print(f" [WARN] {self.display_name} 找不到上传按钮")
            return False
        try:
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
            from selenium.webdriver.common.action_chains import ActionChains
            ActionChains(driver).move_to_element(btn).click().perform()
            print(f" [上传] {self.display_name} 已点击上传按钮（ActionChains）")
        except Exception:
            try:
                btn.click()
                print(f" [上传] {self.display_name} 已点击上传按钮（原生click）")
            except Exception:
                driver.execute_script("arguments[0].click();", btn)
                print(f" [上传] {self.display_name} 已点击上传按钮（JS click）")
        _time.sleep(1.5)

        # 2) 点击 "上传文件或图片"（多选择器 + 多点击方式）
        item = None
        for sel_xpath in [
            "//div[@role='menuitem'][contains(., '上传文件或图片')]",
            "//*[@role='menuitem'][contains(., '上传文件或图片')]",
        ]:
            try:
                item = WebDriverWait(driver, 5).until(
                    EC.presence_of_element_located((By.XPATH, sel_xpath)))
                if item:
                    break
            except Exception:
                continue
        if item is None:
            print(f" [WARN] {self.display_name} 找不到上传文件或图片菜单项")
            return False
        try:
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", item)
            from selenium.webdriver.common.action_chains import ActionChains
            ActionChains(driver).move_to_element(item).click().perform()
            print(f" [上传] {self.display_name} 已点击上传文件或图片（ActionChains）")
        except Exception:
            try:
                item.click()
            except Exception:
                driver.execute_script("arguments[0].click();", item)
        _time.sleep(2)

        # 3) 启用拦截 + 注入捕获，多策略写入文件
        self._enable_file_chooser_intercept(driver)
        self._inject_upload_capture(driver)
        try:
            WebDriverWait(driver, 5).until(
                lambda d: (d.execute_script("return (window.__baInputs||[]).length") or 0) > 0)
        except Exception:
            pass

        abs_path = _os.path.abspath(file_path)
        if self._fill_file_input(driver, "input[type='file']", abs_path):
            return True
        if self._set_file_via_cdp(driver, "input[type='file']", abs_path):
            return True
        if self._set_file_via_cdp_deep(driver, abs_path):
            return True
        # 系统级兜底（关闭拦截让对话框正常弹出）
        try:
            driver.execute_cdp_cmd("Page.setInterceptFileChooserDialog", {"enabled": False})
        except Exception:
            pass
        return self._upload_via_pyautogui(abs_path, wait=2, tabs=3)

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

        resp_el = None
        try:
            # 等待回复正文容器出现，取最后一个 = 最新回答
            WebDriverWait(driver, self.config.wait_seconds).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, self.config.response_selector)))
            els = driver.find_elements(By.CSS_SELECTOR, self.config.response_selector)
            if els:
                resp_el = els[-1]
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
        _time.sleep(3)

        # 豆包回复含"思考过程 + 正式回复"两段：思考过程的 .md-box-root 文本会短暂
        # 稳定，文本稳定判断会误判。以按钮状态（#flow-end-msg-send 消失=全部完成）
        # 为唯一完成信号，完成后取最新正文返回。
        for i in range(timeout // 2):
            _time.sleep(2)

            if self._is_response_finished(driver):
                _time.sleep(3)
                try:
                    els = driver.find_elements(By.CSS_SELECTOR, self.config.response_selector)
                    if els:
                        txt = els[-1].text.strip()  # 最新正文（正式回复）
                        if len(txt) >= MIN_LENGTH:
                            print(f" [OK] {self.display_name} 按钮完成({len(txt)}字符)")
                            return txt
                except:
                    pass

        # 超时兜底：取最新正文
        try:
            els = driver.find_elements(By.CSS_SELECTOR, self.config.response_selector)
            if els:
                final = els[-1].text.strip()
                if len(final) >= MIN_LENGTH:
                    print(f" [超时] {self.display_name} 超时({len(final)}字符)")
                    return final
        except:
            pass
        return None
