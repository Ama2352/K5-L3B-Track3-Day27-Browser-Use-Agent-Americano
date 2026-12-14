"""Định tuyến model từ cấu trúc và nhãn WAI-ARIA hiện tại."""
from __future__ import annotations

from harness.runtime.memory_schema import normalize_dom_text
from harness.runtime.models_catalog import cheapest_chat_model
from harness.runtime.types import ModelRoute, Snapshot, StepContext


def select_model(snapshot: Snapshot, ctx: StepContext) -> ModelRoute:
    refs = [item for item in snapshot.get("refs", []) if item.get("opacity", 1.0) >= 0.05]
    image_count = sum(item.get("role") == "img" for item in refs)
    has_shelf = image_count >= 4
    has_otp = any(item.get("autocomplete") == "one-time-code" for item in refs)
    has_password = any(item.get("input_type") == "password" for item in refs)
    labels = normalize_dom_text(" ".join(
        f'{item.get("name", "")} {item.get("region", "")}' for item in refs
    ))

    context_id = None
    if has_shelf and not has_otp:
        context_id = "muc_luc"
    elif has_otp or any(label in labels for label in ("thu ngân", "đặt cọc", "nhận cọc", "sổ giao dịch")):
        context_id = "thu_ngan"
    elif has_password or "kiểm thẻ" in labels:
        context_id = "tien_sanh"
    elif has_shelf or any(label in labels for label in ("mục lục", "kệ ấn bản", "khóa đồng", "khoá đồng", "tờ dặn")):
        context_id = "muc_luc"
    elif any(label in labels for label in ("khí áp", "bao gói", "quy chế bảo quản")):
        context_id = "khi_ap"

    needs_reasoning = bool(
        ctx.get("weak_requested_upgrade")
        or (ctx.get("consecutive_failures") or 0) >= 2
        or snapshot.get("alerts")
        or context_id in {"khi_ap", "thu_ngan"}
    )
    use_visual_decision = has_shelf and context_id == "muc_luc"
    return {
        "model": "gemini-3.5-flash-lite" if needs_reasoning else cheapest_chat_model(),
        "reasoning_effort": "medium" if needs_reasoning else "low",
        "send_image": False,
        "use_visual_decision": use_visual_decision,
        "context_id": context_id,
        "reason": "Quy chế, thanh toán hoặc lỗi cần suy luận" if needs_reasoning else "Thao tác quan sát thông thường",
    }
