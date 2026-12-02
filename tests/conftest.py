"""Shared test setup. The tests never call a real AI model: they are free, fast and work offline."""
import os
import sys
from pathlib import Path
from typing import Any

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

os.environ.setdefault("MODEL", "groq:qwen/qwen3.8-27b")
os.environ.setdefault("GROQ_API_KEY", "test-key-not-used")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class ScriptedModel(BaseChatModel):
    """A fake chat model that replies with a fixed script of messages, one per call.

    Use it to pretend an agent decided to call a certain tool, then gave a certain answer.
    """

    script: list = []
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        reply = self.script[min(self.calls, len(self.script) - 1)]
        self.calls += 1
        if isinstance(reply, Exception):
            raise reply
        return ChatResult(generations=[ChatGeneration(message=reply)])


def call(tool_name: str, call_id: str = "c1", **args) -> AIMessage:
    """An AI message that calls one tool."""
    return AIMessage(content="", tool_calls=[{"name": tool_name, "args": args, "id": call_id}])


@pytest.fixture
def scripted():
    return ScriptedModel
