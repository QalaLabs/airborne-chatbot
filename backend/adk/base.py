"""
Google Agent Development Kit (ADK) Base Contracts for Airborne Aviation Assistant.
Defines base interfaces for ADK Agents, Tools, and Tool Execution Contexts.
"""

from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass, field
import os
import inspect
import json

DEFAULT_ADK_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite")

@dataclass
class ADKToolParameter:
    name: str
    type_name: str
    description: str
    required: bool = True
    default: Any = None

class ADKTool:
    """Standard Google ADK Tool specification and executor."""
    def __init__(
        self,
        name: str,
        description: str,
        parameters: Optional[List[ADKToolParameter]] = None,
        func: Optional[Callable[..., Any]] = None
    ):
        self.name = name
        self.description = description
        self.parameters = parameters or []
        self.func = func

    def to_gemini_declaration(self) -> Dict[str, Any]:
        """Converts tool definition to Gemini / Vertex AI Function Declaration schema."""
        properties = {}
        required = []
        for p in self.parameters:
            properties[p.name] = {
                "type": p.type_name,
                "description": p.description
            }
            if p.required:
                required.append(p.name)

        return {
            "name": self.name,
            "description": self.description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required
            }
        }

    def execute(self, **kwargs) -> Any:
        if self.func:
            return self.func(**kwargs)
        raise NotImplementedError(f"Tool {self.name} has no execution handler implemented.")


@dataclass
class ADKAgentContext:
    student_id: str
    session_id: str
    persona: str = "GroundSchoolCadet"
    chat_history: List[Dict[str, str]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


class ADKAgent:
    """Base Agent class following Google ADK Multi-Agent abstractions."""
    def __init__(
        self,
        name: str,
        description: str,
        system_instruction: str,
        model: str = DEFAULT_ADK_MODEL,
        tools: Optional[List[ADKTool]] = None,
        api_key: Optional[str] = None
    ):
        self.name = name
        self.description = description
        self.system_instruction = system_instruction
        self.model = model
        self.tools = tools or []
        self.api_key = api_key
        self._tool_map = {t.name: t for t in self.tools}

    def add_tool(self, tool: ADKTool):
        self.tools.append(tool)
        self._tool_map[tool.name] = tool

    def get_tool(self, name: str) -> Optional[ADKTool]:
        return self._tool_map.get(name)

    def run(self, message: str, context: Optional[ADKAgentContext] = None) -> Dict[str, Any]:
        raise NotImplementedError("Subclasses must implement run()")
