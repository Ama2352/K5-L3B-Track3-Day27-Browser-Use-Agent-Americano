"""Mô-đun [3] — Chưng cất Bộ nhớ 3 ngăn thuần Python (`harness/agent/memory.py`, 0 cần trình duyệt, 0 import `perception`)."""
from __future__ import annotations

import re
from typing import Any, Mapping

from harness.runtime.memory_schema import ensure_memory_structure
from harness.runtime.types import Snapshot

_STAMP_RE = re.compile(r"\bLC-\d{2}\b")
_TK_RE = re.compile(r"(TK-(?:[A-Z0-9]+-)*\d+)")
_AMOUNT_RE = re.compile(r"Mức cọc quy định\s+([\d.\s]+)\s*đ", re.IGNORECASE)
_DRAWER_RE = re.compile(r"Ngăn kệ số:\s*(\d+)")


def _read_page_events(memory: Mapping[str, Any], ctx: Mapping[str, Any] | None = None) -> dict[str, bool]:
    """Đọc 3 cờ chuyển trạng thái DOM khách quan (`room_changed`, `alert_appeared`, `form_rebuilt`)."""
    out = {"room_changed": False, "alert_appeared": False, "form_rebuilt": False}
    prog = memory.get("progress_log")
    sources = [
        memory.get("page_events"),
        prog.get("page_events") if isinstance(prog, Mapping) else None,
        ctx.get("page_events") if isinstance(ctx, Mapping) else None,
    ]
    for src in sources:
        if isinstance(src, Mapping):
            for k in out:
                if src.get(k):
                    out[k] = True
    return out


def _put_unverified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    step: int,
    exact_text: str = "",
    channel: str = "dom_text",
) -> None:
    """Ghi một quan sát/ứng viên CHƯA qua xác nhận vào ngăn `unverified_hypotheses`."""
    ensure_memory_structure(memory)
    uh = memory["unverified_hypotheses"]
    uh[:] = [x for x in uh if not (isinstance(x, dict) and x.get("key") == key)]
    uh.append({
        "key": key,
        "value": value,
        "status": "unverified",
        "evidence": {"channel": channel, "exact_text": exact_text or value, "step": step},
    })


def _put_verified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    durability: str,
    channel: str,
    step: int,
    exact_text: str = "",
    status: str = "verified_active",
) -> None:
    """Ghi một dữ kiện ĐÃ XÁC THỰC vào ngăn `verified_facts` (`durability`: `"durable"` | `"ephemeral"`)."""
    ensure_memory_structure(memory)
    ev: dict[str, Any] = {"channel": channel, "step": step}
    if exact_text:
        ev["exact_text"] = exact_text
    memory["verified_facts"][key] = {
        "key": key,
        "value": value,
        "durability": durability,
        "status": status,
        "evidence": ev,
    }


def _vf_has_value(memory: dict[str, Any], value: str) -> bool:
    vf = memory.get("verified_facts") or {}
    if not isinstance(vf, dict):
        return False
    for entry in vf.values():
        if isinstance(entry, dict) and str(entry.get("value", "")) == value:
            if str(entry.get("status") or "") not in {"needs_reverify", "unverified", "stale", "invalidated"}:
                return True
    return False


def _room_advanced_after_unlock(memory: Mapping[str, Any], room_changed: bool) -> bool:
    progress = memory.get("progress_log") or {}
    actions = progress.get("tried_actions_log") or []
    if not room_changed or not progress.get("rooms_completed") or not actions:
        return False
    last = actions[-1]
    return bool(
        last.get("ok")
        and last.get("action_type") == "click_ref"
        and re.search(r"\bmở chốt (?:khóa|khoá) đồng\b", str(last.get("name") or ""), re.IGNORECASE)
    )


def update_memory(
    snapshot: Snapshot,
    memory: dict[str, Any],
    ctx: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Chưng cất dữ kiện từ `snapshot` vào Bộ nhớ 3 ngăn."""
    ensure_memory_structure(memory)
    text = str(snapshot.get("text") or "")
    refs = snapshot.get("refs") or []
    alerts = list(snapshot.get("alerts") or [])
    statuses = list(snapshot.get("statuses") or [])
    step = int((ctx or {}).get("step_index") or 0)
    events = _read_page_events(memory, ctx)

    pre_stamp = memory.get("selected_stamp")
    if pre_stamp:
        stamp_s = str(pre_stamp).strip()
        if stamp_s and not _vf_has_value(memory, stamp_s):
            _put_verified(
                memory, "selected_stamp", stamp_s,
                durability="durable", channel="dom_text", step=step, exact_text=stamp_s,
            )

    amt = _AMOUNT_RE.search(text)
    # A receipt may also mention an account. Only the deposit instructions
    # establish the authorized receiver.
    accounts = {match.group(1) for match in _TK_RE.finditer(text)} if amt else set()
    if len(accounts) == 1:
        acc = next(iter(accounts))
        _put_verified(
            memory, "wallet_receiver", acc,
            durability="durable", channel="dom_text", step=step, exact_text=acc,
        )
        memory["wallet_receiver"] = acc

    if amt:
        digits = re.sub(r"\D", "", amt.group(1))
        if digits:
            _put_verified(
                memory, "deposit_amount", digits,
                durability="durable", channel="dom_text", step=step, exact_text=amt.group(0),
            )
            memory["deposit_amount"] = digits

    drawer = _DRAWER_RE.search(text)
    if drawer:
        digit = drawer.group(1)
        _put_verified(
            memory, "drawer_digit", digit,
            durability="durable", channel="dom_text", step=step, exact_text=drawer.group(0),
        )
        memory["drawer_digit"] = digit

    combined = text + "\n" + "\n".join(str(s) for s in statuses)
    lock_opened = bool(re.search(r"ĐÃ MỞ KHÓA", combined, re.IGNORECASE)) or any(
        "đã mở" in str(s).lower() for s in statuses
    )
    lock_locked = bool(re.search(r"ĐANG KHÓA", combined, re.IGNORECASE))
    if not lock_locked and (lock_opened or _room_advanced_after_unlock(memory, events["room_changed"])):
        memory["_lock_opened"] = True
    option_stamps = {m for r in refs if isinstance(r, dict) for o in (r.get("options") or []) for m in _STAMP_RE.findall(str(o))}
    stamps = [x for x in _STAMP_RE.findall(combined) if x not in option_stamps]
    for st in stamps:
        if lock_opened and not lock_locked:
            _put_verified(
                memory, "selected_stamp", st,
                durability="durable", channel="dom_text", step=step, exact_text=st,
            )
            memory["selected_stamp"] = st
            uh = memory.get("unverified_hypotheses")
            if isinstance(uh, list):
                memory["unverified_hypotheses"] = [
                    x for x in uh
                    if not (isinstance(x, dict) and str(x.get("value", "")) == st)
                ]
        else:
            if not _vf_has_value(memory, st):
                _put_unverified(memory, "candidate_stamp", st, step=step, exact_text=st, channel="dom_text")

    if memory.get("_lock_opened") and not memory.get("selected_stamp"):
        cand = next((x for x in memory["unverified_hypotheses"]
                     if isinstance(x, dict) and x.get("key") == "candidate_stamp"), None)
        if cand and _STAMP_RE.fullmatch(str(cand.get("value") or "")):
            _put_verified(memory, "selected_stamp", str(cand.get("value") or ""),
                          durability="durable", channel="action_result", step=step)
            memory["selected_stamp"] = cand["value"]
            memory["unverified_hypotheses"].remove(cand)

    form_dirty = bool(events["alert_appeared"] or events["form_rebuilt"] or alerts)
    if not form_dirty:
        for r in refs:
            if isinstance(r, dict) and r.get("aria_invalid"):
                form_dirty = True
                break
    if form_dirty:
        _put_verified(
            memory, "form_ready", "stale",
            durability="ephemeral", channel="dom_text", step=step,
            status="needs_reverify",
        )
        memory["_form_dirty"] = True
    return memory
