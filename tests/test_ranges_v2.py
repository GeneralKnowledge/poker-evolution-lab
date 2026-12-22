"""Weighted-range v2: tables smooth to valid distributions; ranges are proper, floored, and use only public input."""
import math

from poker.reads.ranges_v2 import Tables, add_count, context, draw_kind, new_counts


def test_smoothed_table_is_a_distribution_and_backs_off():
    c = new_counts()
    ctx = context(0, 20, 0, 0.5, 50, 30)
    for _ in range(50):
        add_count(c, ctx, 9, 0, -1, "r")
    t = Tables(dict(c))
    p = t.prob(ctx, 9, 0, 2)  # unseen style band: backs off to the pooled cell
    assert math.isclose(sum(p.values()), 1.0) and p["r"] > 0.8
    q = t.prob(context(0, 0, 0, 0.5, 50, 30), 3, 0, -1)  # checking is free: no fold
    assert set(q) == {"c", "r"} and math.isclose(sum(q.values()), 1.0)


def test_draw_kinds():
    assert draw_kind(("Ah", "Kh"), ("2h", "7h", "9c")) == 2
    assert draw_kind(("9s", "8d"), ("7c", "6h", "2d")) == 1
    assert draw_kind(("9h", "8h"), ("7h", "6h", "2d")) == 3
    assert draw_kind(("9h", "8h"), ("7h", "6h", "2d", "Kc", "3s")) == 0  # river: no draws
