"""Kịch bản Playwright cho biểu mẫu Tiền Sảnh v1."""
from __future__ import annotations

from typing import Any, Mapping


def run_script_pipeline(page: Any, credentials: Mapping[str, Any]) -> dict[str, Any]:
    """Gửi biểu mẫu quen thuộc và nhường cho Agent khi DOM thay đổi."""
    fallback = {"ok": False, "passed": False, "fallback_to_agent": True}
    fields = (
        ("#member-id", "member_id"),
        ("#member-password", "password"),
        ("#booking-ref", "booking_code"),
    )
    if any(not credentials.get(key) for _, key in fields):
        return {**fallback, "error_code": "MISSING_CREDENTIALS"}

    submit = page.locator("#btn-checkin-submit")
    inputs = [(page.locator(selector), key) for selector, key in fields]
    try:
        if submit.count() != 1 or not submit.is_visible():
            kiosk = page.get_by_role("button", name="Trạm kiểm thẻ thành viên", exact=True)
            if kiosk.count() == 1 and kiosk.is_visible() and kiosk.is_enabled():
                kiosk.click(timeout=400)
                submit.wait_for(state="visible", timeout=400)

        targets = [target for target, _ in inputs] + [submit]
        if any(target.count() != 1 or not target.is_visible() or not target.is_enabled()
               for target in targets):
            return {**fallback, "error_code": "NOT_FOUND"}
        if any(not field.is_editable() for field, _ in inputs):
            return {**fallback, "error_code": "NOT_EDITABLE"}

        for field, key in inputs:
            field.fill(str(credentials[key]), timeout=400)
        submit.click(timeout=400)
    except Exception:
        # Avoid echoing Playwright errors that may contain submitted values.
        return {**fallback, "error_code": "EXEC_ERROR"}

    # Runtime verifies room completion after the UI settles.
    return {"ok": True, "passed": True, "error_code": "OK", "fallback_to_agent": True}
