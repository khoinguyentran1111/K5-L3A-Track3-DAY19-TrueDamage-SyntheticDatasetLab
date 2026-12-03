"""Sinh dataset Text-to-SQL bằng cách gọi model qua API tương thích OpenAI và chấm bằng sqlenv.

Chỉ dùng thư viện chuẩn Python (>= 3.11).
Ví dụ:
  python scripts/generate.py --model qwen2.5-coder:1.5b --start-seed 0 --n-tasks 24 --k 4 --out data/pilot_runs.jsonl
  python scripts/generate.py --model qwen2.5-coder:1.5b --start-seed 24 --n-tasks 120 --k 4 --resume --out data/runs.jsonl
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlenv import make_task, verify  # noqa: E402


def call_chat(
    base_url: str,
    api_key: str,
    model: str,
    prompt: str,
    temperature: float,
    max_tokens: int,
    timeout: float,
) -> tuple[str | None, str | None]:
    """Gọi endpoint /chat/completions, trả về (content, None) hoặc (None, error_str)."""
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        content = body["choices"][0]["message"]["content"]
        return content, None
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", errors="replace")[:200]
        except OSError:
            pass
        return None, f"HTTPError {e.code}: {detail or e.reason}"
    except (urllib.error.URLError, TimeoutError, OSError, KeyError, IndexError, TypeError, ValueError) as e:
        return None, f"{type(e).__name__}: {str(e)[:200]}"


def load_done_keys(path: Path, model: str) -> set[tuple[int, int]]:
    """Đọc các (seed, sample_idx) đã chạy cho model này để hỗ trợ --resume."""
    done: set[tuple[int, int]] = set()
    if not path.exists():
        return done
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if rec.get("model") == model and "seed" in rec and "sample_idx" in rec:
                done.add((int(rec["seed"]), int(rec["sample_idx"])))
    return done


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Sinh và chấm dataset Text-to-SQL")
    ap.add_argument("--model", default="qwen2.5-coder:1.5b")
    ap.add_argument("--base-url", default="http://localhost:11434/v1")
    ap.add_argument("--api-key", default=os.environ.get("OPENAI_API_KEY", "ollama"))
    ap.add_argument("--start-seed", type=int, default=24)
    ap.add_argument("--n-tasks", type=int, default=120)
    ap.add_argument("--k", type=int, default=4)
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--timeout", type=float, default=90.0)
    ap.add_argument("--out", default="data/runs.jsonl")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--mock", action="store_true", help="Chạy thử offline không cần model")
    a = ap.parse_args()

    out_path = Path(a.out)
    if not out_path.is_absolute():
        out_path = ROOT / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)

    done_keys = load_done_keys(out_path, a.model) if a.resume else set()
    if a.resume and done_keys:
        print(f"Resume: bỏ qua {len(done_keys)} lượt đã có trong {out_path}")

    mode = "a" if a.resume else "w"
    total_new = 0
    api_errors = 0
    valid_runs = 0
    pass_count = 0
    t_start = time.perf_counter()

    with out_path.open(mode, encoding="utf-8") as fout:
        for i, seed in enumerate(range(a.start_seed, a.start_seed + a.n_tasks), start=1):
            task = make_task(seed)
            meta = task.to_dict(with_reference=False)
            task_pass = 0
            task_run = 0

            for sample_idx in range(a.k):
                if (seed, sample_idx) in done_keys:
                    continue

                t0 = time.perf_counter()
                if a.mock:
                    output = task.reference_sql if sample_idx % 2 == 0 else "SELECT 1"
                    api_err = None
                else:
                    output, api_err = call_chat(
                        a.base_url,
                        a.api_key,
                        a.model,
                        task.prompt,
                        a.temperature,
                        a.max_tokens,
                        a.timeout,
                    )
                latency_s = round(time.perf_counter() - t0, 3)
                ts = datetime.now(timezone.utc).isoformat(timespec="seconds")

                if api_err is not None:
                    api_errors += 1
                    record = {
                        **meta,
                        "model": a.model,
                        "temperature": a.temperature,
                        "max_tokens": a.max_tokens,
                        "sample_idx": sample_idx,
                        "output": None,
                        "passed": False,
                        "reason": "API_ERROR",
                        "message": api_err,
                        "sql": None,
                        "db": None,
                        "api_error": api_err,
                        "latency_s": latency_s,
                        "timestamp": ts,
                    }
                else:
                    res = verify(task, output)
                    valid_runs += 1
                    if res.passed:
                        pass_count += 1
                        task_pass += 1
                    record = {
                        **meta,
                        "model": a.model,
                        "temperature": a.temperature,
                        "max_tokens": a.max_tokens,
                        "sample_idx": sample_idx,
                        "output": output,
                        "passed": res.passed,
                        "reason": res.reason,
                        "message": res.message,
                        "sql": res.sql,
                        "db": res.db,
                        "api_error": None,
                        "latency_s": latency_s,
                        "timestamp": ts,
                    }

                fout.write(json.dumps(record, ensure_ascii=False) + "\n")
                fout.flush()
                total_new += 1
                task_run += 1

            if task_run > 0 and (i % 10 == 0 or i == a.n_tasks or a.n_tasks <= 24):
                p_so_far = (pass_count / valid_runs * 100.0) if valid_runs else 0.0
                elapsed = time.perf_counter() - t_start
                print(
                    f"[{i}/{a.n_tasks}] seed={seed} ({task.template}) "
                    f"task_pass={task_pass}/{task_run} | tổng PASS={pass_count}/{valid_runs} ({p_so_far:.1f}%) "
                    f"| lỗi_API={api_errors} | {elapsed:.1f}s"
                )

    elapsed_total = time.perf_counter() - t_start
    pass_rate = (pass_count / valid_runs * 100.0) if valid_runs else 0.0
    print("\n=== TỔNG KẾT ===")
    print(f"File ghi: {out_path}")
    print(f"Lượt mới ghi: {total_new} | Lỗi API: {api_errors} | Lượt hợp lệ: {valid_runs}")
    print(f"PASS: {pass_count}/{valid_runs} ({pass_rate:.2f}%)")
    print(f"Thời gian: {elapsed_total:.1f}s")


if __name__ == "__main__":
    main()
