import json
import os
import re
import urllib.parse
import urllib.request
from typing import Dict, Any, List, Optional
from backend.rag_pipeline import rag_pipeline
from backend.models.student_profile import StudentPersona
from backend.raptor_module import raptor_engine
from backend.agents.quiz_engine import quiz_engine
from backend.services.gemini_service import gemini_service

DEFAULT_GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent"

def clean_textbook_text(raw_text: str) -> str:
    """Cleans OCR page headers and chapter labels while preserving theoretical explanation"""
    import re
    text = re.sub(r'^\s*\d+\s*\n+', '', raw_text)
    text = re.sub(r'^\s*Chapter\s+\d+[\s\w\(\)]*\n+', '', text, flags=re.I)
    cleaned = text.strip()
    return cleaned

def is_question_bank_fragment(raw_text: str) -> bool:
    """Detects if chunk is predominantly a test bank with options a, b, c, d"""
    import re
    lines = [line.strip().lower() for line in raw_text.splitlines() if line.strip()]
    single_letters = sum(1 for line in lines if line in ['a', 'b', 'c', 'd', 'a.', 'b.', 'c.', 'd.'])
    return single_letters >= 3 or len(re.findall(r'\b[a-d]\.\b', raw_text)) >= 3

_STOP = {"what","is","the","and","or","to","for","in","on","a","an","of","how","does","do","can","tell","me","about",
         "why","when","which","where","are","be","with","from","this","that","it","explain","right","please"}

def term_coverage(query: str, text: str) -> float:
    """Fraction of the query's content terms present in the chunk (honest relevance proxy, 0..1)."""
    import re
    terms = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2 and w not in _STOP]
    if not terms:
        return 0.0
    low = text.lower()
    return sum(1 for w in terms if w[:max(4, len(w) - 2)] in low) / len(terms)

def cited_chunk(answer: str, chunks):
    """Return the chunk whose page number the LLM actually cited, else None."""
    import re
    pages = {int(n) for n in re.findall(r"[Pp](?:age|\.)\s*(\d+)", answer)}
    for c in chunks:
        if c["page_number"] in pages:
            return c
    return None

CONFIDENCE_FLOOR = 0.4

class TheoryTutorAgent:
    """
    Autonomous subagent specialized in resolving DGCA Ground School theoretical doubts
    across Air Navigation, Aviation Meteorology, Air Regulations, Technical General,
    and Radio Telephony.
    Integrates RAPTOR tree retrieval and concise textbook citations.
    Testing Agent is activated on-demand or at end-of-session.
    """
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", DEFAULT_GEMINI_KEY)
        self.last_subject: Optional[str] = None
        self.last_book: Optional[str] = None
        self.last_page: Optional[int] = None

    def generate_with_gemini(self, question: str, context_chunks: List[Dict[str, Any]], persona: StudentPersona) -> Optional[str]:
        formatted_context = "\n\n".join([
            f"--- [Textbook: {c['book_title']}, Page {c['page_number']}, Subject: {c['subject']}] ---\n{c['text']}"
            for c in context_chunks
        ])

        persona_guidance = (
            "The student is a beginner (10+2 / Arts / Commerce). Use clear physical analogies, intuitive intuition, and encourage them."
            if persona == StudentPersona.ASPIRING_BEGINNER else
            "The student is an active DGCA Ground School cadet preparing for Pariksha exams. Use rigorous DGCA terminology, exact formulas, and exam question traps."
            if persona == StudentPersona.GROUND_SCHOOL_CADET else
            "The student is converting a foreign license (FAA/EASA) to DGCA CPL. Highlight India-specific airspace regulations and composite exam nuances."
        )

        is_deep_dive = bool(re.search(r"\b(deep\s*dive|explain\s+(?:more|further)|in\s+detail)\b", question, re.I))
        length_guidance = (
            "The student asked for a DEEP DIVE. Provide a thorough, structured explanation with mechanics, key formulas, and DGCA exam traps."
            if is_deep_dive else
            "Keep the answer CRISP and high-signal (max 2–4 short sentences or 3–5 tight bullet points). Do NOT write long paragraphs, preambles, or unrequested quizzes. "
            "End with a brief 1-line offer to deep dive if the concept has exam nuances (e.g., '*Want a deep dive into the mechanics or DGCA exam traps on this?*')."
        )

        system_instruction = (
            "You are the Senior Flight Ground Instructor at Airborne Aviation Academy (DGCA Approved Pilot Training Institute).\n"
            f"Target Student Persona: {persona_guidance}\n\n"
            "Answer the student's doubt accurately based strictly on the provided verified DGCA textbook excerpts.\n"
            f"{length_guidance}\n"
            "Do NOT include 'Referred Background Source', 'Referenced DGCA Textbooks', or raw citation headers in your reply (sources are shown separately in the Under the Hood panel)."
        )

        user_prompt = f"Student Question: {question}\n\nVerified DGCA Textbook Excerpts:\n{formatted_context}"

        response = gemini_service.generate(
            prompt=user_prompt,
            system_instruction=system_instruction,
            temperature=0.2,
            max_output_tokens=1200
        )
        if response:
            return response

        return None

    def answer_theory_query(self, message: str, persona: StudentPersona = StudentPersona.GROUND_SCHOOL_CADET) -> Dict[str, Any]:
        """
        Retrieves verified textbook chunks and synthesizes an authoritative response
        complete with 'under_the_hood' metadata, syllabus breadcrumbs, and DGCA practice quiz.
        """
        rag_results = rag_pipeline.search(message, top_k=3)

        if not rag_results:
            return {
                "answer": (
                    f"Thank you for your question regarding **\"{message}\"**.\n\n"
                    "Our Chief Flying Instructor (CFI) and Ground School faculty are available to clarify this theoretical question in detail.\n\n"
                    "📖 **Referred Background Source:** DGCA Pilot Training Curriculum & Airborne Aviation Ground School Syllabus"
                ),
                "chips": ["DGCA 5 Subjects", "CPL Ground School", "Class 1 & 2 Medicals", "Talk to Ground Instructor"],
                "under_the_hood": {
                    "matched": False,
                    "confidence_score": 0.0,
                    "retrieval_method": "DGCA Syllabus Fallback",
                    "primary_book": "Airborne Aviation Ground Syllabus",
                    "page_number": None,
                    "subject": "General Aviation Ground Training",
                    "chunk_excerpt": "No direct textbook match above similarity threshold."
                }
            }

        top_chunk = rag_results[0]
        raw_score = top_chunk.get("score", 15.0)
        coverage = term_coverage(message, top_chunk["text"])
        confidence = round(min(95.0, coverage * 100.0), 1)
        if coverage < CONFIDENCE_FLOOR:
            return {
                "answer": ("I am not sure based on the verified DGCA textbooks. "
                           "Please ask your ground instructor, or flag this question so Airborne can review it."),
                "chips": ["Talk to Ground Instructor", "DGCA 5 Subjects", "Class 1 & 2 Medicals"],
                "under_the_hood": {"matched": False, "confidence_score": confidence,
                                   "retrieval_method": "Low relevance - declined to answer",
                                   "primary_book": None, "page_number": None,
                                   "subject": top_chunk["subject"], "chunk_excerpt": ""},
            }
        subj_cluster = raptor_engine.resolve_subject_cluster(message) or top_chunk["subject"]
        breadcrumb_info = raptor_engine.get_syllabus_breadcrumb(subj_cluster)

        self.last_subject = top_chunk["subject"]
        self.last_book = top_chunk["book_title"]
        self.last_page = top_chunk["page_number"]

        # Cache context-matching quiz for on-demand testing if student asks to be quizzed
        matched_quiz = quiz_engine.match_quiz_for_query(message, top_chunk["subject"])
        if matched_quiz:
            quiz_engine.last_quiz = matched_quiz

        default_chips = ["Deep Dive", "🎯 Quiz Me on this Topic", "CPL Ground School", "Class 1 & 2 Medicals"]

        # Try Gemini LLM generation if key is configured
        gemini_ans = self.generate_with_gemini(message, rag_results, persona)
        if gemini_ans:
            top_chunk = cited_chunk(gemini_ans, rag_results) or top_chunk
            return {
                "answer": gemini_ans,
                "chips": default_chips,
                "under_the_hood": {
                    "matched": True,
                    "confidence_score": confidence,
                    "retrieval_method": f"RAPTOR Hierarchical Tree ({subj_cluster}) + Gemini Flash",
                    "primary_book": top_chunk["book_title"],
                    "page_number": top_chunk["page_number"],
                    "subject": top_chunk["subject"],
                    "syllabus_breadcrumb": breadcrumb_info["breadcrumb"],
                    "recommended_next": breadcrumb_info["recommended_next"],
                    "chunk_excerpt": top_chunk["text"][:300].strip() + "..."
                }
            }

        # LLM unavailable: never paste raw textbook/OCR/MCQ chunks to the student.
        import logging
        logging.getLogger("theory_tutor").error("LLM generation failed; returning safe fallback (no raw chunks)")
        return {
            "answer": (
                "Our AI tutor is temporarily unavailable. Please flag this question "
                "or ask your ground instructor."
            ),
            "chips": ["Talk to Ground Instructor", "DGCA 5 Subjects", "Class 1 & 2 Medicals"],
            "under_the_hood": {
                "matched": False,
                "confidence_score": 0.0,
                "retrieval_method": "LLM unavailable - safe fallback",
                "primary_book": None,
                "page_number": None,
                "subject": top_chunk["subject"],
                "chunk_excerpt": "",
            },
        }
