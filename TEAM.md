# Team

LAB 19 · Dataset từ environment của bạn. Nhóm 1–3 người · 105 phút trong buổi · nộp 12:45–13:00.

Hai phần: **environment** (task + verifier) và **dataset** (sinh → chấm → lọc). Nộp ba thứ: code, dataset, README một trang. Cách chấm: [RUBRIC.md](RUBRIC.md).

## Thông tin nhóm

- Tên nhóm (`TenNhom`, không dấu, không khoảng trắng): `TrueDamage`
- Lớp: `L3A`
- Nơi nộp (repo, notebook hoặc thư mục; hình thức tự do, miễn người khác mở ra và hiểu được): https://github.com/khoinguyentran1111/K5-L3A-Track3-DAY19-TrueDamage-SyntheticDatasetLab (README nộp: [REPORT.md](REPORT.md))
- Task nhóm chọn: Text-to-SQL tiếng Việt trên DB SQLite nhỏ (cửa hàng điện tử). Model viết một câu SQL; verifier chạy câu đó trong sandbox chỉ đọc và so kết quả với SQL tham chiếu trên 1 DB thấy được + 2 DB ẩn.

## Thành viên

Họ tên đầy đủ và MSSV của mọi thành viên. Nhóm một người chỉ điền dòng 1; nhóm hai người để trống dòng 3.

Vai do nhóm tự chia theo hai phần của lab:

- **Environment:** task, `reset` / action / `step`, chỗ model làm việc.
- **Verifier:** code trả PASS hoặc FAIL kèm lý do, và một ca đã thử lừa verifier (kết quả, và cách vá nếu lách được).
- **Dataset và README:** số lượt sinh, số giữ, vài mẫu bị loại kèm lý do, giới hạn còn thiếu.

| STT | Họ và tên | MSSV | Vai |
| --: | --------- | ---- | --- |
|   1 | Nguyễn Trần Anh Khôi | 2A202603422 | Environment, Verifier |
|   2 | Nguyễn Đức Minh | 2A202603765 | Dataset và README |
|   3 |           |      |     |

## Cá nhân

Mỗi thành viên tự viết một mục bên dưới (chép mẫu, đổi tiêu đề thành họ tên không dấu và MSSV, ví dụ `## NguyenVanAn-20241234`).

## NguyenTranAnhKhoi-2A202603422

### Phần việc phụ trách

Phần 1 (environment, verifier): `sqlenv/` (`db.py`, `tasks.py`, `executor.py`, `verifier.py`, `env.py`, `__main__.py`),
`scripts/check_reference.py`, `scripts/redteam.py`, báo cáo trong `reports/`, mục 1–3 của [REPORT.md](REPORT.md).

### Đóng góp cụ thể

- **Task:** 12 mẫu câu hỏi tiếng Việt (đếm, lọc + sắp xếp, doanh thu theo tháng, anti-join, top-N có tie-break, argmax có hoà,
  trung bình hai tầng…), sinh tất định từ seed; DB SQLite sinh từ seed (cùng seed → cùng bytes). `reset(seed)`, action
  `query`/`submit`, `step`.
- **Verifier kiểm:** đúng một câu `SELECT`/`WITH`; chạy trong sandbox chỉ đọc (authorizer, chặn hàm nguy hiểm, ≤ 1 MB, ≤ 2 s,
  ≤ 1000 dòng); kết quả trùng SQL tham chiếu (số cột, giá trị, thứ tự nếu câu hỏi yêu cầu) trên DB thấy được **và** 2 DB ẩn.
  Trả PASS/FAIL kèm 1 trong 14 mã lý do.
- **Ca đã thử lừa:** chép đáp án của DB thấy được thành hằng số → verifier trả `HIDDEN_MISMATCH` 240/240 nhờ DB ẩn có đáp án
  khác. Tổng cộng 19 tấn công đều FAIL, 10 câu đúng viết kiểu khác đều PASS.
- **Lách được và đã vá:** câu quên tie-break (`, name ASC`) lọt 33/40 vì dữ liệu ngẫu nhiên hầu như không có hoà; câu dùng
  `ORDER BY … LIMIT 1` thay cho "trả về tất cả nếu hoà" lọt 18/40. Vá bằng DB ẩn #2 cố ý có hoà (giá làm tròn thô, khách
  "song sinh") → còn 6/40 và 0/40. Review tự động trên PR #1 tìm thêm 4 lỗi (đột biến đếm sai, lộ seed DB ẩn, crash với
  `1e999`, xem thử > 20 dòng báo lỗi), đã sửa và đo lại.

### Bằng chứng

- Commit: `b36f86c` (Phần 1, merge vào `main` ở `73d0d2a` qua PR #1); bản sửa sau review: PR #2.
- Chạy lại (chỉ cần Python ≥ 3.11):
  - `python scripts/check_reference.py` → [reports/reference_check.md](reports/reference_check.md):
    SQL tham chiếu PASS 600/600, đáp án suy biến 0, bắt được hardcode 600/600.
  - `python scripts/redteam.py` → [reports/redteam.md](reports/redteam.md): bảng tấn công / đối chứng / đột biến.
- Chưa làm: chưa chạy model thật (thuộc Phần 2). Giới hạn còn lại của verifier ghi ở REPORT.md mục 3.

## NguyenDucMinh-2A202603765

### Phần việc phụ trách

Phần 2 (sinh, chấm, lọc dataset và báo cáo): `scripts/generate.py`, `scripts/filter_stats.py`, dữ liệu trong `data/` (`pilot_runs.jsonl`, `runs.jsonl`, `kept.jsonl`, `rejected_samples.jsonl`), báo cáo [reports/dataset_stats.md](reports/dataset_stats.md), mục 4–5 của [REPORT.md](REPORT.md).

### Đóng góp cụ thể

- **Sinh dữ liệu:** viết `scripts/generate.py` (chỉ dùng thư viện chuẩn Python, gọi API tương thích OpenAI của Ollama local, hỗ trợ `--resume` và `--mock`, loại bỏ `reference_sql` và `hidden_seeds` qua `task.to_dict(with_reference=False)`).
- **Pilot & chạy thật:** cài Ollama chạy local trên RTX 3050 Ti với model `qwen2.5-coder:1.5b` (`temperature=0.7`, `max_tokens=512`). Pilot 24 task (seed 0–23) × 4 lượt đạt **24/95 PASS (25.26%)**, 10/24 task có cả PASS lẫn FAIL (1 lỗi API). Tập chính 120 task (seed 24–143) × 4 lượt = **480 lượt**, 0 lỗi API, 0 `INTERNAL_ERROR`, giữ **146/480 PASS (30.42%)**, **60/120** task có cả PASS lẫn FAIL.
- **Lọc & thống kê:** viết `scripts/filter_stats.py` xuất `data/kept.jsonl` (146 dòng, 120 cặp `(task_id, canonical_sql)` duy nhất, 26 lượt trùng SQL), `data/rejected_samples.jsonl` (18 mẫu cho 7 mã lỗi: `WRONG_RESULT` 142, `SQL_ERROR` 142, `WRONG_ORDER` 27, `WRONG_COLUMNS` 10, `HIDDEN_MISMATCH` 10, `MULTIPLE_ANSWERS` 2, `NOT_SELECT` 1) và [reports/dataset_stats.md](reports/dataset_stats.md).

### Bằng chứng

- File: [scripts/generate.py](scripts/generate.py), [scripts/filter_stats.py](scripts/filter_stats.py), [data/pilot_runs.jsonl](data/pilot_runs.jsonl), [data/runs.jsonl](data/runs.jsonl), [data/kept.jsonl](data/kept.jsonl), [data/rejected_samples.jsonl](data/rejected_samples.jsonl), [reports/dataset_stats.md](reports/dataset_stats.md).
- Chạy lại thống kê và lọc (chỉ cần Python ≥ 3.11):
  - `python scripts/filter_stats.py --input data/runs.jsonl --pilot data/pilot_runs.jsonl`
- Chưa làm: chưa chạy chế độ multi-turn `query` (`SQLEnv.step`), mới chạy single-shot trên 1 model nhỏ (`qwen2.5-coder:1.5b`).
