"""Chọn một hành động với tối đa một lần thử lại khi JSON không hợp lệ."""
from __future__ import annotations

import json
import re
from typing import Any, Callable, Mapping

from harness.runtime.types import Snapshot, StepContext


ACTION_TYPES = {
    "click_ref", "fill_ref", "select_ref", "check_ref", "navigate",
    "visual_triage_shelf", "set_lock_wheels", "request_handoff", "handoff",
    "wait", "done",
}


def _shelf_state(prompt: str) -> dict[str, Any]:
    _, marker, tail = prompt.partition("<route_and_tools>\n")
    body, end, _ = tail.partition("\n</route_and_tools>")
    if not marker or not end:
        return {}
    try:
        state = json.loads(body)
    except ValueError:
        return {}
    return state if isinstance(state, dict) else {}


def run_agent_step(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    llm_tools: Mapping[str, Callable[..., Any]],
) -> dict[str, Any] | None:
    system_prompt = llm_tools["compose_system_prompt"](route.get("context_id"))
    prompt = str(ctx.get("compressed_prompt") or "")
    shelf = _shelf_state(prompt)
    selected_slot = re.match(r"SLOT_(\d+)\b", str(shelf.get("vision_shelf_result") or ""))
    refs = snapshot.get("refs") or []
    visible_slots = {
        str(ref.get("name") or "") for ref in refs
        if ref.get("role") == "img" and re.search(r"vị trí \d$", str(ref.get("name") or ""))
    }
    vision_ready = (
        route.get("use_visual_decision")
        and shelf.get("visual_triage_shelf_available", True)
        and not selected_slot
        and len(visible_slots) == 6
    )
    if selected_slot:
        prompt += "\nDùng vision_shelf_result để mở đúng nút vị trí và đọc tem. Nếu đã đọc tem, tiếp tục ổ khóa."
    chat_options = {
        "model": str(route.get("model") or ""),
        "reasoning_effort": str(route.get("reasoning_effort") or "default"),
        "max_output_tokens": route.get("max_output_tokens"),
        "temperature": route.get("temperature"),
        "send_image": bool(route.get("send_image") and not route.get("use_visual_decision")),
    }

    correction = ""
    rejected_vision = False
    for _ in range(2):
        response = llm_tools["call_chat"](
            system_prompt=system_prompt, user_text=prompt + correction, **chat_options
        )
        action = response.get("parsed") if isinstance(response, Mapping) else None
        if isinstance(action, Mapping):
            action_type = action.get("type")
            if isinstance(action_type, str) and action_type in ACTION_TYPES:
                if action_type == "visual_triage_shelf" and (
                    not vision_ready or not str(action.get("query") or "").strip()
                ):
                    rejected_vision = True
                    correction = (
                        "\nĐã có kết quả. Chọn ref của vị trí trong vision_shelf_result hoặc tiếp tục ổ khóa."
                        if selected_slot else
                        "\nChỉ gọi thị giác khi thấy đủ sáu ảnh vị trí và query có đủ mô tả từ tờ dặn."
                    )
                    continue
                if action_type == "click_ref" and selected_slot:
                    item = next((ref for ref in refs if ref.get("ref") == action.get("ref")), {})
                    slot_name = str(item.get("name") or action.get("name") or "")
                    slot = re.search(r"(?:vật phẩm|ấn bản)\s+vị trí\s+(\d+)", slot_name, re.IGNORECASE)
                    if slot and slot[1] != selected_slot[1]:
                        rejected_vision = True
                        correction = f"\nChọn nút vị trí {selected_slot[1]} theo kết quả thị giác."
                        continue
                return dict(action)
        correction = "\nTrả đúng một đối tượng JSON hành động theo giao thức."
    if rejected_vision or selected_slot:
        # Returning None would let the runtime issue another unguarded model call.
        return {"type": "done", "reason": "Không có hành động hợp lệ ở kệ ảnh sau khi thử sửa"}
    return None
