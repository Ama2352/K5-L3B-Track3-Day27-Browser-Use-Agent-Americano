"""Chọn một hành động với tối đa một lần thử lại khi JSON không hợp lệ."""
from __future__ import annotations

from typing import Any, Callable, Mapping

from harness.runtime.types import Snapshot, StepContext


ACTION_TYPES = {
    "click_ref", "fill_ref", "select_ref", "check_ref", "navigate",
    "visual_triage_shelf", "set_lock_wheels", "request_handoff", "handoff",
    "wait", "done",
}


def _shelf_query(snapshot: Snapshot) -> str:
    text = str(snapshot.get("text") or "")
    for line in text.splitlines():
        s = line.strip()
        if len(s) >= 24 and any(k in s.casefold() for k in ("lấy", "ấn bản", "bìa", "chọn")):
            return s[:400]
    return s if (s := text.strip()[:400]) else "chọn đúng ấn bản theo tờ dặn trên trang"


def run_agent_step(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    llm_tools: Mapping[str, Callable[..., Any]],
) -> dict[str, Any] | None:
    refs = snapshot.get("refs") or []
    img_count = sum(1 for r in refs if isinstance(r, Mapping) and r.get("role") == "img")
    if route.get("use_visual_decision") and img_count >= 4:
        return {
            "type": "visual_triage_shelf",
            "query": _shelf_query(snapshot),
            "reason": "kệ nhiều ảnh — gọi công cụ thị giác, không chọn mù",
        }

    system_prompt = llm_tools["compose_system_prompt"](route.get("context_id"))
    prompt = str(ctx.get("compressed_prompt") or "")
    chat_options = {
        "model": str(route.get("model") or ""),
        "reasoning_effort": str(route.get("reasoning_effort") or "default"),
        "max_output_tokens": route.get("max_output_tokens"),
        "temperature": route.get("temperature"),
        "send_image": bool(route.get("send_image") and not route.get("use_visual_decision")),
    }

    for retry in (False, True):
        user_text = prompt
        if retry:
            user_text += "\nHãy trả đúng một đối tượng JSON hành động theo giao thức, không thêm văn bản."
        response = llm_tools["call_chat"](
            system_prompt=system_prompt, user_text=user_text, **chat_options
        )
        if not isinstance(response, Mapping):
            continue
        action = response.get("parsed")
        if isinstance(action, Mapping):
            action_type = action.get("type")
            if isinstance(action_type, str) and action_type in ACTION_TYPES:
                return dict(action)
    return None
