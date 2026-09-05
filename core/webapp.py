"""Mini App HTTP API + static file serving, mounted on the FastAPI app.

All /app/api routes require a signed session token (Bearer header) issued in
exchange for valid Telegram initData, and are scoped to that user's data.
"""
import logging
import secrets
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core import db
from core.config import PET_API_SECRET
from core.services import expenses as expense_svc
from core.services import pet as pet_svc
from core.services import reminders as reminder_svc
from core.services import todos as todo_svc
from core.timeutil import parse_utc, user_tz
from core.webapp_auth import issue_session, verify_init_data, verify_session

logger = logging.getLogger(__name__)

_WEBAPP_DIR = Path(__file__).resolve().parent.parent / "webapp"


class InitRequest(BaseModel):
    init_data: str


class TodoCreate(BaseModel):
    title: str


class TodoPatch(BaseModel):
    is_done: bool


class PetTokenRequest(BaseModel):
    secret: str
    telegram_id: int


def _user(authorization: str | None) -> dict:
    token = (authorization or "").removeprefix("Bearer ").strip()
    tid = verify_session(token)
    if tid is None:
        raise HTTPException(status_code=401, detail="Invalid session")
    return db.get_or_create_user(tid, None)


def register_webapp(app: FastAPI) -> None:
    @app.post("/app/api/session")
    async def session(body: InitRequest):
        identity = verify_init_data(body.init_data)
        if identity is None:
            raise HTTPException(status_code=401, detail="Bad initData")
        return {"token": issue_session(identity["tid"]), "name": identity["name"]}

    # ---------- todos ----------

    @app.get("/app/api/todos")
    async def list_todos(authorization: str | None = Header(None)):
        user = _user(authorization)
        items = todo_svc.open_items(user["id"])
        return {"items": [{"id": t["id"], "title": t["title"]} for t in items]}

    @app.post("/app/api/todos")
    async def create_todo(body: TodoCreate, authorization: str | None = Header(None)):
        user = _user(authorization)
        try:
            item = todo_svc.add(user["id"], body.title)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"item": {"id": item["id"], "title": item["title"]}}

    @app.patch("/app/api/todos/{todo_id}")
    async def patch_todo(todo_id: int, body: TodoPatch, authorization: str | None = Header(None)):
        user = _user(authorization)
        if not body.is_done:
            raise HTTPException(status_code=422, detail="only completion supported")
        if not todo_svc.complete(user["id"], todo_id):
            raise HTTPException(status_code=404, detail="Not found")
        return {"ok": True}

    @app.delete("/app/api/todos/{todo_id}")
    async def delete_todo(todo_id: int, authorization: str | None = Header(None)):
        user = _user(authorization)
        if not todo_svc.delete(user["id"], todo_id):
            raise HTTPException(status_code=404, detail="Not found")
        return {"ok": True}

    # ---------- reminders ----------

    @app.get("/app/api/reminders")
    async def list_reminders(authorization: str | None = Header(None)):
        user = _user(authorization)
        tz = user_tz(user)
        items = []
        for r in reminder_svc.upcoming(user["id"]):
            local = parse_utc(r["remind_at"]).astimezone(tz)
            items.append({
                "id": r["id"],
                "message": r["message"],
                "when": local.strftime("%a %d %b, %I:%M %p"),
                "recurring": r["recurring"],
            })
        return {"items": items}

    @app.delete("/app/api/reminders/{reminder_id}")
    async def delete_reminder(reminder_id: int, authorization: str | None = Header(None)):
        user = _user(authorization)
        if not reminder_svc.cancel(user["id"], reminder_id):
            raise HTTPException(status_code=404, detail="Not found")
        return {"ok": True}

    # ---------- expenses ----------

    @app.get("/app/api/expenses")
    async def expense_summary(period: str = "week", authorization: str | None = Header(None)):
        user = _user(authorization)
        tz = user_tz(user)
        rows = expense_svc.summary_rows(user["id"], period, tz)
        total, cats = expense_svc.aggregate(rows)
        return {
            "period": period,
            "total": round(total, 2),
            "categories": [{"category": c, "amount": round(a, 2)} for c, a in cats],
        }

    # ---------- desktop pet ----------

    @app.post("/app/api/pet-token")
    async def pet_token(body: PetTokenRequest):
        """Exchange the desktop pet's shared secret for a short-lived session
        token scoped to the given telegram_id. Disabled unless PET_API_SECRET
        is set."""
        if not PET_API_SECRET or not secrets.compare_digest(body.secret, PET_API_SECRET):
            raise HTTPException(status_code=401, detail="Bad secret")
        db.get_or_create_user(body.telegram_id, None)
        return {"token": issue_session(body.telegram_id)}

    @app.get("/app/api/pet-state")
    async def pet_state(authorization: str | None = Header(None)):
        user = _user(authorization)
        return pet_svc.build_state(user)

    app.mount("/app", StaticFiles(directory=_WEBAPP_DIR, html=True), name="webapp")
