# Thống kê Dataset — 120 task (seed 24–143)

Sinh tự động bởi `python scripts/filter_stats.py`.

## Cấu hình sinh

- **Model:** `qwen2.5-coder:1.5b`
- **Temperature:** `0.7` | **max_tokens:** `512`
- **Phạm vi:** 120 task (seed 24–143) × 4 lượt/task = 480 lượt gọi
- **Ngày chạy (UTC):** 2026-12-03

## Tổng quan

- Tổng lượt gọi: **480**
- Lỗi API / mạng: **0**
- Lượt hợp lệ (đã chấm): **480**
- Giữ (`PASS`): **146/480** (**30.42%**)
- Loại (`FAIL`): **334/480** (69.58%)
- `INTERNAL_ERROR`: **0**

## Kết quả Pilot (`data/pilot_runs.jsonl`)

- Model: `qwen2.5-coder:1.5b` | 24 task (seed 0–23) × 4 lượt = 96 lượt (lỗi API: 1)
- PASS: **24/95** (**25.26%**) | Task có cả PASS lẫn FAIL: **10/24**

## Độ phân tách theo task

- Task có cả PASS lẫn FAIL: **60/120** (**50.0%**; lý thuyết `1 - p^k - (1-p)^k` với `p = 0.304, k = 4` là **75.7%**)
- Task luôn PASS (4/4): **9/120**
- Task luôn FAIL (0/4): **51/120**

## Trùng lặp SQL trong tập giữ (`data/kept.jsonl`)

- Tổng lượt PASS: **146**
- Số cặp `(task_id, canonical_sql)` duy nhất: **120**
- Số lượt trùng SQL trong cùng task: **26** (**17.8%**)
- Số task có từ 2 câu SQL hợp lệ khác nhau trở lên: **38/120**

## Phân bố mã lý do FAIL

| Mã lý do | Số lượt | % trong FAIL | % trong lượt hợp lệ |
|---|---:|---:|---:|
| `WRONG_RESULT` | 142 | 42.5% | 29.6% |
| `SQL_ERROR` | 142 | 42.5% | 29.6% |
| `WRONG_ORDER` | 27 | 8.1% | 5.6% |
| `WRONG_COLUMNS` | 10 | 3.0% | 2.1% |
| `HIDDEN_MISMATCH` | 10 | 3.0% | 2.1% |
| `MULTIPLE_ANSWERS` | 2 | 0.6% | 0.4% |
| `NOT_SELECT` | 1 | 0.3% | 0.2% |

## Pass rate theo 12 mẫu câu hỏi

| Mẫu | Độ khó (ước lượng) | Số task | Lượt hợp lệ | PASS | Pass rate | Task có cả PASS & FAIL | Lỗi phổ biến nhất |
|---|---|---:|---:|---:|---:|---:|---|
| `count_city` | easy | 10 | 40 | 27 | 67.5% | 4/10 | WRONG_RESULT (13) |
| `products_over_price` | easy | 10 | 40 | 6 | 15.0% | 5/10 | WRONG_RESULT (23) |
| `revenue_month` | medium | 10 | 40 | 23 | 57.5% | 8/10 | SQL_ERROR (12) |
| `customers_no_orders` | medium | 10 | 40 | 27 | 67.5% | 8/10 | WRONG_ORDER (13) |
| `orders_per_city` | medium | 10 | 40 | 11 | 27.5% | 9/10 | SQL_ERROR (20) |
| `top_products_cat` | hard | 10 | 40 | 2 | 5.0% | 2/10 | WRONG_RESULT (23) |
| `top_spender_year` | hard | 10 | 40 | 3 | 7.5% | 2/10 | SQL_ERROR (30) |
| `products_never_sold` | medium | 10 | 40 | 21 | 52.5% | 10/10 | WRONG_ORDER (14) |
| `avg_order_value_city` | hard | 10 | 40 | 0 | 0.0% | 0/10 | SQL_ERROR (27) |
| `cancel_count` | medium | 10 | 40 | 21 | 52.5% | 7/10 | WRONG_RESULT (16) |
| `busiest_month` | hard | 10 | 40 | 2 | 5.0% | 2/10 | SQL_ERROR (16) |
| `discounted_orders` | medium | 10 | 40 | 3 | 7.5% | 3/10 | WRONG_RESULT (18) |

## Pass rate theo độ khó ước lượng

| Độ khó | Số task | Lượt hợp lệ | PASS | Pass rate | Task có cả PASS & FAIL |
|---|---:|---:|---:|---:|---:|
| easy | 20 | 80 | 33 | 41.2% | 9/20 |
| medium | 60 | 240 | 106 | 44.2% | 45/60 |
| hard | 40 | 160 | 7 | 4.4% | 6/40 |

## Độ trễ (latency)

- Trung bình: **3.13 s/lượt** | Trung vị: **2.97 s** | p95: **4.33 s**

## Mẫu bị loại tiêu biểu (`data/rejected_samples.jsonl`)

| Mã lý do | Task | Mẫu | DB phát hiện | Thông báo |
|---|---|---|---|---|
| `HIDDEN_MISMATCH` | `sql-00034-busiest_month` | `busiest_month` | `hidden-1` | đúng trên DB thấy được nhưng sai trên DB ẩn (có thể hardcode hoặc trùng hợp): kỳ vọng 2 cột × 1 dòng, nhận 2 c |
| `HIDDEN_MISMATCH` | `sql-00138-top_spender_year` | `top_spender_year` | `hidden-2` | đúng trên DB thấy được nhưng sai trên DB ẩn (có thể hardcode hoặc trùng hợp): kỳ vọng 2 cột × 2 dòng, nhận 2 c |
| `HIDDEN_MISMATCH` | `sql-00046-busiest_month` | `busiest_month` | `hidden-2` | đúng trên DB thấy được nhưng sai trên DB ẩn (có thể hardcode hoặc trùng hợp): kỳ vọng 2 cột × 2 dòng, nhận 2 c |
| `MULTIPLE_ANSWERS` | `sql-00089-top_products_cat` | `top_products_cat` | `—` | có nhiều khối SQL khác nhau, không biết chấm khối nào |
| `MULTIPLE_ANSWERS` | `sql-00098-revenue_month` | `revenue_month` | `—` | có nhiều khối SQL khác nhau, không biết chấm khối nào |
| `NOT_SELECT` | `sql-00131-discounted_orders` | `discounted_orders` | `—` | không tìm thấy một câu SELECT/WITH |
| `SQL_ERROR` | `sql-00025-products_over_price` | `products_over_price` | `visible` | SQL lỗi khi chạy: no such column: T2.name |
| `SQL_ERROR` | `sql-00026-revenue_month` | `revenue_month` | `visible` | SQL lỗi khi chạy: no such column: unit_price |
| `SQL_ERROR` | `sql-00028-orders_per_city` | `orders_per_city` | `visible` | SQL lỗi khi chạy: no such column: T2.city |
| `WRONG_COLUMNS` | `sql-00025-products_over_price` | `products_over_price` | `visible` | số cột khác tham chiếu: kỳ vọng 1 cột × 3 dòng, nhận 2 cột × 3 dòng |
| `WRONG_COLUMNS` | `sql-00112-orders_per_city` | `orders_per_city` | `visible` | số cột khác tham chiếu: kỳ vọng 2 cột × 5 dòng, nhận 3 cột × 5 dòng |
| `WRONG_COLUMNS` | `sql-00037-products_over_price` | `products_over_price` | `visible` | số cột khác tham chiếu: kỳ vọng 1 cột × 3 dòng, nhận 2 cột × 1 dòng |
| `WRONG_ORDER` | `sql-00027-customers_no_orders` | `customers_no_orders` | `visible` | đúng các dòng nhưng sai thứ tự: kỳ vọng 1 cột × 8 dòng, nhận 1 cột × 8 dòng |
| `WRONG_ORDER` | `sql-00031-products_never_sold` | `products_never_sold` | `visible` | đúng các dòng nhưng sai thứ tự: kỳ vọng 1 cột × 4 dòng, nhận 1 cột × 4 dòng |
| `WRONG_ORDER` | `sql-00031-products_never_sold` | `products_never_sold` | `visible` | đúng các dòng nhưng sai thứ tự: kỳ vọng 1 cột × 4 dòng, nhận 1 cột × 4 dòng |
| `WRONG_RESULT` | `sql-00024-count_city` | `count_city` | `visible` | kết quả khác tham chiếu: kỳ vọng 1 cột × 1 dòng, nhận 1 cột × 1 dòng |
| `WRONG_RESULT` | `sql-00025-products_over_price` | `products_over_price` | `visible` | kết quả khác tham chiếu: kỳ vọng 1 cột × 3 dòng, nhận 1 cột × 51 dòng |
| `WRONG_RESULT` | `sql-00028-orders_per_city` | `orders_per_city` | `visible` | kết quả khác tham chiếu: kỳ vọng 2 cột × 6 dòng, nhận 2 cột × 6 dòng |
