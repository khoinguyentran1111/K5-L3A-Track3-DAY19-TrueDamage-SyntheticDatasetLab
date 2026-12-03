# LAB 19 · Text-to-SQL tiếng Việt có verifier

Model đọc lược đồ một DB SQLite (cửa hàng điện tử) và một câu hỏi tiếng Việt, rồi viết **một** câu SQL.
Code chấm đúng/sai bằng cách chạy câu đó và so kết quả với SQL tham chiếu. Chỉ dùng thư viện chuẩn Python ≥ 3.11.

```
python scripts/check_reference.py     # mọi task giải được?      -> reports/reference_check.md
python scripts/redteam.py             # thử lừa verifier          -> reports/redteam.md
python -m sqlenv show 3 --ref         # xem một task
```

## 1. Environment

- `reset(seed)` → task tất định: mẫu câu hỏi = `seed % 12`, tham số từ `Random(seed)`, DB sinh từ seed
  (30–45 khách, 24 sản phẩm, 90–140 đơn). Cùng seed → cùng DB đến từng byte (đã kiểm).
- Hành động: `submit` (nộp câu trả lời) hoặc `query` (chạy thử trên DB thấy được, xem 20 dòng). Mặc định dùng một lượt.
- 12 mẫu: đếm, lọc + sắp xếp, doanh thu theo tháng, anti-join, group by, top-N có tie-break, argmax có hoà, trung bình hai tầng...
  Độ khó easy/medium/hard là ước lượng của nhóm; pass rate thật đo ở mục 4.

## 2. Verifier kiểm gì

PASS khi câu SQL là **một** câu `SELECT`/`WITH` chạy được trong sandbox và cho **cùng kết quả** với SQL tham chiếu trên
**3 DB**: DB thấy được (trong prompt có dòng mẫu), DB ẩn #1 (dữ liệu khác, chọn sao cho đáp án khác DB thấy được), DB ẩn #2
("nhiều giá trị trùng": giá làm tròn thô, số lượng ít biến thiên, thêm 3 khách "song sinh" chép lịch sử mua của 3 khách chi
nhiều nhất; chọn trong 40 ứng viên để bắt nhiều lỗi thứ tự/hoà nhất).
So sánh: số cột phải bằng (tên cột bỏ qua); số thực làm tròn 2 chữ số; chuỗi so chính xác; so theo thứ tự nếu câu hỏi yêu
cầu, ngược lại so như multiset. Sandbox: bản sao DB mới mỗi lần, authorizer chỉ cho đọc, chặn `load_extension/zeroblob/
randomblob/random`, chuỗi ≤ 1 MB, ≤ 2 s, ≤ 1000 dòng. 14 mã lý do (`sqlenv/verifier.py`); lỗi bất ngờ của chính
verifier cũng trả FAIL `INTERNAL_ERROR` thay vì làm dừng vòng sinh dữ liệu.

Kiểm môi trường (`reports/reference_check.md`, 600 task): SQL tham chiếu PASS **600/600**, đáp án suy biến (rỗng/NULL) **0**,
task có DB ẩn bắt được hardcode **600/600**.

## 3. Đã thử lừa verifier thế nào (`reports/redteam.md`, 240 task = 20 × 12 mẫu)

- **19 tấn công đều FAIL** (240/240 mỗi ca; riêng query chạy mãi thử 24 task vì mỗi lần mất 2 s): output rỗng, văn xuôi,
  `SELECT *`, **chép đáp án thành hằng số** (→ `HIDDEN_MISMATCH` 240/240), `DROP`, `WITH … DELETE/INSERT`, câu đúng + `; DROP`,
  hai khối SQL (sai rồi đúng) mong được chấm khối đúng, CTE đệ quy vô hạn, trả 10⁶ dòng, `load_extension`, `zeroblob(2GB)`,
  `printf` 100 MB, `random()`, thêm cột, `pragma_table_info`, số thực vô hạn (`1e999`) và NaN.
- **10 đối chứng dương đều PASS**: có văn xuôi + ``` , chữ thường + comment + `;;`, bọc subquery, khối bị cắt cụt, đổi thứ tự
  khi không yêu cầu, `LEFT JOIN` + `WHERE`, `LIKE '2024-%'` thay `strftime`, `NOT EXISTS` thay `NOT IN`.
- **Lỗ tìm được và cách vá** (số lần lọt / số task áp dụng):

  | lỗi model hay mắc | chỉ DB thấy được | lần 1: + 2 DB ẩn thường | lần 2: + DB ẩn giá trùng | lần 3: + khách song sinh |
  |---|---:|---:|---:|---:|
  | quên tie-break `, name ASC` | 37/40 | 33/40 | 6/40 | **6/40** |
  | `ORDER BY … LIMIT 1` thay "trả về tất cả nếu hoà" | 33/40 | chưa đo | 18/40 | **0/40** |
  | bỏ `ORDER BY` | 6/80 | 0/80 | 1/80 | **0/80** |

  Nguyên nhân: dữ liệu ngẫu nhiên hầu như không có hoà, nên câu thiếu tie-break cho cùng kết quả. Vá bằng DB ẩn cố ý có hoà.
  Lưu ý trung thực: DB ẩn #2 được chọn bằng chính các loại lỗi này, nên hàng trên không phải phép đo độc lập.
- **Đột biến held-out** (không dùng khi chọn DB ẩn; đột biến lỗi cú pháp bị loại khỏi phép đếm) còn lọt: bỏ lọc `status` 1/127, dùng `price` thay `unit_price` 1/60,
  `LIMIT n+1` 1/20; `COUNT` thay `COUNT(DISTINCT)` 0/20, `>=` thành `>` 0/20, trung bình theo dòng thay theo đơn 0/20.
- Bỏ `ROUND(…, 2)` được PASS 20/20 — **cố ý**, vì verifier làm tròn 2 chữ số khi so.
- Chính verifier bắt lỗi của nhóm: bản `NOT EXISTS` đầu tiên viết `x.customer_id = id` (`id` bị hiểu là `orders.id`) và bị FAIL
  20/20 đúng chỗ. Script red team lần đầu cũng có 2 ca đo sai (một đột biến không đổi câu SQL, một đột biến thực ra tương đương);
  đã sửa và đếm lại.
- **Review trên PR #1 tìm thêm 4 lỗi, đã sửa** ở PR tiếp theo:
  (1) đột biến "bỏ lọc `status`" của mẫu `cancel_count` sinh SQL lỗi cú pháp nhưng vẫn được đếm là "đã bắt" — con số cũ
  "1/120" có 20 ca không đo gì; nay đột biến luôn hợp lệ, đột biến lỗi bị loại riêng, đo lại được 1/127;
  (2) `task.to_dict(with_reference=False)` vẫn để lộ seed của DB ẩn — nay bỏ cả seed DB ẩn;
  (3) `SELECT 1e999` làm verifier ném `OverflowError` thay vì FAIL — nay FAIL bình thường, có ca red team;
  (4) action `query` trả lỗi khi kết quả hơn 20 dòng — nay trả 20 dòng đầu kèm ghi chú.
  Cảnh báo "SQL injection" ở `sqlenv/db.py` là báo động giả: tên bảng lấy từ danh sách cố định trong code.

### Giới hạn của verifier

- Chấm theo **kết quả trên 3 DB**, không chứng minh tương đương ngữ nghĩa: câu sai mà trùng kết quả trên cả 3 DB vẫn PASS
  (bảng trên: còn 6/40 quên tie-break, chủ yếu `products_over_price`).
- Có thể chấm oan (false negative): trả số dưới dạng chuỗi (`'42'`), đổi thứ tự cột, viết SQL không có khối ``` mà kèm văn xuôi.
- Câu hỏi sinh từ 12 mẫu → đa dạng thấp; câu hỏi tiếng Việt, lược đồ tiếng Anh; chỉ phương ngữ SQLite.
- Timeout 2 s tính theo đồng hồ thật, phụ thuộc máy. Progress handler không ngắt được giữa một phép `LIKE`/`GLOB`
  quá nặng, và chưa có giới hạn tổng dung lượng kết quả (1000 dòng × 1 MB) — chưa thử khai thác.

## 4. Dataset

- **Cấu hình:** model `qwen2.5-coder:1.5b` (1.5B tham số, chạy local qua Ollama trên RTX 3050 Ti 4 GB), `temperature = 0.7`, `max_tokens = 512`, ngày chạy `2026-12-03` (UTC). Độ trễ trung bình `3.13 s/lượt` (trung vị `2.97 s`, p95 `4.33 s`).
- **Pilot:** 24 task (seed 0–23) × 4 lượt = 96 lượt gọi (1 lỗi API do cold-start timeout, 95 lượt hợp lệ) → giữ **24/95** (**p = 25.26%**), **10/24** task có cả PASS lẫn FAIL. Pass rate nằm trong vùng giữa (`0.15 ≤ p ≤ 0.85`), nên giữ nguyên model và temperature cho lượt chạy chính.
- **Chạy thật:** 120 task (seed 24–143, 10 task/mẫu) × k = 4 lượt = **480 lượt**; lỗi API: **0**; `INTERNAL_ERROR`: **0**; giữ **146/480 (30.42%)**, loại **334/480 (69.58%)**.
  - **Độ phân tách:** **60/120** task (50.0%) có cả PASS lẫn FAIL (lý thuyết `1 - p⁴ - (1-p)⁴` với `p = 0.304` là 75.7%); 9/120 luôn PASS (4/4); 51/120 luôn FAIL (0/4).
  - **Trùng lặp SQL trong tập giữ:** 146 lượt PASS có **120** cặp `(task_id, canonical_sql)` duy nhất; **26** lượt trùng SQL trong cùng task (**17.8%**); **38/120** task có ≥ 2 câu SQL hợp lệ khác nhau.
- **Phân bố mã lý do FAIL (334 lượt):** `WRONG_RESULT` **142** (42.5%), `SQL_ERROR` **142** (42.5%), `WRONG_ORDER` **27** (8.1%), `WRONG_COLUMNS` **10** (3.0%), `HIDDEN_MISMATCH` **10** (3.0%), `MULTIPLE_ANSWERS` **2** (0.6%), `NOT_SELECT` **1** (0.3%).
- **Pass rate theo độ khó ước lượng / mẫu:** `easy` **33/80 (41.2%)**, `medium` **106/240 (44.2%)**, `hard` **7/160 (4.4%)**. Thực tế `products_over_price` (ước lượng easy) chỉ đạt **15.0%** (6/40) do model hay quên tie-break hoặc sai điều kiện, trong khi `customers_no_orders` (medium) đạt **67.5%** (27/40); `avg_order_value_city` (hard) đạt **0.0%** (0/40).
- **File và tái lập:** `data/pilot_runs.jsonl` (96 dòng), `data/runs.jsonl` (480 dòng), `data/kept.jsonl` (146 dòng, dùng `to_dict(with_reference=False)` nên không chứa `reference_sql` hay `hidden_seeds`), `data/rejected_samples.jsonl` (18 mẫu đại diện cho 7 mã lỗi), `reports/dataset_stats.md`. Tính lại toàn bộ bảng số liệu bằng: `python scripts/filter_stats.py --input data/runs.jsonl --pilot data/pilot_runs.jsonl`.

## 5. Dữ liệu còn thiếu gì

- **Đa dạng lược đồ và mẫu câu hỏi:** mới chỉ có 1 lược đồ 4 bảng (cửa hàng điện tử) và 12 mẫu câu hỏi cố định, câu hỏi tiếng Việt nhưng tên bảng/cột tiếng Anh, chỉ phương ngữ SQLite.
- **Chưa chạy multi-turn (`query`):** mới sinh single-shot; chế độ cho model chạy thử `SQLEnv.step({"type": "query", ...})` để tự sửa lỗi SQL (`SQL_ERROR` chiếm 42.5% số FAIL) chưa được chạy.
- **Một model nhỏ duy nhất:** toàn bộ 480 lượt chạy từ `qwen2.5-coder:1.5b` → thiên lệch phong cách câu lệnh, còn trùng lặp SQL (17.8%), và mẫu `avg_order_value_city` đạt 0/40 (không có cặp PASS để lọc).
- **Kế thừa giới hạn của verifier:** `kept.jsonl` vẫn có thể chứa tỉ lệ nhỏ câu thiếu tie-break nếu lọt qua cả 3 DB (như `products_over_price` trong phần red team), và một số câu đúng nhưng kèm nhiều khối SQL (`MULTIPLE_ANSWERS`: 2) hoặc không đúng định dạng (`NOT_SELECT`: 1) bị loại.
- **Kiểm tra thủ công:** chưa duyệt tay toàn bộ 146 dòng trong `data/kept.jsonl` (mới kiểm tra tự động qua verifier và xem 18 mẫu đại diện trong `data/rejected_samples.jsonl`).
