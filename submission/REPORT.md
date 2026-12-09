# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | `mock`, model ghi trong trace `qwen/qwen3-coder-30b-a3b-instruct`, seed 2311. Không gọi API thật. |
| Lý do chọn ngưỡng trước val | Chốt ở CP2, trước khi có ứng viên và trước mọi lượt val. (1) `min_net_gain = 4`: val chỉ có 40 cặp, nên b − c ≥ 4 tương ứng +10 pp, đủ lớn để không coi dao động 1–2 cặp là cải thiện. Đặt cao hơn (6–8) thì gần như chỉ ứng viên sửa được hơn 2 họ lỗi mới qua, trong khi CP3 chỉ cho sửa một chỗ nhắm vào một cụm dev 3 bài. (2) `max_broken = 2`: cho phép làm hỏng tối đa 5 % số bài, để mức tăng ròng không che được việc phá bài khác. (3) `max_protected_broken = 0`, `max_critical = 0`, `smoke_required = 3`: cố định theo lab, không làm hỏng bài quan trọng và bản đích phải chạy được. (4) `max_token_increase_pct = 20`: v0 tốn 403–523 token mỗi bài trên dev, trung bình khoảng 460 (prompt + completion), một bài học 1–3 câu thêm khoảng 30–70 token (+7–15 %). 20 % đủ cho một chỉ dẫn ngắn nhưng chặn cách "cải thiện" bằng nhồi thêm context. (5) `require_significance = false`, `alpha = 0.10`: với 40 cặp, McNemar exact có lực kiểm định thấp (ví dụ b = 5, c = 1 cho p ≈ 0,22), nên bắt buộc p sẽ loại cả cải thiện thật. Vẫn báo p và CI bootstrap 90 % để người đọc tự đánh giá độ chắc chắn. |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không. Ứng viên `v1` sinh bằng `python run.py propose` từ `submission/idea.json` (`used_example: false`, `edited_by_human: false`). |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Cấu hình khóa, ứng viên và cụm dev | _(điền)_ |
| Dự đoán, bảng ghép cặp và thống kê | _(điền)_ |
| Token, quyết định và rollback | _(điền)_ |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | _(điền)_ |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | _(điền)_ |
| Δpass và Δtoken: dự đoán so với đo thật | _(điền)_ |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | _(điền)_ |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | _(điền)_ |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | _(điền)_ |
| Bước tiếp theo và cách kiểm chứng | _(điền)_ |
