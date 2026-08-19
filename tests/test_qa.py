"""
/api/ai-qa-ask 和 /api/ai-qa-records 测试
"""
import time
import os
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

# ==========================================
# 1. 辅助函数：放在类外面，避免混淆
# ==========================================

def check_browser_profile_path(path: str):
    """
    独立函数：检查浏览器路径是否可用。
    注意：不要以 test_ 开头，否则 pytest 会把它当测试用例执行。
    """
    print(f" [检查] 正在测试路径: {path}")

    # 确保目录存在
    if not os.path.exists(path):
        try:
            os.makedirs(path, exist_ok=True)
        except Exception as e:
            print(f" [错误] 无法创建目录: {e}")
            return False

    options = Options()
    # 关键：这里传入的是字符串 path，千万不要传 self
    options.add_argument(f"--user-data-dir={path}")
    options.add_argument("--headless")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage") # 解决资源限制问题

    driver = None
    try:
        driver = webdriver.Chrome(options=options)
        driver.get("https://www.baidu.com")
        print(f" [成功] 浏览器启动成功，标题: {driver.title}")
        return True
    except Exception as e:
        print(f" [失败] 启动异常: {e}")
        return False
    finally:
        if driver:
            driver.quit()

# ==========================================
# 2. 测试类
# ==========================================

class TestAsk:
    def test_ask_creates_record(self, client):
        r = client.post("/api/ai-qa-ask", json={"question":"你好","platforms":["deepseek"]})
        assert r.status_code == 200
        d = r.get_json()
        assert d["total"] == 1
        assert d["results"][0]["status"] == "pending"

    def test_ask_multi(self, client):
        r = client.post("/api/ai-qa-ask", json={"question":"测试","platforms":["deepseek","kimi"]})
        assert r.status_code == 200
        assert r.get_json()["total"] == 2

    def test_ask_all_platforms(self, client):
        r = client.post("/api/ai-qa-ask", json={"question":"默认"})
        assert r.status_code == 200
        assert r.get_json()["total"] == 6

    def test_ask_with_prompt(self, client):
        pr = client.post("/api/prompts", json={"name":"分析","content":"请分析"}).get_json()["prompt"]
        r = client.post("/api/ai-qa-ask", json={"question":"A股","platforms":["deepseek"],"prompt_id":pr["id"]})
        assert r.status_code == 200
        recs = client.get("/api/ai-qa-records").get_json()["records"]
        assert len(recs) > 0

    def test_ask_empty(self, client):
        assert client.post("/api/ai-qa-ask", json={"question":"","platforms":["deepseek"]}).status_code == 400

class TestRecords:
    def _create(self, client, n=2, plat="deepseek"):
        for i in range(n):
            client.post("/api/ai-qa-ask", json={"question":f"问题{i}","platforms":[plat]})
        time.sleep(0.2)

    def test_list_empty(self, client):
        assert client.get("/api/ai-qa-records").get_json()["records"] == []

    def test_list_all(self, client):
        self._create(client, 3)
        assert len(client.get("/api/ai-qa-records").get_json()["records"]) == 3

    def test_single_record(self, client):
        self._create(client, 1)
        qid = client.get("/api/ai-qa-records").get_json()["records"][0]["id"]
        r = client.get(f"/api/ai-qa-records/{qid}")
        assert r.status_code == 200
        assert "answers" in r.get_json()["record"]

    def test_not_found(self, client):
        assert client.get("/api/ai-ai-qa-records/9999").status_code == 404

class TestStatus:
    def test_status(self, client):
        r = client.get("/api/status")
        assert r.status_code == 200
        d = r.get_json()
        assert d["service"] == "browser-analyzer"
        assert d["version"] == "0.3.0"
        client.post("/api/prompts", json={"name":"T","content":"C"})
        client.post("/api/ai-qa-ask", json={"question":"Q","platforms":["deepseek"]})
        time.sleep(0.2)
        s = client.get("/api/status").get_json()["stats"]
        assert s["prompts"] == 1
        assert s["qa_count"] == 1

# ==========================================
# 3. 真正的浏览器路径测试用例
# ==========================================

def test_browser_profile_dir_is_valid():
    """
    这是真正的测试用例（以 test_ 开头）。
    它调用外部的 check_browser_profile_path 函数。
    """
    # 获取项目根目录下的 browser_profile 路径
    # 假设 tests 目录在项目根目录下
    project_root = Path(__file__).resolve().parent.parent
    profile_path = str(project_root / "browser_profile")

    # 调用辅助函数检查
    is_ok = check_browser_profile_path(profile_path)

    # 断言检查结果
    assert is_ok, f"浏览器无法启动，路径: {profile_path} 可能有误或被占用"
