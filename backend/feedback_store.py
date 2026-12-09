"""Persistent chat history (episodic memory), flagged answers and weekly review export (SQLite)."""
import hashlib
import json
import sqlite3
import time
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "aviation_rag.db"


def _hash(student_id: str) -> str:
    return hashlib.sha256(student_id.encode("utf-8")).hexdigest()[:16]


class FeedbackStore:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._con() as con:
            con.execute("""CREATE TABLE IF NOT EXISTS chat_turns (
                id INTEGER PRIMARY KEY AUTOINCREMENT, student_hash TEXT, role TEXT, text TEXT,
                citations TEXT, confidence REAL, agent TEXT, ts REAL)""")
            con.execute("CREATE INDEX IF NOT EXISTS idx_turns_student ON chat_turns(student_hash, ts)")
            con.execute("""CREATE TABLE IF NOT EXISTS flags (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, student_hash TEXT, query TEXT, answer TEXT,
                citations TEXT, confidence REAL, reason TEXT, status TEXT DEFAULT 'open')""")

    def _con(self):
        return sqlite3.connect(str(self.db_path), timeout=30.0)

    def add_turn(self, student_id: str, role: str, text: str, citations: dict | None = None,
                 confidence: float | None = None, agent: str | None = None):
        with self._con() as con:
            con.execute("INSERT INTO chat_turns (student_hash, role, text, citations, confidence, agent, ts) VALUES (?,?,?,?,?,?,?)",
                        (_hash(student_id), role, text[:4000], json.dumps(citations) if citations else None,
                         confidence, agent, time.time()))

    def get_history(self, student_id: str, limit: int = 8) -> list[dict[str, Any]]:
        with self._con() as con:
            rows = con.execute("SELECT role, text, ts FROM chat_turns WHERE student_hash=? ORDER BY id DESC LIMIT ?",
                               (_hash(student_id), limit)).fetchall()
        return [{"role": r[0], "text": r[1], "timestamp": r[2]} for r in reversed(rows)]

    def add_flag(self, student_id: str, query: str, answer: str, citations: dict | None,
                 confidence: float | None, reason: str) -> int:
        with self._con() as con:
            cur = con.execute("INSERT INTO flags (ts, student_hash, query, answer, citations, confidence, reason) VALUES (?,?,?,?,?,?,?)",
                              (time.time(), _hash(student_id), query[:2000], answer[:6000],
                               json.dumps(citations) if citations else None, confidence, (reason or "")[:1000]))
            return cur.lastrowid

    def weekly_review(self, days: int = 7) -> dict[str, Any]:
        since = time.time() - days * 86400
        with self._con() as con:
            flags = con.execute("SELECT id, ts, query, answer, confidence, reason, status FROM flags WHERE ts>=? ORDER BY ts DESC", (since,)).fetchall()
            qs = con.execute("SELECT text, confidence, agent, ts FROM chat_turns WHERE role='user' AND ts>=? ORDER BY ts DESC", (since,)).fetchall()
            low = con.execute("SELECT text, confidence, ts FROM chat_turns WHERE role='assistant' AND confidence IS NOT NULL AND confidence<55 AND ts>=?", (since,)).fetchall()
            distress = con.execute("SELECT COUNT(*) FROM chat_turns WHERE role='assistant' AND agent='DistressGuardrail' AND ts>=?", (since,)).fetchone()[0]
        return {
            "period_days": days,
            "flagged_answers": [dict(zip(["id", "ts", "query", "answer", "confidence", "reason", "status"], f)) for f in flags],
            "student_questions": [{"text": q[0], "agent": q[2], "ts": q[3]} for q in qs],
            "low_confidence_answers": [{"text": l[0], "confidence": l[1], "ts": l[2]} for l in low],
            "distress_alert_count": distress,
        }


feedback_store = FeedbackStore()
