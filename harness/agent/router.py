"""Định tuyến model từ cấu trúc và nhãn WAI-ARIA hiện tại."""
from __future__ import annotations

import re

from harness.runtime.memory_schema import normalize_dom_text
from harness.runtime.models_catalog import cheapest_chat_model
from harness.runtime.types import ModelRoute, Snapshot, StepContext


def select_model(snapshot: Snapshot, ctx: StepContext) -> ModelRoute:
    refs = [item for item in snapshot.get("refs", []) if item.get("opacity", 1.0) >= 0.05]
    images = [item for item in refs if item.get("role") == "img"]
    has_shelf = len(images) >= 4 or any(
        re.search(r"\bvị trí\s+\d+$", normalize_dom_text(item.get("name")))
        for item in images
    )
    has_otp = any(item.get("autocomplete") == "one-time-code" for item in refs)
    has_password = any(item.get("input_type") == "password" for item in refs)
    labels = normalize_dom_text(" ".join(
        f'{item.get("name", "")} {item.get("region", "")}' for item in refs
        if item.get("role") != "link"
        and not re.match(r"^(?:cửa|cổng|đi tiếp)\b", normalize_dom_text(item.get("name")))
    ))

    context_id = None
    if has_shelf and not has_otp:
        context_id = "muc_luc"
    elif has_otp or any(label in labels for label in ("thu ngân", "đặt cọc", "nhận cọc", "sổ giao dịch")):
        context_id = "thu_ngan"
    elif has_password or "kiểm thẻ" in labels:
        context_id = "tien_sanh"
    elif any(label in labels for label in ("khí áp", "bao gói", "quy chế bảo quản")):
        context_id = "khi_ap"
    elif any(label in labels for label in ("mục lục", "kệ ấn bản", "khóa đồng", "khoá đồng", "tờ dặn")):
        context_id = "muc_luc"

    recovering = bool(
        ctx.get("weak_requested_upgrade")
        or (ctx.get("consecutive_failures") or 0) >= 2
    )
    needs_reasoning = recovering or bool(snapshot.get("alerts")) or (
        context_id == "khi_ap" and any(r.get("role") == "combobox" for r in refs)
    )
    use_visual_decision = has_shelf and context_id == "muc_luc"
    return {
        "model": "gemini-3.5-flash-lite" if needs_reasoning else cheapest_chat_model(),
        "reasoning_effort": "low" if needs_reasoning else "none",
        "max_output_tokens": 2400 if needs_reasoning else 1800,
        "send_image": False,
        "use_visual_decision": use_visual_decision,
        "context_id": context_id,
        "reason": "Quy chế, thanh toán hoặc lỗi cần suy luận" if needs_reasoning else "Thao tác quan sát thông thường",
    }
