"""Stripe-hosted billing. Access is granted only by verified Stripe events."""

import hashlib
import hmac
import json
import os
from time import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request as Remote, urlopen
from uuid import uuid4

from fastapi import HTTPException, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from pathlib import Path
from starlette.concurrency import run_in_threadpool

from . import usage

SITE = "https://ericentrup.com"
PRICES = {
    "pro": (1500, "Entrupe Pro"),
    "founding": (9900, "Entrupe Pro · one year"),
    "pack": (999, "Three private tailored résumés"),
}


def mode():
    key = os.getenv("STRIPE_SECRET_KEY", "")
    if not os.getenv("STRIPE_WEBHOOK_SECRET", "").startswith("whsec_"):
        return None
    if key.startswith("sk_test_"):
        return "test"
    if key.startswith(("sk_live_", "rk_live_")) and os.getenv("BILLING_LIVE") == "1":
        return "live"


def stripe(path, fields=None, key=None):
    headers = {
        "Authorization": "Bearer " + os.environ["STRIPE_SECRET_KEY"],
        "Stripe-Version": "2024-06-20",
    }
    if key:
        headers["Idempotency-Key"] = key
    req = Remote(
        "https://api.stripe.com/v1/" + path,
        data=urlencode(fields).encode() if fields is not None else None,
        headers=headers,
    )
    try:
        with urlopen(req, timeout=12) as response:
            return json.load(response)
    except (OSError, ValueError) as error:
        raise HTTPException(
            503, "Billing is unavailable. Please try again later."
        ) from error


def available(db, handle):
    if mode() == "live":
        return "live"
    if mode() == "test":
        row = db.execute(
            "SELECT address FROM emails WHERE handle=?", (handle,)
        ).fetchone()
        if (
            row
            and row[0]
            and row[0] in os.getenv("STRIPE_TEST_EMAILS", "").lower().split(",")
        ):
            return "test"
    return None


def remaining(db):
    used = db.execute(
        """SELECT count(*) FROM orders WHERE sku='founding' AND mode=?
        AND (status='paid' OR (status='open' AND (expires>? OR checkout IS NOT NULL)))""",
        (mode(), time()),
    ).fetchone()[0]
    return max(0, 100 - used)


def create_session(database, row, email, now, sku, order, amount, title):
    customer = row["customer"]
    if not customer:
        customer = stripe(
            "customers",
            {"email": email[0], "metadata[member]": row["id"]},
            "customer-" + row["id"],
        )["id"]
        with database() as db:
            db.execute(
                "UPDATE members SET customer=?,billing_mode=? WHERE id=?",
                (customer, mode(), row["id"]),
            )
    data = {
        "customer": customer,
        "mode": "subscription" if sku == "pro" else "payment",
        "client_reference_id": order,
        "expires_at": now + 2100,
        # Use standard Checkout even when the account defaults to Managed Payments.
        "managed_payments[enabled]": "false",
        "payment_method_types[0]": "card",
        "success_url": SITE + "/studio?mode=plan&checkout=success",
        "cancel_url": SITE + "/studio?mode=plan&checkout=cancel",
        "line_items[0][quantity]": 1,
        "line_items[0][price_data][currency]": "usd",
        "line_items[0][price_data][product_data][name]": title,
        "line_items[0][price_data][unit_amount]": amount,
    }
    if sku == "pro":
        data["line_items[0][price_data][recurring][interval]"] = "month"
    else:
        data["invoice_creation[enabled]"] = "true"
    return stripe("checkout/sessions", data, order)


def checkout(database, owner, request, sku):
    if request.headers.get("sec-fetch-site") not in (None, "same-origin"):
        raise HTTPException(403)
    if not mode() or sku not in PRICES:
        raise HTTPException(503, "Checkout is not enabled.")
    now = int(time())
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        user = owner(request, db)
        if not available(db, user["handle"]):
            raise HTTPException(403, "Checkout unavailable.")
        row = usage.member(db, user["handle"])
        if usage.complimentary(row):
            raise HTTPException(409, "Your account already includes permanent Pro access.")
        if mode() == "live" and row["billing_mode"] == "test":
            # Keep the audit trail, but never reuse sandbox identifiers or grants.
            db.execute("""UPDATE members SET customer=NULL,billing_mode=NULL,
                subscription=NULL,expires=0,founding=0,cancel=0,credits=0
                WHERE id=? AND billing_mode='test'""", (row["id"],))
            row = usage.member(db, user["handle"])
        if row["customer"] and row["billing_mode"] != mode():
            raise HTTPException(
                409, "Contact support before switching billing environments."
            )
        email = db.execute(
            "SELECT address FROM emails WHERE handle=?", (user["handle"],)
        ).fetchone()
        if not email or not email[0]:
            raise HTTPException(
                409, "Verify your email under Security before checkout."
            )
        if sku != "pack" and (usage.paid(row) or row["subscription"]):
            raise HTTPException(409, "Manage your existing plan first.")
        if db.execute(
            "SELECT 1 FROM orders WHERE member=? AND mode=? AND status='open' AND (expires>? OR checkout IS NOT NULL)",
            (row["id"], mode(), now),
        ).fetchone():
            session = db.execute(
                "SELECT checkout,sku FROM orders WHERE member=? AND mode=? AND status='open' AND (expires>? OR checkout IS NOT NULL)",
                (row["id"], mode(), now),
            ).fetchone()
            if session and session["checkout"] and session["sku"] == sku:
                db.commit()
                current = stripe("checkout/sessions/" + session["checkout"])
                if current.get("status") == "open" and current.get("url"):
                    return {"url": current["url"]}
            raise HTTPException(
                409,
                "Finish your open checkout or wait up to 35 minutes for it to expire.",
            )
        if sku == "founding" and not remaining(db):
            raise HTTPException(409, "All founding places are reserved.")
        amount, title = PRICES[sku]
        order = uuid4().hex
        db.execute(
            "INSERT INTO orders VALUES(?,?,?,?,'open',NULL,NULL,?,?,?)",
            (order, row["id"], sku, now + 2100, now, amount, mode()),
        )
    try:
        session = create_session(database, row, email, now, sku, order, amount, title)
    except HTTPException as exc:
        # Release the reservation only on definitive rejection, never a timeout.
        cause = exc.__cause__
        if isinstance(cause, HTTPError) and cause.code in (400, 401, 402, 403, 404):
            with database() as db:
                db.execute("UPDATE orders SET status='failed' WHERE id=? AND status='open'", (order,))
        raise
    with database() as db:
        db.execute("UPDATE orders SET checkout=? WHERE id=?", (session["id"], order))
    return {"url": session["url"]}


def verify(payload, signature):
    if not mode():
        raise HTTPException(503)
    parts = [p.strip().split("=", 1) for p in signature.split(",") if "=" in p]
    stamp = dict(parts).get("t", "")
    if (
        not stamp.isascii()
        or not stamp.isdigit()
        or len(stamp) > 12
        or abs(time() - int(stamp)) > 300
    ):
        raise HTTPException(400, "Invalid timestamp.")
    expected = hmac.new(
        os.environ["STRIPE_WEBHOOK_SECRET"].encode(),
        stamp.encode() + b"." + payload,
        hashlib.sha256,
    ).hexdigest()
    if not any(
        k == "v1" and hmac.compare_digest(v.encode(), expected.encode())
        for k, v in parts
    ):
        raise HTTPException(400, "Invalid signature.")
    event = json.loads(payload)
    if event["livemode"] != (mode() == "live"):
        raise HTTPException(400)
    return event


def reconcile(database, event):
    obj, kind = event["data"]["object"], event["type"]
    with database() as db:
        if db.execute("SELECT 1 FROM events WHERE id=?", (event["id"],)).fetchone():
            return
    sub = None
    if kind == "checkout.session.completed":
        if obj.get("payment_status") != "paid":
            raise HTTPException(409)
        if obj.get("subscription"):
            sub = stripe("subscriptions/" + obj["subscription"])
    elif kind.startswith("customer.subscription."):
        sub = stripe("subscriptions/" + obj["id"])
    elif kind not in ("checkout.session.expired", "charge.refunded"):
        return
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute(
            "INSERT OR IGNORE INTO events VALUES(?,?,?,NULL)",
            (event["id"], int(time()), kind),
        ).rowcount:
            return
        if kind == "checkout.session.expired":
            db.execute(
                "UPDATE orders SET status='expired' WHERE checkout=? AND status='open'",
                (obj["id"],),
            )
            return
        if kind == "charge.refunded":
            if not obj.get("refunded"):
                return
            order = db.execute(
                "SELECT * FROM orders WHERE payment=? AND status='paid'",
                (obj.get("payment_intent"),),
            ).fetchone()
            if order:
                db.execute(
                    "UPDATE orders SET status='refunded' WHERE id=?", (order["id"],)
                )
                if order["sku"] == "pack":
                    db.execute(
                        "UPDATE members SET credits=max(0,credits-3) WHERE id=?",
                        (order["member"],),
                    )
                elif order["sku"] == "founding":
                    db.execute(
                        "UPDATE members SET founding=0 WHERE id=?", (order["member"],)
                    )
            return
        if kind == "checkout.session.completed":
            order = db.execute(
                """SELECT o.* FROM orders o JOIN members m ON m.id=o.member
                WHERE o.id=? AND o.checkout=? AND m.customer=? AND o.mode=?""",
                (
                    obj.get("client_reference_id"),
                    obj["id"],
                    obj.get("customer"),
                    mode(),
                ),
            ).fetchone()
            if not order:
                raise HTTPException(409)
            if order["status"] != "open":
                return
            if (
                obj.get("currency") != "usd"
                or obj.get("amount_total") != order["amount"]
                or (order["sku"] == "pro") != bool(sub)
            ):
                raise HTTPException(400)
            db.execute(
                "UPDATE orders SET status='paid',payment=? WHERE id=?",
                (obj.get("payment_intent"), order["id"]),
            )
            if order["sku"] == "pack":
                db.execute(
                    "UPDATE members SET credits=credits+3 WHERE id=?",
                    (order["member"],),
                )
            elif order["sku"] == "founding":
                db.execute(
                    "UPDATE members SET founding=? WHERE id=?",
                    (int(time()) + 365 * 86400, order["member"]),
                )
            else:
                db.execute(
                    "UPDATE members SET subscription=? WHERE id=?",
                    (sub["id"], order["member"]),
                )
        if sub:
            status = sub["status"]
            until = sub["current_period_end"] if status in ("active", "trialing") else 0
            sid = None if status in ("canceled", "incomplete_expired") else sub["id"]
            db.execute(
                """UPDATE members SET expires=?,cancel=?,subscription=?
                WHERE subscription=? AND customer=?""",
                (
                    until,
                    int(sub.get("cancel_at_period_end", False)),
                    sid,
                    sub["id"],
                    sub["customer"],
                ),
            )


def install(router, database, owner):
    @router.post("/api/billing/webhook")
    async def webhook(request: Request):
        event = verify(
            await request.body(), request.headers.get("stripe-signature", "")
        )
        await run_in_threadpool(reconcile, database, event)
        return {"received": True}

    @router.post("/api/billing/checkout/{sku}")
    def start_checkout(sku: str, request: Request):
        return checkout(database, owner, request, sku)

    @router.post("/api/billing/portal")
    def portal(request: Request):
        with database() as db:
            row = usage.member(db, owner(request, db)["handle"])
            allowed = available(db, row["handle"])
        if not allowed or allowed != row["billing_mode"] or not row["customer"]:
            raise HTTPException(409, "No Stripe customer yet.")
        return {
            "url": stripe(
                "billing_portal/sessions",
                {"customer": row["customer"], "return_url": SITE + "/studio?mode=plan"},
            )["url"]
        }

    @router.get("/api/plans")
    def plans():
        with database() as db:
            return {"live": mode() == "live", "seats": remaining(db) if mode() == "live" else 100}

    @router.get("/pricing")
    def pricing(request: Request):
        with database() as db:
            db.execute(
                "INSERT INTO events VALUES(?,?,?,?)",
                (uuid4().hex, int(time()), "pricing", request.session.get("ref")),
            )
        return FileResponse(Path(__file__).parent / "static" / "pricing.html")

    @router.get("/r/{source}")
    def referral(source: str, request: Request):
        with database() as db:
            if db.execute("SELECT 1 FROM members WHERE id=?", (source,)).fetchone():
                request.session.setdefault("ref", source)
                db.execute(
                    "INSERT INTO events VALUES(?,?,?,?)",
                    (uuid4().hex, int(time()), "referral", source),
                )
        return RedirectResponse("/")

    @router.get("/api/billing/report")
    def costs(request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with database() as db:
            handle = owner(request, db)["handle"]
            address = db.execute(
                "SELECT address FROM emails WHERE handle=?", (handle,)
            ).fetchone()
            if (
                not address
                or not address[0]
                or address[0] != os.getenv("BILLING_REPORT_EMAIL")
            ):
                raise HTTPException(403)
            period = (usage.period(),)
            result = db.execute(
                """SELECT u.member,u.kind,c.model,count(distinct u.id) activities,
                sum(c.inputs) input_tokens,sum(c.outputs) output_tokens,sum(c.usd) reported_usd,
                count(c.activity) calls,count(c.activity)-count(c.usd) unpriced_calls
                FROM usage_log u LEFT JOIN model_calls c ON c.activity=u.id
                WHERE u.created>=? GROUP BY u.member,u.kind,c.model""",
                period,
            )
            return {
                "usage": [dict(r) for r in result],
                "events": dict(
                    db.execute(
                        "SELECT kind,count(*) FROM events WHERE created>=? GROUP BY kind",
                        period,
                    )
                ),
                "orders": [
                    dict(r)
                    for r in db.execute(
                        """SELECT sku,mode,status,count(*) total FROM orders
                        WHERE created>=? GROUP BY sku,mode,status""",
                        period,
                    )
                ],
                "referred": db.execute(
                    "SELECT count(*) FROM members WHERE joined>=? AND referrer IS NOT NULL",
                    period,
                ).fetchone()[0],
            }

    @router.get("/api/billing")
    def summary(request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with database() as db:
            row = usage.member(
                db, owner(request, db)["handle"], request.session.get("ref")
            )
            key = row["id"]
            start = usage.period()
            stats = db.execute(
                """SELECT count(distinct thread) threads,count(*) questions
                FROM usage_log WHERE member=? AND kind='public' AND created>=? AND state='ok'""",
                (key, start),
            ).fetchone()
            history = db.execute(
                """SELECT created,amount,sku,status FROM orders WHERE member=?
                AND mode=? AND status IN ('paid','refunded') ORDER BY created DESC LIMIT 12""",
                (key, mode()),
            ).fetchall()
            referrals = db.execute(
                "SELECT count(*) FROM members WHERE referrer=?", (key,)
            ).fetchone()[0]
            if row["billing_mode"] == "test" and mode() != "test":
                row = dict(row, customer=None, expires=0, founding=0, cancel=0, credits=0)
            return dict(
                pro=usage.paid(row),
                complimentary=usage.complimentary(row),
                expires=max(row["expires"], row["founding"]),
                founding=row["founding"] > time(),
                cancel=bool(row["cancel"]),
                credits=row["credits"],
                usage=usage.totals(db, key),
                limits=usage.PRO if usage.paid(row) else usage.FREE,
                brand=row["brand"],
                analytics=dict(stats) if usage.paid(row) else None,
                seats=remaining(db),
                payments=available(db, row["handle"]),
                customer=bool(row["customer"]),
                referral=SITE + "/r/" + key,
                referrals=referrals,
                history=[dict(r) for r in history],
            )
