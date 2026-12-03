"""Environment Text-to-SQL: reset(seed) / step(action) / verify.

Bốn phần:
  reset(seed)     tạo task + DB. Cùng seed -> cùng task, cùng DB, cùng DB ẩn.
  actions         {"type": "query", "sql": ...}   chạy thử trên DB thấy được, xem 20 dòng đầu
                  {"type": "submit", "output": ...} nộp câu trả lời (văn bản thô của model)
  step(action)    trả (observation, done, info)
  verify(...)     PASS/FAIL + mã lý do (xem verifier.py)

Dùng một lượt (single-shot): task = env.reset(seed); env.verify(task, model_output).
"""
from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field

from .db import SCHEMA, TIE_BASE, sample_rows
from .executor import run_sql
from .tasks import TEMPLATES, order_mutants
from .verifier import VerifyResult, compare, extract_sql, reference_rows, verify

HIDDEN_BASE = 1_000_000
INSTRUCTION = ("Hãy viết MỘT câu truy vấn SQLite (SELECT hoặc WITH ... SELECT) trả lời câu hỏi. "
               "Chỉ trả về câu truy vấn trong một khối ```sql ... ```.")


@dataclass
class Task:
    task_id: str
    seed: int
    template: str
    difficulty: str
    question: str
    prompt: str
    reference_sql: str
    order_matters: bool
    hidden_seeds: list[int]
    hardcode_detectable: bool  # ít nhất một DB ẩn có đáp án khác DB thấy được
    order_mutants_killed: int  # số mutant thứ tự/hoà (tasks.order_mutants) mà bộ DB bắt được
    order_mutants_total: int

    def to_dict(self, with_reference: bool = True) -> dict:
        """with_reference=False: bỏ mọi thứ giúp dựng lại đáp án (SQL tham chiếu, seed DB ẩn).
        Dùng bản này khi ghi dataset."""
        d = asdict(self)
        if not with_reference:
            for k in ("reference_sql", "hidden_seeds", "order_mutants_killed", "order_mutants_total"):
                d.pop(k)
        return d


def _degenerate(rows: tuple) -> bool:
    return len(rows) == 0 or all(v is None for row in rows for v in row)


def _differs(sql: str, seed_a: int, seed_b: int, order_matters: bool) -> bool:
    na, ra = reference_rows(sql, seed_a)
    nb, rb = reference_rows(sql, seed_b)
    return compare(nb, list(rb), na, ra, order_matters) is not None


def _killed(mutant: str, ref_sql: str, seed: int, order_matters: bool) -> bool:
    """Mutant bị phát hiện trên DB seed (kết quả khác tham chiếu, hoặc lỗi)."""
    r = run_sql(seed, mutant)
    if not r.ok:
        return True
    n, rows = reference_rows(ref_sql, seed)
    return compare(r.ncols, r.rows, n, rows, order_matters) is not None


def _choose_hidden(seed: int, sql: str, order_matters: bool, n_hidden: int) -> tuple[list[int], bool, int, int]:
    """DB ẩn #1 (thường): đáp án khác DB thấy được -> bắt hardcode.
    DB ẩn #2 (nhiều giá trị trùng): bắt nhiều mutant thứ tự/hoà nhất mà #1 và DB thấy được chưa bắt.
    Trả (hidden_seeds, hardcode_detectable, số mutant bị bắt, tổng số mutant)."""
    normal = [HIDDEN_BASE + seed * 100 + j for j in range(1, 60)]
    tie = [TIE_BASE + seed * 100 + j for j in range(1, 41)]

    h1 = next((s for s in normal if _differs(sql, seed, s, order_matters)), normal[0])
    mutants = order_mutants(sql)
    alive = [m for m in mutants if not (_killed(m, sql, seed, order_matters) or _killed(m, sql, h1, order_matters))]

    def score(s: int) -> tuple[int, int]:
        return (sum(_killed(m, sql, s, order_matters) for m in alive), _differs(sql, seed, s, order_matters))

    h2 = max(tie, key=score)  # max() giữ ứng viên đầu tiên khi bằng điểm -> tất định
    hidden = [h1, h2] + [s for s in normal if s != h1][: max(0, n_hidden - 2)]
    hidden = hidden[:n_hidden]
    detectable = any(_differs(sql, seed, s, order_matters) for s in hidden)
    killed = sum(any(_killed(m, sql, s, order_matters) for s in [seed] + hidden) for m in mutants)
    return hidden, detectable, killed, len(mutants)


def build_prompt(question: str, seed: int) -> str:
    return (f"Bạn có một cơ sở dữ liệu SQLite của một cửa hàng điện tử với lược đồ:\n\n"
            f"{SCHEMA}\n\nVài dòng dữ liệu mẫu:\n{sample_rows(seed)}\n\n"
            f"Câu hỏi: {question}\n\n{INSTRUCTION}")


def make_task(seed: int, n_hidden: int = 2) -> Task:
    if seed < 0 or seed >= 10_000:
        raise ValueError("seed phải trong [0, 10000) để không trùng dải seed của DB ẩn")
    tpl = TEMPLATES[seed % len(TEMPLATES)]
    for attempt in range(20):
        spec = tpl.make(random.Random(f"task:{seed}:{attempt}"))
        if not _degenerate(reference_rows(spec.sql, seed)[1]):
            break
    hidden, detectable, killed, n_mut = _choose_hidden(seed, spec.sql, spec.order_matters, n_hidden)
    return Task(
        task_id=f"sql-{seed:05d}-{tpl.name}",
        seed=seed,
        template=tpl.name,
        difficulty=tpl.difficulty,
        question=spec.question,
        prompt=build_prompt(spec.question, seed),
        reference_sql=spec.sql,
        order_matters=spec.order_matters,
        hidden_seeds=hidden,
        hardcode_detectable=detectable,
        order_mutants_killed=killed,
        order_mutants_total=n_mut,
    )


@dataclass
class SQLEnv:
    max_steps: int = 6
    n_hidden: int = 2
    task: Task | None = None
    steps: int = 0
    done: bool = False
    trajectory: list[dict] = field(default_factory=list)

    def reset(self, seed: int) -> Task:
        self.task = make_task(seed, self.n_hidden)
        self.steps, self.done, self.trajectory = 0, False, []
        return self.task

    def step(self, action: dict) -> tuple[str, bool, dict]:
        if self.task is None or self.done:
            raise RuntimeError("gọi reset(seed) trước")
        self.steps += 1
        kind = action.get("type")
        if kind == "submit":
            res = verify(self.task, action.get("output"))
            obs, info = ("PASS" if res.passed else f"FAIL {res.reason}"), res.to_dict()
            self.done = True
        elif kind == "query":
            sql, err = extract_sql(action.get("sql"))
            if err:
                obs, info = f"ERROR {err}", {"error": err}
            else:
                r = run_sql(self.task.seed, sql, max_rows=20, truncate=True)
                if r.ok:
                    obs = "\n".join([" | ".join(r.colnames or [])] + [repr(row) for row in r.rows]
                                    + (["... (chỉ hiện 20 dòng đầu)"] if r.truncated else []))
                    info = {"rows": len(r.rows), "truncated": r.truncated}
                else:
                    obs, info = f"ERROR {r.error_code}: {r.error_msg}", {"error": r.error_code}
        else:
            obs, info = f"ERROR unknown action {kind!r}", {"error": "BAD_ACTION"}
        if not self.done and self.steps >= self.max_steps:
            self.done = True
            info = {**info, "passed": False, "reason": "STEP_LIMIT"}
        self.trajectory.append({"action": dict(action), "observation": obs, "done": self.done})
        return obs, self.done, info

    def verify(self, task: Task, output: str | None) -> VerifyResult:
        return verify(task, output)
