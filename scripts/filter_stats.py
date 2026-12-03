"""Lọc dataset và tính thống kê từ runs.jsonl.

Chỉ dùng thư viện chuẩn Python (>= 3.11).
Ví dụ:
  python scripts/filter_stats.py --input data/pilot_runs.jsonl --stats-only
  python scripts/filter_stats.py --input data/runs.jsonl --pilot data/pilot_runs.jsonl
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlenv import TEMPLATES  # noqa: E402

SECRET_KEYS = ("reference_sql", "hidden_seeds")


def canon_sql(sql: str | None) -> str:
    if not sql:
        return ""
    return re.sub(r"\s+", " ", sql).strip().rstrip(";").strip().lower()


def load_jsonl(path: Path) -> list[dict]:
    rows: list[dict] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def percentile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    idx = (len(sorted_vals) - 1) * q
    lo = int(idx)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = idx - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def compute_stats(rows: list[dict]) -> dict:
    api_err_rows = [r for r in rows if r.get("api_error")]
    valid_rows = [r for r in rows if not r.get("api_error")]
    kept_rows = [r for r in valid_rows if r.get("passed") is True]
    fail_rows = [r for r in valid_rows if r.get("passed") is not True]

    internal_errors = sum(1 for r in fail_rows if r.get("reason") == "INTERNAL_ERROR")
    reason_counts = Counter(r.get("reason", "UNKNOWN") for r in fail_rows)

    by_task: dict[str, list[dict]] = defaultdict(list)
    for r in valid_rows:
        by_task[r["task_id"]].append(r)

    mixed_tasks = 0
    always_pass_tasks = 0
    always_fail_tasks = 0
    for trows in by_task.values():
        n_p = sum(1 for r in trows if r.get("passed") is True)
        if n_p == 0:
            always_fail_tasks += 1
        elif n_p == len(trows):
            always_pass_tasks += 1
        else:
            mixed_tasks += 1

    # Trùng lặp SQL trong tập giữ
    unique_pairs: set[tuple[str, str]] = set()
    kept_by_task: dict[str, set[str]] = defaultdict(set)
    for r in kept_rows:
        c = canon_sql(r.get("sql"))
        unique_pairs.add((r["task_id"], c))
        kept_by_task[r["task_id"]].add(c)
    dup_kept = len(kept_rows) - len(unique_pairs)
    multi_solution_tasks = sum(1 for s in kept_by_task.values() if len(s) >= 2)

    # Theo mẫu câu hỏi
    tpl_stats: dict[str, dict] = {}
    for tpl in TEMPLATES:
        t_valid = [r for r in valid_rows if r["template"] == tpl.name]
        t_pass = sum(1 for r in t_valid if r.get("passed") is True)
        t_fail_reasons = Counter(r.get("reason") for r in t_valid if r.get("passed") is not True)
        t_by_task: dict[str, list[dict]] = defaultdict(list)
        for r in t_valid:
            t_by_task[r["task_id"]].append(r)
        t_mixed = sum(
            1
            for tr in t_by_task.values()
            if 0 < sum(1 for r in tr if r.get("passed") is True) < len(tr)
        )
        top_reason = t_fail_reasons.most_common(1)[0] if t_fail_reasons else None
        tpl_stats[tpl.name] = {
            "difficulty": tpl.difficulty,
            "n_tasks": len(t_by_task),
            "valid": len(t_valid),
            "passed": t_pass,
            "pass_rate": (t_pass / len(t_valid)) if t_valid else 0.0,
            "mixed": t_mixed,
            "top_reason": f"{top_reason[0]} ({top_reason[1]})" if top_reason else "—",
        }

    # Theo độ khó
    diff_stats: dict[str, dict] = {}
    for diff in ("easy", "medium", "hard"):
        d_valid = [r for r in valid_rows if r["difficulty"] == diff]
        d_pass = sum(1 for r in d_valid if r.get("passed") is True)
        d_by_task: dict[str, list[dict]] = defaultdict(list)
        for r in d_valid:
            d_by_task[r["task_id"]].append(r)
        d_mixed = sum(
            1
            for tr in d_by_task.values()
            if 0 < sum(1 for r in tr if r.get("passed") is True) < len(tr)
        )
        diff_stats[diff] = {
            "n_tasks": len(d_by_task),
            "valid": len(d_valid),
            "passed": d_pass,
            "pass_rate": (d_pass / len(d_valid)) if d_valid else 0.0,
            "mixed": d_mixed,
        }

    latencies = sorted(float(r["latency_s"]) for r in valid_rows if r.get("latency_s") is not None)
    models = sorted({str(r.get("model", "")) for r in rows})
    temps = sorted({r.get("temperature") for r in rows if r.get("temperature") is not None})
    max_toks = sorted({r.get("max_tokens") for r in rows if r.get("max_tokens") is not None})
    seeds = sorted({int(r["seed"]) for r in rows if "seed" in r})
    dates = sorted({str(r.get("timestamp", ""))[:10] for r in rows if r.get("timestamp")})
    k_vals = sorted({len(tr) for tr in by_task.values()})

    p = (len(kept_rows) / len(valid_rows)) if valid_rows else 0.0
    k_nom = k_vals[0] if len(k_vals) == 1 else (max(k_vals) if k_vals else 0)
    theory_mixed = (1.0 - p**k_nom - (1.0 - p) ** k_nom) if k_nom > 0 else 0.0

    return {
        "total_calls": len(rows),
        "api_errors": len(api_err_rows),
        "valid_runs": len(valid_rows),
        "kept_count": len(kept_rows),
        "fail_count": len(fail_rows),
        "internal_errors": internal_errors,
        "pass_rate": p,
        "n_tasks": len(by_task),
        "k_vals": k_vals,
        "k_nom": k_nom,
        "mixed_tasks": mixed_tasks,
        "always_pass_tasks": always_pass_tasks,
        "always_fail_tasks": always_fail_tasks,
        "theory_mixed": theory_mixed,
        "unique_kept_pairs": len(unique_pairs),
        "dup_kept": dup_kept,
        "multi_solution_tasks": multi_solution_tasks,
        "reason_counts": reason_counts,
        "tpl_stats": tpl_stats,
        "diff_stats": diff_stats,
        "lat_mean": statistics.mean(latencies) if latencies else 0.0,
        "lat_median": statistics.median(latencies) if latencies else 0.0,
        "lat_p95": percentile(latencies, 0.95),
        "models": models,
        "temps": temps,
        "max_toks": max_toks,
        "seed_min": seeds[0] if seeds else None,
        "seed_max": seeds[-1] if seeds else None,
        "dates": dates,
        "kept_rows": kept_rows,
        "fail_rows": fail_rows,
    }


def select_rejected_samples(fail_rows: list[dict], per_reason: int) -> list[dict]:
    """Chọn tối đa `per_reason` mẫu cho mỗi mã lỗi, ưu tiên đa dạng template."""
    by_reason: dict[str, list[dict]] = defaultdict(list)
    for r in fail_rows:
        by_reason[r.get("reason", "UNKNOWN")].append(r)

    selected: list[dict] = []
    for reason in sorted(by_reason.keys()):
        candidates = sorted(by_reason[reason], key=lambda x: (int(x["seed"]), int(x["sample_idx"])))
        chosen: list[dict] = []
        seen_tpls: set[str] = set()
        for c in candidates:
            if c["template"] not in seen_tpls:
                chosen.append(c)
                seen_tpls.add(c["template"])
                if len(chosen) >= per_reason:
                    break
        if len(chosen) < per_reason:
            chosen_keys = {(x["seed"], x["sample_idx"]) for x in chosen}
            for c in candidates:
                if (c["seed"], c["sample_idx"]) not in chosen_keys:
                    chosen.append(c)
                    chosen_keys.add((c["seed"], c["sample_idx"]))
                    if len(chosen) >= per_reason:
                        break
        for c in chosen:
            selected.append(
                {
                    "task_id": c["task_id"],
                    "seed": c["seed"],
                    "template": c["template"],
                    "difficulty": c["difficulty"],
                    "question": c["question"],
                    "model": c["model"],
                    "temperature": c["temperature"],
                    "sample_idx": c["sample_idx"],
                    "output": c["output"],
                    "sql": c["sql"],
                    "reason": c["reason"],
                    "message": c["message"],
                    "db": c["db"],
                }
            )
    return selected


def sanitize_kept(row: dict) -> dict:
    clean = dict(row)
    for k in SECRET_KEYS:
        clean.pop(k, None)
    return clean


def render_report(st: dict, rejected: list[dict], pilot_st: dict | None, pilot_path: str | None) -> str:
    n_tasks = st["n_tasks"]
    valid = st["valid_runs"]
    kept = st["kept_count"]
    fails = st["fail_count"]
    p_pct = st["pass_rate"] * 100.0
    mixed_pct = (st["mixed_tasks"] / n_tasks * 100.0) if n_tasks else 0.0
    theory_pct = st["theory_mixed"] * 100.0
    dup_pct = (st["dup_kept"] / kept * 100.0) if kept else 0.0
    seed_range = f"{st['seed_min']}–{st['seed_max']}" if st["seed_min"] is not None else "—"
    date_str = ", ".join(st["dates"]) if st["dates"] else "—"

    lines: list[str] = [
        f"# Thống kê Dataset — {n_tasks} task (seed {seed_range})\n",
        "Sinh tự động bởi `python scripts/filter_stats.py`.\n",
        "## Cấu hình sinh\n",
        f"- **Model:** `{', '.join(st['models'])}`",
        f"- **Temperature:** `{', '.join(map(str, st['temps']))}` | **max_tokens:** `{', '.join(map(str, st['max_toks']))}`",
        f"- **Phạm vi:** {n_tasks} task (seed {seed_range}) × {st['k_nom']} lượt/task = {st['total_calls']} lượt gọi",
        f"- **Ngày chạy (UTC):** {date_str}\n",
        "## Tổng quan\n",
        f"- Tổng lượt gọi: **{st['total_calls']}**",
        f"- Lỗi API / mạng: **{st['api_errors']}**",
        f"- Lượt hợp lệ (đã chấm): **{valid}**",
        f"- Giữ (`PASS`): **{kept}/{valid}** (**{p_pct:.2f}%**)",
        f"- Loại (`FAIL`): **{fails}/{valid}** ({(fails / valid * 100.0) if valid else 0.0:.2f}%)",
        f"- `INTERNAL_ERROR`: **{st['internal_errors']}**\n",
    ]

    if pilot_st is not None:
        p_valid = pilot_st["valid_runs"]
        p_kept = pilot_st["kept_count"]
        p_rate = pilot_st["pass_rate"] * 100.0
        p_mixed = pilot_st["mixed_tasks"]
        p_tasks = pilot_st["n_tasks"]
        p_seed = f"{pilot_st['seed_min']}–{pilot_st['seed_max']}"
        lines += [
            f"## Kết quả Pilot (`{pilot_path}`)\n",
            f"- Model: `{', '.join(pilot_st['models'])}` | {p_tasks} task (seed {p_seed}) × {pilot_st['k_nom']} lượt = {pilot_st['total_calls']} lượt (lỗi API: {pilot_st['api_errors']})",
            f"- PASS: **{p_kept}/{p_valid}** (**{p_rate:.2f}%**) | Task có cả PASS lẫn FAIL: **{p_mixed}/{p_tasks}**\n",
        ]

    lines += [
        "## Độ phân tách theo task\n",
        f"- Task có cả PASS lẫn FAIL: **{st['mixed_tasks']}/{n_tasks}** (**{mixed_pct:.1f}%**; lý thuyết `1 - p^k - (1-p)^k` với `p = {st['pass_rate']:.3f}, k = {st['k_nom']}` là **{theory_pct:.1f}%**)",
        f"- Task luôn PASS ({st['k_nom']}/{st['k_nom']}): **{st['always_pass_tasks']}/{n_tasks}**",
        f"- Task luôn FAIL (0/{st['k_nom']}): **{st['always_fail_tasks']}/{n_tasks}**\n",
        "## Trùng lặp SQL trong tập giữ (`data/kept.jsonl`)\n",
        f"- Tổng lượt PASS: **{kept}**",
        f"- Số cặp `(task_id, canonical_sql)` duy nhất: **{st['unique_kept_pairs']}**",
        f"- Số lượt trùng SQL trong cùng task: **{st['dup_kept']}** (**{dup_pct:.1f}%**)",
        f"- Số task có từ 2 câu SQL hợp lệ khác nhau trở lên: **{st['multi_solution_tasks']}/{n_tasks}**\n",
        "## Phân bố mã lý do FAIL\n",
        "| Mã lý do | Số lượt | % trong FAIL | % trong lượt hợp lệ |",
        "|---|---:|---:|---:|",
    ]
    for reason, cnt in st["reason_counts"].most_common():
        pct_f = (cnt / fails * 100.0) if fails else 0.0
        pct_v = (cnt / valid * 100.0) if valid else 0.0
        lines.append(f"| `{reason}` | {cnt} | {pct_f:.1f}% | {pct_v:.1f}% |")
    if not st["reason_counts"]:
        lines.append("| *(không có)* | 0 | 0.0% | 0.0% |")

    lines += [
        "",
        "## Pass rate theo 12 mẫu câu hỏi\n",
        "| Mẫu | Độ khó (ước lượng) | Số task | Lượt hợp lệ | PASS | Pass rate | Task có cả PASS & FAIL | Lỗi phổ biến nhất |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for tpl in TEMPLATES:
        s = st["tpl_stats"][tpl.name]
        lines.append(
            f"| `{tpl.name}` | {s['difficulty']} | {s['n_tasks']} | {s['valid']} | {s['passed']} | "
            f"{s['pass_rate'] * 100.0:.1f}% | {s['mixed']}/{s['n_tasks']} | {s['top_reason']} |"
        )

    lines += [
        "",
        "## Pass rate theo độ khó ước lượng\n",
        "| Độ khó | Số task | Lượt hợp lệ | PASS | Pass rate | Task có cả PASS & FAIL |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for diff in ("easy", "medium", "hard"):
        d = st["diff_stats"][diff]
        lines.append(
            f"| {diff} | {d['n_tasks']} | {d['valid']} | {d['passed']} | "
            f"{d['pass_rate'] * 100.0:.1f}% | {d['mixed']}/{d['n_tasks']} |"
        )

    lines += [
        "",
        "## Độ trễ (latency)\n",
        f"- Trung bình: **{st['lat_mean']:.2f} s/lượt** | Trung vị: **{st['lat_median']:.2f} s** | p95: **{st['lat_p95']:.2f} s**\n",
        "## Mẫu bị loại tiêu biểu (`data/rejected_samples.jsonl`)\n",
        "| Mã lý do | Task | Mẫu | DB phát hiện | Thông báo |",
        "|---|---|---|---|---|",
    ]
    for r in rejected:
        msg = str(r.get("message") or "").replace("|", "/").replace("\n", " ")[:110]
        db_lbl = r.get("db") or "—"
        lines.append(f"| `{r['reason']}` | `{r['task_id']}` | `{r['template']}` | `{db_lbl}` | {msg} |")
    if not rejected:
        lines.append("| *(không có)* | — | — | — | — |")

    return "\n".join(lines) + "\n"


def resolve_path(p: str) -> Path:
    path = Path(p)
    return path if path.is_absolute() else (ROOT / path)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Lọc dataset PASS và sinh báo cáo thống kê")
    ap.add_argument("--input", default="data/runs.jsonl")
    ap.add_argument("--kept", default="data/kept.jsonl")
    ap.add_argument("--rejected", default="data/rejected_samples.jsonl")
    ap.add_argument("--report", default="reports/dataset_stats.md")
    ap.add_argument("--pilot", default=None, help="Đường dẫn pilot_runs.jsonl (tuỳ chọn)")
    ap.add_argument("--samples-per-reason", type=int, default=3)
    ap.add_argument("--stats-only", action="store_true", help="Chỉ in tóm tắt ra stdout, không ghi file")
    a = ap.parse_args()

    in_path = resolve_path(a.input)
    rows = load_jsonl(in_path)
    st = compute_stats(rows)
    rejected = select_rejected_samples(st["fail_rows"], a.samples_per_reason)

    pilot_st = None
    if a.pilot:
        p_path = resolve_path(a.pilot)
        if p_path.exists():
            pilot_st = compute_stats(load_jsonl(p_path))

    report_md = render_report(st, rejected, pilot_st, a.pilot)

    if a.stats_only:
        print(report_md)
        return

    kept_path = resolve_path(a.kept)
    kept_path.parent.mkdir(parents=True, exist_ok=True)
    with kept_path.open("w", encoding="utf-8") as f:
        for r in st["kept_rows"]:
            f.write(json.dumps(sanitize_kept(r), ensure_ascii=False) + "\n")

    rej_path = resolve_path(a.rejected)
    rej_path.parent.mkdir(parents=True, exist_ok=True)
    with rej_path.open("w", encoding="utf-8") as f:
        for r in rejected:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    rep_path = resolve_path(a.report)
    rep_path.parent.mkdir(parents=True, exist_ok=True)
    rep_path.write_text(report_md, encoding="utf-8")

    print(f"Đã ghi: {kept_path} ({st['kept_count']} dòng)")
    print(f"Đã ghi: {rej_path} ({len(rejected)} mẫu)")
    print(f"Đã ghi: {rep_path}")
    print(
        f"Tổng kết: {st['kept_count']}/{st['valid_runs']} PASS ({st['pass_rate'] * 100.0:.2f}%), "
        f"mixed={st['mixed_tasks']}/{st['n_tasks']}, dup_sql={st['dup_kept']}, "
        f"api_errors={st['api_errors']}, internal_errors={st['internal_errors']}"
    )


if __name__ == "__main__":
    main()
