"""Usage accounting. Never retain messages, source documents or provider tokens."""

import os
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from threading import Lock
from time import time
from uuid import uuid4

from fastapi import HTTPException
from langchain_core.callbacks import BaseCallbackHandler

FREE = dict(public=50, knowledge=5, resume=1, private=0, interview=0, visitor_resume=1)
PRO = dict(
    public=500, knowledge=30, resume=30, private=100, interview=50, visitor_resume=10
)
active = ContextVar("active_usage", default=None)


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS members(
        id TEXT PRIMARY KEY, handle TEXT UNIQUE, customer TEXT UNIQUE, billing_mode TEXT, subscription TEXT UNIQUE,
        expires INTEGER DEFAULT 0, founding INTEGER DEFAULT 0, cancel INTEGER DEFAULT 0,
        credits INTEGER DEFAULT 0, brand TEXT DEFAULT '', referrer TEXT, joined INTEGER)""")
    db.execute("""CREATE TABLE IF NOT EXISTS usage_log(
        id TEXT PRIMARY KEY, member TEXT, kind TEXT, created INTEGER, state TEXT,
        thread TEXT, credit INTEGER DEFAULT 0)""")
    db.execute(
        "CREATE INDEX IF NOT EXISTS usage_period ON usage_log(member,created,kind)"
    )
    db.execute("""CREATE TABLE IF NOT EXISTS model_calls(
        activity TEXT, model TEXT, inputs INTEGER, outputs INTEGER, usd REAL, created INTEGER)""")
    db.execute("CREATE INDEX IF NOT EXISTS usage_call ON model_calls(activity)")
    db.execute("""CREATE TABLE IF NOT EXISTS orders(
        id TEXT PRIMARY KEY, member TEXT, sku TEXT, expires INTEGER, status TEXT, checkout TEXT UNIQUE,
        payment TEXT, created INTEGER, amount INTEGER, mode TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS events(
        id TEXT PRIMARY KEY, created INTEGER, kind TEXT, source TEXT)""")


def member(db, handle, ref=None):
    row = db.execute("SELECT * FROM members WHERE handle=?", (handle,)).fetchone()
    if row is None:
        if (
            handle != "eric"
            and not db.execute(
                "SELECT 1 FROM portfolios WHERE handle=?", (handle,)
            ).fetchone()
        ):
            raise HTTPException(404, "Portfolio unavailable.")
        source = db.execute(
            "SELECT id FROM members WHERE id=? AND handle<>?", (ref, handle)
        ).fetchone()
        db.execute(
            "INSERT OR IGNORE INTO members(id,handle,joined,referrer) VALUES(?,?,?,?)",
            (uuid4().hex, handle, int(time()), source[0] if source else None),
        )
        row = db.execute("SELECT * FROM members WHERE handle=?", (handle,)).fetchone()
    return row


def complimentary(row):
    # Use the persistent member ID, never a recyclable handle or email.
    return row["id"] == os.getenv("COMPLIMENTARY_PRO_MEMBER_ID", "").strip()


def paid(row):
    if complimentary(row):
        return True
    return (
        row["billing_mode"] != "test"
        or os.getenv("STRIPE_SECRET_KEY", "").startswith("sk_test_")
    ) and max(row["expires"], row["founding"]) > time()


def period():
    return int(
        datetime.now(timezone.utc)
        .replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        .timestamp()
    )


def totals(db, key):
    return dict(
        db.execute(
            """SELECT kind,count(*) FROM usage_log WHERE member=? AND created>=?
        AND state IN ('ok','busy') AND credit=0 GROUP BY kind""",
            (key, period()),
        ).fetchall()
    )


class Meter(BaseCallbackHandler):
    run_inline = True

    def on_llm_end(self, response, **kwargs):
        context = active.get()
        if context is None:
            return
        msg = getattr(response.generations[0][0], "message", None)
        meta = getattr(msg, "response_metadata", {}) or {}
        output = response.llm_output or {}
        raw = output.get("token_usage") or meta.get("token_usage") or {}
        usage = getattr(msg, "usage_metadata", {}) or {}
        call = (
            output.get("model_name") or meta.get("model_name"),
            raw.get("prompt_tokens", usage.get("input_tokens")),
            raw.get("completion_tokens", usage.get("output_tokens")),
            raw.get("cost"),
            int(time()),
        )
        with context["lock"]:
            context["calls"].append(call)


def reserve(db, row, kind, thread):
    key = row["id"]
    now = int(time())
    db.execute(
        """UPDATE members SET credits=credits+(SELECT count(*) FROM usage_log
        WHERE member=? AND state='busy' AND credit=1 AND created<?) WHERE id=?""",
        (key, now - 1800, key),
    )
    db.execute(
        "UPDATE usage_log SET state='failed' WHERE member=? AND state='busy' AND created<?",
        (key, now - 1800),
    )
    limits = PRO if paid(row) or row["handle"] == "eric" else FREE
    credit = 0
    if totals(db, key).get(kind, 0) >= limits[kind]:
        if (
            kind == "resume"
            and (
                row["billing_mode"] != "test"
                or os.getenv("STRIPE_SECRET_KEY", "").startswith("sk_test_")
            )
            and db.execute(
                "UPDATE members SET credits=credits-1 WHERE id=? AND credits>0", (key,)
            ).rowcount
        ):
            credit = 1
        elif kind in ("public", "visitor_resume"):
            raise HTTPException(
                429, "This portfolio has reached its monthly limit for this feature."
            )
        else:
            raise HTTPException(402, "Open My plan for more usage or a Pro plan.")
    event = uuid4().hex
    db.execute(
        "INSERT INTO usage_log VALUES(?,?,?,?,?,?,?)",
        (event, key, kind, now, "busy", thread, credit),
    )
    return event, credit


@contextmanager
def track(handle, kind, thread=None, request=None):
    if not os.getenv("PORTFOLIO_DB"):
        yield
        return
    from .profiles import database, owner

    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if request:
            handle = owner(request, db)["handle"]
        row = member(db, handle)
        event, credit = reserve(db, row, kind, thread)
    context = dict(handle=handle, kind=kind, calls=[], lock=Lock())
    token = active.set(context)
    state = "failed"
    try:
        yield
        state = "ok"
    finally:
        active.reset(token)
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "UPDATE usage_log SET state=? WHERE id=? AND state='busy'",
                (state, event),
            ).rowcount:
                if credit and state == "failed":
                    db.execute(
                        "UPDATE members SET credits=credits+1 WHERE id=?", (row["id"],)
                    )
                db.executemany(
                    "INSERT INTO model_calls VALUES(?,?,?,?,?,?)",
                    [(event, *call) for call in context["calls"]],
                )


@contextmanager
def public_resume():
    context = active.get()
    if context and context["kind"] == "public":
        with track(context["handle"], "visitor_resume"):
            yield
    else:
        yield
