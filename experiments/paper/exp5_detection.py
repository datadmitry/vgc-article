# -*- coding: utf-8 -*-
"""
Эксперимент 5. Качество обнаружения дефектов: алгоритм ВГЦ против базовых методов.

Исходные корректные конструкции: LIN и HIER (n = 12). К ним применяются типовые ошибки:
  D0 — без ошибки;
  D1 — в базу включена посторонняя деталь (баланс сохраняется);
  D2 — добавлена лишняя база (перебазирование, delta = -1);
  D3 — утеряна база (недоопределённость, delta = +1);
  D4 — база перенесена: одна удалена, другая (случайная) добавлена (баланс сохраняется).
Эталон («истина»): точный перебор нормальных стягиваний; дефект = модель не является s-гиперграфом.

Сравниваемые методы (сигнал «дефект»):
  G   — граф связей (2-сечение) содержит цикл (mu(G) > 0);
  B   — проверка баланса и связности по теореме 1 [2];
  GYO — гиперграф не alpha-ацикличен;
  BRG — есть цикл Бержа (mu_B > 0);
  CORE— скрининг ВГЦ: delta != 0, несвязность или непустое 2-ядро;
  VGC — полный алгоритм ВГЦ (шаг 6 — точная проверка по ядру).
Метрики: чувствительность Se, специфичность Sp, с 95%-ными интервалами Уилсона.
Результат: results/exp5_detection.csv, results/exp5_summary.csv
"""
import csv
import math
import os
import random
import sys

from hypercycles import (Hypergraph, berge_mu, components, contractible, gyo_alpha_acyclic, peel,
                         random_hierarchical_design, random_linear_design)

OUT = os.path.join(os.path.dirname(__file__), "results")


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def graph_cycle(H):
    """mu(G) > 0 для 2-сечения (графа связей)."""
    E = {tuple(sorted((a, b))) for e in H.edges for i, a in enumerate(e) for b in e[i + 1:]}
    parent = list(range(H.n))

    def f(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for a, b in E:
        parent[f(a)] = f(b)
    c = len({f(v) for v in range(H.n)})
    return len(E) - H.n + c > 0


def defect(H, kind, rng):
    E = [list(e) for e in H.edges]
    n = H.n
    if kind == "D1":
        while True:
            j, v = rng.randrange(len(E)), rng.randrange(n)
            if v not in E[j]:
                E[j].append(v)
                break
    elif kind == "D2":
        E.append(rng.sample(range(n), rng.choice((2, 2, 3))))
    elif kind == "D3":
        E.pop(rng.randrange(len(E)))
    elif kind == "D4":
        E.pop(rng.randrange(len(E)))
        E.append(rng.sample(range(n), rng.choice((2, 2, 3))))
    return Hypergraph(n, E)


def vgc_exact(H, pr):
    """Полный ВГЦ: дефект <=> не s-гиперграф (точная проверка по ядру, теорема 1 статьи)."""
    if components(H) != 1 or H.n != H.m + 1:
        return True
    if pr.empty:
        return False
    if pr.leftover:
        return True
    idx = {v: i for i, v in enumerate(pr.core_vertices)}
    C = Hypergraph(len(idx), [[idx[v] for v in H.edges[j]] for j in pr.core_edges])
    return not (C.n == C.m + 1 and contractible(C) is not None)


def main(n=12, per=300, seed=31):
    rng = random.Random(seed)
    rows = []
    for base in ("LIN", "HIER"):
        for kind in ("D0", "D1", "D2", "D3", "D4"):
            for s in range(per):
                H0 = random_linear_design(n, rng) if base == "LIN" else random_hierarchical_design(n, rng)
                H = H0 if kind == "D0" else defect(H0, kind, rng)
                truth = not (components(H) == 1 and H.n == H.m + 1 and contractible(H) is not None)
                pr = peel(H)
                sig = dict(G=graph_cycle(H),
                           B=(components(H) != 1 or H.n != H.m + 1),
                           GYO=not gyo_alpha_acyclic(H),
                           BRG=berge_mu(H) > 0,
                           CORE=(components(H) != 1 or H.n != H.m + 1 or not pr.empty),
                           VGC=vgc_exact(H, pr))
                rows.append(dict(base=base, kind=kind, sample=s, truth=int(truth), **{k: int(v) for k, v in sig.items()}))
        print(base, "готово", flush=True)
    with open(os.path.join(OUT, "exp5_detection.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    summ = []
    pos = [r for r in rows if r["truth"]]
    neg = [r for r in rows if not r["truth"]]
    print(f"Моделей: {len(rows)}; с дефектом (не s-гиперграф): {len(pos)}; корректных: {len(neg)}")
    for kind in ("D0", "D1", "D2", "D3", "D4"):
        sub = [r for r in rows if r["kind"] == kind]
        print(f"  {kind}: доля дефектных {sum(r['truth'] for r in sub)/len(sub):.3f}")
    for m in ("G", "B", "GYO", "BRG", "CORE", "VGC"):
        se = wilson(sum(r[m] for r in pos), len(pos))
        sp = wilson(sum(1 - r[m] for r in neg), len(neg))
        # обнаружение скрытых дефектов: модели с выполненным балансом
        hid = [r for r in pos if r["kind"] in ("D1", "D4") and not r["B"]]
        sh = wilson(sum(r[m] for r in hid), len(hid))
        summ.append(dict(method=m, Se=se[0], Se_lo=se[1], Se_hi=se[2], Sp=sp[0], Sp_lo=sp[1], Sp_hi=sp[2],
                         Se_hidden=sh[0], Se_hidden_lo=sh[1], Se_hidden_hi=sh[2], n_pos=len(pos), n_neg=len(neg),
                         n_hidden=len(hid)))
        print(f"{m:5s} Se={se[0]:.3f} [{se[1]:.3f}; {se[2]:.3f}]  Sp={sp[0]:.3f} [{sp[1]:.3f}; {sp[2]:.3f}]  "
              f"Se(скрытые, N={len(hid)})={sh[0]:.3f} [{sh[1]:.3f}; {sh[2]:.3f}]")
    with open(os.path.join(OUT, "exp5_summary.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summ[0].keys()))
        w.writeheader()
        w.writerows(summ)


if __name__ == "__main__":
    main()
