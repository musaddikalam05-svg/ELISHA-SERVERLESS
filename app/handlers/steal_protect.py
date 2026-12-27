"""Disabled mini-game module (/steal, /protect, /give removed)."""
from __future__ import annotations

async def _disabled_handler(update, context) -> None:
    return None

async def steal_command(*args, **kwargs):
    return None

async def steal_callback(*args, **kwargs):
    return None

async def protect_command(*args, **kwargs):
    return None

async def protect_callback(*args, **kwargs):
    return None
