# -*- coding: utf-8 -*-
"""
Эксперимент 1. Появление гиперциклов трёх уровней в случайных k-однородных гиперграфах.

Для n вершин и m = c*n случайных k-рёбер оцениваются:
  P_B    — вероятность цикла Бержа (mu_B > 0);
  P_core — вероятность непустого 2-ядра (блокирующего гиперцикла);
  P_even — вероятность чётного покрытия (mu_2 > 0);
  доли вершин и рёбер в 2-ядре.
Теория (k-однородный случай, n -> inf):
  цикл Бержа почти наверное при c > 1/(k(k-1));
  2-ядро при c > c*_k = min_x x / (k (1-e^-x)^(k-1));
  чётное покрытие при c > c_xor, где число рёбер ядра сравнивается с числом его вершин.
Результат: results/exp1_thresholds.csv, results/exp1_theory.csv
"""
import csv
import math
import os
import random
import time

from hypercycles import berge_mu, even_covers, peel, random_uniform

OUT = os.path.join(os.path.dirname(__file__), "results")
os.makedirs(OUT, exist_ok=True)


def theory(k: int, cs):
    """Точка разветвления x(c) и доли ядра по уравнению x = k c (1 - e^-x)^(k-1)."""
    xs = [i / 2000 for i in range(1, 20001)]
    cfun = [x / (k * (1 - math.exp(-x)) ** (k - 1)) for x in xs]
    i_min = min(range(len(xs)), key=lambda i: cfun[i])
    c_core = cfun[i_min]
    rows = []
    for c in cs:
        if c < c_core:
            rows.append((c, 0.0, 0.0))
            continue
        # наибольший корень на правой ветви
        best = None
        for i in range(i_min, len(xs)):
            if cfun[i] >= c:
                best = xs[i]
                break
        x = best
        v = 1 - math.exp(-x) * (1 + x)
        e = c * (1 - math.exp(-x)) ** k
        rows.append((c, v, e))
    # порог XOR-SAT: e(c) = v(c)
    c_xor = None
    c = c_core
    while c < 2.0:
        x = next(xs[i] for i in range(i_min, len(xs)) if cfun[i] >= c)
        v = 1 - math.exp(-x) * (1 + x)
        e = c * (1 - math.exp(-x)) ** k
        if e >= v:
            c_xor = c
            break
        c += 0.0005
    return c_core, c_xor, rows


def main(n=1000, k=3, trials=60, seed=2026, tag=""):
    rng = random.Random(seed + n)
    cs = [round(0.025 * i, 3) for i in range(1, 49)]
    c_core, c_xor, th = theory(k, cs)
    print(f"Теория (k={k}): цикл Бержа c > {1/(k*(k-1)):.4f}; 2-ядро c* = {c_core:.4f}; "
          f"чётное покрытие c_xor = {c_xor:.4f}")
    with open(os.path.join(OUT, "exp1_theory.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["k", "c_berge", "c_core", "c_xor"])
        w.writerow([k, 1 / (k * (k - 1)), c_core, c_xor])
        w.writerow([])
        w.writerow(["c", "core_vertex_frac_theory", "core_edge_frac_theory_per_n"])
        w.writerows(th)
    rows = []
    t0 = time.time()
    for c in cs:
        m = int(round(c * n))
        nb = nc = ne = 0
        fv = fe = 0.0
        for _ in range(trials):
            H = random_uniform(n, m, k, rng)
            nb += berge_mu(H) > 0
            pr = peel(H)
            if not pr.empty:
                nc += 1
                fv += len(pr.core_vertices) / n
                fe += len(pr.core_edges) / n
                # rank_2 <= |X_C|, поэтому при |R_C| > |X_C| чётное покрытие гарантировано
                if len(pr.core_edges) > len(pr.core_vertices):
                    ne += 1
                else:
                    ne += even_covers(H, pr.core_edges).mu2 > 0
        rows.append([c, m, trials, nb / trials, nc / trials, ne / trials, fv / trials, fe / trials])
        print(f"c={c:4.2f}  P_B={nb/trials:5.2f}  P_core={nc/trials:5.2f}  P_even={ne/trials:5.2f}  "
              f"|X_C|/n={fv/trials:5.3f}  |R_C|/n={fe/trials:5.3f}   ({time.time()-t0:5.1f} с)")
    with open(os.path.join(OUT, f"exp1_thresholds_n{n}.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["c", "m", "trials", "P_berge", "P_core", "P_even", "core_vertex_frac", "core_edge_frac_per_n"])
        w.writerows(rows)


if __name__ == "__main__":
    import sys
    plan = ((250, 200), (1000, 100), (4000, 50))
    if len(sys.argv) > 1:          # запуск одной серии: python exp1_random_thresholds.py 1000 100
        plan = ((int(sys.argv[1]), int(sys.argv[2])),)
    for n, tr in plan:
        main(n=n, trials=tr)
