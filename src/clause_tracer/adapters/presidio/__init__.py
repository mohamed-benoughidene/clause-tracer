"""Adapter for personal-data detection (Presidio, on the user's computer).

Implements a port defined in core (Spec section 8).
"""

from clause_tracer.adapters.presidio.config import IDENTITY
from clause_tracer.adapters.presidio.detector import PresidioDetector

__all__ = ["IDENTITY", "PresidioDetector"]
