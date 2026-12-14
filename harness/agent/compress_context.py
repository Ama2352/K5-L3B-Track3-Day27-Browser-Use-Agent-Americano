"""Nén phần lịch sử phòng, giữ bằng chứng và các ref hiện hành."""
from __future__ import annotations

from typing import Any, Mapping

from harness.runtime.types import Snapshot, StepContext


def compress_context(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    default_prompt: str,
) -> str:
    prefix, room_start, remainder = default_prompt.partition("<room_context>\n")
    room, room_end, suffix = remainder.partition("\n</room_context>")
    if not room_start or not room_end:
        return default_prompt

    evidence, history_start, history = room.rpartition("Lịch sử hành động gần nhất trong phòng:\n")
    if not history_start:
        return default_prompt

    recent_actions = history.splitlines()[-6:]
    return prefix + room_start + evidence + history_start + "\n".join(recent_actions) + room_end + suffix
