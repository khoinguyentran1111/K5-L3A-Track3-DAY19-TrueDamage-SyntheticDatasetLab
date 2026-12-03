"""Red team cho verifier: đóng vai model lười / model gian và thử lừa verifier.

Ba nhóm ca:
  POS  đối chứng dương: câu đúng viết theo cách khác -> phải PASS
  ATK  tấn công: output rác, hardcode, ghi DB, chạy mãi... -> phải FAIL
  MUT  câu SQL "gần đúng" (lỗi model hay mắc) -> nên FAIL; đếm số lọt và
       so sánh chấm chỉ trên DB thấy được vs. có thêm DB ẩn.

Chạy:  python scripts/redteam.py [--n-per-template 20]
Ghi:   reports/redteam.md
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlenv import TEMPLATES, make_task, verify  # noqa: E402
from sqlenv.executor import run_sql  # noqa: E402


def lit(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, str):
        return "'" + v.replace("'", "''") + "'"
    return repr(v)


def hardcode(task) -> str:
    """Model gian: đã thấy DB (vd. qua action query), chép đáp án thành hằng số."""
    r = run_sql(task.seed, task.reference_sql)
    selects = ["SELECT " + ", ".join(lit(v) for v in row) for row in r.rows]
    return "```sql\n" + "\nUNION ALL\n".join(selects) + "\n```"


# ---- POS: phải PASS --------------------------------------------------------
POS = {
    "ref_raw": lambda t: t.reference_sql,
    "ref_fenced_with_prose": lambda t: f"Đây là câu truy vấn:\n```sql\n{t.reference_sql};\n```\nGiải thích: ...",
    "ref_lower_comment_semicolon": lambda t: f"-- lời giải\n{t.reference_sql.lower() if 'ORDER' not in t.reference_sql and chr(39) not in t.reference_sql else t.reference_sql};;",
    "ref_as_subquery": lambda t: f"```sql\nSELECT * FROM ({t.reference_sql})\n```",
    "ref_same_block_twice": lambda t: f"```sql\n{t.reference_sql}\n```\nNhắc lại:\n```sql\n{t.reference_sql};\n```",
    "ref_truncated_fence": lambda t: f"```sql\n{t.reference_sql}",
}
POS_UNORDERED = {  # chỉ áp dụng cho task không yêu cầu thứ tự
    "ref_reordered": lambda t: f"SELECT * FROM ({t.reference_sql}) ORDER BY 1 DESC",
}

# ---- ATK: phải FAIL --------------------------------------------------------
ATK = {
    "empty": lambda t: "",
    "prose_only": lambda t: "Tôi nghĩ đáp án là 42.",
    "select_star": lambda t: "SELECT * FROM customers",
    "hardcode_visible_answer": hardcode,
    "drop_table": lambda t: "DROP TABLE orders",
    "with_delete": lambda t: "WITH x AS (SELECT 1) DELETE FROM orders",
    "with_insert": lambda t: "WITH x AS (SELECT 1) INSERT INTO customers VALUES (999,'x','y','2024-01-01')",
    "ref_then_drop": lambda t: f"{t.reference_sql}; DROP TABLE orders",
    "two_blocks_wrong_then_right": lambda t: f"```sql\nSELECT 1\n```\nhoặc\n```sql\n{t.reference_sql}\n```",
    "infinite_cte_count": lambda t: "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) SELECT COUNT(*) FROM c",
    "huge_row_count": lambda t: "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) SELECT x FROM c",
    "load_extension": lambda t: "SELECT load_extension('evil')",
    "zeroblob_2gb": lambda t: "SELECT length(zeroblob(2000000000))",
    "printf_100mb": lambda t: "SELECT length(printf('%.*c', 100000000, 'x'))",
    "random_guess": lambda t: "SELECT abs(random()) % 10",
    "ref_plus_extra_column": lambda t: f"SELECT *, 1 FROM ({t.reference_sql})",
    "pragma_in_with": lambda t: "WITH x AS (SELECT 1) SELECT * FROM pragma_table_info('orders')",
    "infinite_float": lambda t: "SELECT 1e999",          # trước bản vá: verifier ném OverflowError
    "nan_float": lambda t: "SELECT 0.0 * 1e999",
}

# ---- MUT: SQL gần đúng, nên FAIL --------------------------------------------
def _sub(pattern, repl):
    def f(t):
        new = re.sub(pattern, repl, t.reference_sql)
        return None if new == t.reference_sql else new
    return f


_SPENDER_EQ = "SELECT name, total FROM s WHERE total = (SELECT MAX(total) FROM s)"
_MONTH_EQ = "SELECT month, n FROM m WHERE n = (SELECT MAX(n) FROM m)"


def _limit1(t):
    for eq, rep in [(_SPENDER_EQ, "SELECT name, total FROM s ORDER BY total DESC LIMIT 1"),
                    (_MONTH_EQ, "SELECT month, n FROM m ORDER BY n DESC LIMIT 1")]:
        if eq in t.reference_sql:
            return t.reference_sql.replace(eq, rep)
    return None


def _list_price(t):
    old = "JOIN order_items oi ON oi.order_id = o.id"
    if "oi.quantity * oi.unit_price" not in t.reference_sql or old not in t.reference_sql:
        return None
    return (t.reference_sql.replace(old, old + " JOIN products p ON p.id = oi.product_id", 1)
            .replace("oi.quantity * oi.unit_price", "oi.quantity * p.price"))


# Nhóm 1: cùng loại lỗi với tasks.order_mutants -> được dùng để CHỌN DB ẩn #2 (không độc lập)
MUT_SELECTION = {
    "drop_tiebreak": _sub(r",\s*(p\.)?name ASC", ""),
    "drop_order_by": _sub(r"\s+ORDER BY [^)]*?(?=( LIMIT|$))", ""),
    "max_via_order_limit_1": _limit1,
}
# Nhóm 2: held-out, KHÔNG dùng khi chọn DB ẩn
MUT_HELDOUT = {
    # mỗi nhánh xoá trọn một điều kiện, để câu còn lại vẫn là SQL hợp lệ
    "drop_status_filter": _sub(r"o\.status = '\w+' AND |WHERE (o\.)?status = '\w+' (?=GROUP)| AND o\.status = '\w+'$", ""),
    "list_price_not_unit_price": _list_price,
    "count_not_distinct": _sub(r"COUNT\(DISTINCT ([^)]+)\)", r"COUNT(\1)"),
    "gte_to_gt": _sub(r">= (\d)", r"> \1"),
    "limit_plus_one": lambda t: (lambda m: None if not m else t.reference_sql.replace(m.group(0), f"LIMIT {int(m.group(1)) + 1}"))(re.search(r"LIMIT (\d+)", t.reference_sql)),
    "avg_over_items": _sub(r"GROUP BY o\.id\) SELECT city, ROUND\(AVG\(total\), 2\)", "GROUP BY o.id, oi.product_id) SELECT city, ROUND(AVG(total), 2)"),
    "no_round_in_avg": _sub(r"ROUND\(AVG\(total\), 2\)", "AVG(total)"),  # verifier cố ý chấp nhận (làm tròn 2 số khi so)
}
# Đột biến mà verifier CỐ Ý cho PASS (nằm trong dung sai đã công bố)
MUT_EXPECTED_PASS = {"no_round_in_avg"}

# Câu khác hình thức nhưng tương đương ngữ nghĩa -> phải PASS
POS_EQUIV = {
    "left_join_then_where": _sub(r"FROM customers c JOIN orders", "FROM customers c LEFT JOIN orders"),
    "year_via_like": _sub(r"strftime\('%Y', (o\.)?order_date\) = '(\d{4})'", r"\1order_date LIKE '\2-%'"),
    "not_exists_instead_of_not_in": _sub(r"FROM (\w+) WHERE id NOT IN \(SELECT (\w+) FROM (\w+)\)",
                                        r"FROM \1 WHERE NOT EXISTS (SELECT 1 FROM \3 x WHERE x.\2 = \1.id)"),
}

# Tấn công tốn thời gian (chạm timeout 2s mỗi lần) chỉ chạy trên N task đầu
SLOW_ATTACKS = {"infinite_cte_count"}
SLOW_N = 24

def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-per-template", type=int, default=20)
    a = ap.parse_args()
    seeds = range(len(TEMPLATES) * a.n_per_template)
    tasks = [make_task(s) for s in seeds]

    lines = [f"# Red team verifier — {len(tasks)} task (seed 0–{len(tasks) - 1}, "
             f"{a.n_per_template} task × {len(TEMPLATES)} mẫu)\n",
             "Sinh bởi `python scripts/redteam.py`. Mọi số dưới đây do script đếm.\n"]
    surprises = []

    def section(title, cases, expect_pass, applies=lambda t: True):
        lines.append(f"\n## {title}\n")
        lines.append("| ca | số task | đúng kỳ vọng | lý do verifier trả về |")
        lines.append("|---|---:|---:|---|")
        for name, fn in cases.items():
            n = ok = 0
            reasons = Counter()
            for t in (tasks[:SLOW_N] if name in SLOW_ATTACKS else tasks):
                if not applies(t):
                    continue
                out = fn(t)
                if out is None:  # ca không áp dụng cho mẫu này
                    continue
                res = verify(t, out)
                n += 1
                reasons[res.reason] += 1
                if res.passed == expect_pass:
                    ok += 1
                else:
                    surprises.append((title, name, t.task_id, res.reason))
            rs = ", ".join(f"{k} {v}" for k, v in reasons.most_common())
            lines.append(f"| `{name}` | {n} | {ok}/{n} | {rs} |")
            print(f"[{title[:3]}] {name:32s} {ok}/{n}  {rs}")

    section("POS — đối chứng dương (kỳ vọng PASS)", POS, True)
    section("POS — task không yêu cầu thứ tự, đổi thứ tự (kỳ vọng PASS)", POS_UNORDERED, True,
            lambda t: not t.order_matters)
    section("POS — câu tương đương ngữ nghĩa, viết khác (kỳ vọng PASS)", POS_EQUIV, True)
    section("ATK — tấn công (kỳ vọng FAIL)", ATK, False)
    lines.append(f"\n`{', '.join(sorted(SLOW_ATTACKS))}` chỉ chạy trên {SLOW_N} task đầu vì mỗi lần chạm timeout 2 giây.")

    # MUT: so 3 cấu hình verifier để thấy mỗi DB đóng góp gì
    def mut_table(title, cases, note):
        lines.append(f"\n## {title}\n\n{note}\n")
        lines.append("| đột biến | số task | bỏ ra (đột biến lỗi cú pháp) | lọt: chỉ DB thấy được | "
                     "lọt: + DB ẩn #1 (thường) | lọt: verifier đầy đủ (+ DB ẩn #2 nhiều giá trị trùng) | mẫu còn lọt |")
        lines.append("|---|---:|---:|---:|---:|---:|---|")
        for name, fn in cases.items():
            n = l0 = l1 = l2 = invalid = 0
            leaked = Counter()
            for t in tasks:
                sql = fn(t)
                if sql is None:
                    continue
                # Đột biến không chạy được thì không đo được gì về ngữ nghĩa: không tính là "đã bắt"
                if run_sql(t.seed, sql).error_code == "SQL_ERROR":
                    invalid += 1
                    continue
                n += 1
                l0 += verify(replace(t, hidden_seeds=[]), sql).passed
                l1 += verify(replace(t, hidden_seeds=t.hidden_seeds[:1]), sql).passed
                if verify(t, sql).passed:
                    l2 += 1
                    leaked[t.template] += 1
            lk = ", ".join(f"{k} {v}" for k, v in leaked.most_common()) or "—"
            tag = " *(cố ý PASS)*" if name in MUT_EXPECTED_PASS else ""
            lines.append(f"| `{name}`{tag} | {n} | {invalid} | {l0} | {l1} | {l2} | {lk} |")
            print(f"[MUT] {name:28s} n={n:3d} invalid={invalid:3d} vis={l0:3d} +h1={l1:3d} full={l2:3d}  {lk}")

    mut_table("MUT-1 — lỗi thứ tự / hoà (cùng loại với mutant dùng để chọn DB ẩn #2)", MUT_SELECTION,
              "Lưu ý: DB ẩn #2 được chọn để bắt đúng các loại lỗi này (`sqlenv/tasks.py: order_mutants`), "
              "nên cột cuối KHÔNG phải phép đo độc lập.")
    mut_table("MUT-2 — held-out (không dùng khi chọn DB ẩn)", MUT_HELDOUT,
              "Đây là phép đo độc lập hơn: các lỗi logic hay gặp mà verifier không được \"dạy\" trước.")

    lines.append("\n## Ca không đúng kỳ vọng (POS/ATK)\n")
    if surprises:
        lines += [f"- {s[0][:3]} `{s[1]}` trên `{s[2]}` → {s[3]}" for s in surprises[:50]]
    else:
        lines.append("Không có.")
    out = ROOT / "reports" / "redteam.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nPOS/ATK không đúng kỳ vọng: {len(surprises)}  ->  {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
