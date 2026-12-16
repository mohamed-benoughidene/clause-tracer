"""Adapter for the AI provider (OpenRouter).

Implements the `AiClient` port defined in core (Spec section 8).
"""

from clause_tracer.adapters.openrouter.client import OpenRouterClient
from clause_tracer.adapters.openrouter.cut_off import reply_is_cut_off
from clause_tracer.adapters.openrouter.key_check import check_key

__all__ = ["OpenRouterClient", "check_key", "reply_is_cut_off"]
