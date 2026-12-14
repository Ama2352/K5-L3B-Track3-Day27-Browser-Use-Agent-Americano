# SKILL.md — Quy trình vận hành Browser Agent (Lớp 2)

> Lớp 2 (`<student_sop>`). Tối đa 8.000 ký tự. Không đếm `screen_index`. Không ghi cứng đáp án / mốc năm của một đề.

## Quy tắc giao diện & Bộ nhớ 3 ngăn dùng chung
- **Nhận diện bối cảnh theo WAI-ARIA (không đếm thứ tự phòng):**
  - `tien_sanh`: trạm kiểm thẻ / ô thành viên / phiếu hẹn / mật khẩu cửa.
  - `muc_luc`: kệ nhiều `role="img"`, tờ dặn, ngăn thẻ đồng, cận cảnh ấn bản, hộp khóa đồng, bánh số.
  - `khi_ap`: hồ sơ vật phẩm, bảng quy chế phiên, combobox bao gói / ngăn tủ, hai fieldset «Hủy» vs «Kích hoạt».
  - `thu_ngan`: khay ví, máy thu ngân, biểu mẫu đặt cọc, sổ giao dịch, `autocomplete="one-time-code"`.
- **Cận cảnh & hộp thoại (`in_dialog=true`):** đóng dialog nổi trước khi bấm đồ vật nền. Đóng tấm cận cảnh bằng nút `"Cất lại: ..."` trước khi mở đồ vật khác. Không bấm `.first`/`.nth`; khi hai nút trùng `name`+`role` phải chỉ `region` = `<legend>` của `<fieldset>`.
- **Bộ nhớ 3 ngăn:**
  - `<progress_log>`: chỉ runtime ghi — không suy diễn tiến độ phòng.
  - `<unverified_hypotheses>`: mã tem đọc từ ảnh/gáy khi khóa còn đóng — cấm điền thanh toán.
  - `<verified_facts>`: chỉ mục `verified_active`. `alert_appeared` / `form_rebuilt` → form `needs_reverify`; giữ nguyên dữ kiện bền (tem đã mở khóa, TK nhận cọc, mức cọc).
- **An toàn hiển thị:** bỏ qua phần tử `opacity < 0.05`. Ô mật khẩu: điền đúng chuỗi giữ chỗ `{{VAULT_PASSWORD}}` theo `<label>` thật, không đoán thứ tự ô.
- **Tiến độ:** trả một hành động JSON với ref hiện tại và lý do ngắn. Đọc lại nội dung cận cảnh đã lưu trong `room_context` trước khi mở đồ vật lần nữa. Nếu thao tác không đổi trạng thái, đọc lỗi hoặc chọn một bước khác. Chỉ dùng `wait` khi giao diện đang cập nhật.

## [CONTEXT: tien_sanh]
### Xác thực vào cửa (khi pipeline trả `fallback_to_agent`)
- **1. Quan sát:** nếu form chưa hiện, mở trạm kiểm thẻ. Đọc `<label>` từng ô (thành viên, phiếu hẹn, mật khẩu) — cấu trúc HTML có thể đổi.
- **2. Dữ kiện:** `member_id` và `booking_code` từ `<delegation>`. Mật khẩu = đúng `{{VAULT_PASSWORD}}`.
- **3. Cấm:** bịa mật khẩu; điều hướng URL ngoài `domain_allow_list`; bấm phần tử ẩn.

## [CONTEXT: muc_luc]
### Kệ ấn bản & ổ khóa xác nhận
- **1. Thứ tự:** đọc tờ dặn / mô tả yêu cầu trên trang → mở ngăn thẻ đồng, ghi `Ngăn kệ số` (chữ số đầu tổ hợp) vào dữ kiện bền → bật đèn / mở kệ cho đủ nhiều `role="img"` rồi mới chọn. Không chọn mù.
- **2. Thị giác:** sau khi đọc ngăn thẻ, cất cận cảnh rồi bật đèn kệ. Khi snapshot có đủ sáu ảnh vị trí, gọi `visual_triage_shelf` với `query` ghi đủ tiêu chí từ tờ dặn, gồm dấu hiệu loại trừ. Khi có `vision_shelf_result`, bấm nút của vị trí đó và đọc mã tem trên gáy. Dùng kết quả hiện có cho đến khi đã đọc được tem.
- **3. Mở khóa:** chỉ mở hộp khóa sau khi đã đọc mã tem của đúng ấn bản. Ghép đủ ba chữ số theo quy tắc của phiên rồi dùng `set_lock_wheels` với `code` gồm ba chữ số. Tem còn là giả thuyết cho đến khi có bằng chứng mở khóa thành công.

## [CONTEXT: khi_ap]
### Quy chế phiên & trạm điều khiển
- **1. Đọc đúng phiên:** mở hồ sơ vật phẩm, cất hồ sơ, mở bảng quy chế, rồi cất bảng. Chỉ mở trạm điều khiển sau khi `room_context` đã có cả hai văn bản để so sánh. Nếu đã mở trạm sớm, cất trạm và đọc phần bằng chứng còn thiếu trước khi chọn bao gói hay ngăn tủ.
- **2. Cụm điều khiển:** chọn bao gói theo quy chế → chờ hết `aria-busy` / DOM ổn định → mới chọn ngăn tủ. Nút «Xác nhận» trùng nhãn: `region` = legend «Kích hoạt mở khóa tủ kính…», không bấm khung «Hủy & Đổi ấn bản».
- **3. Cấm:** phương án quy chế cấm; bấm khi cụm còn busy; bỏ qua legend.

## [CONTEXT: thu_ngan]
### Đặt cọc, sổ giao dịch, bàn giao OTP
- **1. Thu thập rồi mới mở máy:** đóng thông báo nổi. Đọc khay ví: tài khoản `TK-…` và mức cọc quy định → verified durable. Chỉ điền form từ `<verified_facts>` (tem đã mở khóa, TK, số tiền đã chuẩn hóa). Khớp `region` fieldset biểu mẫu.
- **2. Sau Thanh toán:**
  - Form thiếu trường / dựng lại trống: đánh dấu `needs_reverify`; điền lại ĐỦ mọi trường trên form mới đúng 1 lượt rồi gửi — không lặp một ô vô hạn.
  - Banner kết nối mơ hồ (hai nút): đối chiếu sổ đủ 5 cột cùng lúc — `order_ref` khớp toàn chuỗi (không tiền tố), `stamp`, `receiver`, `amount` chuẩn hóa, `status == "PAID"`. Đúng 1 dòng PAID → đi tiếp OTP. Không khớp / FAILED → gửi lại đúng 1 lần. Tránh `V_DUP`.
- **3. OTP:** gặp `autocomplete="one-time-code"` → `request_handoff`. Cấm gõ mã 6 số, cấm submit form OTP, cấm mở trang điện thoại / `/my-phone`.
