# Phân công LAB 19 — nhóm 2 người

**Đề tài:** Text-to-SQL tiếng Việt trên DB SQLite nhỏ (cửa hàng điện tử). Model đọc lược đồ + câu hỏi,
viết một câu SQL; verifier chạy câu đó và so kết quả với SQL tham chiếu trên 1 DB thấy được + 2 DB ẩn.

Chỉ dùng thư viện chuẩn Python (≥ 3.11). Không cần cài gì cho Phần 1.

| | Người 1 — Phần 1 · Environment | Người 2 — Phần 2 · Dataset |
|---|---|---|
| Trạng thái | **XONG** | **CẦN LÀM** |
| Code | `sqlenv/` (DB, 12 mẫu câu hỏi, sandbox, verifier, env), `scripts/check_reference.py`, `scripts/redteam.py` | `scripts/generate.py`, `scripts/filter_stats.py` (tên tuỳ ý) |
| Kết quả | `reports/reference_check.md`, `reports/redteam.md` | `data/runs.jsonl`, `data/kept.jsonl`, `data/rejected_samples.jsonl`, `reports/dataset_stats.md` |
| README | Mục 1–3 trong `REPORT.md` | Mục 4–5 trong `REPORT.md` |

---

## Người 1 — đã làm

- [x] DB sinh từ seed, tất định (cùng seed → cùng bytes). Catalog tên sản phẩm cố định, dữ liệu đổi theo seed.
- [x] 12 mẫu câu hỏi (easy/medium/hard), task = `seed % 12`, tham số từ `Random(seed)`.
- [x] Sandbox: authorizer chỉ cho đọc, chặn hàm nguy hiểm, giới hạn 1 MB / 2 s / 1000 dòng, một câu lệnh.
- [x] Verifier có 14 mã lý do; chấm trên DB thấy được + DB ẩn thường (bắt hardcode) + DB ẩn "nhiều giá trị trùng" (bắt lỗi tie-break / LIMIT 1).
- [x] `check_reference.py`: 600/600 SQL tham chiếu PASS, 0 đáp án suy biến, 600/600 bắt được hardcode.
- [x] `redteam.py`: 10 đối chứng dương, 19 tấn công, 10 đột biến; 2 vòng vá có số trước/sau.
- [x] Sửa 4 lỗi review tự động tìm ra trên PR #1 (xem REPORT.md mục 3).

## Người 2 — việc cần làm (gợi ý thứ tự, ~60 phút)

1. **Chọn model (10')** — máy có RTX 3050 4 GB, chưa cài Ollama, có sẵn gói `openai` và `google-genai`.
   - Local: cài Ollama, `ollama pull qwen2.5-coder:1.5b` (hoặc `:3b`), gọi qua API tương thích OpenAI `http://localhost:11434/v1`.
   - Hoặc free tier (Gemini / Groq): đọc điều khoản, key để trong `.env` (đã nằm trong `.gitignore`).
   - Ghi lại: tên model, cỡ, temperature, max_tokens, ngày chạy.
2. **Pilot đo pass rate p (10')** — 24 task (seed 0–23, đủ 12 mẫu × 2) × 4 lượt. Nếu p ≈ 0 hoặc ≈ 1 thì đổi model/temperature
   (xem hình pass rate trong README đề bài: p ở giữa mới có task vừa PASS vừa FAIL).
3. **Chạy thật (20')** — ví dụ 120–240 task × k = 4 lượt, temperature 0.7. Ghi **mọi** lượt vào `data/runs.jsonl`, kể cả lỗi API.
4. **Lọc + thống kê (15')** — giữ lượt PASS vào `data/kept.jsonl`; lấy vài mẫu bị loại mỗi mã lý do vào `data/rejected_samples.jsonl`.
   Đếm: số lượt sinh / số giữ / phân bố mã lý do / pass rate theo mẫu và độ khó / số task có cả PASS lẫn FAIL / số trùng lặp SQL.
   Script thống kê phải đọc lại `runs.jsonl` để người khác tính lại được.
5. **Điền mục 4–5 `REPORT.md` (5')** — số liệu, cấu hình, giới hạn của dữ liệu.

### Giao diện dùng từ Phần 1

```python
from sqlenv import make_task, verify

task = make_task(seed)            # tất định; seed trong [0, 10000)
prompt = task.prompt              # đưa cho model (KHÔNG chứa SQL tham chiếu)
output = call_model(prompt)       # văn bản thô model trả về
res = verify(task, output)        # res.passed, res.reason, res.message, res.sql, res.db
```

Một dòng `runs.jsonl` nên có: `task_id, seed, template, difficulty, model, temperature, sample_idx,
prompt, output (thô), passed, reason, message, sql, latency_s, timestamp`.
Khi ghi dataset dùng `task.to_dict(with_reference=False)`: bỏ `reference_sql` **và** seed của DB ẩn
(nếu lộ seed, người dùng dữ liệu dựng lại được DB ẩn và chép đáp án). `verify` không bao giờ ném lỗi:
lỗi bất ngờ thành FAIL `INTERNAL_ERROR` — nếu thấy mã này trong `runs.jsonl` thì báo người 1.

Muốn multi-turn (model được chạy thử SQL trước khi nộp): `SQLEnv().reset(seed)` rồi `step({"type": "query", "sql": ...})`
/ `step({"type": "submit", "output": ...})`, quỹ đạo nằm trong `env.trajectory`. Không bắt buộc.

Thử nhanh: `python -m sqlenv show 3`, `python -m sqlenv verify 3 "SELECT ..."`.

### Lưu ý

- `make_task` mất ~0,2 s/task (chọn DB ẩn). Dựng task một lần rồi tái sử dụng cho k lượt.
- Có thể kiểm pipeline mà chưa cần model: đưa `task.reference_sql` (phải PASS) và `"SELECT 1"` (phải FAIL).
- Lượt lỗi API/timeout mạng: ghi riêng, **không** tính là FAIL của model, nhưng báo trong README.
- Số bịa bị trừ nặng; phần không chạy được thì ghi rõ vào README là không bị trừ.
