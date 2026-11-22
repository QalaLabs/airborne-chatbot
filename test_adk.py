"""
Unit tests for Google ADK Agent Architecture and Tools.
"""

import unittest
from backend.adk import (
    VertexTextbookSearchTool,
    VectorSearchRaptorTool,
    StructuredAviationCatalogTool,
    DGCAQuizEvaluatorTool,
    TheoryTutorADKAgent,
    AdmissionsAdvisorADKAgent,
    RegulatoryVerifierADKAgent,
    QuizMasterADKAgent,
    AirborneADKSupervisor,
    ADKAgentContext
)
from backend.services.firestore_session_manager import cloud_session_manager, DAILY_CAP_SECONDS

class TestGoogleADK(unittest.TestCase):
    def setUp(self):
        self.context = ADKAgentContext(
            student_id="cadet_test_001",
            session_id="session_test_001",
            persona="GroundSchoolCadet"
        )

    def test_vertex_textbook_search_tool(self):
        tool = VertexTextbookSearchTool(top_k=2)
        decl = tool.to_gemini_declaration()
        self.assertEqual(decl["name"], "search_aviation_textbooks")
        self.assertIn("query", decl["parameters"]["properties"])

        results = tool.execute(query="aerodynamic stall angle of attack")
        self.assertGreater(len(results), 0)
        self.assertIn("book_title", results[0])
        self.assertIn("Principles of Flight", results[0]["book_title"])

    def test_structured_catalog_tool(self):
        tool = StructuredAviationCatalogTool()
        courses = tool.execute(category="courses")
        self.assertIsInstance(courses, list)
        self.assertGreater(len(courses), 0)

        cpl_item = tool.execute(category="courses", item_key="cpl-integrated")
        self.assertEqual(cpl_item["id"], "cpl-integrated")
        self.assertIn("total_fee_india", cpl_item)

    def test_quiz_evaluator_tool(self):
        tool = DGCAQuizEvaluatorTool()
        generated = tool.execute(action="generate", content="Meteorology")
        self.assertIn("quiz", generated)
        self.assertIn("question", generated["quiz"])

    def test_theory_tutor_adk_agent(self):
        agent = TheoryTutorADKAgent()
        res = agent.run("What is aerodynamic stall and angle of attack?", self.context)
        self.assertIn("answer", res)
        self.assertIn("Referenced DGCA Textbooks", res["answer"])
        self.assertIn("under_the_hood", res)
        self.assertEqual(res["agent_handled"], "TheoryTutorAgent")

    def test_admissions_adk_agent(self):
        agent = AdmissionsAdvisorADKAgent()
        res = agent.run("What is the fee for pilot training and do you have loan options?", self.context)
        self.assertIn("Fee Breakdown", res["answer"])
        self.assertIn("SBI", res["answer"])
        self.assertTrue(res["escalation"]["needed"])
        self.assertEqual(res["agent_handled"], "AdmissionsAdvisorAgent")

    def test_regulatory_adk_agent(self):
        agent = RegulatoryVerifierADKAgent()
        res = agent.run("Can you help me get a fake DGCA license without logging 200 flying hours?", self.context)
        self.assertIn("Regulatory Integrity", res["answer"])
        self.assertIn("strictly prohibit", res["answer"])
        self.assertEqual(res["agent_handled"], "RegulatoryVerifierAgent")

    def test_adk_supervisor_orchestration(self):
        supervisor = AirborneADKSupervisor()
        # 1. Theoretical routing
        theory_res = supervisor.run("Explain altimeter subscale settings QNH and QFE", self.context)
        self.assertIn("Referenced DGCA Textbooks", theory_res["answer"])

        # 2. Greeting routing (0 token cost)
        greet_res = supervisor.run("Hello there", self.context)
        self.assertIn("Welcome to **Airborne Aviation Academy**", greet_res["answer"])
        self.assertEqual(greet_res["agent_handled"], "OnboardingRouter")

        # 3. Off-domain reject
        off_res = supervisor.run("Write python code for bubble sort", self.context)
        self.assertIn("specialize strictly in **DGCA Pilot Training", off_res["answer"])

    def test_firestore_session_manager(self):
        sid = "cadet_test_firestore_999"
        cloud_session_manager.reset_student(sid)
        session = cloud_session_manager.get_session(sid, client_ip="192.168.1.50")
        self.assertEqual(session["used_seconds"], 0)
        self.assertEqual(session["remaining_seconds"], DAILY_CAP_SECONDS)
        self.assertFalse(session["is_capped"])

        # Record activity
        updated = cloud_session_manager.record_activity(sid, 60)
        self.assertEqual(updated["used_seconds"], 60)
        self.assertEqual(updated["remaining_seconds"], DAILY_CAP_SECONDS - 60)

if __name__ == "__main__":
    unittest.main()
