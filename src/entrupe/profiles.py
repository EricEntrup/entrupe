import hashlib
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from time import time

from fastapi import BackgroundTasks, APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field, field_validator, ValidationInfo

from uuid import uuid4

from . import studio, oauth, usage, billing, career
from .agent import published_agent


# This internal identifier cannot be chosen as a Studio username.
DEMO_HANDLE = "_demo"
DEMO_SOURCE = Path(__file__).parent / "data" / "default-resume.md"

STATIC_DIR = Path(__file__).resolve().parent / "static"


router = APIRouter()
public_router = APIRouter()


@contextmanager
def database():
    db = sqlite3.connect(os.environ["PORTFOLIO_DB"], timeout=10)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS portfolios (
                handle TEXT PRIMARY KEY, salt BLOB, digest BLOB, session TEXT,
                expires INTEGER, name TEXT DEFAULT '', headline TEXT DEFAULT '',
                bio TEXT DEFAULT '', published INTEGER DEFAULT 0, requests INTEGER DEFAULT 0,
                window INTEGER DEFAULT 0)""")
            db.execute("""CREATE TABLE IF NOT EXISTS recovery (
                handle TEXT PRIMARY KEY, digest BLOB NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS attempts (
                bucket TEXT PRIMARY KEY, count INTEGER, expires INTEGER)""")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(portfolios)")}
            if not {"github", "linkedin"} <= columns:
                db.execute("BEGIN IMMEDIATE")
                columns = {row["name"] for row in db.execute("PRAGMA table_info(portfolios)")}
                for column in ("github", "linkedin"):
                    if column not in columns:
                        db.execute(f"ALTER TABLE portfolios ADD COLUMN {column} TEXT DEFAULT ''")
                db.commit()
            db.execute("""CREATE TABLE IF NOT EXISTS privacy (
                handle TEXT PRIMARY KEY, downloads INTEGER DEFAULT 1, links INTEGER DEFAULT 1)""")
            db.execute("""CREATE TABLE IF NOT EXISTS emails (
                handle TEXT PRIMARY KEY, address TEXT UNIQUE, pending TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS mail_links (
                handle TEXT, purpose TEXT, address TEXT, digest BLOB UNIQUE, expires INTEGER,
                PRIMARY KEY(handle,purpose))""")
            oauth.schema(db)
            usage.schema(db)
            db.execute("""CREATE TABLE IF NOT EXISTS portfolio_aliases (
                alias TEXT PRIMARY KEY, member TEXT UNIQUE NOT NULL)""")
            yield db
    finally:
        db.close()


class Credentials(BaseModel):
    email: str | None = Field(default=None, max_length=254)
    handle: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9-]{2,29}$")
    password: str | None = Field(default=None, min_length=12, max_length=256)


class ResetCredentials(BaseModel):
    handle: str = Field(pattern=r"^[a-z][a-z0-9-]{2,29}$")
    password: str = Field(min_length=12, max_length=256)
    code: str = Field(min_length=1, max_length=128)


def throttle(request: Request, action: str, handle: str):
    address = request.client.host if request.client else "unknown"
    now = int(time())
    limits = [(f"ip:{address}", 15, 900), ("total", 100, 900)]
    if action == "signup":
        limits.append((f"signup:{address}", 4, 3600))
    else:
        limits.append((f"{action}:{handle}", 6, 900))
    with database() as db:
        db.execute("DELETE FROM attempts WHERE expires<=?", (now,))
        for key, limit, duration in limits:
            row = db.execute(
                """INSERT INTO attempts VALUES (?,1,?) ON CONFLICT(bucket)
                   DO UPDATE SET count=count+1 RETURNING count""", (key, now+duration)
            ).fetchone()
            if row["count"] > limit:
                raise HTTPException(429, "Too many attempts. Try again later.")


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=32768, r=8, p=3, maxmem=67108864)



def mail_enabled():
    return bool(os.getenv("RESEND_API_KEY") and os.getenv("RESEND_FROM"))


def normalize_email(value):
    address = (value or "").strip().lower()
    if (len(address) > 254 or ".." in address or
            not re.fullmatch(r"[a-z0-9_+%-][a-z0-9._+%-]{0,63}(?<!\.)@(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", address)):
        raise HTTPException(422, "Enter a valid email address.")
    return address


def send_link(address, purpose, token, handle):
    import json
    import logging
    import urllib.request
    title = "Verify your Entrupe email" if purpose == "verify" else "Reset your Entrupe password"
    if purpose == "register":
        title = "Finish creating your Entrupe account"
    recipient = "" if purpose == "register" else f" for @{handle}"
    link = f"https://ericentrup.com/studio?mode={purpose}#{token}"
    payload = {"from": os.environ["RESEND_FROM"], "to": [address], "subject": title,
               "text": f"{title}{recipient} using this link within 30 minutes:\n\n{link}\n\n"
                       "If you didn't request this, ignore this message."}
    req = urllib.request.Request("https://api.resend.com/emails", data=json.dumps(payload).encode(),
        headers={"Authorization": "Bearer " + os.environ["RESEND_API_KEY"],
                 "Content-Type": "application/json", "User-Agent": "Entrupe/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=10) as result:
            result.read()
    except OSError:
        logging.getLogger(__name__).error("Entrupe %s email delivery failed", purpose)


def queue_link(db, tasks, handle, address, purpose):
    db.execute("DELETE FROM mail_links WHERE expires<=?", (time(),))
    token = secrets.token_urlsafe(32)
    db.execute("INSERT OR REPLACE INTO mail_links VALUES(?,?,?,?,?)",
               (handle, purpose, address, hashlib.sha256(token.encode()).digest(), time()+1800))
    tasks.add_task(send_link, address, purpose, token, handle)


class EmailRequest(BaseModel):
    email: str = Field(max_length=254)


class EmailChange(EmailRequest):
    password: str = Field(min_length=1, max_length=256)


class LinkRequest(BaseModel):
    token: str = Field(min_length=40, max_length=64)
    password: str = Field(min_length=12, max_length=256)


@router.get("/api/email")
def email_status(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    with database() as db:
        handle = owner(request, db)["handle"]
        row = db.execute("SELECT address, pending FROM emails WHERE handle=?", (handle,)).fetchone()
        linked = [item[0] for item in db.execute("SELECT provider FROM identities WHERE handle=?", (handle,))]
        return {"linked": linked, "providers": oauth.enabled(), "enabled": mail_enabled(), "address": row["address"] if row else None,
                "pending": row["pending"] if row else None}


@router.post("/api/email")
def change_email(body: EmailChange, request: Request, tasks: BackgroundTasks):
    address = normalize_email(body.email)
    with database() as db:
        row = owner(request, db)
    handle = row["handle"]
    throttle(request, "email", handle)
    if not secrets.compare_digest(row["digest"], password_hash(body.password, row["salt"])):
        raise HTTPException(403, "Check your current password.")
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        owner(request, db)
        db.execute("""INSERT INTO emails(handle,pending) VALUES(?,?)
                      ON CONFLICT(handle) DO UPDATE SET pending=excluded.pending""", (handle,address))
        if mail_enabled():
            queue_link(db, tasks, handle, address, "verify")
        return {"enabled": mail_enabled()}


@router.post("/api/email/forgot")
def forgot_email(body: EmailRequest, request: Request, tasks: BackgroundTasks):
    if not mail_enabled():
        raise HTTPException(503, "Email delivery is not configured yet.")
    address = normalize_email(body.email)
    throttle(request, "forgot", hashlib.sha256(address.encode()).hexdigest())
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT handle FROM emails WHERE address=?", (address,)).fetchone()
        if row:
            queue_link(db, tasks, row["handle"], address, "reset")
    return {"ok": True}


@router.post("/api/email/register")
def register(body: LinkRequest, request: Request):
    digest = hashlib.sha256(body.token.encode()).digest()
    throttle(request, "register", digest.hex())
    salt = secrets.token_bytes(16)
    hashed = password_hash(body.password, salt)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""DELETE FROM mail_links WHERE digest=? AND purpose='register'
                            AND expires>? RETURNING address""", (digest,time())).fetchone()
        if not row:
            raise HTTPException(400, "This link is invalid or expired. Start signup again.")
        handle = "portfolio-" + secrets.token_hex(6)
        token = secrets.token_urlsafe(32)
        try:
            db.execute("INSERT INTO emails(handle,address) VALUES(?,?)", (handle,row["address"]))
            db.execute("""INSERT INTO portfolios(handle,salt,digest,session,expires)
                          VALUES(?,?,?,?,?)""", (handle,salt,hashed,token,time()+604800))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "This email is already registered. Sign in instead.") from None
        usage.member(db,handle,request.session.get("ref"))
        request.session.update(owner=handle, token=token)
        return studio_profile(db, owner(request, db))


@router.post("/api/email/{purpose}")
def redeem_link(purpose: str, body: LinkRequest, request: Request):
    if purpose not in ("reset", "verify"):
        raise HTTPException(404)
    digest = hashlib.sha256(body.token.encode()).digest()
    throttle(request, "redeem", digest.hex())
    invalid = HTTPException(400, "This link is invalid or expired. Request a new one.")
    with database() as db:
        row = db.execute("""SELECT l.handle,l.address,p.salt,p.digest FROM mail_links l
                            JOIN portfolios p ON p.handle=l.handle
                            WHERE l.digest=? AND l.purpose=? AND l.expires>?""",
                         (digest,purpose,time())).fetchone()
        if not row:
            raise invalid
        salt = secrets.token_bytes(16) if purpose == "reset" else row["salt"]
        hashed = password_hash(body.password, salt)
        if purpose == "verify" and not secrets.compare_digest(hashed, row["digest"]):
            raise HTTPException(403, "Check the password for this account.")
        db.execute("BEGIN IMMEDIATE")
        handle = row["handle"]
        if not db.execute("DELETE FROM mail_links WHERE handle=? AND digest=? AND expires>?",
                          (handle,digest,time())).rowcount:
            raise invalid
        if purpose == "verify":
            try:
                changed = db.execute("UPDATE emails SET address=pending,pending=NULL WHERE handle=? AND pending=?",
                                     (handle,row["address"]))
                db.execute("DELETE FROM mail_links WHERE address=? AND purpose='register'", (row["address"],))
            except sqlite3.IntegrityError:
                raise HTTPException(409, "This address is already verified on another account.") from None
        else:
            changed = db.execute("""UPDATE portfolios SET salt=?,digest=?,session=NULL WHERE handle=?
                AND EXISTS(SELECT 1 FROM emails WHERE handle=? AND address=?)""",
                (salt,hashed,handle,handle,row["address"]))
        if not changed.rowcount:
            raise invalid
        db.execute("DELETE FROM recovery WHERE handle=?", (handle,))
        db.execute("DELETE FROM mail_links WHERE handle=?", (handle,))
    return {"ok": True}


def rotate_code(db, handle):
    code = secrets.token_urlsafe(24)
    db.execute("INSERT OR REPLACE INTO recovery VALUES(?,?)",
               (handle, hashlib.sha256(code.encode()).digest()))
    return code


@router.post("/api/recover")
def recover(body: ResetCredentials, request: Request, response: Response):
    throttle(request, "recover", body.handle)
    with database() as db:
        digest = hashlib.sha256(body.code.strip().encode()).digest()
        if not db.execute("DELETE FROM recovery WHERE handle=? AND digest=?",
                          (body.handle, digest)).rowcount:
            raise HTTPException(401, "Invalid username or recovery code.")
        salt = secrets.token_bytes(16)
        db.execute("UPDATE portfolios SET salt=?,digest=?,session=NULL WHERE handle=?",
                   (salt, password_hash(body.password, salt), body.handle))
        response.headers["Cache-Control"] = "no-store"
        db.execute("DELETE FROM mail_links WHERE handle=?", (body.handle,))
        return {"code": rotate_code(db, body.handle)}


class Profile(BaseModel):
    name: str = Field(max_length=80)
    headline: str = Field(max_length=120)
    bio: str = Field(max_length=24000)
    published: bool
    github: str = ""
    linkedin: str = ""

    @field_validator("github", "linkedin")
    @classmethod
    def profile_link(cls, value: str, info: ValidationInfo) -> str:
        value = value.strip().rstrip("/")
        if not value:
            return ""
        if info.field_name == "github":
            prefix = "https://github.com/"
            pattern = r"[A-Za-z0-9][A-Za-z0-9-]{0,38}"
        else:
            prefix = "https://www.linkedin.com/in/"
            pattern = r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}"
            value = value.replace("https://linkedin.com/in/", prefix, 1)
        slug = value.removeprefix(prefix)
        if not re.fullmatch(pattern, slug):
            raise ValueError("Enter a profile username or a matching HTTPS profile URL.")
        return prefix + slug


class Question(BaseModel):
    message: str = Field(min_length=1, max_length=20_000)


def owner(request: Request, db):
    row = db.execute(
        "SELECT * FROM portfolios WHERE handle=? AND session=? AND expires>?",
        (request.session.get("owner"), request.session.get("token"), time()),
    ).fetchone()
    if not row:
        raise HTTPException(401, "Sign in again.")
    return row


def featured_member():
    return os.getenv("ERIC_PORTFOLIO_MEMBER_ID", "").strip()


def studio_profile(db, row):
    data = profile(row)
    member = usage.member(db, row["handle"])
    if member["id"] == featured_member():
        data["public_path"] = "/eric"
        if not row["name"] and not row["headline"] and not row["bio"]:
            data.update(name="Eric Entrup", headline="Principal AI Research Engineer",
                        github="https://github.com/EricEntrup")
    return data


def activate_alias(db, handle):
    # Bind on first publication, in the same transaction as the public snapshot.
    # Keep the binding after unpublish/deletion so old content never returns.
    member_id = featured_member()
    if member_id:
        db.execute("""INSERT OR IGNORE INTO portfolio_aliases(alias,member)
                      SELECT 'eric',id FROM members WHERE id=? AND handle=?""",
                   (member_id, handle))


def profile(row):
    return {"handle": row["handle"], **Profile.model_validate(dict(row)).model_dump()}


@router.get("/studio")
def page(request: Request):
    # Keep Studio sessions on the host registered for OAuth and billing returns.
    if request.url.hostname in {"entrupe.com", "www.entrupe.com"}:
        target = request.url.replace(scheme="https", netloc="ericentrup.com")
        return RedirectResponse(str(target), status_code=307, headers={"Cache-Control": "no-store"})
    return FileResponse(STATIC_DIR / "studio.html")


@public_router.get("/demo")
def demo_page():
    return portfolio_page(DEMO_HANDLE)


@public_router.get("/eric")
def featured_page():
    return portfolio_page("eric")


@public_router.get("/p/{handle}")
def portfolio_page(handle: str):
    published(handle)
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})


@router.get("/api/accounts/status")
def status():
    return {"enabled": True, "email_enabled": mail_enabled(), "providers": oauth.enabled()}


@router.post("/api/accounts/{action}")
def account(tasks: BackgroundTasks, action: str, body: Credentials, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    address = normalize_email(body.email) if body.email is not None else None
    if action not in ("signup", "login") or not (address or body.handle):
        raise HTTPException(422, "Enter an email address.")
    identity = hashlib.sha256(address.encode()).hexdigest() if address else body.handle
    throttle(request, action, identity)
    if action == "signup":
        if not address:
            raise HTTPException(422, "Enter an email address.")
        if not mail_enabled():
            raise HTTPException(503, "Email signup is temporarily unavailable.")
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM emails WHERE address=?", (address,)).fetchone():
                queue_link(db, tasks, "signup:" + identity, address, "register")
        return {"registration": True}

    invalid = HTTPException(401, "Check your sign-in details and try again.")
    if not body.password:
        raise invalid
    with database() as db:
        row = db.execute("""SELECT p.* FROM portfolios p LEFT JOIN emails e ON e.handle=p.handle
                            WHERE e.address=? OR (? IS NULL AND p.handle=? AND e.address IS NULL)""",
                         (address, address, body.handle)).fetchone()
        salt = row["salt"] if row else secrets.token_bytes(16)
        digest = password_hash(body.password, salt)
        if not row or not secrets.compare_digest(row["digest"], digest):
            raise invalid
        handle = row["handle"]
        token = secrets.token_urlsafe(32)
        if not db.execute(
            """UPDATE portfolios SET session=?, expires=? WHERE handle=? AND digest=?
               AND (SELECT address FROM emails WHERE handle=?) IS ?""",
            (token, time() + 604800, handle, digest, handle, address),
        ).rowcount:
            raise invalid
        request.session.update(owner=handle, token=token)
        result = studio_profile(db, owner(request, db))
        result["needs_email"] = not address
        return result


class Privacy(BaseModel):
    published: bool
    downloads: bool
    links: bool


class AccountEdit(BaseModel):
    password: str = Field(min_length=1, max_length=256)
    new_password: str | None = Field(default=None, min_length=12, max_length=256)
    username: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9-]{2,29}$")
    confirmation: str | None = None


def preferences(db, handle):
    row = db.execute("SELECT downloads, links FROM privacy WHERE handle=?", (handle,)).fetchone()
    return {key: bool(row[key]) if row else True for key in ("downloads", "links")}


@router.get("/api/account/privacy")
def read_privacy(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    with database() as db:
        row = owner(request, db)
        return {"published": bool(row["published"]), **preferences(db, row["handle"])}


@router.put("/api/account/privacy")
def update_privacy(body: Privacy, request: Request):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row = owner(request, db)
        handle = row["handle"]
        if body.published and not all(row[key].strip() for key in ("name", "headline", "bio")):
            raise HTTPException(422, "Complete your portfolio before publishing.")
        db.execute("UPDATE portfolios SET published=? WHERE handle=?", (body.published, handle))
        db.execute("INSERT OR REPLACE INTO privacy VALUES(?,?,?)",
                   (handle, body.downloads, body.links))
        if body.published:
            activate_alias(db, handle)
        return {"published": body.published}


@router.post("/api/account/{operation}")
def change_account(operation: str, body: AccountEdit, request: Request):
    with database() as db:
        row = owner(request, db)
    handle = row["handle"]
    throttle(request, "settings", handle)
    if not secrets.compare_digest(row["digest"], password_hash(body.password, row["salt"])):
        raise HTTPException(403, "Check your current password.")
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        owner(request, db)
        plan = db.execute("SELECT * FROM members WHERE handle=?", (handle,)).fetchone()
        if operation=="delete" and body.confirmation==handle and plan:
            if plan["subscription"] or db.execute(
                    "SELECT 1 FROM orders WHERE member=? AND status='open' AND (expires>? OR checkout IS NOT NULL)",
                    (plan["id"],time())).fetchone():
                raise HTTPException(409,"Finish checkout or end your subscription before deleting this account.")
            db.execute("DELETE FROM model_calls WHERE activity IN (SELECT id FROM usage_log WHERE member=?)",(plan["id"],))
            db.execute("DELETE FROM usage_log WHERE member=?", (plan["id"],))
            db.execute("UPDATE members SET referrer=NULL WHERE referrer=?",(plan["id"],))
        tables = ["members","privacy", "recovery", "emails", "mail_links", "identities"]
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_notes'").fetchone():
            tables.append("studio_notes")
        if operation == "delete" and body.confirmation == handle:
            for table in [*tables, "portfolios"]:
                db.execute(f"DELETE FROM {table} WHERE handle=?", (handle,))
            db.execute("DELETE FROM attempts WHERE bucket=?", ("organize:" + handle,))
            request.session.clear()
            published_agent.cache_clear()
            return {"deleted": True}
        if operation == "username" and body.username:
            if body.username in (handle, "eric"):
                raise HTTPException(409, "Choose a different portfolio URL.")
            try:
                for table in ["portfolios", *tables]:
                    db.execute(f"UPDATE {table} SET handle=? WHERE handle=?", (body.username, handle))
            except sqlite3.IntegrityError:
                raise HTTPException(409, "That portfolio URL is taken.") from None
            handle = body.username
        elif operation == "password" and body.new_password:
            if body.new_password == body.password:
                raise HTTPException(422, "Use a different new password.")
            db.execute("DELETE FROM mail_links WHERE handle=?", (handle,))
            salt = secrets.token_bytes(16)
            db.execute("UPDATE portfolios SET salt=?, digest=? WHERE handle=?",
                       (salt, password_hash(body.new_password, salt), handle))
        else:
            raise HTTPException(422, "Check the confirmation and try again.")
        token = secrets.token_urlsafe(32)
        db.execute("UPDATE portfolios SET session=? WHERE handle=?", (token, handle))
        request.session.update(owner=handle, token=token)
        return {"handle": handle}


@router.post("/api/logout")
def logout(request: Request):
    with database() as db:
        db.execute(
            "UPDATE portfolios SET session=NULL WHERE session=?", (request.session.get("token"),)
        )
    request.session.clear()
    return {"ok": True}


@router.get("/api/me")
def me(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    with database() as db:
        return studio_profile(db, owner(request, db))


@router.put("/api/me")
def save(body: Profile, request: Request):
    with database() as db:
        handle = owner(request, db)["handle"]
        if body.published and not all(v.strip() for v in (body.name, body.headline, body.bio)):
            raise HTTPException(422, "Complete all fields before publishing.")
        db.execute(
            """UPDATE portfolios SET name=?, headline=?, bio=?, published=?, github=?, linkedin=?
                      WHERE handle=? AND session=?""",
            (body.name, body.headline, body.bio, body.published, body.github, body.linkedin,
             handle, request.session["token"]),
        )
        if body.published:
            activate_alias(db, handle)
        return studio_profile(db, owner(request, db))


def published(handle):
    if handle == DEMO_HANDLE:
        return dict(handle=handle, name="Alex Morgan", headline="Principal AI Engineer",
                    bio=DEMO_SOURCE.read_text(encoding="utf-8"), demo=True,
                    published=True, github="", linkedin="", downloads=True)
    if not os.getenv("PORTFOLIO_DB"):
        raise HTTPException(404, "Portfolio unavailable.")
    with database() as db:
        if handle == "eric":
            binding = db.execute(
                """SELECT m.handle FROM portfolio_aliases a
                   LEFT JOIN members m ON m.id=a.member WHERE a.alias='eric'"""
            ).fetchone()
            if not binding or not binding["handle"]:
                raise HTTPException(404, "Portfolio unavailable.")
            handle = binding["handle"]
        row = db.execute(
            "SELECT * FROM portfolios WHERE handle=? AND published=1", (handle,)
        ).fetchone()
        if not row:
            raise HTTPException(404, "Portfolio unavailable.")
        data = profile(row)
        plan = usage.member(db,handle)
        if usage.paid(plan):
            data["brand"] = plan["brand"]
        else:
            data["referral"] = plan["id"]
        options = preferences(db, handle)
        if not options["links"]:
            data["github"] = data["linkedin"] = ""
        data["downloads"] = options["downloads"]
        if plan["id"] == featured_member() and data["github"].lower() == "https://github.com/ericentrup":
            data["connected_github"] = True
        return data


@public_router.get("/api/p/{handle}")
def public_profile(handle: str, response: Response):
    response.headers["Cache-Control"] = "no-store"
    data = published(handle)
    if not data.get("downloads", True):
        data.pop("bio", None)
    return data


def charge_question(handle):
    hour = int(time() // 3600)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if handle == DEMO_HANDLE:
            # Keep request counters separate from all real accounts.
            db.execute("INSERT OR IGNORE INTO portfolios(handle,published) VALUES(?,1)", (handle,))
        total = db.execute(
            "SELECT SUM(requests) FROM portfolios WHERE window=?", (hour,)
        ).fetchone()[0]
        if (total or 0) >= 100:
            raise HTTPException(429, "Portfolio service is busy. Try next hour.")
        changed = db.execute(
            """UPDATE portfolios SET requests=CASE WHEN window=? THEN requests+1
                              ELSE 1 END, window=? WHERE handle=? AND published=1
                              AND (window!=? OR requests<30)""",
            (hour, hour, handle, hour),
        )
        if not changed.rowcount:
            raise HTTPException(429, "Question limit reached. Try again next hour.")


def portfolio_agent(candidate):
    agent = published_agent(candidate["handle"], candidate["name"],
                            candidate["headline"], candidate["bio"],
                            connected_github=candidate.get("connected_github", False))
    agent.expire_idle()
    return agent


@public_router.post("/api/p/{handle}/chat")
def answer(handle: str, body: Question, request: Request):
    candidate = published(handle)
    handle = candidate["handle"]
    if os.getenv("PORTFOLIO_DB"):
        charge_question(handle)
    agent = portfolio_agent(candidate)
    session = request.session.setdefault("thread_id", uuid4().hex)
    conversation = request.session.get("conversation_ids", {}).get(handle, session)
    with usage.track(handle, "public", conversation):
        result = agent.ask(body.message, f"{handle}:{session}")
    if isinstance(result, dict):
        return result
    bio = agent.candidate["bio"]
    result = format_evidence(result, bio)
    if "> — **" not in result:
        result = add_matching_passage(result, body.message, bio)
    return {"response": result}


@public_router.post("/api/p/{handle}/reset")
def reset_profile(handle: str, request: Request):
    candidate = published(handle)
    handle = candidate["handle"]
    if session := request.session.get("thread_id"):
        portfolio_agent(candidate).reset(f"{handle}:{session}")
        # A new conversation counts separately without resetting other portfolios.
        ids = request.session.setdefault("conversation_ids", {})
        ids.pop(handle, None)
        if len(ids) >= 10:
            ids.pop(next(iter(ids)))
        ids[handle] = uuid4().hex
    return {"status": "ok"}


@public_router.post("/api/chat")
def featured_chat(body: Question, request: Request):
    return answer("eric", body, request)


@public_router.post("/api/reset")
def featured_reset(request: Request):
    return reset_profile("eric", request)


def add_matching_passage(answer: str, question: str, bio: str) -> str:
    """Recover a closely matching line without sending data to another service."""
    def keywords(text):
        words = re.findall(r"[a-z]{4,}", text.lower())
        return {re.sub(r"(ing|ed|s)$", "", word) for word in words
                if word not in {"what", "does", "experience", "with", "have", "that",
                                "this", "from", "about", "their", "which", "would"}}

    if len(answer) < 120 or answer.rstrip().endswith("?"):
        return answer
    topic = keywords(question)
    claims = keywords(answer)
    best = 0
    selected = None
    for number, line in enumerate(bio.splitlines(), 1):
        if line.startswith("#") or not 30 <= len(line) <= 600:
            continue
        words = keywords(line)
        shared = words & claims
        if len(shared) < 4 or not shared & topic or len(shared) < len(words) * 0.4:
            continue
        score = len(shared) + 3 * len(shared & topic)
        if score > best:
            selected = number
            best = score
    if selected:
        return answer + "\n\n" + format_evidence(f"[SOURCE {selected}]", bio)
    return answer


def format_evidence(answer: str, bio: str) -> str:
    """Only attribute excerpts found in the published profile."""
    source = "\n".join(bio.splitlines())
    lines = bio.splitlines()
    output = []
    seen = set()
    for line in re.sub(r"\[SOURCE\s+(\d+)\]", r"\n[SOURCE \1]\n", answer).splitlines():
        marker = re.fullmatch(r"\[SOURCE (\d+)\]", line.strip())
        if marker:
            number = int(marker[1])
            if not 1 <= number <= len(lines) or number in seen:
                continue
            seen.add(number)
            passage = lines[number - 1].strip().removeprefix("- ").strip()
            if not passage or passage.startswith("#"):
                continue
            escaped = re.sub(r"([^\w\s])", r"\\\1", passage)
            output.extend(["", f"> {escaped}", ">", f"> — **Candidate profile**, line {number}", ""])
            continue
        text = line.strip()
        marked = text.startswith("EVIDENCE:")
        quote = re.fullmatch(r'(?:[-*>]\s*)?["“](.+)["”]', text)
        if not marked and not quote:
            output.append(line)
            continue

        excerpt = quote.group(1) if quote else text.removeprefix("EVIDENCE:").strip().strip('"“”')
        if len(excerpt) < 12:
            if not marked:
                output.append(line)
            continue
        pattern = r"\s+".join(map(re.escape, excerpt.split()))
        match = re.search(pattern, source)
        if match:
            start = source.count("\n", 0, match.start()) + 1
            end = start + match.group().count("\n")
            location = f"line {start}" if start == end else f"lines {start}–{end}"
            escaped = re.sub(r"([^\w\s])", r"\\\1", " ".join(match.group().split()))
            output.extend(["", f"> {escaped}", ">", f"> — **Candidate profile**, {location}", ""])
        elif not marked:
            output.append(line)
    return "\n".join(output).strip()



oauth.install(router, database, normalize_email, password_hash, throttle)
billing.install(router,database,owner)
career.install(router,database,owner)
studio.install(router, database, owner)
router.include_router(public_router)
