"""CLI nhỏ.

  python -m sqlenv show 3                  # in prompt của task seed 3
  python -m sqlenv show 3 --ref            # kèm SQL tham chiếu + DB ẩn
  python -m sqlenv verify 3 "SELECT ..."   # chấm một câu SQL
  python -m sqlenv verify 3 -f out.txt     # chấm output thô của model từ file
"""
import argparse
import json
import sys

from .env import make_task
from .verifier import verify


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="sqlenv")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show")
    s.add_argument("seed", type=int)
    s.add_argument("--ref", action="store_true")
    v = sub.add_parser("verify")
    v.add_argument("seed", type=int)
    v.add_argument("sql", nargs="?")
    v.add_argument("-f", "--file")
    a = ap.parse_args()

    task = make_task(a.seed)
    if a.cmd == "show":
        print(f"# {task.task_id} ({task.difficulty})\n")
        print(task.prompt)
        if a.ref:
            print("\n--- reference_sql ---\n" + task.reference_sql)
            print(f"order_matters={task.order_matters} hidden_seeds={task.hidden_seeds} "
                  f"hardcode_detectable={task.hardcode_detectable}")
    else:
        text = open(a.file, encoding="utf-8").read() if a.file else a.sql
        print(json.dumps(verify(task, text).to_dict(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
