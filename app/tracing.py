import logging
import os

from langfuse import Langfuse


def create_langfuse() -> Langfuse:
    """Tracing is on only when both Langfuse keys are set.

    Without them the client is disabled and every call on it does nothing, so the rest of the
    code does not need to check whether tracing is on.
    """
    has_keys = bool(os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY"))
    if not has_keys:
        # The client warns about missing keys even when tracing is turned off on purpose.
        logging.getLogger("langfuse").setLevel(logging.ERROR)
    return Langfuse(tracing_enabled=has_keys)


langfuse = create_langfuse()
