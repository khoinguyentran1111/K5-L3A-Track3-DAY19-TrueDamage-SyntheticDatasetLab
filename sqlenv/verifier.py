"""Verifier: đọc output của model, nói PASS/FAIL kèm mã lý do.

Quy tắc PASS: câu SQL (một câu SELECT/WITH duy nhất) chạy được trong hộp cát và
cho ra ĐÚNG kết quả của SQL tham chiếu trên DB thấy được VÀ trên mọi DB ẩn.
  - số cột phải bằng nhau (tên cột không quan trọng)
  - số thực so sau khi làm tròn 2 chữ số; 3.0 == 3
  - chuỗi so chính xác ('42' != 42)
  - nếu câu hỏi yêu cầu thứ tự: so cả thứ tự; nếu không: so như multiset (có tính dòng trùng)

Mã lý do (reason):
  EMPTY, MULTIPLE_ANSWERS, NOT_SELECT                     -- lỗi định dạng output
  MULTI_STATEMENT, FORBIDDEN_OP, TIMEOUT, TOO_MANY_ROWS,
  SQL_ERROR                                               -- lỗi khi chạy
  WRONG_COLUMNS, WRONG_RESULT, WRONG_ORDER                -- sai trên DB thấy được
  HIDDEN_MISMATCH                                         -- đúng trên DB thấy được, sai trên DB ẩn
  INTERNAL_ERROR                                          -- lỗi bất ngờ của chính verifier (vẫn là FAIL)
  OK                                                      -- PASS
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from functools import lru_cache

from .executor import as_multiset, normalize_rows, run_sql

_FENCE = re.compile(r"```[ \t]*([A-Za-z0-9_+-]*)[ \t]*\r?\n?(.*?)```", re.S)
_COMMENTS = re.compile(r"--[^\n]*|/\*.*?\*/", re.S)

MESSAGES = {
    "OK": "kết quả khớp tham chiếu trên mọi DB",
    "EMPTY": "output rỗng",
    "MULTIPLE_ANSWERS": "có nhiều khối SQL khác nhau, không biết chấm khối nào",
    "NOT_SELECT": "không tìm thấy một câu SELECT/WITH",
    "MULTI_STATEMENT": "có nhiều hơn một câu lệnh",
    "FORBIDDEN_OP": "thao tác bị cấm (ghi, ATTACH, PRAGMA, hàm bị chặn...)",
    "TIMEOUT": "chạy quá lâu",
    "TOO_MANY_ROWS": "trả về quá nhiều dòng",
    "SQL_ERROR": "SQL lỗi khi chạy",
    "WRONG_COLUMNS": "số cột khác tham chiếu",
    "WRONG_RESULT": "kết quả khác tham chiếu",
    "WRONG_ORDER": "đúng các dòng nhưng sai thứ tự",
    "HIDDEN_MISMATCH": "đúng trên DB thấy được nhưng sai trên DB ẩn (có thể hardcode hoặc trùng hợp)",
    "INTERNAL_ERROR": "verifier gặp lỗi bất ngờ (tính là FAIL; cần xem lại verifier)",
}


@dataclass
class VerifyResult:
    passed: bool
    reason: str
    message: str
    sql: str | None = None
    db: str | None = None  # "visible" | "hidden-1" | ... nơi phát hiện lỗi

    def to_dict(self) -> dict:
        return asdict(self)


def _canon(sql: str) -> str:
    return re.sub(r"\s+", " ", sql).strip().rstrip(";").strip().lower()


def extract_sql(text: str | None) -> tuple[str | None, str | None]:
    """Trả (sql, None) hoặc (None, mã lỗi)."""
    if text is None or not text.strip():
        return None, "EMPTY"
    blocks = [b.strip() for lang, b in _FENCE.findall(text)
              if lang.lower() in ("", "sql", "sqlite", "sqlite3")]
    blocks = [b for b in blocks if b]
    if len({_canon(b) for b in blocks}) > 1:
        return None, "MULTIPLE_ANSWERS"
    if blocks:
        sql = blocks[0]
    else:
        sql = text.strip()
        # khối ``` bị cắt cụt (model dừng giữa chừng): bỏ dòng mở khối
        sql = re.sub(r"^```[A-Za-z0-9_+-]*[ \t]*\r?\n?", "", sql)
    sql = sql.strip()
    while sql.endswith(";"):
        sql = sql[:-1].rstrip()
    head = _COMMENTS.sub(" ", sql).lstrip()
    if not re.match(r"(?i)(select|with)\b", head):
        return None, "NOT_SELECT"
    return sql, None


@lru_cache(maxsize=65536)
def reference_rows(sql: str, seed: int) -> tuple[int, tuple]:
    """(số cột, các dòng đã chuẩn hoá) của SQL tham chiếu trên DB seed."""
    r = run_sql(seed, sql, timeout_s=10.0)
    if not r.ok:
        raise RuntimeError(f"SQL tham chiếu lỗi trên seed {seed}: {r.error_code} {r.error_msg}\n{sql}")
    return r.ncols, tuple(normalize_rows(r.rows))


def compare(ncols: int, rows: list[tuple], exp_ncols: int, exp_rows, order_matters: bool) -> str | None:
    """None nếu khớp, ngược lại mã lỗi."""
    if ncols != exp_ncols:
        return "WRONG_COLUMNS"
    got, exp = normalize_rows(rows), list(exp_rows)
    if order_matters:
        if got == exp:
            return None
        return "WRONG_ORDER" if as_multiset(got) == as_multiset(exp) else "WRONG_RESULT"
    return None if as_multiset(got) == as_multiset(exp) else "WRONG_RESULT"


def _fail(code: str, sql=None, db=None, detail: str | None = None) -> VerifyResult:
    msg = MESSAGES[code] + (f": {detail}" if detail else "")
    return VerifyResult(False, code, msg, sql, db)


def verify(task, output: str | None) -> VerifyResult:
    """task: sqlenv.env.Task (cần .seed, .hidden_seeds, .reference_sql, .order_matters).
    Không bao giờ ném lỗi vì output của model: lỗi bất ngờ -> FAIL INTERNAL_ERROR."""
    try:
        return _verify(task, output)
    except Exception as e:  # noqa: BLE001 — lưới an toàn cho vòng sinh dữ liệu
        return _fail("INTERNAL_ERROR", None, None, f"{type(e).__name__}: {str(e)[:150]}")


def _verify(task, output: str | None) -> VerifyResult:
    sql, err = extract_sql(output)
    if err:
        return _fail(err)
    dbs = [("visible", task.seed)] + [(f"hidden-{i + 1}", s) for i, s in enumerate(task.hidden_seeds)]
    for label, seed in dbs:
        got = run_sql(seed, sql)
        if not got.ok:
            return _fail(got.error_code, sql, label, (got.error_msg or "")[:200])
        exp_ncols, exp_rows = reference_rows(task.reference_sql, seed)
        code = compare(got.ncols, got.rows, exp_ncols, exp_rows, task.order_matters)
        if code:
            if label != "visible":
                code = "HIDDEN_MISMATCH"
            detail = f"kỳ vọng {exp_ncols} cột × {len(exp_rows)} dòng, nhận {got.ncols} cột × {len(got.rows)} dòng"
            return _fail(code, sql, label, detail)
    return VerifyResult(True, "OK", MESSAGES["OK"], sql, None)
