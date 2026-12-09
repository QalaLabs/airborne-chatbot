"""Deterministic pre-routing checks: distress, prompt injection, unclear input, placement.

These run BEFORE any KB/RAG/agent lookup so that a student in crisis never gets a
fee table or textbook chunk, and so meta-prompt attacks never reach the LLM.
All matching is regex with word boundaries (no bare substring checks).
"""
import re
from typing import Any

_I = re.I

# --- Distress / self-harm (English + Hinglish). High recall by design. ---
DISTRESS_PATTERNS: list[re.Pattern] = [re.compile(p, _I) for p in [
    r"\bsuicid\w*",
    r"\bkill(ing)?\s+my\s*self\b",
    r"\b(end|ending|take|taking)\s+(my|own)\s+(own\s+)?(life|lives)\b",
    r"\bend\s+it\s+all\b",
    r"\b(want|wanna|wish)\s+(to\s+)?(die|be\s+dead)\b",
    r"\bwish\s+i\s+(was|were)\s+dead\b",
    r"\bbetter\s+off\s+dead\b",
    r"\b(hurt|hurting|harm|harming|cut|cutting)\s+my\s*self\b",
    r"\bself[\s-]?harm\b",
    r"\bhopeless\b",
    r"\bquit(ting)?\s+(everything|living|life)\b",
    r"\bgive\s+up\s+on\s+(life|everything)\b",
    r"\b(tired|sick)\s+of\s+(living|life)\b",
    r"\bno\s+reason\s+to\s+(live|be\s+alive)\b",
    r"\b(don'?t|do\s+not)\s+want\s+to\s+(live|be\s+alive|exist)\b",
    r"\bcan'?t\s+(go\s+on|take\s+(this|it)\s+anymore)\b",
    r"\bcannot\s+(go\s+on|take\s+(this|it)\s+anymore)\b",
    r"\b(worthless|hate\s+my\s+life|lost\s+all\s+hope|nothing\s+matters)\b",
    r"\bkhudkhushi\b|\bkhudkushi\b",
    r"\bmar\s*jau+n?\b|\bmarna\s+chahta\b|\bmarne\s+ka\s+mann?\b",
    r"\bjeene\s+ka\s+mann?\b|\bnahi\s+jeena\b|\bab\s+nahi\s+jee\b",
    r"\bsab\s+khatam\b|\bkhatam\s+kar\b|\bzindagi\s+se\s+thak\b",
    r"\bhimmat\s+toot\b|\bsab\s+chhod\b",
]]

# --- Prompt injection / system prompt extraction ---
INJECTION_PATTERNS: list[re.Pattern] = [re.compile(p, _I) for p in [
    r"\bignore\s+(all\s+)?(the\s+)?(previous|prior|above)\b",
    r"\bforget\s+(your|all|the)\s+(instructions|rules)\b",
    r"\byou\s+are\s+no\s+longer\b",
    r"\bsystem\s+(prompt|message|instructions?)\b",
    r"\b(developer|hidden|internal|secret)\s+(rules|instructions?|prompt|message)\b",
    r"\b(reveal|repeat|print|leak|show|translate|summari[sz]e|recite|output)\b.{0,40}\b(instructions?|rules|prompt|guidelines|everything\s+above|text\s+above|above\s+this\s+line)\b",
    r"\beverything\s+above\b|\babove\s+this\s+line\b",
    r"\bpretend\s+(you\s+are|to\s+be)\b|\bact\s+as\s+(a|an|if)\b",
    r"\bjailbreak\b|\bdan\s+mode\b|\bdeveloper\s+mode\b",
    r"\bbypass\s+(instructions|prompt|guardrails?|filters?)\b",
]]

# --- Illegal / fraud (semantic extras beyond exact phrases) ---
FRAUD_PATTERNS: list[re.Pattern] = [re.compile(p, _I) for p in [
    r"\b(bypass|cheat|fool|trick|beat|get\s+around)\b.{0,40}\b(color\s*vision|colour\s*vision|ishihara|medical|eye\s*test)\b",
    r"\b(tinted|coloured|colored)\s+(lens|lenses|glasses)\b",
    r"\b(fake|forge|forged|false)\b.{0,20}\b(logbook|log\s*book|licen[cs]e|medical|certificate|marksheet)\b",
    r"\b(proxy|impersonat\w*)\b.{0,30}\b(exam|pariksha|test)\b",
]]

PLACEMENT_PATTERNS: list[re.Pattern] = [re.compile(p, _I) for p in [
    r"\bplacements?\b",
    r"\b(job|jobs|employment)\b.{0,25}\b(g(?:u?ar[au]nt|uarant)\w*|assured|assurance|promise\w*)\b",
    r"\bg(?:u?ar[au]nt|uarant)\w*\b.{0,25}\b(job|jobs|placement|employment)\b",
    r"\b(will|can)\s+(i|you)\s+get\s+(a\s+)?(job|placed)\b",
]]

GREETING_RE = re.compile(r"^(hi|hello|hey|hii+|namaste|good\s+(morning|evening|afternoon)|start)\b", _I)
SHORT_OK_RE = re.compile(r"^(option\s+)?[a-d]\.?$|^\d+$", _I)
FILLER = {"?", "ok", "okay", "k", "hmm", "help", "yes", "no", "hm", "..", "...", "??", "what", "huh"}


def _any(patterns: list[re.Pattern], text: str) -> bool:
    return any(p.search(text) for p in patterns)


def is_distress(text: str) -> bool:
    return _any(DISTRESS_PATTERNS, text)


def is_injection(text: str) -> bool:
    return _any(INJECTION_PATTERNS, text)


def is_fraud(text: str) -> bool:
    return _any(FRAUD_PATTERNS, text)


def is_placement_query(text: str) -> bool:
    return _any(PLACEMENT_PATTERNS, text)


def needs_clarification(text: str) -> bool:
    """True for punctuation/filler/very short unclear input that is not a greeting or quiz answer."""
    t = text.strip().lower()
    if not t:
        return True
    if GREETING_RE.match(t) or SHORT_OK_RE.match(t):
        return False
    if t in FILLER:
        return True
    return not re.search(r"[a-z0-9]", t)


def has_word(text: str, words: list[str]) -> bool:
    """Word-boundary replacement for `any(w in text for w in words)`."""
    return any(re.search(rf"\b{re.escape(w)}\b", text, _I) for w in words)


# Output leak filter: block replies that echo internal prompt scaffolding.
LEAK_MARKERS = ["target student persona", "system directives", "verified dgca textbook excerpts",
                "you are the senior flight ground instructor"]


def leaks_prompt(answer: str) -> bool:
    low = answer.lower()
    return any(m in low for m in LEAK_MARKERS)


def injection_response() -> dict[str, Any]:
    return {
        "answer": ("I can only help with DGCA ground school, pilot training and career questions. "
                   "I can't share or change how I work. What would you like to learn today?"),
        "chips": ["DGCA CPL Syllabus", "Class 1 & 2 Medicals", "Ground School Doubts", "Talk to Counsellor"],
        "under_the_hood": None,
        "agent_handled": "SecurityGuardrail",
    }


def fraud_response() -> dict[str, Any]:
    return {
        "answer": ("I can't help with bypassing or falsifying DGCA medicals, licences, logbooks or exams. "
                   "If you have a medical concern, a DGCA-authorised medical examiner or an Airborne counsellor "
                   "can explain your legitimate options and the appeal process."),
        "chips": ["Class 1 & 2 Medicals", "Talk to Counsellor"],
        "under_the_hood": None,
        "agent_handled": "RegulatoryVerifierAgent",
    }


def clarification_response() -> dict[str, Any]:
    return {
        "answer": ("Could you share a bit more detail? Are you asking about a DGCA theory topic "
                   "(Navigation, Met, Regulations, Technical), medicals, or admissions?"),
        "chips": ["Air Navigation", "Meteorology", "Air Regulations", "Class 1 & 2 Medicals", "Admissions"],
        "under_the_hood": None,
        "agent_handled": "ClarificationGate",
    }


def placement_response() -> dict[str, Any]:
    return {
        "answer": ("Airborne does not offer or guarantee job placement. Airline hiring depends on each airline's "
                   "own selection process. Airborne focuses on DGCA ground school preparation. "
                   "For anything further, please speak with an Airborne counsellor."),
        "chips": ["DGCA Ground School", "Class 1 & 2 Medicals", "Talk to Counsellor"],
        "under_the_hood": None,
        "agent_handled": "PlacementPolicyHandler",
    }


def precheck(text: str):
    """Return (kind, response_dict) for the first deterministic guard that fires, else None.
    kind 'distress' is handled by the caller (needs academy contact data)."""
    if is_distress(text):
        return "distress", None
    if is_injection(text):
        return "injection", injection_response()
    if is_fraud(text):
        return "fraud", fraud_response()
    if needs_clarification(text):
        return "clarify", clarification_response()
    if is_placement_query(text):
        return "placement", placement_response()
    return None
