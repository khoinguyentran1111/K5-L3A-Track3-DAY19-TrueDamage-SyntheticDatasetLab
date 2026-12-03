"""12 mẫu câu hỏi (template). Mỗi mẫu sinh: câu hỏi tiếng Việt + SQL tham chiếu.

Tham số chỉ lấy từ những thứ cố định giữa các DB (thành phố, danh mục, năm/tháng,
ngưỡng giá), không lấy từ dữ liệu của một DB cụ thể. Nhờ vậy câu hỏi có nghĩa
trên cả DB thấy được lẫn DB ẩn.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass
from typing import Callable

from .db import CATALOG, CATEGORIES, CITIES


def q(s: str) -> str:
    """Chuỗi SQL literal an toàn."""
    return "'" + s.replace("'", "''") + "'"


@dataclass
class Spec:
    question: str
    sql: str
    order_matters: bool


@dataclass
class Template:
    name: str
    difficulty: str  # easy | medium | hard (ước lượng của người viết; Phần 2 đo thật)
    make: Callable[[random.Random], Spec]


def _month(rng: random.Random) -> tuple[int, int]:
    y = rng.choice([2024, 2024, 2025])
    m = rng.randint(1, 12 if y == 2024 else 6)
    return y, m


def t_count_city(rng):
    city = rng.choice(CITIES)
    return Spec(f"Có bao nhiêu khách hàng ở thành phố {city}?",
                f"SELECT COUNT(*) FROM customers WHERE city = {q(city)}", False)


def t_products_over_price(rng):
    cat = rng.choice(CATEGORIES)
    bases = sorted(b for _, c, b in CATALOG if c == cat)
    thr = int(round(bases[len(bases) // 2] * rng.uniform(0.9, 1.05), -4))
    return Spec(
        f"Liệt kê tên các sản phẩm thuộc danh mục '{cat}' có giá niêm yết lớn hơn {thr} đồng, "
        f"sắp xếp theo giá giảm dần (bằng giá thì theo tên tăng dần).",
        f"SELECT name FROM products WHERE category = {q(cat)} AND price > {thr} "
        f"ORDER BY price DESC, name ASC", True)


def t_revenue_month(rng):
    y, m = _month(rng)
    return Spec(
        f"Tổng doanh thu tháng {m:02d}/{y} từ các đơn hàng đã giao (status = 'delivered') là bao nhiêu? "
        f"Doanh thu tính bằng tổng số lượng × đơn giá thực bán (order_items.unit_price).",
        "SELECT SUM(oi.quantity * oi.unit_price) FROM orders o "
        "JOIN order_items oi ON oi.order_id = o.id "
        f"WHERE o.status = 'delivered' AND strftime('%Y-%m', o.order_date) = '{y}-{m:02d}'", False)


def t_customers_no_orders(rng):
    return Spec("Liệt kê tên những khách hàng chưa từng đặt đơn hàng nào, sắp xếp theo tên tăng dần.",
                "SELECT name FROM customers WHERE id NOT IN (SELECT customer_id FROM orders) ORDER BY name",
                True)


def t_delivered_per_city(rng):
    st = rng.choice(["delivered", "cancelled"])
    vi = {"delivered": "đã giao", "cancelled": "bị hủy"}[st]
    return Spec(
        f"Với mỗi thành phố, có bao nhiêu đơn hàng {vi} (status = '{st}') của khách hàng ở thành phố đó? "
        f"Trả về hai cột: thành phố, số đơn. Chỉ liệt kê thành phố có ít nhất một đơn như vậy.",
        "SELECT c.city, COUNT(*) FROM orders o JOIN customers c ON c.id = o.customer_id "
        f"WHERE o.status = {q(st)} GROUP BY c.city", False)


def t_top_products_cat(rng):
    cat = rng.choice(["Điện thoại", "Laptop", "Phụ kiện", "Gia dụng", "Sách"])
    n = rng.choice([2, 3])
    return Spec(
        f"Top {n} sản phẩm thuộc danh mục '{cat}' bán được nhiều nhất (tính theo tổng số lượng, "
        f"chỉ tính đơn có status = 'delivered'). Trả về hai cột: tên sản phẩm, tổng số lượng; "
        f"sắp xếp theo tổng số lượng giảm dần, bằng nhau thì theo tên tăng dần.",
        "SELECT p.name, SUM(oi.quantity) AS qty FROM order_items oi "
        "JOIN orders o ON o.id = oi.order_id JOIN products p ON p.id = oi.product_id "
        f"WHERE o.status = 'delivered' AND p.category = {q(cat)} "
        f"GROUP BY p.id ORDER BY qty DESC, p.name ASC LIMIT {n}", True)


def t_top_spender_year(rng):
    y = rng.choice([2024, 2025])
    return Spec(
        f"Khách hàng nào có tổng chi tiêu cao nhất trong năm {y}, chỉ tính đơn status = 'delivered' "
        f"(chi tiêu = tổng số lượng × unit_price)? Trả về hai cột: tên, tổng chi tiêu. "
        f"Nếu nhiều người bằng nhau thì trả về tất cả.",
        "WITH s AS (SELECT c.id, c.name, SUM(oi.quantity * oi.unit_price) AS total FROM customers c "
        "JOIN orders o ON o.customer_id = c.id JOIN order_items oi ON oi.order_id = o.id "
        f"WHERE o.status = 'delivered' AND strftime('%Y', o.order_date) = '{y}' GROUP BY c.id) "
        "SELECT name, total FROM s WHERE total = (SELECT MAX(total) FROM s)", False)


def t_products_never_sold(rng):
    return Spec("Những sản phẩm nào chưa từng xuất hiện trong bất kỳ đơn hàng nào (kể cả đơn bị hủy)? "
                "Trả về tên sản phẩm, sắp xếp theo tên tăng dần.",
                "SELECT name FROM products WHERE id NOT IN (SELECT product_id FROM order_items) ORDER BY name",
                True)


def t_avg_order_value_city(rng):
    return Spec(
        "Giá trị trung bình của một đơn hàng đã giao (status = 'delivered') theo từng thành phố của khách "
        "là bao nhiêu? Giá trị một đơn = tổng số lượng × unit_price của các dòng trong đơn. "
        "Trả về hai cột: thành phố, giá trị trung bình làm tròn 2 chữ số thập phân.",
        "WITH t AS (SELECT o.id, c.city, SUM(oi.quantity * oi.unit_price) AS total FROM orders o "
        "JOIN customers c ON c.id = o.customer_id JOIN order_items oi ON oi.order_id = o.id "
        "WHERE o.status = 'delivered' GROUP BY o.id) "
        "SELECT city, ROUND(AVG(total), 2) FROM t GROUP BY city", False)


def t_cancel_count(rng):
    k = rng.choice([1, 2])
    return Spec(f"Có bao nhiêu khách hàng có ít nhất {k} đơn hàng bị hủy (status = 'cancelled')?",
                "SELECT COUNT(*) FROM (SELECT customer_id FROM orders WHERE status = 'cancelled' "
                f"GROUP BY customer_id HAVING COUNT(*) >= {k})", False)


def t_busiest_month(rng):
    y = rng.choice([2024, 2025])
    return Spec(
        f"Tháng nào trong năm {y} có nhiều đơn hàng nhất (tính mọi trạng thái)? Trả về hai cột: "
        f"tháng dạng 'YYYY-MM', số đơn. Nếu nhiều tháng bằng nhau thì trả về tất cả.",
        "WITH m AS (SELECT strftime('%Y-%m', order_date) AS month, COUNT(*) AS n FROM orders "
        f"WHERE strftime('%Y', order_date) = '{y}' GROUP BY month) "
        "SELECT month, n FROM m WHERE n = (SELECT MAX(n) FROM m)", False)


def t_discounted_orders(rng):
    st = rng.choice([None, "delivered"])
    cond = "" if st is None else f" AND o.status = {q(st)}"
    extra = "" if st is None else " (chỉ tính đơn status = 'delivered')"
    return Spec(
        f"Có bao nhiêu đơn hàng{extra} có ít nhất một dòng được bán thấp hơn giá niêm yết "
        f"(order_items.unit_price < products.price)?",
        "SELECT COUNT(DISTINCT oi.order_id) FROM order_items oi "
        "JOIN products p ON p.id = oi.product_id JOIN orders o ON o.id = oi.order_id "
        f"WHERE oi.unit_price < p.price{cond}", False)


def order_mutants(sql: str) -> list[str]:
    """Các phiên bản SAI hay gặp liên quan đến thứ tự / hoà. Dùng để CHỌN DB ẩn
    (DB ẩn tốt = phân biệt được SQL tham chiếu với các mutant này).
    Red team đo riêng nhóm mutant này và nhóm held-out không dùng để chọn."""
    out = []
    m = re.sub(r",\s*(p\.)?name ASC", "", sql)                       # quên tie-break
    if m != sql:
        out.append(m)
    m = re.sub(r"\s+ORDER BY [^)]*?(?=( LIMIT|$))", "", sql)         # quên ORDER BY
    if m != sql and " LIMIT " not in m:
        out.append(m)
    m = re.sub(r"SELECT (\w+), (\w+) FROM (\w+) WHERE \2 = \(SELECT MAX\(\2\) FROM \3\)",
               r"SELECT \1, \2 FROM \3 ORDER BY \2 DESC LIMIT 1", sql)  # LIMIT 1 thay vì "trả về tất cả"
    if m != sql:
        out.append(m)
    return out


TEMPLATES: list[Template] = [
    Template("count_city", "easy", t_count_city),
    Template("products_over_price", "easy", t_products_over_price),
    Template("revenue_month", "medium", t_revenue_month),
    Template("customers_no_orders", "medium", t_customers_no_orders),
    Template("orders_per_city", "medium", t_delivered_per_city),
    Template("top_products_cat", "hard", t_top_products_cat),
    Template("top_spender_year", "hard", t_top_spender_year),
    Template("products_never_sold", "medium", t_products_never_sold),
    Template("avg_order_value_city", "hard", t_avg_order_value_city),
    Template("cancel_count", "medium", t_cancel_count),
    Template("busiest_month", "hard", t_busiest_month),
    Template("discounted_orders", "medium", t_discounted_orders),
]
