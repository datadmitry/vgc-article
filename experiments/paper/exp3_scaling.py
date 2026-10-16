# -*- coding: utf-8 -*-
"""
Эксперимент 3. Масштабируемость алгоритма ВГЦ на больших моделях.

Модели: иерархическая конструкция (HIER) из n деталей с внесёнными ошибками (n/200 искажённых баз).
Измеряются: время очистки (уровень 2), время исключения Гаусса над GF(2) по рёбрам ядра (уровень 3),
время вычисления mu_B (уровень 1), а также объём N = sum|r| и размер ядра.
Результат: results/exp3_scaling.csv
"""
import csv
import os
import random
import sys
import time

from hypercycles import Hypergraph, berge_mu, components, even_covers, peel, random_hierarchical_design

OUT = os.path.join(os.path.dirname(__file__), "results")
os.makedirs(OUT, exist_ok=True)


def defects(H: Hypergraph, k: int, rng: random.Random) -> Hypergraph:
    edges = [list(e) for e in H.edges]
    for _ in range(k):
        j = rng.randrange(len(edges))
        v = rng.randrange(H.n)
        if v not in edges[j]:
            edges[j].append(v)
    return Hypergraph(H.n, edges)


def main(sizes=(1000, 3000, 10000, 30000, 100000), reps=5, seed=11):
    rng = random.Random(seed)
    rows = []
    for n in sizes:
        for r in range(reps):
            H = defects(random_hierarchical_design(n, rng), max(1, n // 200), rng)
            t0 = time.perf_counter(); c = components(H); muB = berge_mu(H); t1 = time.perf_counter() - t0
            t0 = time.perf_counter(); pr = peel(H); t2 = time.perf_counter() - t0
            t0 = time.perf_counter(); ec = even_covers(H, pr.core_edges); t3 = time.perf_counter() - t0
            rows.append(dict(n=n, rep=r, N=H.size, mu_B=muB, core_edges=len(pr.core_edges),
                             core_vertices=len(pr.core_vertices), leftover_extra=max(0, len(pr.leftover) - (1 if pr.empty else 0)),
                             mu2=ec.mu2, t_level1_ms=t1 * 1e3, t_peel_ms=t2 * 1e3, t_gf2_ms=t3 * 1e3))
            print(f"n={n:6d} N={H.size:6d} muB={muB:5d} ядро={len(pr.core_edges):4d} баз/{len(pr.core_vertices):4d} дет. "
                  f"mu2={ec.mu2:3d} | t1={t1*1e3:7.1f} мс  t_peel={t2*1e3:7.1f} мс  t_gf2={t3*1e3:7.1f} мс", flush=True)
    fn = os.path.join(OUT, "exp3_scaling.csv")
    new = not os.path.exists(fn)
    with open(fn, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        if new:
            w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    sizes = [int(a) for a in sys.argv[1:]] or [1000, 3000, 10000, 30000, 100000]
    main(sizes)
