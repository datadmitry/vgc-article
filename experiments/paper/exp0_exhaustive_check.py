# -*- coding: utf-8 -*-
"""
Эксперимент 0. Исчерпывающая проверка теоретических утверждений на ВСЕХ связных гиперграфах
с n <= 6 вершинами, |R| = n - 1 рёбрами мощности 2..4 (с точностью до перебора наборов рёбер).
Проверяются:
  (У2)  H линейно стягиваем  <=>  2-ядро пусто;
  (Л)   лемма об очистке: удаление вершины степени 1 вместе с её ребром сохраняет стягиваемость;
  (Т)   H стягиваем  <=>  нет деталей без баз (l = 0) и 2-ядро стягиваемо.
Результат: results/exp0_exhaustive.txt
"""
import itertools, os
from hypercycles import Hypergraph, components, contractible, peel

OUT = os.path.join(os.path.dirname(__file__), "results")


def core_hg(H, pr):
    idx = {v: i for i, v in enumerate(pr.core_vertices)}
    return Hypergraph(len(idx), [[idx[v] for v in H.edges[j]] for j in pr.core_edges])


def main(nmax=6):
    lines = []
    for n in range(3, nmax + 1):
        cand = [c for s in (2, 3, 4) for c in itertools.combinations(range(n), s)]
        total = ok2 = okL = okT = 0
        for E in itertools.combinations_with_replacement(cand, n - 1):
            H = Hypergraph(n, E)
            if components(H) != 1:
                continue
            total += 1
            pr = peel(H)
            lin = contractible(H, linear=True) is not None
            full = contractible(H) is not None
            ok2 += (pr.empty == lin)
            # лемма: для каждой вершины степени 1
            good = True
            for v in range(n):
                if H.degree(v) == 1 and full:
                    j = H.inc[v][0]
                    keep = [u for u in range(n) if u != v]
                    idx = {u: i for i, u in enumerate(keep)}
                    H2 = Hypergraph(n - 1, [[idx[u] for u in e] for k, e in enumerate(H.edges) if k != j])
                    if contractible(H2) is None:
                        good = False
            okL += good
            if pr.empty:
                t = len(pr.leftover) == 1
            else:
                C = core_hg(H, pr)
                t = len(pr.leftover) == 0 and C.n == C.m + 1 and contractible(C) is not None
            okT += (t == full)
        s = f"n={n}: связных гиперграфов с |R|=n-1: {total}; У2 верно: {ok2}; лемма верна: {okL}; теорема верна: {okT}"
        print(s, flush=True)
        lines.append(s)
    with open(os.path.join(OUT, "exp0_exhaustive.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
