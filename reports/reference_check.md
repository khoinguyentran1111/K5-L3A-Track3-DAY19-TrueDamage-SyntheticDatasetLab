# Kiểm tra lời giải tham chiếu — 600 task (seed 0–599)

Sinh bởi `python scripts/check_reference.py`.

| mẫu | độ khó (ước lượng) | số task | SQL tham chiếu PASS | đáp án suy biến | TB số dòng đáp án | bắt được hardcode | mutant thứ tự/hoà bị bắt |
|---|---|---:|---:|---:|---:|---:|---:|
| `count_city` | easy | 50 | 50/50 | 0 | 1.0 | 50/50 | — |
| `products_over_price` | easy | 50 | 50/50 | 0 | 2.3 | 50/50 | 83/100 |
| `revenue_month` | medium | 50 | 50/50 | 0 | 1.0 | 50/50 | — |
| `customers_no_orders` | medium | 50 | 50/50 | 0 | 8.7 | 50/50 | 50/50 |
| `orders_per_city` | medium | 50 | 50/50 | 0 | 5.4 | 50/50 | — |
| `top_products_cat` | hard | 50 | 50/50 | 0 | 2.5 | 50/50 | 49/50 |
| `top_spender_year` | hard | 50 | 50/50 | 0 | 1.0 | 50/50 | 50/50 |
| `products_never_sold` | medium | 50 | 50/50 | 0 | 4.0 | 50/50 | 50/50 |
| `avg_order_value_city` | hard | 50 | 50/50 | 0 | 5.8 | 50/50 | — |
| `cancel_count` | medium | 50 | 50/50 | 0 | 1.0 | 50/50 | — |
| `busiest_month` | hard | 50 | 50/50 | 0 | 1.3 | 50/50 | 50/50 |
| `discounted_orders` | medium | 50 | 50/50 | 0 | 1.0 | 50/50 | — |
| **tổng** | | 600 | 600/600 | 0 | 2.9 | 600/600 | 332/350 |

- Tất định (dựng lại 20 task đầu, so mọi trường): **có**; DB seed 0 dựng lại cho cùng bytes: **có**
- Thời gian dựng 600 task (kể cả chọn DB ẩn): 120.3 s
- SQL tham chiếu FAIL: 0
