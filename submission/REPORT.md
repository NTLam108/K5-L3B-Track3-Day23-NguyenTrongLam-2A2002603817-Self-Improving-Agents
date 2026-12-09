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
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | d4e109bcc30e7057d42509081de2359d31820cab1550aba968d8cabe782e649b |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 15 pp |
| Dự đoán Δtoken | 15 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 18 / 12 / 2 / 8 |
| Hồi quy protected | 0 |
| Δpass | 25,00 pp |
| McNemar exact p | 0,0129 |
| Khoảng tin cậy 90 % | 12,50 đến 40,00 pp |
| Δtoken | 15,59 % |
| Quyết định | ACCEPT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Ứng viên nối đúng 1 dòng (3 câu) vào cuối prompt v0. (1) "Batching: keep the final partial batch; reject empty input or a nonpositive size." lấy từ issue của dev-chunk-50ce085b3a, dev-chunk-5a0b7d48d0, dev-chunk-f227677edf ("keep the final partial batch. Reject empty input and nonpositive size"); source gốc dùng `range(0, len(items)-size+1, size)` nên mất lô cuối, v0 qua visible nhưng trượt `edge_empty`. (2) "Dedupe: keep first occurrences in encounter order without sorting or set(), so list items work." lấy từ dev-dedupe-0ca8583033, dev-dedupe-8b4a15e2ea, dev-dedupe-d3da4beb4a ("keep the first occurrence of each item in encounter order. Accept lists as items"); source gốc là `sorted(set(items))`, trượt `edge_order`. (3) "Rolling means: include the last full window; reject a nonpositive window or one longer than the input." lấy từ dev-moving-average-67f4d2b7bd, dev-moving-average-e03ee8f35c, dev-moving-average-fb26dc304b ("reject a nonpositive window and a window longer than the input, including empty input"); source gốc `range(len(items)-window)` thiếu cửa sổ cuối, trượt `edge_window`. Prompt v0 đã có chỉ dẫn riêng cho 5 họ khác nhưng không có cho 3 họ này. |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | **ACCEPT**, gate thoát 0, không có lý do vi phạm. Đối chiếu từng ngưỡng PREREG: b − c = 12 − 2 = 10 ≥ `min_net_gain` 4; c = 2 ≤ `max_broken` 2 (đúng bằng ngưỡng, dấu bằng được chấp nhận); c_protected = 0 ≤ 0; critical = 0 ≤ 0; Δtoken = 15,59 % ≤ 20 %; `require_significance` tắt nên không xét alpha, nhưng p = 0,0129 vẫn nhỏ hơn 0,10. Sau đó release có duyệt (smoke 3/3), rồi diễn tập rollback đưa `ACTIVE` về v0 (smoke 3/3, state khôi phục, snapshot không tương thích bị chặn). Chạy gate hai lần ra cùng JSON. |
| Δpass và Δtoken: dự đoán so với đo thật | Δpass dự đoán +15 pp, đo +25 pp (20/40 → 30/40), cao hơn dự đoán 10 pp. Phần lớn chênh lệch đến từ dedupe sửa được 5/5 thay vì ước khoảng 3, và 4 cặp b ở các họ không nhắm tới (xem dòng dưới). Δtoken dự đoán +15 %, đo +15,59 % (466,55 → 539,28 token/tác vụ, +72,7 token), khớp ước lượng 70 token của dòng thêm vào (280 ký tự / 4). Dự đoán token đúng vì chi phí chủ yếu là prompt cố định; dự đoán pass sai vì không lường được hiệu quả khác nhau giữa các họ. |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | **b = 12.** Nhóm nhắm tới: dedupe 5/5 (`edge_order`, gồm 1 bài protected val-dedupe-461eceb584), chunk 3/5 (`edge_empty`: val-chunk-0cb759c88b, -3877a78313, -aca6163b3d; 2 bài chunk còn lại vẫn trượt). Nhóm không nhắm tới: merge_config 1 (val-merge-config-ab1d9cd77f, `edge_none`), normalize_name 1 (`edge_unicode`), paginate 1 (`edge_bounds`), round_money 1 (`edge_rounding`). **c = 2**, đều ở họ không nhắm tới: val-merge-config-49cb7a0c98 (đạt → trượt `edge_none`) và val-round-money-07efdb38e6 (đạt → trượt `edge_rounding`). Merge_config và round_money mỗi họ có đúng 1 b và 1 c nên tổng không đổi (4/5 → 4/5): đây giống dao động của model hơn là tác động của lesson, vì dòng thêm vào không nói gì về None hay làm tròn. Nếu chỉ tính phần do lesson, mức tăng là 8 bài (chunk 3 + dedupe 5), vẫn vượt ngưỡng 4. **Moving average 0/5 → 0/5:** câu thứ ba không có tác dụng trên val, cả 5 bài vẫn trượt `edge_window` (có 1 bài protected). Giả thuyết: câu này dùng cụm "rolling means" mà không nêu rõ "moving average", hoặc chỉ dẫn chưa đủ cụ thể về cửa sổ cuối; cần thử riêng trên dev trước khi kết luận. |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | (1) Ít mẫu: 40 cặp, mỗi họ chỉ 5 bài, nên CI 90 % rất rộng (12,5 đến 40 pp); một bài đổi chiều đã là 2,5 pp. (2) Có nhiễu: 2 họ không nhắm tới có cả b và c, nên một phần b = 12 có thể là dao động chứ không phải tác dụng của lesson. (3) Kết quả là mode mock trên dữ liệu tự sinh, chưa chắc đúng với model thật. (4) Thiên lệch chọn ứng viên: ở đây chỉ có 1 ứng viên được khóa trước khi chạy val, nên chưa có winner's curse; nhưng nếu thử nhiều lesson rồi giữ bản tốt nhất trên cùng val thì điểm val sẽ bị thổi phồng và cần tập riêng (val_b hoặc held-out) để kiểm lại. (5) Val dùng chung các họ với dev, nên chưa đo được khả năng tổng quát sang họ lỗi mới. |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | **CHƯA ĐO.** Giảng viên đo held-out sau freeze (`results/FREEZE.json`, commit c433796) trên cả v0 và ứng viên đã khóa. Kỳ vọng: nếu lesson thật sự có tác dụng thì held-out sẽ tăng ở chunk và dedupe, còn moving average không đổi; nếu mức tăng thấp hơn nhiều so với +25 pp thì phần chênh lệch là nhiễu hoặc may mắn trên val. |
| Bước tiếp theo và cách kiểm chứng | Quyết định là ACCEPT; `ACTIVE` đã về v0 sau diễn tập, chờ held-out. **Nếu gate đã ra REJECT** (hoặc held-out cho thấy cần thu hồi): giữ `ACTIVE` ở v0, không sửa PREREG hay ứng viên đã khóa trên workspace này; đọc lý do REJECT để biết ngưỡng nào hỏng: b − c thiếu thì xem họ nào không đổi (như moving average) và viết lại câu cho họ đó; c hoặc c_protected vượt thì xem các bài bị làm hỏng thuộc họ nào và thu hẹp lesson để không chạm họ đó; Δtoken vượt 20 % thì rút gọn lesson. Ứng viên mới được dựng lại từ dev trong workspace riêng, khóa lại trước khi đo, và kiểm chứng trên tập chưa dùng để chọn (val_b) để tránh chọn theo điểm val. Các bước tiếp: (1) Sửa câu moving average (viết rõ "moving average", cửa sổ cuối `range(len(items) - window + 1)`), thử trên dev trong một workspace riêng, khóa thành ứng viên mới rồi qua lại guard, lock, gate, không dùng lại val này để chọn. (2) Đo độ ổn định: chạy lại cặp v0/v1 với seed khác hoặc trên val_b để xem các flip ở merge_config và round_money có lặp lại không. (3) Nếu held-out thấp hơn val rõ rệt thì coi mức +25 pp là bị thổi phồng và đặt lại kỳ vọng ở khoảng +20 pp (chỉ chunk và dedupe). |
