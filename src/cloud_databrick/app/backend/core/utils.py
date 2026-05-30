"""Utility helpers for the backend."""

import json
import logging


def format_sse(event: str, data: dict) -> str:
    """Format a single Server-Sent Event string."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


class RichLogger(logging.Logger):
    """Thin wrapper that mirrors the hotspot_chatbot RichAsyncLogger interface."""

    def __init__(self, name: str):
        super().__init__(name)
