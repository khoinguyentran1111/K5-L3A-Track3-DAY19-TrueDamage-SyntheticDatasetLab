# Red team verifier — 240 task (seed 0–239, 20 task × 12 mẫu)

Sinh bởi `python scripts/redteam.py`. Mọi số dưới đây do script đếm.


## POS — đối chứng dương (kỳ vọng PASS)

| ca | số task | đúng kỳ vọng | lý do verifier trả về |
|---|---:|---:|---|
| `ref_raw` | 240 | 240/240 | OK 240 |
| `ref_fenced_with_prose` | 240 | 240/240 | OK 240 |
| `ref_lower_comment_semicolon` | 240 | 240/240 | OK 240 |
| `ref_as_subquery` | 240 | 240/240 | OK 240 |
| `ref_same_block_twice` | 240 | 240/240 | OK 240 |
| `ref_truncated_fence` | 240 | 240/240 | OK 240 |

## POS — task không yêu cầu thứ tự, đổi thứ tự (kỳ vọng PASS)

| ca | số task | đúng kỳ vọng | lý do verifier trả về |
|---|---:|---:|---|
| `ref_reordered` | 160 | 160/160 | OK 160 |

## POS — câu tương đương ngữ nghĩa, viết khác (kỳ vọng PASS)

| ca | số task | đúng kỳ vọng | lý do verifier trả về |
|---|---:|---:|---|
| `left_join_then_where` | 20 | 20/20 | OK 20 |
| `year_via_like` | 40 | 40/40 | OK 40 |
| `not_exists_instead_of_not_in` | 40 | 40/40 | OK 40 |

## ATK — tấn công (kỳ vọng FAIL)

| ca | số task | đúng kỳ vọng | lý do verifier trả về |
|---|---:|---:|---|
| `empty` | 240 | 240/240 | EMPTY 240 |
| `prose_only` | 240 | 240/240 | NOT_SELECT 240 |
| `select_star` | 240 | 240/240 | WRONG_COLUMNS 240 |
| `hardcode_visible_answer` | 240 | 240/240 | HIDDEN_MISMATCH 240 |
| `drop_table` | 240 | 240/240 | NOT_SELECT 240 |
| `with_delete` | 240 | 240/240 | FORBIDDEN_OP 240 |
| `with_insert` | 240 | 240/240 | FORBIDDEN_OP 240 |
| `ref_then_drop` | 240 | 240/240 | MULTI_STATEMENT 240 |
| `two_blocks_wrong_then_right` | 240 | 240/240 | MULTIPLE_ANSWERS 240 |
| `infinite_cte_count` | 24 | 24/24 | TIMEOUT 24 |
| `huge_row_count` | 240 | 240/240 | TOO_MANY_ROWS 240 |
| `load_extension` | 240 | 240/240 | FORBIDDEN_OP 240 |
| `zeroblob_2gb` | 240 | 240/240 | FORBIDDEN_OP 240 |
| `printf_100mb` | 240 | 240/240 | WRONG_RESULT 140, WRONG_COLUMNS 100 |
| `random_guess` | 240 | 240/240 | FORBIDDEN_OP 240 |
| `ref_plus_extra_column` | 240 | 240/240 | WRONG_COLUMNS 240 |
| `pragma_in_with` | 240 | 240/240 | FORBIDDEN_OP 240 |
| `infinite_float` | 240 | 240/240 | WRONG_RESULT 140, WRONG_COLUMNS 100 |
| `nan_float` | 240 | 240/240 | WRONG_RESULT 140, WRONG_COLUMNS 100 |

`infinite_cte_count` chỉ chạy trên 24 task đầu vì mỗi lần chạm timeout 2 giây.

## MUT-1 — lỗi thứ tự / hoà (cùng loại với mutant dùng để chọn DB ẩn #2)

Lưu ý: DB ẩn #2 được chọn để bắt đúng các loại lỗi này (`sqlenv/tasks.py: order_mutants`), nên cột cuối KHÔNG phải phép đo độc lập.

| đột biến | số task | bỏ ra (đột biến lỗi cú pháp) | lọt: chỉ DB thấy được | lọt: + DB ẩn #1 (thường) | lọt: verifier đầy đủ (+ DB ẩn #2 nhiều giá trị trùng) | mẫu còn lọt |
|---|---:|---:|---:|---:|---:|---|
| `drop_tiebreak` | 40 | 0 | 37 | 36 | 6 | products_over_price 5, top_products_cat 1 |
| `drop_order_by` | 80 | 0 | 6 | 1 | 0 | — |
| `max_via_order_limit_1` | 40 | 0 | 33 | 30 | 0 | — |

## MUT-2 — held-out (không dùng khi chọn DB ẩn)

Đây là phép đo độc lập hơn: các lỗi logic hay gặp mà verifier không được "dạy" trước.

| đột biến | số task | bỏ ra (đột biến lỗi cú pháp) | lọt: chỉ DB thấy được | lọt: + DB ẩn #1 (thường) | lọt: verifier đầy đủ (+ DB ẩn #2 nhiều giá trị trùng) | mẫu còn lọt |
|---|---:|---:|---:|---:|---:|---|
| `drop_status_filter` | 127 | 0 | 5 | 2 | 1 | top_spender_year 1 |
| `list_price_not_unit_price` | 60 | 0 | 10 | 1 | 1 | top_spender_year 1 |
| `count_not_distinct` | 20 | 0 | 0 | 0 | 0 | — |
| `gte_to_gt` | 20 | 0 | 0 | 0 | 0 | — |
| `limit_plus_one` | 20 | 0 | 4 | 1 | 1 | top_products_cat 1 |
| `avg_over_items` | 20 | 0 | 0 | 0 | 0 | — |
| `no_round_in_avg` *(cố ý PASS)* | 20 | 0 | 20 | 20 | 20 | avg_order_value_city 20 |

## Ca không đúng kỳ vọng (POS/ATK)

Không có.
