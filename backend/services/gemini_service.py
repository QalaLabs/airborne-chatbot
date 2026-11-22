"""
Vertex AI & Gemini Model Service for Airborne Aviation Academy.
Connects to Google Cloud Vertex AI using Project airborne-aviation-505100,
location=global, and model=gemini-3.1-flash-lite.
"""
import os
import json
import logging
import warnings
from typing import Optional, List, Dict, Any

warnings.filterwarnings("ignore", message=".*automatic function calling.*")

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

logger = logging.getLogger("gemini_service")

DEFAULT_PROJECT_ID = os.environ.get("GOOGLE_CLOUD_PROJECT", "airborne-aviation-505100")
DEFAULT_LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "global")
DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite")

class GeminiService:
    def __init__(
        self,
        project_id: str = DEFAULT_PROJECT_ID,
        location: str = DEFAULT_LOCATION,
        model: str = DEFAULT_MODEL
    ):
        self.project_id = project_id
        self.location = location
        self.model = model
        self._client = None
        self._init_client()

    def _init_client(self):
        try:
            from google import genai
            self._client = genai.Client(
                vertexai=True,
                project=self.project_id,
                location=self.location
            )
            logger.info(f"Initialized Vertex AI Gemini Client: model={self.model}, project={self.project_id}, location={self.location}")
        except Exception as e:
            logger.warning(f"Could not initialize google.genai Client: {e}")
            self._client = None

    def generate(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        temperature: float = 0.2,
        max_output_tokens: int = 1500
    ) -> Optional[str]:
        """Generates text content using the configured Gemini model (Vertex AI or Gemini API)."""
        if not self._client:
            self._init_client()

        if self._client:
            try:
                from google.genai import types
                config = types.GenerateContentConfig(
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                )
                if system_instruction:
                    config.system_instruction = system_instruction
                
                resp = self._client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=config
                )
                if resp and resp.text:
                    return resp.text.strip()
            except Exception as e:
                logger.error(f"Vertex AI Gemini generation error: {e}")

        # Fallback to standard generative API if GEMINI_API_KEY is provided
        api_key = os.environ.get("GEMINI_API_KEY")
        if api_key:
            import urllib.request
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
            payload = {
                "contents": [{"parts": [{"text": (f"{system_instruction}\n\n{prompt}" if system_instruction else prompt)}]}],
                "generationConfig": {"temperature": temperature, "maxOutputTokens": max_output_tokens}
            }
            try:
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-goog-api-key": api_key}
                )
                with urllib.request.urlopen(req, timeout=12.0) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    candidates = data.get("candidates", [])
                    if candidates:
                        parts = candidates[0].get("content", {}).get("parts", [])
                        if parts:
                            return parts[0].get("text", "").strip()
            except Exception as e:
                logger.error(f"Gemini API Key fallback error: {e}")

        return None

gemini_service = GeminiService()
