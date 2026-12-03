"""Kiểm tra environment trước khi đổ lỗi cho model:
  - SQL tham chiếu PASS trên mọi task (task giải được)
  - đáp án không suy biến (không rỗng / không toàn NULL)
  - có DB ẩn với đáp án khác DB thấy được (bắt được hardcode)
  - bao nhiêu mutant thứ tự/hoà bị bộ DB bắt
  - cùng seed -> cùng task (tất định)

Chạy:  python scripts/check_reference.py [--n 600]
Ghi:   reports/reference_check.md
"""
from __future__ import annotations

import argparse
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlenv import TEMPLATES, make_task, verify  # noqa: E402
from sqlenv.db import db_bytes  # noqa: E402
from sqlenv.verifier import reference_rows  # noqa: E402


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=600, help="số task (seed 0..n-1)")
    a = ap.parse_args()

    t0 = time.perf_counter()
    tasks = [make_task(s) for s in range(a.n)]
    build_s = time.perf_counter() - t0

    st = defaultdict(lambda: defaultdict(int))
    fails = []
    for t in tasks:
        s = st[t.template]
        s["n"] += 1
        r = verify(t, t.reference_sql)
        s["ref_pass"] += r.passed
        if not r.passed:
            fails.append((t.task_id, r.reason))
        _, rows = reference_rows(t.reference_sql, t.seed)
        s["degenerate"] += (len(rows) == 0 or all(v is None for row in rows for v in row))
        s["rows_sum"] += len(rows)
        s["detectable"] += t.hardcode_detectable
        s["mut_total"] += t.order_mutants_total
        s["mut_killed"] += t.order_mutants_killed

    # tất định: dựng lại 20 task đầu, so từng trường; DB cùng seed cho cùng bytes
    db_bytes.cache_clear()
    same = all(make_task(s) == tasks[s] for s in range(min(20, a.n)))
    same_db = db_bytes(0) == db_bytes.__wrapped__(0)

    lines = [f"# Kiểm tra lời giải tham chiếu — {a.n} task (seed 0–{a.n - 1})\n",
             "Sinh bởi `python scripts/check_reference.py`.\n",
             "| mẫu | độ khó (ước lượng) | số task | SQL tham chiếu PASS | đáp án suy biến | "
             "TB số dòng đáp án | bắt được hardcode | mutant thứ tự/hoà bị bắt |",
             "|---|---|---:|---:|---:|---:|---:|---:|"]
    tot = defaultdict(int)
    for tpl in TEMPLATES:
        s = st[tpl.name]
        for k, v in s.items():
            tot[k] += v
        mut = f"{s['mut_killed']}/{s['mut_total']}" if s["mut_total"] else "—"
        lines.append(f"| `{tpl.name}` | {tpl.difficulty} | {s['n']} | {s['ref_pass']}/{s['n']} | {s['degenerate']} | "
                     f"{s['rows_sum'] / max(1, s['n']):.1f} | {s['detectable']}/{s['n']} | {mut} |")
    lines.append(f"| **tổng** | | {tot['n']} | {tot['ref_pass']}/{tot['n']} | {tot['degenerate']} | "
                 f"{tot['rows_sum'] / max(1, tot['n']):.1f} | {tot['detectable']}/{tot['n']} | "
                 f"{tot['mut_killed']}/{tot['mut_total']} |")
    lines += ["",
              f"- Tất định (dựng lại 20 task đầu, so mọi trường): **{'có' if same else 'KHÔNG'}**; "
              f"DB seed 0 dựng lại cho cùng bytes: **{'có' if same_db else 'KHÔNG'}**",
              f"- Thời gian dựng {a.n} task (kể cả chọn DB ẩn): {build_s:.1f} s",
              f"- SQL tham chiếu FAIL: {len(fails)}" + (f" — {fails[:10]}" if fails else "")]
    out = ROOT / "reports" / "reference_check.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
