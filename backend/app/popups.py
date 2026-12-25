"""Publishing and subscriber collection (SQLite for now)."""
import csv
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from math import sqrt
from pathlib import Path
from typing import Literal
from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from .auth import current_user
from .auth import router as auth_router
from .mailer import send_welcome

DB_PATH = Path(__file__).resolve().parent.parent / "popups.db"
DATABASE_URL = os.getenv("DATABASE_URL", "")  # Postgres in production
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
COLOR = r"^#[0-9a-fA-F]{6}$"
PUBLIC = {"Access-Control-Allow-Origin": "*"}  # only for the two embed routes
router = APIRouter()
router.include_router(auth_router)


class Design(BaseModel):
    headline: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=220)
    cta: str = Field(min_length=1, max_length=32)
    incentive: str = Field(default="", max_length=100)
    popupBg: str = Field(pattern=COLOR)
    buttonBg: str = Field(pattern=COLOR)
    layout: Literal["center", "corner", "bottom"] = "center"


class PublishedPopup(Design):
    variant_b: Design | None = None  # set to run an A/B test


TABLES = (
    "CREATE TABLE IF NOT EXISTS users(email TEXT PRIMARY KEY, salt TEXT, hash TEXT)",
    "CREATE TABLE IF NOT EXISTS ownership(popup_id TEXT PRIMARY KEY, email TEXT)",
    "CREATE TABLE IF NOT EXISTS events(popup_id TEXT, kind TEXT, at TEXT)",
    "CREATE TABLE IF NOT EXISTS popups(id TEXT PRIMARY KEY, owner_key TEXT, config TEXT)",
    "CREATE TABLE IF NOT EXISTS subscribers(popup_id TEXT, email TEXT, "
    "consented_at TEXT, UNIQUE(popup_id, email))",
)


def _run(db, sql: str, args: tuple) -> list[tuple]:
    for table in TABLES:
        db.execute(table)
    cursor = db.execute(sql, args)
    return cursor.fetchall() if cursor.description else []


def query(sql: str, *args) -> list[tuple]:
    if DATABASE_URL:
        import psycopg

        with psycopg.connect(DATABASE_URL) as db:  # commits and closes
            return _run(db, sql.replace("?", "%s"), args)
    with closing(sqlite3.connect(DB_PATH)) as db, db:
        return _run(db, sql, args)


def find(popup_id: str) -> tuple[str, str]:
    rows = query("SELECT owner_key, config FROM popups WHERE id=?", popup_id)
    if not rows:
        raise HTTPException(404, "Popup not found.", headers=PUBLIC)
    return rows[0]


def check_owner(popup_id: str, key: str):
    if not hmac.compare_digest(find(popup_id)[0].encode(), key.encode()):
        raise HTTPException(403, "Wrong owner key.")


@router.post("/api/popups")
def publish(popup: PublishedPopup, user: str = Depends(current_user)):
    popup_id, key = secrets.token_urlsafe(8), secrets.token_urlsafe(24)
    query("INSERT INTO popups VALUES(?,?,?)", popup_id, key, popup.model_dump_json())
    claim_popup(popup_id, user)
    return {"id": popup_id, "key": key}


@router.post("/api/popups/{popup_id}")
def update(popup_id: str, popup: PublishedPopup, x_owner_key: str = Header(),
           user: str = Depends(current_user)):
    check_owner(popup_id, x_owner_key)
    claim_popup(popup_id, user)  # adopts popups published before accounts existed
    query("UPDATE popups SET config=? WHERE id=?", popup.model_dump_json(), popup_id)
    return {"id": popup_id, "key": x_owner_key}


@router.get("/api/popups/{popup_id}")
def read(popup_id: str):
    return JSONResponse(json.loads(find(popup_id)[1]), headers=PUBLIC)


@router.post("/api/popups/{popup_id}/subscribers")
async def subscribe(popup_id: str, request: Request, tasks: BackgroundTasks):
    owner_key = find(popup_id)[0]
    # Sent as text/plain so browsers skip the CORS preflight.
    try:
        data = json.loads(await request.body())
        email = data["email"].strip().lower()
        consent = data["consent"] is True
        variant = data.get("variant")
    except (ValueError, KeyError, TypeError, AttributeError):
        email, consent = "", False
    if not consent or len(email) > 254 or not EMAIL.fullmatch(email):
        raise HTTPException(422, "A valid email and consent are required.", headers=PUBLIC)
    added = query("INSERT INTO subscribers VALUES(?,?,?) ON CONFLICT DO NOTHING RETURNING email",
                  popup_id, email, datetime.now(timezone.utc).isoformat())
    if added:  # repeat submissions never send another email
        record(popup_id, "signup", variant)
        link = urlencode({"p": popup_id, "e": email, "t": token(owner_key, email)})
        tasks.add_task(send_welcome, email, f"/unsubscribe?{link}")
    return JSONResponse({"ok": True}, headers=PUBLIC)


@router.get("/api/popups/{popup_id}/subscribers.csv")
def export(popup_id: str, x_owner_key: str = Header()):
    check_owner(popup_id, x_owner_key)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["email", "consented_at"])
    for email, when in query("SELECT email, consented_at FROM subscribers WHERE popup_id=?", popup_id):
        # Stop spreadsheet apps from running an address as a formula.
        writer.writerow(["'" + email if email[0] in "=+-@" else email, when])
    return Response(out.getvalue(), media_type="text/csv")


@router.get("/embed.js")
def embed():
    return FileResponse(Path(__file__).with_name("embed.js"), media_type="application/javascript")


def token(owner_key: str, email: str) -> str:
    return hmac.new(owner_key.encode(), email.encode(), hashlib.sha256).hexdigest()


def check_token(p: str, e: str, t: str):
    if not hmac.compare_digest(token(find(p)[0], e).encode(), t.encode()):
        raise HTTPException(403, "Invalid unsubscribe link.")


# GET only shows a button, so email scanners cannot unsubscribe people.
@router.get("/unsubscribe", response_class=HTMLResponse)
def unsubscribe_page(p: str, e: str, t: str):
    check_token(p, e, t)
    return '<form method="post"><button>Unsubscribe me</button></form>'


@router.post("/unsubscribe", response_class=HTMLResponse)
def unsubscribe(p: str, e: str, t: str):
    check_token(p, e, t)
    query("DELETE FROM subscribers WHERE popup_id=? AND email=?", p, e)
    return "<p>You have been unsubscribed.</p>"


def record(popup_id: str, kind: str, variant: str | None = None):
    if variant in ("a", "b"):  # A/B results are stored as "view:a", "signup:b", ...
        kind = f"{kind}:{variant}"
    query("INSERT INTO events VALUES(?,?,?)", popup_id, kind, datetime.now(timezone.utc).isoformat())


@router.post("/api/popups/{popup_id}/events")
async def track(popup_id: str, request: Request):
    find(popup_id)
    try:
        data = json.loads(await request.body())
        kind, variant = data["kind"], data.get("variant")
    except (ValueError, KeyError, TypeError):
        kind = variant = None
    if kind not in ("view", "dismiss"):  # signups are only recorded by the server
        raise HTTPException(422, "Unknown event.", headers=PUBLIC)
    record(popup_id, kind, variant)
    return JSONResponse({"ok": True}, headers=PUBLIC)


@router.get("/api/popups/{popup_id}/stats")
def stats(popup_id: str, x_owner_key: str = Header()):
    check_owner(popup_id, x_owner_key)
    counts = dict(query("SELECT kind, COUNT(*) FROM events WHERE popup_id=? GROUP BY kind", popup_id))

    def total(kind):
        return sum(n for name, n in counts.items() if name.split(":")[0] == kind)

    def summary(views, signups):
        rate = round(100 * signups / views, 1) if views else 0
        return {"views": views, "signups": signups, "conversion": rate}

    result = {**summary(total("view"), total("signup")), "dismissals": total("dismiss")}
    if json.loads(find(popup_id)[1]).get("variant_b"):
        a, b = (summary(counts.get(f"view:{v}", 0), counts.get(f"signup:{v}", 0)) for v in "ab")
        result["ab"] = {"a": a, "b": b, "verdict": verdict(a, b)}
    return result


def verdict(a: dict, b: dict, needed: int = 100) -> str:
    """Two-proportion z-test at the 95% level."""
    if min(a["views"], b["views"]) < needed:
        return f"Not enough data yet: each version needs {needed} views."
    pooled = (a["signups"] + b["signups"]) / (a["views"] + b["views"])
    error = sqrt(max(pooled * (1 - pooled), 0) * (1 / a["views"] + 1 / b["views"]))
    rate_a, rate_b = a["signups"] / a["views"], b["signups"] / b["views"]
    if error == 0 or abs(rate_a - rate_b) / error < 1.96:
        return "No clear winner: the difference could be chance."
    return f"Version {'A' if rate_a > rate_b else 'B'} is likely better."


def claim_popup(popup_id: str, email: str):
    query("INSERT INTO ownership VALUES(?,?) ON CONFLICT DO NOTHING", popup_id, email)


@router.get("/api/my/popups")
def my_popups(user: str = Depends(current_user)):
    rows = query("SELECT p.id, p.owner_key, p.config FROM popups p "
                 "JOIN ownership o ON o.popup_id = p.id WHERE o.email=?", user)
    return [
        {"id": i, "key": key, "headline": json.loads(config)["headline"], **stats(i, key)}
        for i, key, config in rows
    ]


@router.post("/api/popups/{popup_id}/delete")
def delete(popup_id: str, user: str = Depends(current_user)):
    if not query("SELECT 1 FROM ownership WHERE popup_id=? AND email=?", popup_id, user):
        raise HTTPException(404, "Popup not found.")
    for table, column in (("subscribers", "popup_id"), ("events", "popup_id"),
                          ("ownership", "popup_id"), ("popups", "id")):
        query(f"DELETE FROM {table} WHERE {column}=?", popup_id)
    return {"ok": True}


@router.get("/demo/{popup_id}", response_class=HTMLResponse)
def demo(popup_id: str, trigger: str = "delay"):
    find(popup_id)  # 404 for unknown ids, so only real ids reach the HTML
    trigger = trigger if trigger in ("delay", "scroll", "exit") else "delay"
    hint = {"delay": "The popup opens after a second.",
            "scroll": "Scroll down to open the popup.",
            "exit": "Move your mouse out through the top of the page."}[trigger]
    return f"""<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Popup test page</title>
<body style="font-family:Arial,sans-serif;margin:40px;min-height:250vh">
<h1>Popup test page</h1>
<p>{hint} Refresh to see it again. Signups and views here count in your stats.</p>
<script src="/embed.js" data-popup="{popup_id}" data-trigger="{trigger}"
        data-delay="1" data-test="true"></script>
</body>"""