# -*- coding: utf-8 -*-
"""
Эксперимент 6. Точность локализации скрытых ошибок (баланс |X| = |R| + 1 сохранён).
Исходные корректные конструкции LIN и HIER (n = 12, 16) искажаются ошибкой одного из типов:
  extra — в базу включена посторонняя деталь;
  move  — одна база удалена, другая (случайная, 2–3 детали) добавлена;
  dup   — база заменена копией другой базы.
Для моделей, ставших нестягиваемыми (эталон — точный перебор), измеряется:
  hit   — доля случаев, когда искажённая база попадает в 2-ядро (или её деталь — в число деталей без баз);
  frac  — средняя доля баз модели, попавших в 2-ядро (насколько сужается область поиска ошибки).
Результат: results/exp6_localization.csv
"""
import csv, math, os, random
from hypercycles import Hypergraph, components, contractible, peel, random_hierarchical_design, random_linear_design

OUT = os.path.join(os.path.dirname(__file__), "results")


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def corrupt(H, kind, rng):
    E = [list(e) for e in H.edges]
    j = rng.randrange(len(E))
    if kind == "extra":
        v = rng.choice([v for v in range(H.n) if v not in E[j]])
        E[j] = E[j] + [v]
    elif kind == "move":
        E[j] = rng.sample(range(H.n), rng.choice((2, 2, 3)))
    elif kind == "dup":
        k = rng.choice([k for k in range(len(E)) if k != j])
        E[j] = list(E[k])
    return Hypergraph(H.n, E), j


def main(sizes=(12, 16), per=400, seed=41):
    rng = random.Random(seed)
    rows = []
    for n in sizes:
        for base in ("LIN", "HIER"):
            for kind in ("extra", "move", "dup"):
                hit = tot = 0
                fr = 0.0
                for _ in range(per):
                    H0 = random_linear_design(n, rng) if base == "LIN" else random_hierarchical_design(n, rng)
                    H, j = corrupt(H0, kind, rng)
                    if components(H) != 1 or contractible(H) is not None:
                        continue                       # ошибка не сделала модель дефектной
                    pr = peel(H)
                    tot += 1
                    left = set(pr.leftover) if not pr.empty else set()
                    hit += (j in pr.core_edges) or bool(left & set(H.edges[j]))
                    fr += len(pr.core_edges) / H.m
                p, lo, hi = wilson(hit, tot) if tot else (float("nan"),) * 3
                rows.append(dict(n=n, base=base, kind=kind, defective=tot, hit=p, hit_lo=lo, hit_hi=hi,
                                 core_frac=fr / tot if tot else float("nan")))
                print(f"n={n} {base:4s} {kind:5s}: дефектных {tot:3d}/{per}; искажённая база в ядре "
                      f"{p:.3f} [{lo:.3f}; {hi:.3f}]; ядро = {fr / max(tot, 1):.2f} баз модели", flush=True)
    with open(os.path.join(OUT, "exp6_localization.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
