"""The reply models of the checking steps (S8-M2-T3).

Every reply model is a strict, frozen Pydantic model that forbids extra
fields. The registry below is filled by M4 to M6; the schema test builds
each one.
"""

from pydantic import BaseModel

REPLY_MODELS: tuple[type[BaseModel], ...] = ()
