"""
Spire Modules - LLM

LLM client modules used by Spires.
These handle direct API connections to LLM providers.
"""

from .gemini_client import GeminiClient, GeminiAPIError

__all__ = [
    "GeminiClient",
    "GeminiAPIError",
]
