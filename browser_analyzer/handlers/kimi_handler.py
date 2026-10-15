"""
Kimi (Lexical 编辑器) 专用处理器
"""
import time
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from .base import BaseHandler


class KimiHandler(BaseHandler):
    """针对 Kimi Lexical 编辑器的专用处理器"""

    def input_text(self, driver, prompt) -> bool:
        el = self._input_el
        try:
            # Kimi 使用 Lexical 编辑器，标准 JS 写入无效
            # 方法: 聚焦 → 清空 → execCommand → 验证
            driver.execute_script("""
                var el = arguments[0];
                var txt = arguments[1];

                // 1. 聚焦编辑器
                el.focus();
                el.click();

                // 2. 清空已有内容（Lexical 内部用 p 标签）
                var p = el.querySelector('p');
                if (p) {
                    p.innerHTML = '';
                } else {
                    el.innerHTML = '<p></p>';
                    p = el.querySelector('p');
                }

                // 3. 创建文本节点并插入
                var textNode = document.createTextNode(txt);
                p.appendChild(textNode);

                // 4. 触发 Lexical 监听的完整事件序列
                var events = [
                    new FocusEvent('focus', {bubbles: true}),
                    new InputEvent('beforeinput', {
                        bubbles: true,
                        cancelable: true,
                        inputType: 'insertText',
                        data: txt
                    }),
                    new InputEvent('input', {
                        bubbles: true,
                        inputType: 'insertText',
                        data: txt
                    }),
                    new Event('input', {bubbles: true}),
                    new Event('change', {bubbles: true}),
                    new FocusEvent('blur', {bubbles: true})
                ];
                for (var i = 0; i < events.length; i++) {
                    el.dispatchEvent(events[i]);
                }

                return true;
            """, el, prompt)

            # 验证是否写入成功
            time.sleep(0.5)
            actual = driver.execute_script(
                "return arguments[0].innerText || arguments[0].textContent;", el)
            if prompt.strip() in actual:
                return True

            # 降级: 用 execCommand
            print(f"  [WARN] {self.display_name} Lexical JS 写入验证失败，尝试 execCommand")
            driver.execute_script("""
                var el = arguments[0];
                var txt = arguments[1];
                el.focus();
                var sel = window.getSelection();
                var range = document.createRange();
                range.selectNodeContents(el);
                sel.removeAllRanges();
                sel.addRange(range);
                document.execCommand('insertText', false, txt);
            """, el, prompt)
            time.sleep(0.5)
            actual2 = driver.execute_script(
                "return arguments[0].innerText || arguments[0].textContent;", el)
            if prompt.strip() in actual2:
                return True

            # 最终降级: send_keys
            print(f"  [WARN] {self.display_name} execCommand 也失败，回退 send_keys")
            el.clear()
            el.send_keys(prompt)
            return True

        except Exception as e:
            print(f"  [ERROR] {self.display_name} 输入异常: {e}")
            try:
                el.clear()
                el.send_keys(prompt)
                return True
            except:
                return False

    def upload_file(self, driver, file_path) -> bool:
        """Kimi 上传：+ 按钮 → 文件和图片 → input.hidden-input（常驻 DOM）"""
        import time as _time
        from selenium.webdriver.common.by import By

        sel = "label.toolkit-item input[type='file'], input.hidden-input[type='file']"
        # 1) 输入框常驻于弹层内（隐藏），直接写入即可触发文件选择
        if self._fill_file_input(driver, sel, file_path):
            return True

        # 2) 兜底：点击 + 打开工具弹层
        try:
            btn = driver.find_element(By.CSS_SELECTOR, ".toolkit-trigger-btn")
            driver.execute_script(
                "arguments[0].scrollIntoView({block:'center'}); arguments[0].click();", btn)
            _time.sleep(1)
        except Exception as e:
            print(f" [WARN] {self.display_name} 点击工具按钮失败: {e}")

        return self._fill_file_input(driver, sel, file_path)

    def submit(self, driver) -> bool:
        # Kimi: 优先用 Enter 提交（Lexical 支持 Ctrl+Enter）
        # 但先尝试点击发送按钮
        try:
            btn = driver.find_element(By.CSS_SELECTOR, '.send-button-container:not(.disabled) svg')
            if btn.is_displayed():
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'}); arguments[0].click();", btn)
                time.sleep(2)
                try:
                    el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
                    if len(el.text) > 20:
                        return True
                except:
                    pass
        except:
            pass

        # Enter 提交
        for sel in [s.strip() for s in self.config.submit_selector.split(",") if s.strip()]:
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
                except:
                    continue
            except:
                continue

        # 最后尝试 Enter
        try:
            self._input_el.send_keys(Keys.RETURN)
            time.sleep(3)
            try:
                el = driver.find_element(By.CSS_SELECTOR, self.config.response_selector)
                if len(el.text) > 20:
                    return True
            except:
                pass
        except:
            pass
        return False

    def get_response(self, driver, timeout=160) -> str:
        """获取 Kimi 回复：合并回复文本 + 文本稳定判断（含按钮状态诊断）"""
        import time as _time
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC

        # 等待回复元素出现
        try:
            WebDriverWait(driver, self.config.wait_seconds).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, self.config.response_selector)))
        except Exception:
            pass

        MIN_LENGTH = 1
        _time.sleep(3)

        last_len = -1
        no_grow = 0
        MIN_STABLE = 4
        combined = ""

        diag_ts = _time.time()
        for i in range(timeout // 2):
            _time.sleep(2)

            # 诊断：每 30 秒打印一次按钮状态与回复元素数量
            if _time.time() - diag_ts > 30:
                diag_ts = _time.time()
                try:
                    btns = driver.find_elements(By.CSS_SELECTOR, 'div.send-button-container')
                    cls = (btns[0].get_attribute('class') or '') if btns else '(无)'
                    els = driver.find_elements(By.CSS_SELECTOR, self.config.response_selector)
                    print(f" [诊断] Kimi send-button-container={len(btns)} class={cls} 回复元素={len(els)}")
                except Exception as e:
                    print(f" [诊断] Kimi 检测异常: {e}")

            # 合并所有回复元素文本
            try:
                els = driver.find_elements(By.CSS_SELECTOR, self.config.response_selector)
                combined = "\n".join([e.text.strip() for e in els if e.text.strip()])
            except Exception:
                pass

            cur_len = len(combined)
            if cur_len >= MIN_LENGTH:
                if cur_len == last_len:
                    no_grow += 1
                    if no_grow >= MIN_STABLE:
                        print(f" [OK] Kimi 回复稳定({cur_len}字符)")
                        return combined
                else:
                    no_grow = 0
            last_len = cur_len

        if combined:
            print(f" [超时] Kimi 超时({len(combined)}字符)")
            return combined
        return None
