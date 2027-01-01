"""OAuth authorization code flow for Studio. Provider tokens live for one request."""
import base64
import hashlib
import json
import os
import secrets
import sqlite3
from time import time
from urllib.parse import urlencode
from urllib.request import Request as HTTPRequest, urlopen

from .domains import SITE

from fastapi import HTTPException, Request
from fastapi.responses import RedirectResponse

PROVIDERS = {
    "github": ("https://github.com/login/oauth/authorize",
               "https://github.com/login/oauth/access_token", "user:email"),
    "google": ("https://accounts.google.com/o/oauth2/v2/auth",
               "https://oauth2.googleapis.com/token", "openid email"),
}


def enabled():
    return [name for name in PROVIDERS if all(
        os.getenv(f"OAUTH_{name.upper()}_{key}") for key in ("ID", "SECRET"))]


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS identities (
        provider TEXT, subject TEXT, handle TEXT, PRIMARY KEY(provider,subject),
        UNIQUE(handle,provider))""")


def request_json(url, *, form=None, token=None):
    headers = {"Accept": "application/json", "User-Agent": "Entrupe-Studio"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = urlencode(form).encode() if form else None
    with urlopen(HTTPRequest(url, data=data, headers=headers), timeout=10) as response:
        return json.load(response)


def identity(provider, code, verifier, redirect):
    result = request_json(PROVIDERS[provider][1], form={
        "client_id": os.environ[f"OAUTH_{provider.upper()}_ID"],
        "client_secret": os.environ[f"OAUTH_{provider.upper()}_SECRET"],
        "redirect_uri": redirect, "grant_type": "authorization_code",
        "code": code, "code_verifier": verifier,
    })
    token = result["access_token"]
    if not token:
        raise ValueError
    if provider == "google":
        info = request_json("https://openidconnect.googleapis.com/v1/userinfo", token=token)
        email = info.get("email") if info.get("email_verified") is True else None
        authoritative = bool(info.get("hd")) or (email or "").lower().endswith("@gmail.com")
        return info["sub"], email, authoritative
    info = request_json("https://api.github.com/user", token=token)
    addresses = request_json("https://api.github.com/user/emails", token=token)
    email = next((a["email"] for a in addresses
                  if a.get("primary") is True and a.get("verified") is True), None)
    return str(int(info["id"])), email, True


def resolve(db, provider, subject, address, authoritative, password_hash, session, connecting):
    """Never move a linked provider identity based on a changed email."""
    db.execute("BEGIN IMMEDIATE")
    linked = db.execute("""SELECT handle FROM identities WHERE provider=? AND subject=?""",
                        (provider,subject)).fetchone()
    if connecting:
        current = db.execute("""SELECT p.handle FROM portfolios p JOIN emails e ON p.handle=e.handle
            WHERE e.address=? AND p.session=? AND p.expires>?""",
            (address,session.get("token"),time())).fetchone()
        if not current or (linked and linked["handle"] != current["handle"]):
            raise ValueError("mismatch")
    if linked:
        return linked["handle"]
    account = db.execute("SELECT handle FROM emails WHERE address=?", (address,)).fetchone()
    if not authoritative and not (account and db.execute(
        "SELECT 1 FROM portfolios WHERE handle=? AND session=? AND expires>?",
        (account["handle"],session.get("token"),time())).fetchone()):
        raise ValueError("proof")
    if account:
        handle = account["handle"]
    else:
        if db.execute("SELECT 1 FROM emails WHERE pending=? AND address IS NULL", (address,)).fetchone():
            raise ValueError("pending")
        handle = "portfolio-" + secrets.token_hex(6)
        salt = secrets.token_bytes(16)
        db.execute("INSERT INTO portfolios(handle,salt,digest) VALUES(?,?,?)",
                   (handle,salt,password_hash(secrets.token_urlsafe(48),salt)))
        db.execute("INSERT INTO emails(handle,address) VALUES(?,?)", (handle,address))
        db.execute("DELETE FROM mail_links WHERE address=? AND purpose='register'", (address,))
    db.execute("INSERT INTO identities VALUES(?,?,?)", (provider,subject,handle))
    return handle


def redirect_to(url):
    return RedirectResponse(url, status_code=303,
                            headers={"Cache-Control":"no-store","Referrer-Policy":"no-referrer"})


def callback_url(provider):
    return f"{SITE}/api/auth/{provider}/callback"


def install(router, database, normalize_email, password_hash, throttle):
    @router.get("/api/auth/{provider}/start")
    def start(provider: str, request: Request, connect: bool = False):
        if provider not in enabled():
            raise HTTPException(404)
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        request.session["oauth"] = [provider,state,verifier,time()+600,connect]
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        params = {"client_id":os.environ[f"OAUTH_{provider.upper()}_ID"],
                  "redirect_uri":callback_url(provider), "response_type":"code",
                  "scope":PROVIDERS[provider][2], "state":state,
                  "code_challenge":challenge.decode().rstrip("="), "code_challenge_method":"S256"}
        return redirect_to(PROVIDERS[provider][0] + "?" + urlencode(params))

    @router.get("/api/auth/{provider}/callback")
    def callback(provider: str, request: Request, state: str = "", code: str = ""):
        failure = "/studio?mode=login&auth="
        flow = request.session.pop("oauth", None)
        if (provider not in enabled() or not flow or flow[0] != provider or flow[3] <= time()
                or not secrets.compare_digest(state.encode(), flow[1].encode()) or not code):
            return redirect_to(failure + "cancelled")
        try:
            throttle(request, "oauth", hashlib.sha256(flow[1].encode()).hexdigest())
            subject, email, authoritative = identity(provider,code,flow[2],callback_url(provider))
            if not subject or not email:
                return redirect_to(failure + "unverified")
            address = normalize_email(email)
            with database() as db:
                handle = resolve(db,provider,subject,address,authoritative,password_hash,request.session,flow[4])
                token = secrets.token_urlsafe(32)
                if not db.execute("UPDATE portfolios SET session=?,expires=? WHERE handle=?",
                                  (token,time()+604800,handle)).rowcount:
                    raise ValueError
                from . import usage
                usage.member(db,handle,request.session.get("ref"))
            request.session.clear()
            request.session.update(owner=handle,token=token)
            return redirect_to("/studio?mode=account" if flow[4] else "/studio")
        except sqlite3.IntegrityError:
            return redirect_to(failure + "conflict")
        except (OSError, ValueError, KeyError, TypeError, AttributeError, HTTPException) as exc:
            reason = str(exc) if str(exc) in ("pending", "proof", "mismatch") else "failed"
            return redirect_to(failure + reason)
