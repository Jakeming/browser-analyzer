"""
/api/prompts CRUD 测试
"""
import pytest

class TestPromptsList:
    def test_empty_list(self, client):
        resp = client.get("/api/prompts")
        assert resp.status_code == 200
        assert resp.get_json() == {"prompts": []}

class TestPromptsCreate:
    def test_create(self, client):
        resp = client.post("/api/prompts", json={"name":"测试","content":"请分析"})
        assert resp.status_code == 201
        d = resp.get_json()["prompt"]
        assert d["name"] == "测试"
        assert d["platform"] == ""

    def test_create_with_platform(self, client):
        resp = client.post("/api/prompts", json={"name":"P","content":"C","platform":"deepseek","category":"分析"})
        assert resp.status_code == 201
        d = resp.get_json()["prompt"]
        assert d["platform"] == "deepseek"
        assert d["category"] == "分析"

    def test_create_missing(self, client):
        assert client.post("/api/prompts", json={"name":"x"}).status_code == 400
        assert client.post("/api/prompts", json={"content":"x"}).status_code == 400

class TestPromptsAll:
    def test_all_empty(self, client):
        d = client.get("/api/prompts/all").get_json()
        assert d == {"prompts": []}

    def test_all_returns_full_list(self, client):
        client.post("/api/prompts", json={"name":"A","content":"C"})
        client.post("/api/prompts", json={"name":"B","content":"D","category":"cat"})
        d = client.get("/api/prompts/all").get_json()
        assert len(d["prompts"]) == 2
        names = {p["name"] for p in d["prompts"]}
        assert names == {"A", "B"}
        # 与分页列表返回的字段保持一致
        assert {"id", "name", "category", "platform"} <= set(d["prompts"][0].keys())

class TestPromptsFull:
    def test_full_cycle(self, client):
        c = client.post("/api/prompts", json={"name":"A","content":"C","category":"cat","platform":"kimi"}).get_json()["prompt"]
        pid = c["id"]
        assert len(client.get("/api/prompts").get_json()["prompts"]) == 1
        u = client.put(f"/api/prompts/{pid}", json={"name":"B","content":"D"}).get_json()["prompt"]
        assert u["name"] == "B"
        assert client.put("/api/prompts/9999", json={"name":"x","content":"y"}).status_code == 404
        client.delete(f"/api/prompts/{pid}")
        assert len(client.get("/api/prompts").get_json()["prompts"]) == 0
