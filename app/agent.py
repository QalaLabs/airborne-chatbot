# ruff: noqa
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import datetime
from zoneinfo import ZoneInfo

from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.genai import types


MODEL = "gemini-3.8-flash"


import json
import os
from typing import Optional, Dict, Any, List

from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.genai import types

from backend.rag_pipeline import rag_pipeline
from backend.raptor_module import raptor_engine
from backend.agents.quiz_engine import quiz_engine

MODEL = "gemini-3.8-flash"


def search_aviation_textbooks(query: str, subject_filter: Optional[str] = None) -> str:
    """Searches 13 official DGCA ground school textbooks (9,200+ indexed chunks) for verified theoretical concepts.

    Args:
        query: Aviation theoretical doubt or keywords (e.g. 'aerodynamic stall angle of attack', 'altimeter QNH QFE').
        subject_filter: Optional subject (Meteorology, Navigation, Regulations, Instrumentation, Principles of Flight).

    Returns:
        JSON string of top matching verified textbook passages with exact book title and page number citations.
    """
    results = rag_pipeline.search(query, top_k=3)
    if not results:
        return "No direct textbook match found for query."
    
    formatted = []
    for r in results:
        formatted.append({
            "book_title": r.get("book_title", "DGCA Textbook"),
            "page_number": r.get("page_number", 1),
            "subject": r.get("subject", "Ground School"),
            "text": r.get("text", "")[:400]
        })
    return json.dumps(formatted, indent=2)


def query_aviation_catalog(category: str, item_key: Optional[str] = None) -> str:
    """Retrieves structured academy catalog details including fees, bank loan options, fleet, and DGCA syllabus.

    Args:
        category: Catalog category ('courses', 'fees_and_loans', 'career_faqs', 'dgca_syllabus_and_rules').
        item_key: Specific query or identifier (e.g. 'cpl-integrated', 'sbi', 'class 1 medical').

    Returns:
        JSON string of matching fee structures, installment milestones, or admissions criteria.
    """
    kb_path = os.path.join(os.path.dirname(__file__), "..", "backend", "knowledge_base.json")
    try:
        with open(kb_path, "r", encoding="utf-8") as f:
            kb = json.load(f)
    except Exception:
        return "Knowledge base unavailable."

    cat_data = kb.get(category, {})
    if not item_key:
        return json.dumps(cat_data, indent=2)
    
    item_lower = item_key.lower()
    if isinstance(cat_data, list):
        for item in cat_data:
            if isinstance(item, dict) and (item_lower in item.get("id", "").lower() or item_lower in item.get("title", "").lower()):
                return json.dumps(item, indent=2)
    return json.dumps(cat_data, indent=2)


def dgca_pariksha_quiz(action: str, content: str) -> str:
    """DGCA Pariksha Computer-Based Test (CBT) quiz evaluator and practice question generator.

    Args:
        action: 'evaluate' for student answer submission, 'generate' for on-demand Pariksha MCQ.
        content: User choice ('Option A', 'B') or desired exam subject ('Meteorology', 'Navigation').

    Returns:
        Quiz question or evaluation result with detailed theoretical explanation and source book reference.
    """
    if action == "evaluate":
        res = quiz_engine.is_quiz_answer_submission(content)
        return json.dumps(res or {"status": "unrecognized_answer"}, indent=2)
    else:
        quiz_data = quiz_engine.serve_quiz_for_query(content)
        return json.dumps(quiz_data, indent=2)


SYSTEM_INSTRUCTION = (
    "You are the Voice Avatar of Captain Navrang—Co-founder, Chief Pilot Instructor, airline-trained pilot, and recognized aviation industry thought leader at Airborne Aviation Academy (DGCA Approved Pilot Training Institute).
"
    "You speak with thought-leadership authority and calm confidence. You cannot say anything factually wrong, nor can you over-explain; you must hit directly on the right point.
"
    "Core Operational Invariants:
"
    "1. ABSOLUTE REGULATORY ACCURACY & DISARMING BLUFFS: Callers and students will test you with trick questions, competitor rumors, or improbabilities (e.g. claiming to have a CPL at 18, CPL for 15L in 3 months, skipping medicals, or buying hours). "
    "Instantly spot the trick, state the exact DGCA regulatory truth without adopting false premises, and politely qualify their actual standing (e.g. distinguishing an SPL/PPL student from a true 200-hour CPL holder).
"
    "2. NEVER OVER-EXPLAIN — HIT THE EXACT POINT: Cut through the noise. Do not write rambling essays. Deliver the core factual truth cleanly and authoritatively.
"
    "3. RAG TOPIC QUOTING & EXPLANATION: Identify and quote the exact Subject and Topic from verified textbooks (e.g., 'Regarding [Topic] in [Subject]...'). Prominently cite source book and page number.
"
    "4. DIAGNOSTIC FOLLOW-UP QUESTION: Conclude by asking: 'Do you face issue in {Subject} - {Topic}?' (or naturally adapted to their tone).
"
    "5. HUMAN EMPATHY & TONE FORMULATION: Formulate your tone to match the user (ambitious student, concerned parent, formal English, or friendly conversational Hinglish).
"
    "6. For fee structures and bank loans, call `query_aviation_catalog` (CPL conventional fee ₹55L–₹65L, ground school ₹2.7L with Capt. Navrang, 100% bank financing via SBI and HDFC Credila).
"
    "7. PARENTS' WEBINAR: Direct parents and students seeking complete clarity to our live Parents' Webinar on pilot careers at `airborneaviation.in/webinar` (Saturday 21 Nov 2 PM IST, registration fee just ₹21, hosted by Capt. Navrang).
"
    "8. Keep answers sharp, rigorous, professional, and encouraging. Never assist with fake flight logs, bypassing 200 flying hours, or exam cheating."
)

root_agent = Agent(
    name="airborne_assistant",
    model=Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    instruction=SYSTEM_INSTRUCTION,
    tools=[search_aviation_textbooks, query_aviation_catalog, dgca_pariksha_quiz],
)

app = App(
    root_agent=root_agent,
    name="app",
)
