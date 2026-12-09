import json
import os
import sqlite3
import time
import urllib.request
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.ai_engine import ai_engine
from backend.feedback_store import feedback_store
from backend.models.student_profile import StudentPersona
from backend.services.firestore_session_manager import (
    cloud_session_manager as session_manager,
)

app = FastAPI(
    title="Airborne Aviation AI Assistant API",
    description="24/7 DGCA Pilot Training AI Assistant with 30-minute daily cap, RAG, and WhatsApp/Phone escalation",
    version="1.1.0"
)

# Enable CORS for cross-origin website embedding
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "aviation_rag.db"
LEADS_FILE = BASE_DIR / "data" / "leads.json"
STATIC_DIR = BASE_DIR / "static"
if not LEADS_FILE.parent.exists():
    LEADS_FILE.parent.mkdir(parents=True, exist_ok=True)
if not LEADS_FILE.exists():
    with open(LEADS_FILE, "w", encoding="utf-8") as f:
        json.dump([], f)

# Initialize persistent leads table in SQLite
def init_leads_table():
    with sqlite3.connect(str(DB_PATH), timeout=30.0) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                email TEXT,
                query TEXT,
                student_id TEXT,
                created_at TEXT,
                timestamp REAL
            );
        """)

init_leads_table()

def get_client_ip(request: Request) -> str:
    """Extract client IP handling reverse proxies & Cloud Run X-Forwarded-For"""
    x_forwarded_for = request.headers.get("x-forwarded-for")
    if x_forwarded_for:
        # Cloud Run appends the real client IP last; earlier entries are client-supplied and spoofable.
        return x_forwarded_for.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"

class SessionInitRequest(BaseModel):
    student_id: str

class SessionHeartbeatRequest(BaseModel):
    student_id: str
    elapsed_seconds: int | None = 15

class ChatRequest(BaseModel):
    student_id: str
    message: str
    persona: StudentPersona | None = StudentPersona.GROUND_SCHOOL_CADET

class PersonaUpdateRequest(BaseModel):
    student_id: str
    persona: StudentPersona

class LeadRequest(BaseModel):
    name: str
    phone: str
    email: str | None = ""
    query: str | None = ""
    student_id: str | None = ""

@app.get("/api/health")
def health_check():
    return {
        "status": "online",
        "service": "Airborne Aviation 24/7 AI Assistant",
        "version": "1.1.0",
        "timestamp": time.time()
    }

@app.post("/api/session/init")
def init_session(req: SessionInitRequest, request: Request):
    client_ip = get_client_ip(request)
    session = session_manager.get_session(req.student_id, client_ip=client_ip)
    return session

@app.post("/api/session/heartbeat")
def session_heartbeat(req: SessionHeartbeatRequest, request: Request):
    client_ip = get_client_ip(request)
    session = session_manager.record_activity(req.student_id, req.elapsed_seconds or 15, client_ip=client_ip)
    return session

ENABLE_DEMO_CONTROLS = os.environ.get("ENABLE_DEMO_CONTROLS", "false").lower() == "true"
ADMIN_API_KEY = os.environ.get("ADMIN_API_KEY", "")

@app.get("/api/config")
def public_config():
    return {"demo_controls": ENABLE_DEMO_CONTROLS}

@app.post("/api/session/reset")
def reset_session(req: SessionInitRequest, request: Request):
    auth = request.headers.get("authorization", "")
    if not ENABLE_DEMO_CONTROLS or not ADMIN_API_KEY or auth != f"Bearer {ADMIN_API_KEY}":
        raise HTTPException(status_code=403, detail="Not allowed")
    session_manager.reset_student(req.student_id)
    return session_manager.get_session(req.student_id)

@app.post("/api/chat")
def chat(req: ChatRequest, request: Request):
    student_id = req.student_id.strip()
    message = req.message.strip()
    client_ip = get_client_ip(request)

    if not student_id or not message:
        raise HTTPException(status_code=400, detail="student_id and message are required")

    # Check session usage cap: 30 minutes (1800s) per student per day (persisted in SQLite with IP tracking)
    session = session_manager.get_session(student_id, client_ip=client_ip)
    if session["is_capped"]:
        escalation_data = ai_engine.generate_escalation_data(
            message,
            "Daily AI interaction allowance of 30 minutes reached"
        )
        return {
            "answer": (
                "⏱️ **Daily AI Limit Reached (30 Minutes)**\n\n"
                "You have utilized your 30 minutes of free AI flight counseling for today! "
                "Our 24/7 Senior Flight Training Advisors are available right now to answer any remaining questions. "
                "Please connect with us on **WhatsApp** or call our **Helpline** below for priority admission and loan support."
            ),
            "chips": ["Connect on WhatsApp", "Call Admissions Desk", "Request Call Back"],
            "escalation": escalation_data,
            "session": session,
            "is_capped": True
        }

    # Usage accounting model: active time is counted ONLY via /api/session/heartbeat (no per-turn deduction).
    history = feedback_store.get_history(student_id, limit=8)

    # Process query with Aviation AI Engine (using EduBot IntentRouter & Subagents)
    persona = req.persona or StudentPersona.GROUND_SCHOOL_CADET
    ai_result = ai_engine.answer_query(message, persona=persona, chat_history=history)

    uth = ai_result.get("under_the_hood") or {}
    feedback_store.add_turn(student_id, "user", message)
    feedback_store.add_turn(student_id, "assistant", ai_result["answer"],
                            citations={"book": uth.get("primary_book"), "page": uth.get("page_number")} if uth else None,
                            confidence=uth.get("confidence_score") if uth else None,
                            agent=ai_result.get("agent_handled"))

    return {
        "answer": ai_result["answer"],
        "chips": ai_result.get("chips", []),
        "escalation": ai_result.get("escalation", {}),
        "under_the_hood": ai_result.get("under_the_hood", None),
        "agent_handled": ai_result.get("agent_handled", "AviationAIEngine"),
        "session": session,
        "is_capped": session["is_capped"]
    }

class FlagRequest(BaseModel):
    student_id: str
    query: str
    answer: str
    reason: str | None = ""
    confidence: float | None = None
    citations: dict[str, Any] | None = None

@app.post("/api/feedback/flag")
def flag_answer(req: FlagRequest):
    fid = feedback_store.add_flag(req.student_id, req.query, req.answer, req.citations, req.confidence, req.reason or "")
    return {"success": True, "flag_id": fid}

def _require_admin(request: Request):
    auth = request.headers.get("authorization", "")
    if not ADMIN_API_KEY or auth != f"Bearer {ADMIN_API_KEY}":
        raise HTTPException(status_code=403, detail="Not allowed")

@app.get("/api/admin/weekly-review")
def weekly_review(request: Request, days: int = 7):
    _require_admin(request)
    return feedback_store.weekly_review(days=days)

@app.post("/api/persona/update")
def update_persona(req: PersonaUpdateRequest):
    return {"status": "success", "student_id": req.student_id, "persona": req.persona}

@app.post("/api/leads")
def capture_lead(req: LeadRequest):
    now_ts = time.time()
    now_str = time.strftime("%Y-%m-%d %H:%M:%S")

    # 1. Persist directly to SQLite database (persists across Cloud Run restarts)
    with sqlite3.connect(str(DB_PATH), timeout=30.0) as con:
        con.execute("""
            INSERT INTO leads (name, phone, email, query, student_id, created_at, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?);
        """, (req.name, req.phone, req.email, req.query, req.student_id, now_str, now_ts))

    # 2. Append to leads.json for local compatibility
    lead_obj = {
        "name": req.name,
        "phone": req.phone,
        "email": req.email,
        "query": req.query,
        "student_id": req.student_id,
        "created_at": now_str,
        "timestamp": now_ts
    }
    try:
        with open(LEADS_FILE, encoding="utf-8") as f:
            leads = json.load(f)
        leads.append(lead_obj)
        with open(LEADS_FILE, "w", encoding="utf-8") as f:
            json.dump(leads, f, indent=2)
    except Exception:
        pass

    # 3. Optional: Dispatch to webhook if configured
    webhook_url = os.environ.get("LEAD_WEBHOOK_URL")
    if webhook_url:
        try:
            req_post = urllib.request.Request(
                webhook_url,
                data=json.dumps(lead_obj).encode("utf-8"),
                headers={"Content-Type": "application/json"}
            )
            urllib.request.urlopen(req_post, timeout=5.0)
        except Exception as e:
            print(f"[Lead Webhook Error]: {e}")

    return {
        "success": True,
        "message": "Senior Flight Instructor will call you within 15 minutes!",
        "lead": lead_obj
    }

@app.get("/api/knowledge")
def get_knowledge_base():
    return ai_engine.kb

# Serve widget and static files
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

@app.get("/widget.js")
def get_widget_js():
    return FileResponse(str(STATIC_DIR / "widget.js"), media_type="application/javascript")

@app.get("/widget.css")
def get_widget_css():
    return FileResponse(str(STATIC_DIR / "widget.css"), media_type="text/css")

@app.get("/embed-demo")
def embed_demo():
    return FileResponse(str(STATIC_DIR / "embed-demo.html"))

@app.get("/")
def home():
    return FileResponse(str(STATIC_DIR / "index.html"))
