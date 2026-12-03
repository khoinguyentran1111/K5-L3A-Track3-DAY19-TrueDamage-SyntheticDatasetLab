"""Chạy một câu SQL của model trên một bản sao DB, trong "hộp cát".

Các lớp chặn (mỗi lớp ứng với một cách lừa đã thử, xem scripts/redteam.py):
  - bản sao DB mới cho mỗi lần chạy        -> sửa DB không ảnh hưởng lần chấm sau
  - authorizer chỉ cho SELECT/READ/FUNCTION -> chặn DROP/DELETE/UPDATE/ATTACH/PRAGMA
  - chặn hàm load_extension, zeroblob, randomblob, random
  - giới hạn độ dài chuỗi/blob 1 MB         -> chặn tạo chuỗi khổng lồ
  - progress handler + hạn thời gian         -> chặn query chạy mãi (CTE đệ quy)
  - lấy tối đa MAX_ROWS + 1 dòng             -> chặn trả về hàng triệu dòng
  - sqlite3.execute chỉ nhận một câu lệnh    -> chặn "SELECT ...; DROP ..."
"""
from __future__ import annotations

import math
import sqlite3
import time
from dataclasses import dataclass

from .db import open_db

MAX_ROWS = 1000
TIMEOUT_S = 2.0
MAX_LENGTH = 1_000_000

_ALLOWED_ACTIONS = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
    sqlite3.SQLITE_RECURSIVE,
}
_DENIED_FUNCTIONS = {"load_extension", "zeroblob", "randomblob", "random", "sqlite_offset"}


def _authorizer(action, arg1, arg2, dbname, source):
    if action not in _ALLOWED_ACTIONS:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() in _DENIED_FUNCTIONS:
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


@dataclass
class ExecResult:
    ok: bool
    rows: list[tuple] | None = None
    ncols: int = 0
    colnames: list[str] | None = None
    truncated: bool = False
    error_code: str | None = None   # MULTI_STATEMENT | FORBIDDEN_OP | TIMEOUT | TOO_MANY_ROWS | SQL_ERROR
    error_msg: str | None = None


def run_sql(seed: int, sql: str, max_rows: int = MAX_ROWS, timeout_s: float = TIMEOUT_S,
            truncate: bool = False) -> ExecResult:
    """truncate=False (verifier): hơn max_rows dòng -> TOO_MANY_ROWS.
    truncate=True (xem thử): trả max_rows dòng đầu, đặt truncated=True."""
    conn = open_db(seed)
    conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_LENGTH)
    conn.set_authorizer(_authorizer)
    deadline = time.monotonic() + timeout_s
    timed_out = False

    def _progress():
        nonlocal timed_out
        if time.monotonic() > deadline:
            timed_out = True
            return 1  # khác 0 -> SQLite ngắt query
        return 0

    conn.set_progress_handler(_progress, 1000)
    try:
        cur = conn.execute(sql)
        if cur.description is None:
            return ExecResult(False, error_code="FORBIDDEN_OP", error_msg="câu lệnh không trả về bảng kết quả")
        rows = cur.fetchmany(max_rows + 1)
        truncated = len(rows) > max_rows
        if truncated and not truncate:
            return ExecResult(False, error_code="TOO_MANY_ROWS", error_msg=f"trả về hơn {max_rows} dòng")
        return ExecResult(True, rows=[tuple(r) for r in rows[:max_rows]], ncols=len(cur.description),
                          colnames=[d[0] for d in cur.description], truncated=truncated)
    except sqlite3.ProgrammingError as e:
        msg = str(e)
        if "one statement" in msg:
            return ExecResult(False, error_code="MULTI_STATEMENT", error_msg=msg)
        return ExecResult(False, error_code="SQL_ERROR", error_msg=msg)
    except sqlite3.DatabaseError as e:
        msg = str(e)
        if timed_out or "interrupted" in msg:
            return ExecResult(False, error_code="TIMEOUT", error_msg=f"quá {timeout_s}s")
        if "not authorized" in msg or "prohibited" in msg:
            return ExecResult(False, error_code="FORBIDDEN_OP", error_msg=msg)
        return ExecResult(False, error_code="SQL_ERROR", error_msg=msg)
    except (sqlite3.Warning, ValueError, OverflowError, MemoryError) as e:
        # Python 3.12+: nhiều câu lệnh có thể ra sqlite3.ProgrammingError hoặc Warning
        msg = str(e)
        if "one statement" in msg:
            return ExecResult(False, error_code="MULTI_STATEMENT", error_msg=msg)
        return ExecResult(False, error_code="SQL_ERROR", error_msg=msg)
    finally:
        conn.close()


def normalize_value(v):
    """Số thực làm tròn 2 chữ số; số thực nguyên -> int. Chuỗi giữ nguyên (không ép kiểu)."""
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, float):
        if not math.isfinite(v):  # inf / -inf / nan: giữ nguyên, int(inf) sẽ ném OverflowError
            return v
        r = round(v, 2)
        return int(r) if r == int(r) else r
    return v


def normalize_rows(rows: list[tuple]) -> list[tuple]:
    return [tuple(normalize_value(v) for v in row) for row in rows]


def _sort_key(row: tuple):
    # None, số, chuỗi lẫn nhau -> sắp theo (loại, giá trị) để không lỗi so sánh
    return tuple((0, 0) if v is None else (1, v) if isinstance(v, (int, float)) else (2, str(v)) for v in row)


def as_multiset(rows: list[tuple]) -> list[tuple]:
    return sorted(rows, key=_sort_key)
