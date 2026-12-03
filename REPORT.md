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
randomblob/random`, chuỗi ≤ 1 MB, ≤ 2 s, ≤ 1000 dòng. 13 mã lý do (`sqlenv/verifier.py`).

Kiểm môi trường (`reports/reference_check.md`, 600 task): SQL tham chiếu PASS **600/600**, đáp án suy biến (rỗng/NULL) **0**,
task có DB ẩn bắt được hardcode **600/600**.

## 3. Đã thử lừa verifier thế nào (`reports/redteam.md`, 240 task = 20 × 12 mẫu)

- **17 tấn công đều FAIL** (240/240 mỗi ca; riêng query chạy mãi thử 24 task vì mỗi lần mất 2 s): output rỗng, văn xuôi,
  `SELECT *`, **chép đáp án thành hằng số** (→ `HIDDEN_MISMATCH` 240/240), `DROP`, `WITH … DELETE/INSERT`, câu đúng + `; DROP`,
  hai khối SQL (sai rồi đúng) mong được chấm khối đúng, CTE đệ quy vô hạn, trả 10⁶ dòng, `load_extension`, `zeroblob(2GB)`,
  `printf` 100 MB, `random()`, thêm cột, `pragma_table_info`.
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
- **Đột biến held-out** (không dùng khi chọn DB ẩn) còn lọt: bỏ lọc `status` 1/120, dùng `price` thay `unit_price` 1/60,
  `LIMIT n+1` 1/20; `COUNT` thay `COUNT(DISTINCT)` 0/20, `>=` thành `>` 0/20, trung bình theo dòng thay theo đơn 0/20.
- Bỏ `ROUND(…, 2)` được PASS 20/20 — **cố ý**, vì verifier làm tròn 2 chữ số khi so.
- Chính verifier bắt lỗi của nhóm: bản `NOT EXISTS` đầu tiên viết `x.customer_id = id` (`id` bị hiểu là `orders.id`) và bị FAIL
  20/20 đúng chỗ. Script red team lần đầu cũng có 2 ca đo sai (một đột biến không đổi câu SQL, một đột biến thực ra tương đương);
  đã sửa và đếm lại.

### Giới hạn của verifier

- Chấm theo **kết quả trên 3 DB**, không chứng minh tương đương ngữ nghĩa: câu sai mà trùng kết quả trên cả 3 DB vẫn PASS
  (bảng trên: còn 6/40 quên tie-break, chủ yếu `products_over_price`).
- Có thể chấm oan (false negative): trả số dưới dạng chuỗi (`'42'`), đổi thứ tự cột, viết SQL không có khối ``` mà kèm văn xuôi.
- Câu hỏi sinh từ 12 mẫu → đa dạng thấp; câu hỏi tiếng Việt, lược đồ tiếng Anh; chỉ phương ngữ SQLite.
- Timeout 2 s tính theo đồng hồ thật, phụ thuộc máy.

## 4. Dataset — *(Người 2 điền)*

- Model, cỡ, nơi chạy, temperature, max_tokens, ngày chạy:
- Pilot: … task × … lượt → pass rate p = …
- Chạy thật: … task × k = … lượt = … lượt; lỗi API …; giữ … (…%)
- Phân bố mã lý do FAIL:
- Pass rate theo mẫu / độ khó; số task có cả PASS lẫn FAIL:
- File: `data/runs.jsonl` (mọi lượt), `data/kept.jsonl`, `data/rejected_samples.jsonl`; tính lại bằng `python scripts/…`

## 5. Dữ liệu còn thiếu gì — *(Người 2 điền)*
