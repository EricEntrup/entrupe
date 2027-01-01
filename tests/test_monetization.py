import hashlib
import hmac
import json
from time import time
from uuid import uuid4

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from entrupe import billing, profiles, usage


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PORTFOLIO_DB", str(tmp_path / "plans.db"))
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_mock")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_mock")
    monkeypatch.setenv("STRIPE_TEST_EMAILS", "demo@example.org")
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="test-only")
    app.include_router(profiles.router)
    c = TestClient(app)
    with profiles.database() as db:
        salt = b"example"
        db.execute(
            "INSERT INTO portfolios(handle,salt,digest,name) VALUES(?,?,?,?)",
            ("demo", salt, profiles.password_hash("testing-only-123", salt), "Demo"),
        )
        db.execute(
            "INSERT INTO emails(handle,address) VALUES('demo','demo@example.org')"
        )
    assert c.post(
        "/api/accounts/login",
        json={"email": "demo@example.org", "password": "testing-only-123"},
    ).is_success
    return c


def post_event(client, kind, obj, valid=True):
    event = {
        "type": kind,
        "id": uuid4().hex,
        "livemode": False,
        "data": {"object": obj},
    }
    body = json.dumps(event).encode()
    stamp = str(int(time()))
    sig = hmac.new(
        b"whsec_mock", stamp.encode() + b"." + body, hashlib.sha256
    ).hexdigest()
    headers = {
        "stripe-signature": "t=" + stamp + ",v1=" + (sig if valid else "invalid")
    }
    return client.post("/api/billing/webhook", content=body, headers=headers)


def purchase(client, monkeypatch, sku):
    sub = {
        "id": "sub_test",
        "customer": "cus_test",
        "status": "active",
        "current_period_end": int(time()) + 600,
    }
    session = {
        "customer": "cus_test",
        "payment_status": "paid",
        "currency": "usd",
        "id": "cs_mock",
        "payment_intent": "pi_test",
    }
    if sku == "pro":
        session["subscription"] = sub["id"]

    def fake(path, fields=None, key=None):
        if path == "customers":
            return {"id": "cus_test"}
        if path.startswith("checkout/sessions/"):
            return {"status": "complete"}
        if path.startswith("subscriptions/"):
            return sub
        assert path == "checkout/sessions"
        assert fields["managed_payments[enabled]"] == "false"
        assert fields["payment_method_types[0]"] == "card"
        session.update(
            client_reference_id=fields["client_reference_id"],
            amount_total=fields["line_items[0][price_data][unit_amount]"],
        )
        return {"id": session["id"], "url": "https://checkout.stripe.com/test"}

    monkeypatch.setattr(billing, "stripe", fake)
    assert client.post("/api/billing/checkout/" + sku).is_success
    assert client.post("/api/billing/checkout/" + sku).status_code == 409
    assert (
        post_event(client, "checkout.session.completed", session, False).status_code
        == 400
    )
    assert not client.get("/api/billing").json()["pro"]
    for _ in range(2):
        assert post_event(client, "checkout.session.completed", session).is_success
    return sub


def test_free(client, monkeypatch):
    assert client.get("/pricing").is_success
    assert client.get("/api/billing/report").status_code == 403
    monkeypatch.delenv("STRIPE_TEST_EMAILS")
    assert client.post("/api/billing/checkout/pack").status_code == 403
    assert client.put("/api/billing/brand", json={"label": "X"}).status_code == 402
    with pytest.raises(HTTPException):
        with usage.track("demo", "private"):
            pass
    with usage.track("demo", "public", "thread1"):
        with usage.public_resume():
            pass
    with usage.track("demo", "resume"):
        pass
    with pytest.raises(HTTPException):
        with usage.track("demo", "resume"):
            pass
    assert client.get("/api/billing").json()["usage"] == {
        "public": 1,
        "resume": 1,
        "visitor_resume": 1,
    }
    assert client.post(
        "/api/account/username",
        json={"password": "testing-only-123", "username": "other"},
    ).is_success
    assert client.get("/api/billing").json()["usage"]["resume"] == 1
    client.post("/api/logout")
    assert client.get("/api/billing").status_code == 401


def test_pack(client, monkeypatch):
    purchase(client, monkeypatch, "pack")
    with usage.track("demo", "resume"):
        pass
    with pytest.raises(RuntimeError):
        with usage.track("demo", "resume"):
            raise RuntimeError()
    assert client.get("/api/billing").json()["credits"] == 3
    with usage.track("demo", "resume"):
        pass
    assert client.get("/api/billing").json()["credits"] == 2
    assert post_event(
        client, "charge.refunded", dict(payment_intent="pi_test", refunded=True)
    ).is_success
    assert client.get("/api/billing").json()["credits"] == 0


def test_pro(client, monkeypatch):
    sub = purchase(client, monkeypatch, "pro")
    assert client.get("/api/billing").json()["pro"]
    assert client.put("/api/billing/brand", json={"label": "Demo"}).is_success
    assert (
        client.post(
            "/api/account/delete",
            json={"password": "testing-only-123", "confirmation": "demo"},
        ).status_code
        == 409
    )
    sub.update(status="canceled")
    assert post_event(client, "customer.subscription.deleted", sub).is_success
    assert not client.get("/api/billing").json()["pro"]


def test_founding(client, monkeypatch):
    purchase(client, monkeypatch, "founding")
    result = client.get("/api/billing").json()
    assert result["founding"] and result["seats"] == 99
    with profiles.database() as db:
        for _ in range(99):
            db.execute(
                "INSERT INTO orders(id,sku,status,mode) VALUES(?,'founding','paid','test')",
                (uuid4().hex,),
            )
        assert billing.remaining(db) == 0


def test_meter_and_report(client, monkeypatch):
    from langchain_core.messages import AIMessage
    from langchain_core.outputs import ChatGeneration, LLMResult

    monkeypatch.setenv("BILLING_REPORT_EMAIL", "demo@example.org")
    with usage.track("demo", "knowledge"):
        for info in [{"cost": 0.001}, {}]:
            result = LLMResult(
                generations=[[ChatGeneration(message=AIMessage(content=""))]],
                llm_output={
                    "model_name": "example",
                    "token_usage": {"prompt_tokens": 2, "completion_tokens": 3, **info},
                },
            )
            usage.Meter().on_llm_end(result)
    row = client.get("/api/billing/report").json()["usage"][0]
    assert (row["activities"], row["input_tokens"], row["output_tokens"]) == (1, 4, 6)
    assert row["reported_usd"] == 0.001 and row["unpriced_calls"] == 1


def test_live_transition(client, monkeypatch):
    purchase(client, monkeypatch, "pack")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_mock")
    monkeypatch.setenv("BILLING_LIVE", "1")
    result = client.get("/api/billing").json()
    assert not any(result[k] for k in ("credits", "history", "customer", "pro"))
    def live_mock(path, *_):
        return {"id": "live_" + path, "url": "https://checkout.stripe.com/mock"}

    monkeypatch.setattr(billing, "stripe", live_mock)
    assert client.post("/api/billing/checkout/pro").is_success
    with profiles.database() as db:
        row = usage.member(db, "demo")
        assert row["billing_mode"] == "live" and not row["credits"]


def test_restricted_key_requires_explicit_launch(client, monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "rk_live_mock")
    monkeypatch.delenv("BILLING_LIVE", raising=False)
    assert not billing.mode()
    monkeypatch.setenv("BILLING_LIVE", "1")
    assert billing.mode() == "live"

    def denied(*args, **kwargs):
        raise HTTPException(503) from billing.HTTPError("mock", 403, "Denied", {}, None)

    monkeypatch.setattr(billing, "stripe", denied)
    for _ in range(2):
        assert client.post("/api/billing/checkout/pack").status_code == 503


def test_complimentary_pro(client, monkeypatch):
    with profiles.database() as db:
        member = usage.member(db, "demo")
    monkeypatch.setenv("COMPLIMENTARY_PRO_MEMBER_ID", member["id"])
    plan = client.get("/api/billing").json()
    assert plan["pro"] and plan["complimentary"] and plan["limits"] == usage.PRO
    assert not plan["history"] and not plan["founding"] and plan["seats"] == 100
    assert plan["analytics"] is not None
    assert client.put("/api/billing/brand", json={"label": "Demo"}).is_success
    for product in billing.PRICES:
        assert client.post("/api/billing/checkout/" + product).status_code == 409
    assert not usage.paid(dict(member, id=uuid4().hex))
    assert usage.paid(dict(member, handle="renamed"))
    monkeypatch.delenv("COMPLIMENTARY_PRO_MEMBER_ID")
    assert not client.get("/api/billing").json()["pro"]


def test_private_career_tools(client, monkeypatch):
    import sys
    from types import SimpleNamespace

    response = SimpleNamespace(text="  ")
    model = SimpleNamespace(invoke=lambda messages: response)
    agent = SimpleNamespace(openrouter_model=lambda _: model, tailor=lambda prompt, person: person)
    monkeypatch.setitem(sys.modules, "entrupe.agent", agent)
    endpoint = "/api/studio/career"
    payload = dict(prompt="Optimize APIs", background="Built a Python API for search.")
    assert client.post(endpoint, json=dict(payload, kind="coach")).status_code == 402
    with profiles.database() as db:
        monkeypatch.setenv("COMPLIMENTARY_PRO_MEMBER_ID", usage.member(db, "demo")["id"])
    assert client.post(endpoint, json=dict(payload, kind="coach")).status_code == 502
    response.text = "Review your API metrics."
    from entrupe.career import JobFit
    fit = JobFit(evidence=["Built a Python API", "Owned a $3M budget"], required=[],
                 preferred=["Cloud budget ownership"], unspecified=[], next_steps=[])
    model.with_structured_output = lambda *a, **kw: SimpleNamespace(invoke=lambda _: fit)
    result = client.post(endpoint, json=dict(payload, kind="fit")).json()["response"]
    assert "Built a Python API" in result and "$3M" not in result and "Preferred" in result
    for kind in ("coach", "interview"):
        assert client.post(endpoint, json=dict(payload, kind=kind)).json()["response"] == response.text
    draft = client.post(endpoint, json=dict(payload, kind="resume", name="Test Person"))
    assert draft.json()["resume"]["name"] == "Test Person"
    with profiles.database() as db:
        assert db.execute("SELECT name FROM portfolios WHERE handle='demo'").fetchone()[0] == "Demo"
    counts = client.get("/api/billing").json()["usage"]
    assert counts["private"] == 2 and counts["interview"] == counts["resume"] == 1


def test_pasted_roles_and_source_only_profile():
    from entrupe.skills.tailor_resume.generate import normalize_roles, evidence_profile
    source = "Engineer — Labs (2021–present)\nBuilt Python APIs.\nDeveloper - Tools (2018–2021)\nMaintained SQL."
    normalized = normalize_roles(source)
    assert normalized.count("### ") == 2
    assert normalize_roles(normalized) == normalized
    jobs = [{"bullets": ["Built Python APIs.", "Led the migration."]}, {"bullets": ["Maintained SQL."]}]
    assert evidence_profile(jobs) == "Built Python APIs."
    assert all(job["bullets"] for job in jobs)


def test_pro_public_analytics_and_brand(client, monkeypatch):
    from types import SimpleNamespace
    client.app.include_router(profiles.public_router)
    with profiles.database() as db:
        db.execute("UPDATE portfolios SET published=1 WHERE handle='demo'")
        monkeypatch.setenv("COMPLIMENTARY_PRO_MEMBER_ID", usage.member(db, "demo")["id"])
    assert client.put("/api/billing/brand", json={"label": "Test footer"}).is_success
    assert profiles.published("demo")["brand"] == "Test footer"
    fake = SimpleNamespace(expire_idle=lambda: None, ask=lambda *_: {"response": "OK"}, reset=lambda *_: None)
    monkeypatch.setattr(profiles, "portfolio_agent", lambda _: fake)
    for i in range(3):
        if i == 2:
            assert client.post("/api/p/demo/reset").is_success
        assert client.post("/api/p/demo/chat", json={"message": "Example"}).is_success
    assert client.get("/api/billing").json()["analytics"] == {"threads": 2, "questions": 3}


@pytest.mark.parametrize("title,expected", [
    ("Principal AI Platform Engineer. Lead architecture and delivery", "Principal AI Platform Engineer"),
    ("Job title: Sr. .NET Engineer", "Sr. .NET Engineer"),
    ("AI Director\nResponsibilities", "AI Director"),
])
def test_resume_target(title, expected):
    from entrupe.skills.tailor_resume.generate import Draft
    draft = Draft(target=title, profile="Example", highlights=[
        dict(role=1, source_line=1, text="Built a service.")], skills=[])
    assert draft.target == expected


def test_eric_alias_lifecycle(client, monkeypatch):
    from types import SimpleNamespace

    with profiles.database() as db:
        mid = usage.member(db, "demo")["id"]
    monkeypatch.setenv("ERIC_PORTFOLIO_MEMBER_ID", mid)
    monkeypatch.setenv("COMPLIMENTARY_PRO_MEMBER_ID", mid)
    assert client.get("/api/me").json()["public_path"] == "/eric"
    public = dict(name="Demo", headline="Research", published=True,
                  bio="Built distributed training systems.", github="example")
    assert client.put("/api/me", json={**public, "published": False}).is_success
    for path in ("/eric", "/p/eric", "/api/p/eric"):
        assert client.get(path).status_code == 404
    for path in ("/api/chat", "/api/p/eric/chat"):
        assert client.post(path, json={"message": "Show the profile"}).status_code == 404
    assert client.put("/api/me", json=public).is_success
    assert client.get("/eric").status_code == 200
    assert client.get("/api/p/eric").json() == client.get("/api/p/demo").json()
    assert client.get("/api/p/eric").json()["bio"] == public["bio"]
    assert client.put("/api/studio/notes", json={"revision": 0, "text": "Private edits"}).is_success
    assert client.get("/api/p/eric").json()["bio"] == public["bio"]
    public["bio"] = "Published updated experience."
    assert client.put("/api/me", json=public).is_success
    privacy = dict(published=True, downloads=False, links=False)
    assert client.put("/api/account/privacy", json=privacy).is_success
    data = client.get("/api/p/eric").json()
    assert "bio" not in data and not data["github"]
    threads = []

    def agent(candidate):
        assert candidate["bio"] == public["bio"] and candidate["handle"] == "demo"
        return SimpleNamespace(candidate=candidate, ask=lambda msg, thread: threads.append(thread) or "Example [SOURCE 1]",
                               reset=threads.append)

    monkeypatch.setattr(profiles, "portfolio_agent", agent)
    for path in ("/api/p/eric/chat", "/api/p/demo/chat", "/api/chat"):
        result = client.post(path, json={"message": "What changed?"})
        assert public["bio"][:-1] in result.json()["response"]
    assert client.post("/api/reset").is_success
    assert len(set(threads)) == 1
    assert client.get("/api/billing").json()["analytics"] == {"threads": 1, "questions": 3}
    assert client.post("/api/account/username", json={"password":"testing-only-123","username":"renamed"}).is_success
    assert client.get("/api/p/eric").json()["handle"] == "renamed"
    assert client.put("/api/account/privacy", json={**privacy, "published": False}).is_success
    assert client.get("/eric").status_code == client.get("/api/p/eric").status_code == 404
    assert client.post("/api/chat", json={"message": "Hello"}).status_code == 404
    assert client.put("/api/account/privacy", json=privacy).is_success
    assert client.get("/eric").is_success
    with profiles.database() as db:
        db.execute("DELETE FROM members WHERE id=?", (mid,))
        usage.member(db, "renamed")
    assert client.get("/eric").status_code == 404


def test_isolated_demo(client, monkeypatch):
    from types import SimpleNamespace
    assert client.get("/demo").is_success
    assert client.get("/eric").status_code == 404
    info = client.get("/api/p/_demo").json()
    assert info["demo"] and info["name"] == "Alex Morgan"
    assert not info.get("connected_github") and not info["github"]
    assert "4,800 cases" in info["bio"] and "Eric Entrup" not in info["bio"]
    def fake(handle, name, headline, bio, *, connected_github):
        assert handle == "_demo" and bio == info["bio"] and not connected_github
        return SimpleNamespace(expire_idle=lambda: None, candidate=info, reset=lambda *_: None,
                               ask=lambda *_: "Pilot [SOURCE 9]")
    monkeypatch.setattr(profiles, "published_agent", fake)
    answer = client.post("/api/p/_demo/chat", json={"message": "What was the impact?"})
    assert "4,800" in answer.json()["response"].replace(chr(92), "")
    assert client.post("/api/p/_demo/reset").is_success
    assert client.get("/api/billing").json()["usage"].get("public", 0) == 0
    assert client.get("/api/p/demo").status_code == 404
