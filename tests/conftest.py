"""
pytest 配置
"""
import os, sys, tempfile, pytest

_test_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_test_db.close()
os.environ["BA_DB_PATH"] = _test_db.name

for mod in list(sys.modules.keys()):
    if "server" in mod: del sys.modules[mod]

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import server as _server

@pytest.fixture(scope="function")
def app():
    _server.app.config["TESTING"] = True
    return _server.app

@pytest.fixture(scope="function")
def client(app):
    return app.test_client()

@pytest.fixture(scope="function", autouse=True)
def reset_db():
    conn = _server.get_db()
    for t in ["ai_qa_answers", "ai_qa", "ai_prompt", "platforms"]:
        conn.execute(f"DELETE FROM {t}")
    for n,d in [("deepseek","DeepSeek"),("kimi","Kimi"),("tongyi","通义千问"),("yiyan","文心一言"),("doubao","豆包"),("zhipu","智谱清言")]:
        conn.execute("INSERT OR IGNORE INTO platforms(name,display_name) VALUES(?,?)",(n,d))
    conn.commit(); conn.close()
    yield

@pytest.fixture(scope="session", autouse=True)
def cleanup():
    yield
    try: os.unlink(_test_db.name)
    except: pass
