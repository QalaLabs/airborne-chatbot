"""
Specialized Google ADK Sub-Agents for the Airborne Aviation Assistant:
- TheoryTutorADKAgent: DGCA 5 ground school subjects & textbook grounding
- AdmissionsAdvisorADKAgent: CPL courses, fee schedules, bank loans, escalation
- RegulatoryVerifierADKAgent: CAR compliance, eGCA, 200 flying hours, anti-fraud
- QuizMasterADKAgent: Interactive Pariksha CBT question bank & evaluation
"""

import os
from typing import Dict, Any, List, Optional
from backend.adk.base import ADKAgent, ADKAgentContext
from backend.adk.tools import (
    VertexTextbookSearchTool,
    VectorSearchRaptorTool,
    StructuredAviationCatalogTool,
    DGCAQuizEvaluatorTool
)
from backend.models.student_profile import StudentPersona
from backend.agents.theory_tutor import TheoryTutorAgent
from backend.agents.admissions_advisor import AdmissionsAdvisorAgent
from backend.agents.regulatory_verifier import RegulatoryVerifierAgent
from backend.agents.quiz_engine import quiz_engine

class TheoryTutorADKAgent(ADKAgent):
    """Google ADK Sub-Agent for DGCA Ground School Theory."""
    def __init__(self, api_key: Optional[str] = None):
        system_instruction = (
            "You are the Senior Flight Ground Instructor at Airborne Aviation Academy (DGCA Approved Pilot Training Institute).\n"
            "Explain the student's doubt thoroughly, accurately, and professionally based strictly on verified DGCA textbook excerpts.\n"
            "Keep the response concise, direct, and focused strictly on answering the query.\n"
            "You MUST state at the beginning: '📖 **Referred Background Source Book:** [Book Title], Page [Number] ([Subject])'.\n"
            "Always cite textbook titles and page numbers in bold.\n"
            "End with: '📚 **Referenced DGCA Textbooks:** [Book Title] (Page [Number])'."
        )
        tools = [
            VertexTextbookSearchTool(top_k=3),
            VectorSearchRaptorTool()
        ]
        super().__init__(
            name="TheoryTutorAgent",
            description="Autonomous sub-agent specialized in resolving DGCA Ground School theoretical doubts with textbook citations.",
            system_instruction=system_instruction,
            model=os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite"),
            tools=tools,
            api_key=api_key
        )
        self._legacy_tutor = TheoryTutorAgent(api_key=self.api_key)

    def run(self, message: str, context: Optional[ADKAgentContext] = None) -> Dict[str, Any]:
        persona = StudentPersona.GROUND_SCHOOL_CADET
        if context and context.persona:
            try:
                persona = StudentPersona(context.persona)
            except Exception:
                pass
        res = self._legacy_tutor.answer_theory_query(message, persona=persona)
        res["agent_handled"] = self.name
        return res


class AdmissionsAdvisorADKAgent(ADKAgent):
    """Google ADK Sub-Agent for Admissions, Fees, Bank Loans & Escalations."""
    def __init__(self, kb_path: str = "backend/knowledge_base.json"):
        system_instruction = (
            "You are the Senior Flight Admissions Counselor at Airborne Aviation Academy.\n"
            "Provide accurate CPL course durations, only counsellor-verified fee and loan guidance (never quote unapproved figures or partner banks),\n"
            "and eligibility criteria. For loan approvals and fee assistance, present WhatsApp counselor escalation."
        )
        tools = [
            StructuredAviationCatalogTool(kb_path=kb_path)
        ]
        super().__init__(
            name="AdmissionsAdvisorAgent",
            description="Autonomous sub-agent specialized in CPL course selection, fee schedules, bank loans, and escalation.",
            system_instruction=system_instruction,
            model=os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite"),
            tools=tools
        )
        self.catalog_tool = tools[0]
        self._legacy_advisor = AdmissionsAdvisorAgent(kb=self.catalog_tool.kb)

    def run(self, message: str, context: Optional[ADKAgentContext] = None) -> Dict[str, Any]:
        persona = StudentPersona.GROUND_SCHOOL_CADET
        if context and context.persona:
            try:
                persona = StudentPersona(context.persona)
            except Exception:
                pass
        res = self._legacy_advisor.answer_admissions_query(message, persona=persona)
        res["agent_handled"] = self.name
        return res


class RegulatoryVerifierADKAgent(ADKAgent):
    """Google ADK Sub-Agent for DGCA CAR Compliance, Medicals & Anti-Fraud."""
    def __init__(self, kb_path: str = "backend/knowledge_base.json"):
        system_instruction = (
            "You are the Chief Regulatory Compliance Officer at Airborne Aviation Academy.\n"
            "Enforce strict DGCA Aircraft Rules 1937, Class 1/2 medical standards, and official eGCA portal protocols.\n"
            "Strictly refuse any illegal shortcuts, fake logbooks, or bribery."
        )
        tools = [
            StructuredAviationCatalogTool(kb_path=kb_path)
        ]
        super().__init__(
            name="RegulatoryVerifierAgent",
            description="Autonomous sub-agent specialized in DGCA regulatory compliance, medical fitness, and anti-fraud guardrails.",
            system_instruction=system_instruction,
            model=os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite"),
            tools=tools
        )
        self.catalog_tool = tools[0]
        self._legacy_verifier = RegulatoryVerifierAgent(kb=self.catalog_tool.kb)

    def run(self, message: str, context: Optional[ADKAgentContext] = None) -> Dict[str, Any]:
        persona = StudentPersona.GROUND_SCHOOL_CADET
        if context and context.persona:
            try:
                persona = StudentPersona(context.persona)
            except Exception:
                pass
        res = self._legacy_verifier.answer_regulatory_query(message, persona=persona)
        res["agent_handled"] = self.name
        return res


class QuizMasterADKAgent(ADKAgent):
    """Google ADK Sub-Agent for Pariksha Practice Tests and Evaluation."""
    def __init__(self):
        system_instruction = (
            "You are the DGCA Pariksha CBT Examination Officer.\n"
            "Evaluate student pilot practice answers and provide comprehensive theoretical explanations with source references."
        )
        tools = [
            DGCAQuizEvaluatorTool()
        ]
        super().__init__(
            name="DGCAQuizEngine",
            description="Autonomous sub-agent for DGCA Pariksha CBT quiz evaluation and question generation.",
            system_instruction=system_instruction,
            model=os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite"),
            tools=tools
        )

    def run(self, message: str, context: Optional[ADKAgentContext] = None) -> Dict[str, Any]:
        quiz_eval = quiz_engine.is_quiz_answer_submission(message)
        if quiz_eval:
            status_emoji = "✅" if quiz_eval["is_correct"] else "❌"
            status_text = "Correct Answer!" if quiz_eval["is_correct"] else f"Incorrect. The correct answer is Option {quiz_eval['correct_option']}."
            quiz_resp = (
                f"### 🎯 **DGCA Pariksha Practice Assessment**\n\n"
                f"**Question:** *{quiz_eval['question']}*\n\n"
                f"**Your Choice:** Option {quiz_eval['chosen']}\n\n"
                f"{status_emoji} **{status_text}**\n\n"
                f"#### 📖 **Theoretical Explanation:**\n"
                f"{quiz_eval['explanation']}\n\n"
                f"📖 **Referred Background Source Book:** {quiz_eval['source']}"
            )
            return {
                "answer": quiz_resp,
                "chips": ["Try Another Question", "DGCA 5 Subjects", "CPL Ground School", "Class 1 & 2 Medicals"],
                "under_the_hood": {
                    "matched": True,
                    "confidence_score": 100.0,
                    "retrieval_method": "DGCA Pariksha Interactive Assessment Evaluator",
                    "primary_book": quiz_eval["source"].split(":")[0] if ":" in quiz_eval["source"] else quiz_eval["source"],
                    "page_number": 1,
                    "subject": "Pariksha Exam Practice & Self-Assessment",
                    "syllabus_breadcrumb": "DGCA CAR Section 7 > Pariksha CBT Question Bank",
                    "recommended_next": "Next Theoretical Subject Review",
                    "chunk_excerpt": quiz_eval["explanation"]
                },
                "agent_handled": self.name
            }
        
        # On-demand quiz request
        quiz_data = quiz_engine.serve_quiz_for_query(message)
        return {
            "answer": quiz_data["answer"],
            "chips": quiz_data["chips"],
            "under_the_hood": {
                "matched": True,
                "confidence_score": 100.0,
                "retrieval_method": "DGCA Pariksha Interactive Assessment (On Demand)",
                "primary_book": quiz_data["quiz"]["source"],
                "page_number": 1,
                "subject": quiz_data["quiz"]["subject"],
                "syllabus_breadcrumb": f"DGCA CAR Sec 7 > {quiz_data['quiz']['subject']} Practice CBT",
                "recommended_next": "Answer submission and theoretical review",
                "chunk_excerpt": quiz_data["quiz"]["explanation"]
            },
            "agent_handled": self.name
        }
