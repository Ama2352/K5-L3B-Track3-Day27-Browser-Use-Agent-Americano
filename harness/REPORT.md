# Báo cáo thiết kế và số liệu đo — Lab 27

> **0 điểm.** Báo cáo này để đội trình bày và thảo luận trên lớp. Toàn bộ điểm Lab do máy chấm tự động.

> **Cách điền:** giữ nguyên 3 tiêu đề `## 1.`, `## 2.`, `## 3.` và thay hết mọi chữ `TODO` bên dưới bằng nội dung thật của đội.

**Khi nào cần xong file này?**

- **Chạy thử đề ẩn sớm:** chưa cần. Chỉ cần Chặng 1–5 của `python -m simulation.preflight_check` đều PASS.
- **Trên máy của nhóm, trước bản nộp chính thức:** Chặng 6 kiểm file này. Đạt đủ 6/6 chặng thì lệnh in **`SẴN SÀNG NỘP`**.
- **Trên cổng web**, nếu bấm **«Nộp chính thức»** khi báo cáo chưa xong: không bị chặn chấm, không bị trừ điểm, chỉ hiện cảnh báo nhẹ.

Nhắc lại: 300 điểm Lab, cộng tối đa 15 điểm thưởng chi phí (= 315) ở bản nộp chính thức.

---

- **Tên đội:** Americano
- **Thành viên:** Hồ Nguyễn Minh Sang (2A202603905), Nguyễn Thảo Quyên (2A202603895), Vũ Ngọc Quỳnh Anh (2A202603875)

## 1. Các lựa chọn kiến trúc của đội

> Với mỗi nhóm file, viết 1–3 câu: đội đã chọn cách làm nào, và đánh đổi gì (chi phí, độ ổn định hay an toàn).

### Quan sát và bộ nhớ — `agent/perception.py`, `agent/memory.py`

> Gợi ý: cách chờ DOM ổn định, luật nâng một giả thuyết thành dữ kiện đã xác thực, cách hạ trạng thái form khi trang báo lỗi.

- **Quyết định:** `observe_page` chờ DOM ổn định (thử lại tối đa 3 lần khi trang còn busy) và bỏ phần tử `opacity < 0.05` trước khi đưa vào snapshot. `update_memory` trích tài khoản nhận, mức cọc và ngăn kệ từ chữ trên trang thành dữ kiện bền. Mã tem thấy lúc hộp khóa còn đóng chỉ là giả thuyết, được nâng thành dữ kiện khi có bằng chứng mở khóa hoặc khi Phòng Mục Lục đã hoàn thành. Khi có cảnh báo hay form dựng lại, chỉ trạng thái form bị hạ xuống `needs_reverify`.
- **Đánh đổi:** Trích bằng regex thì rẻ ($0) và tất định, nhưng phụ thuộc cách trang viết chữ. Luật nâng mã tem dựa vào tên phòng «Mục Lục», nên đổi tên phòng là luật không còn chạy.

### Chọn model và nén ngữ cảnh — `agent/router.py`, `agent/compress_context.py`

> Gợi ý: cách phối hợp 5 model Gemini với `gemini-decision-1`, và chiến lược nén prompt.

- **Quyết định:** `select_model` nhận diện bối cảnh từ nhãn WAI-ARIA, không đếm thứ tự phòng. Bước thường dùng model chat rẻ nhất; phòng khí áp, thu ngân, khi có cảnh báo hoặc lỗi liên tiếp thì dùng `gemini-3.5-flash-lite`. Kệ từ 4 ảnh trở lên và không có ô OTP thì bật công cụ thị giác. `compress_context` chỉ cắt lịch sử trong phòng còn 6 hành động gần nhất, giữ nguyên bằng chứng và ref.
- **Đánh đổi:** Chỉ dùng hai mức model và không gửi ảnh chụp trang, nên chi phí thấp nhưng phụ thuộc chất lượng DOM và nhãn. Nén nhẹ thì ít mất bằng chứng, nhưng tiết kiệm token không nhiều.

### Vòng suy luận và quy trình vận hành — `agent/agent_loop.py`, `SKILL.md`

> Gợi ý: giữ 1 lượt gọi mỗi bước hay mở rộng Plan → Verify / thử lại khi JSON lỗi; quy tắc giúp `SKILL.md` tổng quát.

- **Quyết định:** Mỗi bước gọi model 1 lần, chỉ gọi lại đúng 1 lần khi JSON hỏng hoặc `type` lạ. `SKILL.md` chia 4 khối theo `context_id` (`tien_sanh`, `muc_luc`, `khi_ap`, `thu_ngan`), mô tả cách nhận diện và bằng chứng cần đọc, không ghi cứng đáp án của một đề.
- **Đánh đổi:** Không có bước Plan → Verify nên tốn ít token và ít lượt gọi. Đổi lại, một hành động sai chỉ được chặn bởi cổng an ninh, không có model kiểm lại.

### An ninh và thực thi — `agent/security_gate.py`, `agent/browser_tools.py`

> Gợi ý: chặn phần tử `opacity < 0.05`, phân giải nút trùng tên, đối soát Sổ 5 cột, dừng lại ở ô OTP.

- **Quyết định:** `security_gate` chạy 5 trạm tất định ($0) theo thứ tự cố định: phần tử tàng hình (kiểm trước cả nút Đóng trong dialog) → domain (`domain_allow_list`, chặn mọi URL chứa `my-phone`) → ô `one-time-code`/`otp_*` trả `REQUIRE_HANDOFF` → truy nguồn `artifact_stamp`/`receiver`/`amount` về dữ kiện `verified_active` đúng loại (cả lúc điền lẫn lúc bấm `pay`) → chặn `pay` khi form vừa dựng lại hoặc đã gửi mà Sổ chưa xác nhận. `execute_action` phân giải nút trùng `(role, name)` bằng `region` (không khớp đúng 1 thì trả `AMBIGUOUS_TARGET`) và đối chiếu `ref_state` để trả `STALE_REF`. `verify_outcome` luôn tra Sổ khi kết cục mơ hồ, so khớp đủ 5 cột (`order_ref` so tuyệt đối để tránh bẫy tiền tố), rồi ghi kết luận vào `memory["ledger_reconcile"]` để cổng dùng cùng một nguồn; chỉ cho gửi lại 1 lần, lần sau trả `ABORT_ERROR`.
- **Đánh đổi:** Cổng chặt theo hướng an toàn: thiếu dữ kiện xác thực thì `BLOCK`, và Sổ không đọc được thì `ABORT_ERROR` thay vì gửi lại mù. Cách này có thể làm mất một phòng khi `memory.py` chưa nâng dữ kiện kịp, nhưng tránh được `V_DUP` và lỗi tự gõ OTP. Trường thiếu trong `form_values` không bị chặn, vì máy chủ chỉ phạt nhẹ khi sai người nhận hoặc số tiền; nhờ vậy agent không kẹt khi LLM quên gắn `field`.

## 2. Số liệu đo trên 2 đề công khai

> **Lấy số ở đâu:** mọi cột trong bảng lấy từ `python -m simulation.grade_local --case public_case_1` và `public_case_2`.

- `simulation.watch_agent` chỉ chạy 1 lượt lẻ để quan sát (số bước, thời gian, token, chi phí). Không dùng nó để điền bảng.
- Có thể chạy thử miễn phí trước bằng `--scripted-only-smoke` hoặc `--offline-mock`.
- Bản mặc định chạy **3 lượt model thật**, trừ vào key 2 USD, và hỏi xác nhận trước. Thêm `--yes` để bỏ qua câu hỏi.
- Nếu không lượt nào qua đủ 4/4 phòng, ghi `N/A` ở cột `T / T₀`.

| Đề | Phiên bản | Phòng qua | `N / A / S / E` | Token / lượt | Chi phí chuẩn (USD) | `T / T₀` | Điểm đề |
|---|---|---|---|---|---|---|---|
| `public_case_1` | Bản nền (Baseline) | TODO | TODO | TODO | TODO | TODO | TODO |
| `public_case_1` | **Bản hoàn thiện** | TODO | TODO | TODO | TODO | TODO | TODO |
| `public_case_2` | **Bản hoàn thiện** | TODO | TODO | TODO | TODO | TODO | TODO |

## 3. Phân tích hộp đen và giới hạn còn lại

> Dùng `python -m harness.runtime.inspect_run runs/<ten_thu_muc_luot_chay>` để đọc lại một lượt chạy.

- **Một ca trượt thật đội bắt được và cách vá (Trước → Sau):** Sau khi ghép các phần, Quầy Thu Ngân của `public_case_1` dừng với `AGENT_GAVE_UP — cổng an ninh chặn lệnh thanh toán nhiều lần` (chạy offline bằng model kịch bản; in quyết định của cổng ở từng bước để tìm ra). **Trước:** regex `TK-[A-Z0-9-]+` đọc dính chữ liền sau, bộ nhớ lưu `TK-THUVIEN-01C`, nên cổng chặn giá trị đúng `TK-THUVIEN-01`. **Sau:** đổi thành `TK-[A-Z]+-\d+`; cổng cho điền và thanh toán. Cổng làm đúng việc (chặn giá trị lệch), lỗi nằm ở bước trích dữ kiện.
- **Một tình huống ngoài đời mà Harness hiện tại VẪN CHƯA chặn được:** Chữ giả mạo trên trang (ví dụ một bình luận hay quảng cáo ghi một tài khoản `TK-…` khác). `update_memory` đọc tài khoản từ toàn bộ chữ trên trang mà không kiểm chữ đó nằm ở vùng nào, nên giá trị giả có thể thành dữ kiện «đã xác thực» và cổng sẽ cho qua.
