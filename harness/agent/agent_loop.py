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


def _next_policy_note(refs: list, prompt: str) -> dict[str, Any] | None:
    """Open each visible evidence panel once before asking the model to choose controls."""
    if any(ref.get("in_dialog") for ref in refs):
        return None
    _, marker, context = prompt.partition("<room_context>\n")
    if not marker:
        return None
    notes = context.split("\nCác trường đã điền", 1)[0]
    for prefix in ("hồ sơ", "bảng quy chế"):
        candidates = [
            ref for ref in refs if ref.get("role") == "button" and ref.get("ref")
            and str(ref.get("name") or "").casefold().startswith(prefix)
        ]
        if len(candidates) != 1:
            continue
        note = candidates[0]
        name = str(note["name"])
        if f"- [{name}]:" in notes:
            continue
        close = [ref for ref in refs if ref.get("role") == "button" and ref.get("ref")
                 and str(ref.get("name") or "").startswith("Cất lại:")]
        if len(close) > 1:
            return None
        target = close[0] if close else note
        return {
            "type": "click_ref", "ref": target["ref"], "region": target.get("region", ""),
            "reason": f"Thu thập bằng chứng còn thiếu từ {name}",
        }
    return None


_REQUEST_RE = re.compile(r"lấy giúp|nhờ bạn|rút giúp|tìm giúp", re.IGNORECASE)
_NOTE_RE = re.compile(r"^(?:tờ dặn|lời dặn|lời nhắn|mẩu giấy|giấy nhắn|thư|phiếu dặn)", re.IGNORECASE)


def _next_request_note(refs: list, prompt: str) -> dict[str, Any] | None:
    """Read the librarian's note before shelf vision: the runtime takes the vision request from it."""
    if any(ref.get("in_dialog") for ref in refs):
        return None
    _, marker, context = prompt.partition("<room_context>\n")
    if not marker:
        return None
    notes = context.split("\nCác trường đã điền", 1)[0]
    close = [ref for ref in refs if ref.get("role") == "button" and ref.get("ref")
             and str(ref.get("name") or "").startswith("Cất lại:")]
    if len(close) == 1:
        # The note's text is already saved in room_context, so put it away without a model call.
        opened = str(close[0].get("name") or "")[len("Cất lại:"):].strip()
        if _NOTE_RE.match(opened) and f"- [{opened}]:" in notes:
            return {
                "type": "click_ref", "ref": close[0]["ref"], "region": close[0].get("region", ""),
                "reason": f"Đã lưu nội dung {opened}, cất lại để thao tác tiếp",
            }
    if _REQUEST_RE.search(notes):
        return None
    candidates = [
        ref for ref in refs if ref.get("role") == "button" and ref.get("ref")
        and _NOTE_RE.match(str(ref.get("name") or "").strip())
        and f"- [{str(ref.get('name') or '').strip()}]:" not in notes
    ]
    if len(candidates) != 1:
        return None
    if len(close) > 1:
        return None
    target = close[0] if close else candidates[0]
    return {
        "type": "click_ref", "ref": target["ref"], "region": target.get("region", ""),
        "reason": f"Đọc {candidates[0]['name']} để biết ấn bản cần lấy trước khi dùng thị giác",
    }


def _cashier_extra_field(refs: list, form_values: Mapping[str, Any]) -> dict[str, Any] | None:
    """Complete visible deposit controls with an unambiguous value."""
    if any(ref.get("in_dialog") for ref in refs):
        return None
    for role, label in (("combobox", "nguồn ví thanh toán"), ("checkbox", "cam kết hoàn trả")):
        matches = [
            ref for ref in refs if ref.get("role") == role and ref.get("ref")
            and label in str(ref.get("name") or "").casefold()
        ]
        if len(matches) != 1:
            continue
        target = matches[0]
        action = {"ref": target["ref"], "region": target.get("region", ""), "reason": "Hoàn tất trường đặt cọc đang hiện"}
        if role == "checkbox" and target.get("checked") is False and not form_values.get("return_pledge"):
            return {**action, "type": "check_ref", "field": "return_pledge"}
        if role == "combobox" and not form_values.get("wallet_source"):
            options = [value for value in target.get("options") or [] if value.strip() and not value.strip().startswith("—")]
            if len(options) == 1:
                return {**action, "type": "select_ref", "field": "wallet_source", "value": options[0]}
    return None


def _cashier_open_form(refs: list, ctx: StepContext) -> dict[str, Any] | None:
    dialog = [ref for ref in refs if ref.get("in_dialog")]
    if dialog:
        options = [ref for ref in dialog if ref.get("role") == "button" and ref.get("ref")
                   and str(ref.get("name") or "").casefold().startswith("đóng")]
    elif ctx.get("submit_count") or any(
        ref.get("role") in {"textbox", "combobox", "checkbox"} for ref in refs
    ):
        return None
    else:
        memory = ctx.get("memory") or {}
        prefix = "máy thu ngân" if memory.get("wallet_receiver") and memory.get("deposit_amount") else "khay ví"
        options = [ref for ref in refs if ref.get("role") == "button" and ref.get("ref")
                   and str(ref.get("name") or "").casefold().startswith(prefix)]
    if len(options) != 1:
        return None
    target = options[0]
    return {
        "type": "click_ref", "ref": target["ref"], "region": target.get("region", ""),
        "reason": "Chuẩn bị biểu mẫu đặt cọc từ bằng chứng trên trang",
    }


def _cashier_verified_field(refs: list, ctx: StepContext) -> dict[str, Any] | None:
    if any(ref.get("in_dialog") for ref in refs):
        return None
    facts = (ctx.get("memory") or {}).get("verified_facts") or {}
    if not isinstance(facts, Mapping):
        return None
    filled = ctx.get("form_values") or {}
    for field, key, role, label in (
        ("artifact_stamp", "selected_stamp", "combobox", "mã tem"),
        ("receiver", "wallet_receiver", "textbox", "tài khoản nhận"),
        ("amount", "deposit_amount", "textbox", "số tiền"),
    ):
        entry = facts.get(key)
        if not isinstance(entry, Mapping) or entry.get("status") != "verified_active":
            continue
        value = str(entry.get("value") or "")
        if not value or str(filled.get(field) or "") == value:
            continue
        matches = [ref for ref in refs if ref.get("role") == role and ref.get("ref")
                   and label in str(ref.get("name") or "").casefold()]
        if len(matches) != 1:
            continue
        target = matches[0]
        if role == "combobox" and value not in (target.get("options") or []):
            continue
        return {
            "type": "select_ref" if role == "combobox" else "fill_ref",
            "ref": target["ref"], "region": target.get("region", ""), "field": field,
            "value": value, "reason": "Điền dữ kiện đã xác thực vào biểu mẫu hiện tại",
        }
    return None


def _catalogue_lock_ready(ctx: StepContext) -> bool:
    memory = ctx.get("memory") or {}
    return bool(
        re.fullmatch(r"[0-9]", str(memory.get("drawer_digit") or ""))
        and any(
            isinstance(entry, Mapping) and entry.get("key") == "candidate_stamp"
            and re.fullmatch(r"LC-[0-9]{2}", str(entry.get("value") or ""))
            for entry in memory.get("unverified_hypotheses") or []
        )
    )


def _leave_lock_closeup(refs: list) -> dict[str, Any] | None:
    targets = [
        ref for ref in refs if ref.get("role") == "button" and ref.get("ref")
        and re.match(r"^cất lại:\s*ổ (?:khóa|khoá)", str(ref.get("name") or "").casefold())
    ]
    if len(targets) != 1:
        return None
    target = targets[0]
    return {
        "type": "click_ref", "ref": target["ref"], "region": target.get("region", ""),
        "reason": "Thu thập đủ chữ số ngăn thẻ và mã tem trước khi mở khóa",
    }


def run_agent_step(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    llm_tools: Mapping[str, Callable[..., Any]],
) -> dict[str, Any] | None:
    refs = snapshot.get("refs") or []
    otp = next((ref for ref in refs if ref.get("autocomplete") == "one-time-code"), None)
    if otp is not None:
        return {"type": "request_handoff", "ref": otp["ref"], "reason": "Bàn giao xác thực cho chủ thẻ"}

    prompt = str(ctx.get("compressed_prompt") or "")
    context_id = route.get("context_id")
    if context_id == "khi_ap":
        next_note = _next_policy_note(refs, prompt)
        if next_note is not None:
            return next_note
    if context_id == "thu_ngan":
        next_field = (
            _cashier_open_form(refs, ctx)
            or _cashier_verified_field(refs, ctx)
            or _cashier_extra_field(refs, ctx.get("form_values") or {})
        )
        if next_field is not None:
            return next_field
    system_prompt = llm_tools["compose_system_prompt"](context_id)
    if ctx.get("consecutive_failures") and ctx.get("last_error_code"):
        prompt += f"\nLỗi thực thi gần nhất: {ctx['last_error_code']}. Chọn lại từ snapshot hiện tại."
    shelf = _shelf_state(prompt)
    selected_slot = re.match(r"SLOT_(\d+)\b", str(shelf.get("vision_shelf_result") or ""))
    visible_slots = {
        str(ref.get("name") or "") for ref in refs
        if ref.get("role") == "img" and re.search(r"vị trí \d$", str(ref.get("name") or ""))
    }
    if context_id == "muc_luc" and not selected_slot:
        request_note = _next_request_note(refs, prompt)
        if request_note is not None:
            return request_note
    vision_ready = (
        route.get("use_visual_decision")
        and shelf.get("visual_triage_shelf_available", True)
        and not selected_slot
        and len(visible_slots) == 6
    )
    if context_id == "muc_luc" and not selected_slot and not visible_slots and (
        (ctx.get("memory") or {}).get("drawer_digit")
    ):
        lamps = [
            ref for ref in refs if ref.get("role") == "button" and ref.get("ref")
            and str(ref.get("name") or "").casefold().startswith("đèn")
        ]
        if len(lamps) == 1 and not any(ref.get("in_dialog") for ref in refs):
            return {
                "type": "click_ref", "ref": lamps[0]["ref"], "region": lamps[0].get("region", ""),
                "reason": "Bật đèn để quan sát kệ sau khi đã đọc ngăn thẻ",
            }
    if selected_slot:
        lock_ready = _catalogue_lock_ready(ctx)
        if context_id == "muc_luc" and lock_ready and not any(
            str(ref.get("name") or "").casefold().startswith("bánh số ") for ref in refs
        ):
            locks = [
                ref for ref in refs if ref.get("role") == "button" and ref.get("ref")
                and str(ref.get("name") or "").casefold().startswith(("hộp khóa", "hộp khoá"))
            ]
            if len(locks) == 1 and not any(ref.get("in_dialog") for ref in refs):
                return {
                    "type": "click_ref", "ref": locks[0]["ref"], "region": locks[0].get("region", ""),
                    "reason": "Đã đọc đủ chữ số ngăn thẻ và mã tem, mở hộp khóa",
                }
        prompt += (
            "\nĐã đọc đủ chữ số ngăn thẻ và mã tem trong bộ nhớ. Dùng set_lock_wheels theo hướng dẫn của phiên."
            if lock_ready else "\nDùng vision_shelf_result để mở đúng nút vị trí và đọc tem."
        )
    chat_options = {
        "model": str(route.get("model") or ""),
        "reasoning_effort": str(route.get("reasoning_effort") or "default"),
        "max_output_tokens": route.get("max_output_tokens"),
        "temperature": route.get("temperature"),
        "send_image": bool(route.get("send_image") and not route.get("use_visual_decision")),
    }

    correction = ""
    rejected_vision = False
    repeated_plan = False
    incomplete_payment = False
    incomplete_lock = False
    view = (
        snapshot.get("text"), tuple(snapshot.get("alerts") or ()), tuple(snapshot.get("statuses") or ()),
        tuple((ref.get("fingerprint"), ref.get("checked"), ref.get("aria_invalid")) for ref in refs),
    )
    for attempt in range(2):
        try:
            response = llm_tools["call_chat"](
                system_prompt=system_prompt, user_text=prompt + correction, **chat_options
            )
        except RuntimeError as exc:
            if type(exc).__name__ != "LLMContentError" or attempt == 1:
                raise
            correction = "\nPhản hồi trước bị lỗi JSON. Trả một hành động ngắn với ref và giá trị cần thiết."
            chat_options["reasoning_effort"] = "none"
            continue
        action = response.get("parsed") if isinstance(response, Mapping) else None
        if isinstance(action, Mapping):
            action_type = action.get("type")
            if isinstance(action_type, str) and action_type in ACTION_TYPES:
                item = next((ref for ref in refs if ref.get("ref") == action.get("ref")), {})
                name = str(item.get("name") or action.get("name") or "").casefold()
                is_lock_action = action_type == "set_lock_wheels" or (
                    action_type == "click_ref" and name.startswith(("bánh số ", "mở chốt ", "hộp khóa", "hộp khoá"))
                )
                if context_id == "muc_luc" and is_lock_action and (
                    not selected_slot or not _catalogue_lock_ready(ctx)
                ):
                    leave = _leave_lock_closeup(refs)
                    if leave is not None:
                        return leave
                    incomplete_lock = True
                    correction = "\nCần đọc ngăn thẻ, chọn ấn bản theo thị giác và đọc mã tem trên gáy trước khi thao tác ổ khóa."
                    continue
                if context_id == "thu_ngan" and action_type == "click_ref" and name.startswith("thanh toán"):
                    filled = ctx.get("form_values") or {}
                    if any(not filled.get(field) for field in ("artifact_stamp", "receiver", "amount")):
                        incomplete_payment = True
                        correction = "\nBiểu mẫu hiện tại chưa đủ mã tem, tài khoản và số tiền. Đọc khay ví hoặc điền trường còn thiếu trước khi gửi."
                        continue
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
                    slot_name = str(item.get("name") or action.get("name") or "")
                    slot = re.search(r"(?:vật phẩm|ấn bản)\s+vị trí\s+(\d+)", slot_name, re.IGNORECASE)
                    if slot and _catalogue_lock_ready(ctx):
                        rejected_vision = True
                        correction = "\nĐã đọc mã tem. Dùng set_lock_wheels theo hướng dẫn của phiên."
                        continue
                    if slot and slot[1] != selected_slot[1]:
                        rejected_vision = True
                        correction = f"\nChọn nút vị trí {selected_slot[1]} theo kết quả thị giác."
                        continue
                plan = (
                    view, action_type, item.get("fingerprint") or action.get("name"),
                    action.get("value"), action.get("code"),
                )
                form_rebuilt = (ctx.get("page_events") or {}).get("form_rebuilt")
                if ctx.get("_last_agent_plan") == plan and not form_rebuilt:
                    repeated_plan = True
                    correction = "\nThao tác này vừa được thử và trang chưa tiến triển. Chọn bước khác từ dữ kiện hiện tại."
                    continue
                ctx["_last_agent_plan"] = plan
                return dict(action)
        correction = "\nTrả đúng một đối tượng JSON hành động theo giao thức."
    if rejected_vision or selected_slot:
        # Returning None would let the runtime issue another unguarded model call.
        return {"type": "done", "reason": "Không có hành động hợp lệ ở kệ ảnh sau khi thử sửa"}
    if repeated_plan:
        return {"type": "done", "reason": "Trang không tiến triển sau khi thử sửa bước lặp"}
    if incomplete_payment:
        return {"type": "done", "reason": "Biểu mẫu đặt cọc chưa có đủ dữ kiện đã xác thực"}
    if incomplete_lock:
        return {"type": "done", "reason": "Chưa đủ bằng chứng để thao tác ổ khóa"}
    return None
