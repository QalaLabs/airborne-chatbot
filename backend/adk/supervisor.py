"""
Google ADK Supervisor Agent for Airborne Aviation Assistant.
Implements Level 0 Fast-Path Deterministic Guardrails (0 Token Cost) and
Level 1 Sub-Agent Delegation to specialized ADK Agents.
"""

import os
import re
from typing import Dict, Any, Optional
from backend.adk.base import ADKAgent, ADKAgentContext
from backend.adk.agents import (
    TheoryTutorADKAgent,
    AdmissionsAdvisorADKAgent,
    RegulatoryVerifierADKAgent,
    QuizMasterADKAgent
)
from backend.agents.router import IntentRouter
from backend.models.student_profile import StudentPersona

class AirborneADKSupervisor(ADKAgent):
    """
    Root Orchestrator / Supervisor following Google ADK Multi-Agent architecture.
    Choreographs sub-agents, enforces strict domain and safety guardrails,
    and returns standardized responses with ground school citations and escalation data.
    """
    def __init__(self, kb_path: str = "backend/knowledge_base.json", api_key: Optional[str] = None):
        system_instruction = (
            "You are the Chief Coordinator at Airborne Aviation Academy.\n"
            "Choreograph incoming cadet queries between TheoryTutor, AdmissionsAdvisor, RegulatoryVerifier, and QuizMaster."
        )
        self.theory_tutor_agent = TheoryTutorADKAgent(api_key=api_key)
        self.admissions_agent = AdmissionsAdvisorADKAgent(kb_path=kb_path)
        self.regulatory_agent = RegulatoryVerifierADKAgent(kb_path=kb_path)
        self.quiz_agent = QuizMasterADKAgent()

        super().__init__(
            name="AirborneADKSupervisor",
            description="Chief Multi-Agent Orchestrator for Airborne Aviation Academy.",
            system_instruction=system_instruction,
            model="gemini-1.5-flash",
            tools=[],
            api_key=api_key
        )
        # Wrap our proven high-performance router as the deterministic Level-0 engine
        self._router = IntentRouter(kb_path=kb_path, api_key=api_key)

    def run(self, message: str, context: Optional[ADKAgentContext] = None) -> Dict[str, Any]:
        """
        Executes the hierarchical ADK routing loop:
        1. Fast-Path Deterministic Guardrails (0 token cost)
        2. Specialized ADK Sub-Agent Delegation
        3. Returns grounded payload with UI chips and 'under_the_hood' metadata
        """
        persona = StudentPersona.GROUND_SCHOOL_CADET
        if context and context.persona:
            try:
                persona = StudentPersona(context.persona)
            except Exception:
                pass

        # Execute through the intent router which dispatches to sub-agents
        result = self._router.route_and_process(message, persona=persona)
        return result
