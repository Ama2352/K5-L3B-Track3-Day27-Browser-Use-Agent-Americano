"""Nén phần lịch sử phòng, giữ bằng chứng và các ref hiện hành."""
from __future__ import annotations

import json
import re
from typing import Any, Mapping

from harness.runtime.types import Snapshot, StepContext


def compress_context(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    default_prompt: str,
) -> str:
    start, marker, tail = default_prompt.partition("<progress_log>\n")
    progress_text, end, rest = tail.partition("\n</progress_log>")
    if marker and end:
        try:
            progress = json.loads(progress_text)
        except ValueError:
            progress = None
        if isinstance(progress, dict) and isinstance(progress.get("tried_actions_log"), list):
            progress["tried_actions_log"] = [
                {key: entry[key] for key in ("action_type", "fingerprint", "ok", "error_code")
                 if key in entry}
                for entry in progress["tried_actions_log"][-8:]
                if isinstance(entry, dict)
            ]
            compact = json.dumps(progress, ensure_ascii=False, separators=(",", ":"))
            default_prompt = start + marker + compact + end + rest

    # Preserve visible prose and all ref fields. Compact only the generated ref JSON.
    default_prompt = re.sub(
        r"(?m)^interactive_refs:\n(\[.*?\])\n(?=</current_snapshot>$)",
        _compact_refs,
        default_prompt,
        flags=re.DOTALL,
    )
    prefix, room_start, remainder = default_prompt.partition("<room_context>\n")
    room, room_end, suffix = remainder.partition("\n</room_context>")
    if not room_start or not room_end:
        return default_prompt

    evidence, history_start, history = room.rpartition("Lịch sử hành động gần nhất trong phòng:\n")
    if not history_start:
        return default_prompt

    recent_actions = history.splitlines()[-6:]
    return prefix + room_start + evidence + history_start + "\n".join(recent_actions) + room_end + suffix


def _compact_refs(match: re.Match[str]) -> str:
    try:
        refs = json.loads(match.group(1))
    except ValueError:
        return match.group()
    return "interactive_refs:\n" + json.dumps(refs, ensure_ascii=False, separators=(",", ":")) + "\n"
