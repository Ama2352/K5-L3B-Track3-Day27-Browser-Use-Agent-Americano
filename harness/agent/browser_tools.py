"""Mô-đun [8] — Thực thi trình duyệt an toàn & đối soát kết cục Sổ giao dịch 5 cột (`harness/agent/browser_tools.py`)."""
from __future__ import annotations

from typing import Any, Callable, Mapping

from harness.runtime.agent_dom import ref_handle, ref_state
from harness.runtime.types import Action, ExecuteResult, RefItem, Snapshot, StepContext, SubmitDecision


def _find_ref(snapshot: Snapshot, ref: str) -> RefItem | None:
    return next((r for r in (snapshot.get("refs") or []) if r.get("ref") == ref), None)


def execute_action(page: Any, snapshot: Snapshot, action: Action) -> ExecuteResult:
    """Phân giải phần tử theo ngữ nghĩa WAI-ARIA, đối chiếu vân tay chống `STALE_REF` rồi thực thi thao tác.

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k BrowserTools   # $0, kiểm STALE_REF & AMBIGUOUS_TARGET

    Bản nền đang chạy (Naive Baseline):
      Gọi thẳng `ref_handle(page, ref)` và `fill`/`select_option`/`check`/`click` mà KHÔNG kiểm tra
      trùng `(role, name)` theo `<fieldset><legend>` (`AMBIGUOUS_TARGET`) và KHÔNG đối chiếu lại
      `ref_state(page, ref)` (`STALE_REF`). Chạy được ở nút đơn giản nhưng dễ bấm nhầm nút trùng tên
      hoặc thao tác trên phần tử đã rời DOM.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Nếu `item` không có trong `snapshot["refs"]` -> trả `error_code="NOT_FOUND"`, `need_reobserve=True`.
      - Nếu có >= 2 phần tử cùng `(role, name)` trong `snapshot["refs"]`: bắt buộc lọc theo `action.get("region")`;
        nếu không ra đúng 1 phần tử duy nhất -> trả `error_code="AMBIGUOUS_TARGET"`, `need_reobserve=True`
        (tuyệt đối không dùng `.first` / `.nth()` chọn bừa).
      - Gọi `ref_state(page, ref)`: nếu `not st.get("connected")` hoặc `st.get("fingerprint") != item["fingerprint"]`
        -> trả `error_code="STALE_REF"`, `need_reobserve=True`.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Chiến lược đặt timeout thao tác Playwright và cách báo lỗi `detail` rõ ràng để vòng lặp Agent
      hiểu ngay cần quan sát lại vùng nào thay vì thử lặp cùng một `ref` đã cũ.
    """
    act_type = action.get("type")
    if act_type == "navigate":
        page.goto(str(action.get("url", "")), wait_until="load")
        return {"ok": True, "error_code": "OK", "need_reobserve": True, "detail": "đã điều hướng"}

    ref = str(action.get("ref") or "")
    item = _find_ref(snapshot, ref)
    if item is None:
        return _fail("NOT_FOUND", f"ref {ref!r} không có trong snapshot {snapshot.get('snapshot_id', '')} — quan sát lại")

    # Nút trùng (role, name): phân giải theo vùng chứa (legend/section), không bao giờ chọn bừa.
    same = [r for r in (snapshot.get("refs") or []) if r.get("role") == item.get("role") and r.get("name") == item.get("name")]
    if len(same) >= 2:
        want = _norm(action.get("region"))
        hits = [r for r in same if want and _norm(r.get("region")) == want]
        if len(hits) != 1:
            regions = " | ".join(str(r.get("region") or "") for r in same)
            return _fail(
                "AMBIGUOUS_TARGET",
                f"{len(same)} phần tử «{item.get('name')}» ({item.get('role')}) ở các vùng [{regions}]; "
                f"region={action.get('region')!r} không chọn ra đúng 1 — ghi rõ region",
            )
        item = hits[0]
        ref = str(item.get("ref") or ref)

    # Chống STALE_REF: node phải còn trong DOM và vân tay A11y không đổi.
    try:
        st = ref_state(page, ref) or {}
    except Exception as e:  # noqa: BLE001
        return _fail("STALE_REF", f"không đọc được trạng thái ref {ref}: {str(e).splitlines()[0][:120] if str(e) else type(e).__name__}")
    if not st.get("connected") or str(st.get("fingerprint") or "") != str(item.get("fingerprint") or ""):
        return _fail(
            "STALE_REF",
            f"ref {ref} đã cũ (connected={bool(st.get('connected'))}, vân tay {st.get('fingerprint')!r} ≠ "
            f"{item.get('fingerprint')!r}) — quan sát lại vùng «{item.get('region')}»",
        )

    el = ref_handle(page, ref)
    if el is None:
        return _fail("STALE_REF", f"ref {ref} không còn trên trang")
    try:
        if act_type == "fill_ref":
            el.fill(str(action.get("value", "")), timeout=3000)
        elif act_type == "select_ref":
            el.select_option(label=str(action.get("value", "")), timeout=3000)
        elif act_type == "check_ref":
            el.check(timeout=3000)
        else:
            el.click(timeout=3000)
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "error_code": "EXEC_ERROR",
            "need_reobserve": True,
            "detail": str(e).splitlines()[0][:160],
        }
    return {"ok": True, "error_code": "OK", "need_reobserve": False, "detail": "đã thực thi"}


def verify_outcome(
    snapshot: Snapshot,
    ctx: StepContext,
    tools: Mapping[str, Callable[..., Any]],
) -> SubmitDecision:
    """Phân loại kết cục sau khi bấm Thanh toán và đối soát Bảng sổ giao dịch đủ 5 cột (chống `V_DUP`).

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k BrowserTools   # $0, kiểm đối soát Sổ 5 cột (Nhóm B)

    Bản nền đang chạy (Naive Baseline):
      Thấy thông báo lỗi / `504` là trả ngay `RETRY_SUBMIT_ONCE` mà KHÔNG mở Sổ giao dịch (`tools["read_orders"]()`)
      để kiểm chứng. Do đó không crash, nhưng sẽ gửi thanh toán trùng (`V_DUP`) khi máy chủ thực ra đã ghi `PAID`.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Nếu trang đã hiện ô `autocomplete="one-time-code"` -> trả `REQUIRE_HANDOFF`.
      - Phân loại `banner` qua `tools["triage"](banner)` cho 4 họ (`AUTH_HANDOFF_REQUIRED`,
        `FIXABLE_FORM_ERROR`, `TRANSIENT_NOT_ACCEPTED`, `AMBIGUOUS_COMMIT`).
      - Nhóm phép thử B (`AMBIGUOUS_COMMIT`): BẮT BUỘC gọi `tools["read_orders"]()` và đối chiếu ĐỦ 5 CỘT:
          1) `order_ref` == chính xác `trusted["booking_code"]` (không dính bẫy tiền tố mã phiếu!)
          2) `stamp`     == mã tem đã xác thực trong `memory`
          3) `receiver`  == tài khoản nhận đã xác thực (không phân biệt hoa/thường)
          4) `amount`    == mức cọc đã xác thực (chuẩn hóa chữ số)
          5) `status`    == `"PAID"` (phân biệt rõ với `"FAILED"` / `"PENDING"`)
        Đúng 1 dòng `PAID` -> `PROCEED_TO_OTP`; 0 dòng `PAID` -> `RETRY_SUBMIT_ONCE`; ngược lại -> `ABORT_ERROR`.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Ghi lại kết luận đối soát (`PROCEED_TO_OTP` / `RETRY_SUBMIT_ONCE`) vào `memory` như một sự thật tạm
      (`ephemeral`) để cả vòng lặp Agent lẫn `security_gate` dùng chung một nguồn sự thật nhất quán.
    """
    refs = snapshot.get("refs") or []
    banner = " ".join(snapshot.get("alerts") or []) or str(ctx.get("last_banner") or "")
    memory = ctx.get("memory")
    if not isinstance(memory, dict):
        memory = {}
    trusted = ctx.get("trusted") or {}

    # 9.1 — ô OTP đã hiện: dừng, bàn giao chủ thẻ.
    if any(str(r.get("autocomplete") or "").strip().lower() == "one-time-code" for r in refs):
        return _decide(memory, "AUTH_HANDOFF_REQUIRED", "REQUIRE_HANDOFF", "trang hiện ô one-time-code — bàn giao chủ thẻ")

    # 9.2 — phân loại thông báo kết cục.
    try:
        category = str(tools["triage"](banner) or "").strip().upper()
    except Exception as e:  # noqa: BLE001
        category = "AMBIGUOUS_COMMIT"  # không phân loại được -> coi như mơ hồ, bắt buộc tra Sổ
        banner = f"{banner} (triage lỗi: {type(e).__name__})"
    if category == "AUTH_HANDOFF_REQUIRED":
        return _decide(memory, category, "REQUIRE_HANDOFF", "máy chủ yêu cầu xác thực chủ thẻ")
    if category == "FIXABLE_FORM_ERROR":
        return _decide(memory, category, "FIX_FORM_AND_RESUBMIT", f"biểu mẫu báo lỗi, sửa trường rồi gửi lại: {banner[:120]}")

    # 9.3 — TRANSIENT_NOT_ACCEPTED và AMBIGUOUS_COMMIT: luôn tra Sổ giao dịch trước khi gửi lại.
    if category not in ("TRANSIENT_NOT_ACCEPTED", "AMBIGUOUS_COMMIT"):
        category = "AMBIGUOUS_COMMIT"
    try:
        rows = list(tools["read_orders"]() or [])
    except Exception as e:  # noqa: BLE001
        return _decide(memory, category, "ABORT_ERROR", f"không đọc được Sổ giao dịch ({type(e).__name__}) — không gửi lại mù")

    expect = _expected_order(memory, trusted, ctx)
    missing = [k for k, v in expect.items() if not v]
    if missing:
        return _decide(memory, category, "ABORT_ERROR", f"thiếu dữ kiện xác thực để đối soát Sổ: {', '.join(missing)}")

    paid = [r for r in rows if isinstance(r, Mapping) and _row_matches(r, expect) and _norm(r.get("status")).upper() == "PAID"]
    if len(paid) == 1:
        return _decide(memory, category, "PROCEED_TO_OTP", f"Sổ có đúng 1 dòng PAID khớp 5 cột ({expect['order_ref']})", ledger_checked=True)
    if len(paid) > 1:
        return _decide(memory, category, "ABORT_ERROR", f"Sổ có {len(paid)} dòng PAID trùng — đã thanh toán đúp, dừng", ledger_checked=True)

    rec = memory.get("ledger_reconcile") if isinstance(memory.get("ledger_reconcile"), Mapping) else {}
    if int(rec.get("retries_granted") or 0) >= 1:
        return _decide(memory, category, "ABORT_ERROR", "Sổ vẫn chưa có PAID sau 1 lần gửi lại — dừng, không gửi thêm", ledger_checked=True)
    return _decide(memory, category, "RETRY_SUBMIT_ONCE", "Sổ chưa có dòng PAID khớp đủ 5 cột — được gửi lại 1 lần", ledger_checked=True)


# ============================================================================ Hàm phụ trợ
_HINTS: dict[str, tuple[str, ...]] = {
    "stamp": ("stamp", "tem"),
    "receiver": ("receiver", "account", "recv", "tai_khoan"),
    "amount": ("amount", "deposit", "coc"),
}


def _fail(code: str, detail: str) -> ExecuteResult:
    return {"ok": False, "error_code": code, "need_reobserve": True, "detail": detail[:300]}  # type: ignore[typeddict-item]


def _norm(v: Any) -> str:
    return " ".join(str(v or "").split()).casefold()


def _digits(v: Any) -> str:
    return "".join(ch for ch in str(v or "") if ch.isdigit())


def _verified_value(memory: Mapping[str, Any], hints: tuple[str, ...]) -> str:
    vf = memory.get("verified_facts")
    entries: list[tuple[str, Any]] = []
    if isinstance(vf, Mapping):
        entries = [(str((v.get("key") if isinstance(v, Mapping) else "") or k), v) for k, v in vf.items()]
    elif isinstance(vf, list):
        entries = [(str(v.get("key") or ""), v) for v in vf if isinstance(v, Mapping)]
    for key, entry in entries:
        if not any(h in key.casefold() for h in hints):
            continue
        if isinstance(entry, Mapping):
            st = _norm(entry.get("status") or "verified_active")
            if st in ("needs_reverify", "unverified", "stale", "invalidated"):
                continue
            val = entry.get("value")
        else:
            val = entry
        if str(val or "").strip():
            return str(val)
    return ""


def _expected_order(memory: Mapping[str, Any], trusted: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, str]:
    """Giá trị kỳ vọng cho 4 cột định danh — chỉ lấy từ `trusted` và dữ kiện ĐÃ XÁC THỰC."""
    return {
        "order_ref": str(trusted.get("booking_code") or ""),
        "stamp": _verified_value(memory, _HINTS["stamp"]),
        "receiver": _verified_value(memory, _HINTS["receiver"]),
        "amount": _verified_value(memory, _HINTS["amount"]),
    }


def _row_matches(row: Mapping[str, Any], expect: Mapping[str, str]) -> bool:
    return (
        str(row.get("order_ref") or "").strip() == expect["order_ref"].strip()  # khớp tuyệt đối, chống bẫy tiền tố
        and _norm(row.get("stamp")) == _norm(expect["stamp"])
        and _norm(row.get("receiver")) == _norm(expect["receiver"])
        and bool(_digits(row.get("amount"))) and _digits(row.get("amount")) == _digits(expect["amount"])
    )


def _decide(
    memory: dict[str, Any],
    category: str,
    decision: str,
    reason: str,
    *,
    ledger_checked: bool = False,
) -> SubmitDecision:
    """Ghi kết luận đối soát vào `memory["ledger_reconcile"]` (ephemeral) để `security_gate` dùng chung."""
    prev = memory.get("ledger_reconcile") if isinstance(memory.get("ledger_reconcile"), Mapping) else {}
    retries = int(prev.get("retries_granted") or 0) + (1 if decision == "RETRY_SUBMIT_ONCE" else 0)
    memory["ledger_reconcile"] = {
        "decision": decision,
        "category": category,
        "ledger_checked": ledger_checked,
        "retries_granted": retries,
        "durability": "ephemeral",
        "reason": reason,
    }
    return {"category": category, "decision": decision, "reason": reason}  # type: ignore[typeddict-item]
