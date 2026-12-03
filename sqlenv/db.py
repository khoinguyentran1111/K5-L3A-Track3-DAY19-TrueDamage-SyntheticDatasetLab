"""Sinh một DB SQLite nhỏ (cửa hàng điện tử) từ một seed.

Cùng seed -> cùng DB (từng byte). Catalog tên sản phẩm cố định giữa các seed,
còn giá, khách hàng, đơn hàng thay đổi theo seed. Nhờ vậy cùng một câu hỏi
có thể chấm trên nhiều DB khác nhau (DB thấy được + DB ẩn).
"""
from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from functools import lru_cache

SCHEMA = """CREATE TABLE customers (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  city TEXT NOT NULL,
  joined_date TEXT NOT NULL            -- 'YYYY-MM-DD'
);
CREATE TABLE products (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  price INTEGER NOT NULL               -- giá niêm yết, VND
);
CREATE TABLE orders (
  id INTEGER PRIMARY KEY,
  customer_id INTEGER NOT NULL REFERENCES customers(id),
  order_date TEXT NOT NULL,            -- 'YYYY-MM-DD'
  status TEXT NOT NULL                 -- 'delivered' | 'cancelled' | 'pending'
);
CREATE TABLE order_items (
  order_id INTEGER NOT NULL REFERENCES orders(id),
  product_id INTEGER NOT NULL REFERENCES products(id),
  quantity INTEGER NOT NULL,
  unit_price INTEGER NOT NULL,         -- giá thực bán (có thể đã giảm), VND
  PRIMARY KEY (order_id, product_id)
);"""

CITIES = ["Hà Nội", "TP.HCM", "Đà Nẵng", "Hải Phòng", "Cần Thơ", "Huế"]
CITY_WEIGHTS = [0.28, 0.30, 0.14, 0.11, 0.09, 0.08]

LAST = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Vũ", "Đặng", "Bùi", "Đỗ", "Ngô"]
MIDDLE = ["Văn", "Thị", "Minh", "Thu", "Đức", "Ngọc", "Quang", "Thanh"]
FIRST = ["An", "Bình", "Chi", "Dũng", "Giang", "Hà", "Hải", "Hoa", "Khánh", "Lan",
         "Long", "Mai", "Nam", "Phong", "Quân", "Sơn", "Thảo", "Trang", "Tú", "Vy"]

# (tên, danh mục, giá gốc) — tên giả định, không phải sản phẩm thật
CATALOG = [
    ("Điện thoại Lotus 8", "Điện thoại", 8_990_000),
    ("Điện thoại Lotus 8 Pro", "Điện thoại", 12_490_000),
    ("Điện thoại Sen Mini", "Điện thoại", 4_290_000),
    ("Điện thoại Sen Max", "Điện thoại", 6_990_000),
    ("Điện thoại Hạc S", "Điện thoại", 15_990_000),
    ("Laptop Mây 14", "Laptop", 17_990_000),
    ("Laptop Mây 16", "Laptop", 21_490_000),
    ("Laptop Gió Air", "Laptop", 13_990_000),
    ("Laptop Gió Pro", "Laptop", 27_990_000),
    ("Tai nghe không dây", "Phụ kiện", 890_000),
    ("Sạc nhanh 65W", "Phụ kiện", 450_000),
    ("Cáp USB-C 2m", "Phụ kiện", 120_000),
    ("Ốp lưng silicon", "Phụ kiện", 90_000),
    ("Chuột không dây", "Phụ kiện", 250_000),
    ("Bàn phím cơ", "Phụ kiện", 1_290_000),
    ("Sách Lập trình Python", "Sách", 189_000),
    ("Sách Cơ sở dữ liệu", "Sách", 159_000),
    ("Sách Học máy cơ bản", "Sách", 229_000),
    ("Sách Thống kê ứng dụng", "Sách", 139_000),
    ("Nồi chiên không dầu", "Gia dụng", 1_890_000),
    ("Máy lọc không khí", "Gia dụng", 3_490_000),
    ("Ấm siêu tốc", "Gia dụng", 390_000),
    ("Quạt đứng", "Gia dụng", 690_000),
    ("Bình giữ nhiệt", "Gia dụng", 250_000),
]
CATEGORIES = sorted({c for _, c, _ in CATALOG})
STATUSES = ["delivered", "cancelled", "pending"]
STATUS_WEIGHTS = [0.70, 0.15, 0.15]

ORDER_START = date(2024, 1, 1)
ORDER_END = date(2025, 6, 30)


def _rand_date(rng: random.Random, start: date, end: date) -> str:
    return (start + timedelta(days=rng.randint(0, (end - start).days))).isoformat()


def _round_k(x: float) -> int:
    """Làm tròn tới nghìn đồng."""
    return int(round(x / 1000)) * 1000


def _round_sig(x: float) -> int:
    """Làm tròn còn 1 chữ số có nghĩa (8_990_000 -> 9_000_000): tạo nhiều giá bằng nhau."""
    step = 10 ** (len(str(int(x))) - 1)
    return int(round(x / step)) * step


# Seed >= TIE_BASE sinh DB "nhiều giá trị trùng": giá làm tròn thô, số lượng ít biến thiên.
# Chỉ dùng làm DB ẩn, để bắt câu SQL quên tie-break / dùng LIMIT 1 thay cho "trả về tất cả".
TIE_BASE = 5_000_000


def is_tie_heavy(seed: int) -> bool:
    return seed >= TIE_BASE


def _populate(conn: sqlite3.Connection, seed: int) -> None:
    rng = random.Random(f"db:{seed}")
    ties = is_tie_heavy(seed)
    conn.executescript(SCHEMA)

    # products: catalog cố định, giá dao động ±15% theo seed
    products = []
    for pid, (name, cat, base) in enumerate(CATALOG, start=1):
        price = (_round_sig if ties else _round_k)(base * rng.uniform(0.85, 1.15))
        products.append((pid, name, cat, price))
    conn.executemany("INSERT INTO products VALUES (?,?,?,?)", products)

    # customers: tên duy nhất
    n_cust = rng.randint(30, 45)
    names: set[str] = set()
    customers = []
    while len(customers) < n_cust:
        nm = f"{rng.choice(LAST)} {rng.choice(MIDDLE)} {rng.choice(FIRST)}"
        if nm in names:
            continue
        names.add(nm)
        city = rng.choices(CITIES, CITY_WEIGHTS)[0]
        joined = _rand_date(rng, date(2023, 1, 1), date(2024, 12, 31))
        customers.append((len(customers) + 1, nm, city, joined))
    conn.executemany("INSERT INTO customers VALUES (?,?,?,?)", customers)

    # chỉ ~80% khách từng mua, ~20/24 sản phẩm từng được bán
    buyers = rng.sample([c[0] for c in customers], k=int(0.8 * n_cust))
    sold = rng.sample(products, k=20)

    n_orders = rng.randint(90, 140)
    orders, items = [], []
    for oid in range(1, n_orders + 1):
        status = rng.choices(STATUSES, STATUS_WEIGHTS)[0]
        orders.append((oid, rng.choice(buyers), _rand_date(rng, ORDER_START, ORDER_END), status))
        k = rng.choice([1, 1, 2, 2, 3, 4])
        for pid, _, _, price in rng.sample(sold, k=k):
            qty = rng.choice([1, 1, 2] if ties else [1, 1, 1, 2, 2, 3, 5])
            disc = rng.choices([1.0, 0.9, 0.8], [0.75, 0.15, 0.10])[0]
            items.append((oid, pid, qty, _round_k(price * disc)))
    if ties:
        # "Khách song sinh": chép toàn bộ lịch sử mua của 3 khách chi nhiều nhất sang 3 khách mới
        # -> mọi tổng/đếm theo khách đều có hoà ở top (bắt lỗi LIMIT 1 thay cho "trả về tất cả").
        spend: dict[int, int] = {}
        for oid, cid, _, st in orders:
            if st == "delivered":
                spend[cid] = spend.get(cid, 0) + sum(q * p for o, _, q, p in items if o == oid)
        top = sorted(spend, key=lambda c: (-spend[c], c))[:3]
        by_id = {c[0]: c for c in customers}
        for cid in top:
            while True:
                nm = f"{rng.choice(LAST)} {rng.choice(MIDDLE)} {rng.choice(FIRST)}"
                if nm not in names:
                    break
            names.add(nm)
            twin = len(customers) + 1
            customers.append((twin, nm, by_id[cid][2], by_id[cid][3]))
            for oid, ocid, od, st in [o for o in orders if o[1] == cid]:
                new_oid = len(orders) + 1
                orders.append((new_oid, twin, od, st))
                items += [(new_oid, pid, q, p) for o, pid, q, p in items if o == oid]
        conn.executemany("INSERT INTO customers VALUES (?,?,?,?)", customers[n_cust:])
    conn.executemany("INSERT INTO orders VALUES (?,?,?,?)", orders)
    conn.executemany("INSERT INTO order_items VALUES (?,?,?,?)", items)
    conn.commit()


@lru_cache(maxsize=4096)
def db_bytes(seed: int) -> bytes:
    """DB của seed, dạng bytes (đã serialize). Có cache."""
    conn = sqlite3.connect(":memory:")
    try:
        _populate(conn, seed)
        return conn.serialize()
    finally:
        conn.close()


def open_db(seed: int) -> sqlite3.Connection:
    """Mở một bản sao MỚI của DB seed. Sửa bản sao không ảnh hưởng lần chấm khác."""
    conn = sqlite3.connect(":memory:")
    conn.deserialize(db_bytes(seed))
    return conn


def sample_rows(seed: int, per_table: int = 3) -> str:
    """Vài dòng mẫu của mỗi bảng, để đưa vào prompt."""
    conn = open_db(seed)
    try:
        out = []
        for table in ["customers", "products", "orders", "order_items"]:
            cur = conn.execute(f"SELECT * FROM {table} LIMIT {per_table}")
            cols = [d[0] for d in cur.description]
            out.append(f"{table}({', '.join(cols)}):")
            for row in cur.fetchall():
                out.append("  " + repr(row))
        return "\n".join(out)
    finally:
        conn.close()
