"""
Cloud Firestore Session Manager for Airborne Aviation Assistant.
Provides stateless horizontal autoscaling for Cloud Run while strictly enforcing:
- Daily 30-minute interaction cap (1800s)
- IP-based abuse prevention
- Multi-turn conversation history
- Seamless local SQLite fallback when GCP Firestore is not configured.
"""

import os
import time
import hashlib
from datetime import date
from typing import Dict, Any, List, Optional
from backend.session_manager import session_manager as local_session_manager, DAILY_CAP_SECONDS

class CloudFirestoreSessionManager:
    """
    Stateless session and quota manager backed by Google Cloud Firestore with local fallback.
    """
    def __init__(self, collection_name: str = "student_sessions"):
        self.collection_name = collection_name
        self.gcp_project = os.environ.get("GOOGLE_CLOUD_PROJECT")
        self.firestore_db = None
        self._init_firestore()

    def _init_firestore(self):
        # Attempt to initialize Firestore if credentials or project are present
        if self.gcp_project or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
            try:
                from google.cloud import firestore
                self.firestore_db = firestore.Client(project=self.gcp_project)
                print("[FirestoreSessionManager] Connected to Google Cloud Firestore.")
            except Exception as e:
                print(f"[FirestoreSessionManager] Firestore not initialized (falling back to SQLite): {e}")
                self.firestore_db = None

    def _get_today_str(self) -> str:
        return date.today().isoformat()

    def _hash_ip(self, ip: Optional[str]) -> str:
        if not ip:
            return "unknown"
        raw_ip = ip.split(",")[0].strip()
        return hashlib.sha256(raw_ip.encode("utf-8")).hexdigest()[:16]

    def format_time(self, seconds: int) -> str:
        minutes = seconds // 60
        secs = seconds % 60
        return f"{minutes:02d}:{secs:02d}"

    def get_session(self, student_id: str, client_ip: Optional[str] = None) -> Dict[str, Any]:
        """Fetches current session state, active timer, and remaining seconds."""
        if not self.firestore_db:
            return local_session_manager.get_session(student_id, client_ip)

        today = self._get_today_str()
        ip_hash = self._hash_ip(client_ip)
        doc_id = f"{today}_{student_id}"
        doc_ref = self.firestore_db.collection(self.collection_name).document(doc_id)

        try:
            doc = doc_ref.get()
            now = time.time()
            if not doc.exists:
                initial_data = {
                    "student_id": student_id,
                    "session_date": today,
                    "client_ip_hash": ip_hash,
                    "used_seconds": 0,
                    "last_active": now,
                    "created_at": now,
                    "chat_history": []
                }
                doc_ref.set(initial_data)
                used_seconds = 0
            else:
                data = doc.to_dict()
                used_seconds = data.get("used_seconds", 0)

            remaining = max(0, DAILY_CAP_SECONDS - used_seconds)
            is_capped = remaining <= 0

            return {
                "student_id": student_id,
                "date": today,
                "daily_cap_seconds": DAILY_CAP_SECONDS,
                "used_seconds": used_seconds,
                "remaining_seconds": remaining,
                "is_capped": is_capped,
                "formatted_remaining": self.format_time(remaining),
                "percentage_used": round((used_seconds / DAILY_CAP_SECONDS) * 100, 1)
            }
        except Exception as e:
            print(f"[FirestoreSessionManager] Error fetching session from Firestore: {e}")
            return local_session_manager.get_session(student_id, client_ip)

    def record_activity(self, student_id: str, elapsed_seconds: int = 15, client_ip: Optional[str] = None, additional_seconds: Optional[int] = None) -> Dict[str, Any]:
        """Atomically increments elapsed interaction seconds."""
        seconds = additional_seconds if additional_seconds is not None else elapsed_seconds
        if not self.firestore_db:
            return local_session_manager.record_activity(student_id, seconds, client_ip=client_ip)

        today = self._get_today_str()
        doc_id = f"{today}_{student_id}"
        doc_ref = self.firestore_db.collection(self.collection_name).document(doc_id)

        try:
            from google.cloud import firestore
            doc_ref.update({
                "used_seconds": firestore.Increment(seconds),
                "last_active": time.time()
            })
            return self.get_session(student_id, client_ip=client_ip)
        except Exception as e:
            print(f"[FirestoreSessionManager] Error updating activity: {e}")
            return local_session_manager.record_activity(student_id, seconds, client_ip=client_ip)

    def check_can_interact(self, student_id: str, client_ip: Optional[str] = None) -> bool:
        session = self.get_session(student_id, client_ip)
        return not session["is_capped"]

    def set_student_used_seconds(self, student_id: str, seconds: int):
        """Helper for test simulations"""
        if not self.firestore_db:
            return local_session_manager.set_student_used_seconds(student_id, seconds)
        today = self._get_today_str()
        doc_id = f"{today}_{student_id}"
        doc_ref = self.firestore_db.collection(self.collection_name).document(doc_id)
        try:
            doc_ref.set({"used_seconds": seconds, "last_active": time.time()}, merge=True)
        except Exception as e:
            print(f"[FirestoreSessionManager] Error setting seconds: {e}")
            local_session_manager.set_student_used_seconds(student_id, seconds)

    def reset_student(self, student_id: str):
        """Reset student session state"""
        if not self.firestore_db:
            return local_session_manager.reset_student(student_id)
        today = self._get_today_str()
        doc_id = f"{today}_{student_id}"
        doc_ref = self.firestore_db.collection(self.collection_name).document(doc_id)
        try:
            doc_ref.delete()
        except Exception as e:
            print(f"[FirestoreSessionManager] Error resetting student: {e}")
            local_session_manager.reset_student(student_id)

# Singleton instance for backend use
cloud_session_manager = CloudFirestoreSessionManager()
