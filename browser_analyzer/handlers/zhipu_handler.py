""" 智谱清言 (ChatGLM) 专用处理器 """
import time
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from selenium.common.exceptions import StaleElementReferenceException
from .base import BaseHandler


class ZhipuHandler(BaseHandler):
    """针对智谱清言 (chatglm.cn) 的专用处理器"""

    def input_text(self, driver, prompt) -> bool:
        el = self._input_el
        try:
            el.clear()
            el.click()
            time.sleep(0.3)
            # 逐字输入并触发事件
            for char in prompt:
                el.send_keys(char)
                time.sleep(0.02)
            # 触发各种事件确保 Vue 响应
            driver.execute_script("""
                var el = arguments[0];
                el.dispatchEvent(new Event('input', {bubbles: true}));
                el.dispatchEvent(new Event('change', {bubbles: true}));
                el.dispatchEvent(new Event('keyup', {bubbles: true}));
                el.dispatchEvent(new Event('compositionstart', {bubbles: true}));
                el.dispatchEvent(new Event('compositionend', {bubbles: true}));
            """, el)
            time.sleep(0.5)
            return True
        except Exception as e:
            print(f" [错误] input_text 失败: {e}")
            return False

    def upload_file(self, driver, file_path) -> bool:
        """智谱清言上传：+ 按钮 → 本地文件选择 → input.el-upload__input"""
        import time as _time
        from selenium.webdriver.common.by import By

        # 1) 输入框可能已存在于 DOM（el-upload 常驻渲染），直接写入
        if self._fill_file_input(driver, "input.el-upload__input[type='file']", file_path):
            return True

        # 2) 点击 + 按钮打开上传弹层
        try:
            btn = driver.find_element(
                By.CSS_SELECTOR, ".upload-image-btn-container, .upload-image-btn")
            driver.execute_script(
                "arguments[0].scrollIntoView({block:'center'}); arguments[0].click();", btn)
            _time.sleep(1.5)
        except Exception as e:
            print(f" [WARN] {self.display_name} 点击上传按钮失败: {e}")

        # 3) 弹层出现后再次尝试写入
        return self._fill_file_input(driver, "input.el-upload__input[type='file']", file_path)

    def submit(self, driver) -> bool:
        print(f" [调试] 进入 submit 方法")
        time.sleep(1)

        # 策略1：等待并点击按钮容器（推荐）
        try:
            btn = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable(
                    (By.CSS_SELECTOR, ".enter.is-main-chat:not(.searching) .enter-icon-container:not(.empty)")
                )
            )
            btn.click()
            print(f" [提交] {self.display_name} 点击发送按钮 (原生click)")
            time.sleep(2)
            return True
        except Exception as e:
            print(f" [调试] 原生click失败: {e}")

        # 策略2：JavaScript 点击容器
        try:
            btn = driver.find_element(By.CSS_SELECTOR,
                ".enter.is-main-chat:not(.searching) .enter-icon-container:not(.empty)")
            driver.execute_script("arguments[0].click();", btn)
            print(f" [提交] {self.display_name} 点击发送按钮 (JS点击)")
            time.sleep(2)
            return True
        except Exception as e:
            print(f" [调试] JS点击失败: {e}")

        # 策略3：点击 img 图标（最后的尝试）
        try:
            img = driver.find_element(By.CSS_SELECTOR,
                ".enter.is-main-chat:not(.searching) .enter-icon-container:not(.empty) img.enter_icon")
            driver.execute_script("arguments[0].click();", img)
            print(f" [提交] {self.display_name} 点击发送图标")
            time.sleep(2)
            return True
        except Exception as e:
            print(f" [调试] 点击图标失败: {e}")

        # 策略4：Enter 键
        try:
            self._input_el.send_keys(Keys.RETURN)
            print(f" [提交] {self.display_name} 使用 Enter 键提交")
            time.sleep(2)
            return True
        except Exception as e:
            print(f" [调试] Enter 提交出错: {e}")

        print(f" [警告] {self.display_name} 所有提交方式均失败")
        return False

    def get_response(self, driver, timeout=90) -> str:
        """等待回复：按钮状态 + DOM 稳定性"""
        try:
            resp_el = WebDriverWait(driver, self.config.wait_seconds).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, self.config.response_selector))
            )
            print(f" [等待] {self.display_name} 找到回复元素")
        except Exception:
            print(f" [等待] {self.display_name} 回复元素未出现")
            resp_el = None

        if resp_el is None:
            return None

        # 1. 快速检查：如果已经完成，直接返回
        if self._is_response_finished(driver):
            time.sleep(3)
            try:
                txt = resp_el.text.strip()
                if len(txt) >= 1:
                    print(f" [OK] {self.display_name} 初始完成 ({len(txt)}字符)")
                    return txt
            except:
                pass

        time.sleep(2)
        last_html = ""
        stable_count = 0
        MIN_STABLE = 4

        for i in range(timeout // 2):
            time.sleep(2)

            # 2. 按钮状态检测
            if self._is_response_finished(driver):
                time.sleep(3)
                try:
                    cur = resp_el.text.strip()
                    if len(cur) >= 1:
                        print(f" [OK] {self.display_name} 按钮完成 ({len(cur)}字符)")
                        return cur
                except:
                    pass

            # 3. DOM 稳定性检测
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

            if len(current_text) < 1:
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
            if len(final) >= 1:
                print(f" [超时] {self.display_name} 超时使用 ({len(final)}字符)")
                return final
        except:
            pass

        print(f" [错误] {self.display_name} 获取回复失败")
        return None