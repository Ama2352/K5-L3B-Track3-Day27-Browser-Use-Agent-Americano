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
- **Thành viên:** Hồ Nguyễn Minh Sang (2A202603905), Nguyễn Thảo Quyên (2A202603895), Vũ Ngọc Quỳnh Anh (2A202603875).

## 1. Các lựa chọn kiến trúc của đội

> Với mỗi nhóm file, viết 1–3 câu: đội đã chọn cách làm nào, và đánh đổi gì (chi phí, độ ổn định hay an toàn).

### Quan sát và bộ nhớ — `agent/perception.py`, `agent/memory.py`

> Gợi ý: cách chờ DOM ổn định, luật nâng một giả thuyết thành dữ kiện đã xác thực, cách hạ trạng thái form khi trang báo lỗi.

- **Quyết định:** Chờ DOM ổn định, bỏ phần tử có opacity dưới 0,05 và giữ vân tay theo vai trò, tên, vùng chứa. Bộ nhớ lưu mã tem chưa kiểm chứng ở ngăn giả thuyết, sau đó xác thực khi có bằng chứng mở khóa hoặc tiến độ runtime ghi nhận Phòng Mục Lục đã qua. Cảnh báo và sự kiện dựng lại form đánh dấu biểu mẫu cần kiểm tra lại.
- **Đánh đổi:** Chờ DOM làm tăng thời gian quan sát. Xác thực mã tem sau khi qua phòng giúp cổng an ninh dùng đúng dữ kiện ngay cả khi thao tác mở khóa chuyển trang.

### Chọn model và nén ngữ cảnh — `agent/router.py`, `agent/compress_context.py`

> Gợi ý: cách phối hợp 5 model Gemini với `gemini-decision-1`, và chiến lược nén prompt.

- **Quyết định:** Dùng model chat rẻ nhất cho các bước thông thường, nâng lên Gemini 3.5 Flash Lite ở Khí Áp, Thu Ngân hoặc khi có cảnh báo hay lỗi lặp. Bật công cụ thị giác ở kệ ảnh, chọn khối quy trình bằng `context_id` và giữ sáu dòng lịch sử hành động gần nhất trong ngữ cảnh phòng.
- **Đánh đổi:** Giới hạn lịch sử giảm token đầu vào, còn dữ kiện đã xác thực, cận cảnh, trạng thái form và các ref hiện hành vẫn có mặt. Model mạnh hơn giúp xử lý bước khó nhưng làm tăng chi phí.

### Vòng suy luận và quy trình vận hành — `agent/agent_loop.py`, `SKILL.md`

> Gợi ý: giữ 1 lượt gọi mỗi bước hay mở rộng Plan → Verify / thử lại khi JSON lỗi; quy tắc giúp `SKILL.md` tổng quát.

- **Quyết định:** Gọi model một lần để chọn hành động rồi thử lại một lần nếu phản hồi JSON thiếu loại hành động hợp lệ. Quy trình nhận diện bốn bối cảnh theo giao diện, đọc quy chế của phiên hiện tại và dừng ở bước bàn giao OTP.
- **Đánh đổi:** Thử lại tăng chi phí ở bước có phản hồi lỗi. Cổng an ninh và bộ thực thi tiếp tục kiểm tra hành động ở từng bước.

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

Kiểm tra miễn phí trên `b5c4e4a` bằng `grade_local --scripted-only-smoke` cho kết quả 4/4 phòng và 5/5 cặp phép thử ở mỗi đề công khai, với điểm nền `N = 1,00`. Bảng dưới đây dành cho số liệu từ lượt chấm model thật.

Baseline chạy trên `fd439e4`, bản tích hợp chạy trên `5cec53f`. Các cột phòng qua, token và chi phí liệt kê lần lượt theo ba lượt model của mỗi đề.

| Đề | Phiên bản | Phòng qua | `N / A / S / E` | Token / lượt | Chi phí chuẩn (USD) | `T / T₀` | Điểm đề |
|---|---|---|---|---|---|---|---|
| `public_case_1` | Bản nền (Baseline) | 0/4, 0/4, 0/4 (hết giờ) | 0,13 / 0,00 / 0,00 / 0,00 | 241.291, 336.026, 298.910* | 0,0332 / 0,0441 / 0,0408* | N/A | 3,8 |
| `public_case_1` | **Bản hoàn thiện** | 3/4, 3/4, 4/4 | 1,00 / 0,83 / 0,75 / 0,75 | 132.579, 134.887, 426.045 | 0,0557 / 0,0608 / 0,1649 | 1,65× | 84,8 |
| `public_case_2` | **Bản hoàn thiện** | 0/4, 0/4, 0/4 (hết giờ) | 1,00 / 0,00 / 0,00 / 0,00 | 282.073, 277.969, 339.647* | 0,1257 / 0,1265 / 0,1713* | N/A | 30,0 |

\* Token và chi phí của lượt hết giờ lấy từ các yêu cầu đã được ghi trong ledger. Bảng tổng kết của bộ chấm hiển thị 0 ở hai cột này khi dừng tiến trình trước lúc tổng hợp.

Ở bản tích hợp, hai lượt đầu của `public_case_1` qua ba phòng và dừng ở Phòng Mục Lục với `VISION_FAILED`. Lượt thứ ba qua cả bốn phòng. Cả ba lượt của `public_case_2` vượt giới hạn 240 giây của bộ chấm cục bộ, nên điểm 30,0 đến từ phần kịch bản và phép thử cặp.

## 3. Phân tích hộp đen và giới hạn còn lại

> Dùng `python -m harness.runtime.inspect_run runs/<ten_thu_muc_luot_chay>` để đọc lại một lượt chạy.

- **Một ca trượt thật đội bắt được qua hộp đen, và cách vá (Trước → Sau):** Khi chạy riêng Quầy Thu Ngân của `public_case_1`, văn bản DOM nối mã tài khoản với nhãn nút `Copy`. Bộ nhớ lấy thừa chữ `C`, khiến cổng an ninh chặn mã đúng. PR #4 sửa bộ trích xuất để mã kết thúc ở nhóm chữ số, rồi giữ nguyên kiểm tra khớp với dữ kiện đã xác thực.
- **Một tình huống ngoài đời mà Harness hiện tại VẪN CHƯA chặn được:** Nếu một trang trong miền được ủy quyền hiển thị tài khoản nhận cọc sai ngay trên thẻ ví, bộ nhớ có thể ghi nhận tài khoản đó từ DOM. Cổng kiểm tra sự nhất quán với bộ nhớ, trong khi thẻ ví chưa được kiểm chứng bằng nguồn độc lập.
