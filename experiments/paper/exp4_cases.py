# -*- coding: utf-8 -*-
"""
Эксперимент 4. Верификация конкретных моделей: узел крепления вала H_c (по [2]),
три варианта с внесёнными ошибками и конструкция А-Б-В-Г (нелинейная сборка, по [2]).
Результат: results/exp4_cases.csv и печать отчёта.
"""
import csv
import os

from hypercycles import (HC_BASES, Hypergraph, example_nonlinear, example_shaft_mount, even_covers, linear_sequence,
                         mask_to_list, min_even_cover, peel, verify)

OUT = os.path.join(os.path.dirname(__file__), "results")
os.makedirs(OUT, exist_ok=True)


def hc_variant(add=(), remove=()):
    E = [e for e in HC_BASES if e not in remove] + list(add)
    return Hypergraph(8, [[a - 1 for a in e] for e in E])


CASES = [
    ("V1", "H_c исходный", example_shaft_mount()),
    ("V2", "V1 + лишняя база {3, 8}", hc_variant(add=[(3, 8)])),
    ("V3", "база {4, 5, 8} заменена копией {3, 4, 8} (детали 3 и 4 базируются друг по другу)",
     hc_variant(add=[(3, 4, 8)], remove=[(4, 5, 8)])),
    ("V4", "база {4, 5, 8} утеряна, добавлена база {1, 2, 6}",
     hc_variant(add=[(1, 2, 6)], remove=[(4, 5, 8)])),
    ("V5", "в базу {2, 5} ошибочно включена деталь 4", hc_variant(add=[(2, 4, 5)], remove=[(2, 5)])),
    ("V6", "А-Б-В-Г", example_nonlinear()),
]


def main():
    rows = []
    for code, title, H in CASES:
        r = verify(H)
        pr = peel(H)
        ec = even_covers(H, pr.core_edges)
        me = min_even_cover(ec)
        core = ", ".join(H.edge_label(j) for j in pr.core_edges) or "∅"
        left = pr.leftover[1:] if pr.empty else pr.leftover
        even = ", ".join(H.edge_label(j) for j in mask_to_list(me)) if me else "—"
        # последовательность от базовой детали 2 (для вариантов H_c), иначе — от любой допустимой
        ls = linear_sequence(H, root=1) if code != "V6" else r.linear_seq
        ls = ls or r.linear_seq
        seq = " → ".join(H.names[v] for v, _ in ls) if ls else "—"
        row = dict(code=code, model=title, n=H.n, m=H.m, delta=r.balance, mu_B=r.mu_B,
                   berge_girth=r.berge_girth, core=core, parts_without_base=", ".join(H.names[v] for v in left) or "—",
                   mu2=r.mu2, min_even_cover=even, alpha_acyclic=r.alpha_acyclic,
                   balance_test=("пройден" if r.balance == 0 and r.components == 1 else "не пройден"),
                   verdict=r.verdict, linear_sequence=seq)
        rows.append(row)
        print(f"{code}: {title}\n   n={H.n} m={H.m} delta={r.balance} mu_B={r.mu_B} обхват={r.berge_girth} "
              f"alpha={r.alpha_acyclic}\n   2-ядро: {core}\n   детали без базы: {row['parts_without_base']}\n"
              f"   mu2={r.mu2}, мин. чётный гиперцикл: {even}\n   вердикт: {r.verdict}\n   послед.: {seq}\n")
    with open(os.path.join(OUT, "exp4_cases.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
