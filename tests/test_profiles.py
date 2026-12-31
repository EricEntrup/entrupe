from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from entrupe import profiles


def test_portfolios(tmp_path, monkeypatch):
    monkeypatch.setenv("PORTFOLIO_DB", str(tmp_path / "accounts.db"))
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="test")
    app.include_router(profiles.router)
    alex = TestClient(app)
    visitor = TestClient(app)
    creds = {"handle": "alex", "password": "example-password"}
    assert alex.post("/api/accounts/signup", json=creds).status_code == 200
    assert visitor.post("/api/accounts/signup", json=creds).status_code == 409
    assert visitor.get("/api/me").status_code == 401
    body = dict(name="Alex", headline="Engineer", bio="Built search", published=False)
    assert alex.put("/api/me", json=body).is_success
    url = "/api/p/alex"
    assert visitor.get("/p/alex").status_code == 404
    assert visitor.get(url).status_code == 404
    assert visitor.post(url + "/chat", json={"message": "Skills?"}).status_code == 404
    assert visitor.post("/api/accounts/signup", json=dict(creds, handle="jules")).is_success
    assert visitor.put("/api/me", json=dict(body, name="Jules", bio="Private draft")).is_success
    assert alex.put("/api/me", json=dict(body, published=True)).is_success
    assert visitor.get(url).json()["github"] == ""
    assert alex.put("/api/me", json=dict(body, github="javascript:alert(1)")).status_code == 422
    linked = dict(body, published=True, github="alex", linkedin="https://linkedin.com/in/alex")
    assert alex.put("/api/me", json=linked).is_success
    assert visitor.get(url).json()["linkedin"] == "https://www.linkedin.com/in/alex"
    assert visitor.get(url).json()["github"] == "https://github.com/alex"
    assert set(visitor.get(url).json()) == {*body, "handle", "github", "linkedin"}
    page = visitor.get("/p/alex")
    assert 'id="chat-form"' in page.text
    assert "Eric Entrup" not in page.text
    assert "Private draft" not in page.text
    assert visitor.get(url).json()["name"] == "Alex"

    class Model:
        def invoke(self, messages, **kwargs):
            assert "Built search" in str(messages)
            assert "Private draft" not in str(messages)
            return SimpleNamespace(text="Search")

    monkeypatch.setattr(profiles, "openrouter_model", lambda name: Model())
    assert visitor.post(url + "/chat", json={"message": "Skills?"}).json()["response"] == "Search"
    assert alex.put("/api/me", json=body).is_success
    assert visitor.get(url).status_code == 404
    assert alex.post("/api/logout").is_success
    assert alex.get("/api/me").status_code == 401
    assert alex.post("/api/accounts/login", json=creds).json()["bio"] == "Built search"


def test_recovery_and_throttling(tmp_path, monkeypatch):
    monkeypatch.setenv("PORTFOLIO_DB", str(tmp_path / "pilot.db"))
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="test")
    app.include_router(profiles.router)
    client = TestClient(app)
    user = {"handle": "alex", "password": "example-password"}
    code = client.post("/api/accounts/signup", json=user).json()["code"]
    reset = dict(user, password="new-example-password", code=code)
    assert client.post("/api/recover", json=reset).json()["code"] != code
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/recover", json=reset).status_code == 401
    assert client.post("/api/accounts/login", json=user).status_code == 401
    assert client.post("/api/accounts/login", json=dict(user, password=reset["password"])).is_success
    for _ in range(4):
        assert client.post("/api/accounts/login", json=user).status_code == 401
    assert client.post("/api/accounts/login", json=user).status_code == 429
