"""
Google ADK Tool implementations for the Airborne Aviation Assistant.
Wraps Vertex AI Search, Vector Search, Cloud SQL / JSON catalog, and DGCA Quiz evaluation
with local fallbacks for self-contained execution.
"""

import os
import json
from typing import Dict, Any, List, Optional
from backend.adk.base import ADKTool, ADKToolParameter
from backend.rag_pipeline import rag_pipeline
from backend.raptor_module import raptor_engine
from backend.agents.quiz_engine import quiz_engine

class VertexTextbookSearchTool(ADKTool):
    """
    Retrieves authoritative textbook excerpts across 13 DGCA official textbooks.
    Integrates with Vertex AI Search when configured, or local SQLite FTS5 BM25.
    """
    def __init__(self, top_k: int = 3):
        parameters = [
            ADKToolParameter(
                name="query",
                type_name="STRING",
                description="Aviation theoretical doubt or keyword query (e.g., 'aerodynamic stall angle of attack', 'altimeter QNH QFE')"
            ),
            ADKToolParameter(
                name="subject_filter",
                type_name="STRING",
                description="Optional subject filter: Meteorology, Navigation, Regulations, Instrumentation, Principles of Flight",
                required=False
            )
        ]
        super().__init__(
            name="search_aviation_textbooks",
            description="Searches 13 official DGCA ground school textbooks (9,200+ indexed chunks) for verified theoretical concepts.",
            parameters=parameters,
            func=self._search
        )
        self.top_k = top_k
        self.gcp_project = os.environ.get("GOOGLE_CLOUD_PROJECT")
        self.vertex_data_store_id = os.environ.get("VERTEX_DATA_STORE_ID")

    def _search(self, query: str, subject_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        # In cloud environment with Vertex Search configured:
        if self.gcp_project and self.vertex_data_store_id:
            try:
                from google.cloud import discoveryengine_v1 as discoveryengine
                client = discoveryengine.SearchServiceClient()
                location = os.environ.get("GOOGLE_CLOUD_LOCATION", "asia-south1")
                serving_config = client.serving_config_path(
                    project=self.gcp_project,
                    location=location,
                    data_store=self.vertex_data_store_id,
                    serving_config="default_config"
                )
                request = discoveryengine.SearchRequest(
                    serving_config=serving_config,
                    query=query,
                    page_size=self.top_k
                )
                response = client.search(request)
                results = []
                for result in response.results:
                    data = result.document.derived_struct_data or {}
                    results.append({
                        "book_title": data.get("title", "DGCA Official Textbook"),
                        "page_number": data.get("page_number", 1),
                        "subject": subject_filter or "Ground School Theory",
                        "text": data.get("snippet", ""),
                        "score": 0.95
                    })
                if results:
                    return results
            except Exception as e:
                print(f"[VertexTextbookSearchTool] Vertex Search fallback to local SQLite: {e}")

        # Local SQLite FTS5 BM25 fallback:
        return rag_pipeline.search(query, top_k=self.top_k)


class VectorSearchRaptorTool(ADKTool):
    """
    Hierarchical abstract summarization and deep cluster search using RAPTOR tree.
    """
    def __init__(self):
        parameters = [
            ADKToolParameter(
                name="query",
                type_name="STRING",
                description="Broad conceptual aviation topic (e.g. 'monsoon weather systems in India', 'jet engine bypass ratio')"
            )
        ]
        super().__init__(
            name="query_raptor_hierarchy",
            description="Performs hierarchical multi-layer retrieval across high-level textbook chapter summaries and granular chunks.",
            parameters=parameters,
            func=self._query_raptor
        )

    def _query_raptor(self, query: str) -> List[Dict[str, Any]]:
        try:
            return raptor_engine.search_tree(query, top_k=2)
        except Exception as e:
            print(f"[VectorSearchRaptorTool] Error querying RAPTOR: {e}")
            return []


class StructuredAviationCatalogTool(ADKTool):
    """
    Queries structured aviation data: CPL/ATPL course information and medical requirements.
    Fee, loan and fleet details are only given as counsellor-verified guidance.
    """
    def __init__(self, kb_path: str = "backend/knowledge_base.json"):
        self.kb_path = kb_path
        self._load_kb()
        parameters = [
            ADKToolParameter(
                name="category",
                type_name="STRING",
                description="Catalog category: 'courses', 'fees_and_loans', 'career_faqs', 'dgca_syllabus_and_rules'"
            ),
            ADKToolParameter(
                name="item_key",
                type_name="STRING",
                description="Specific query or item identifier (e.g. 'cpl-integrated', 'sbi', 'class 1 medical')",
                required=False
            )
        ]
        super().__init__(
            name="query_aviation_catalog",
            description="Retrieves structured academy catalog details including fees, bank loan options, fleet, and DGCA syllabus.",
            parameters=parameters,
            func=self._query_catalog
        )

    def _load_kb(self):
        try:
            with open(self.kb_path, "r", encoding="utf-8") as f:
                self.kb = json.load(f)
        except Exception:
            self.kb = {}

    def _query_catalog(self, category: str, item_key: Optional[str] = None) -> Any:
        cat_data = self.kb.get(category, {})
        if not item_key:
            return cat_data
        
        item_lower = item_key.lower()
        if isinstance(cat_data, list):
            for item in cat_data:
                if isinstance(item, dict):
                    if item_lower in item.get("id", "").lower() or item_lower in item.get("title", "").lower():
                        return item
        return cat_data


class DGCAQuizEvaluatorTool(ADKTool):
    """
    Evaluates student pilot Pariksha MCQ practice answers and retrieves question bank items.
    """
    def __init__(self):
        parameters = [
            ADKToolParameter(
                name="action",
                type_name="STRING",
                description="'evaluate' for student answer submission, 'generate' for on-demand Pariksha MCQ"
            ),
            ADKToolParameter(
                name="content",
                type_name="STRING",
                description="User answer text (e.g. 'Option A', 'B') or desired exam subject"
            )
        ]
        super().__init__(
            name="dgca_quiz_tool",
            description="Interactive DGCA Pariksha Computer-Based Test (CBT) quiz evaluator and practice question generator.",
            parameters=parameters,
            func=self._handle_quiz
        )

    def _handle_quiz(self, action: str, content: str) -> Dict[str, Any]:
        if action == "evaluate":
            eval_res = quiz_engine.is_quiz_answer_submission(content)
            return eval_res or {"error": "Not recognized as a quiz answer"}
        else:
            return quiz_engine.serve_quiz_for_query(content)
