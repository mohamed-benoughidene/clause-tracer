"""Adapter for the AI provider (OpenRouter).

Implements the `AiClient` port defined in core (Spec section 8).
"""

from clause_tracer.adapters.openrouter.client import OpenRouterClient

__all__ = ["OpenRouterClient"]
