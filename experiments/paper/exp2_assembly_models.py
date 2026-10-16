# -*- coding: utf-8 -*-
"""
Эксперимент 2. Верификация «сборочных» гиперграфов и проверка критерия 2-ядра.

Четыре генератора моделей с балансом |X| = |R| + 1:
  LIN  — корректная линейная конструкция (каждая деталь базируется по ранее установленным);
  HIER — корректная иерархическая конструкция (слияние подсборок), всегда s-гиперграф;
  DEF  — HIER с внесённой ошибкой: в одну базу включена посторонняя деталь (баланс сохранён);
  RND  — случайный связный гиперграф с рёбрами мощности 2..4 («модель без замысла»).

Для каждой модели:
  * алгоритм ВГЦ (очистка, GF(2), классификация) — время t_vgc;
  * точный перебор нормальных стягиваний: линейных и произвольных — время t_exact;
  * проверка утверждения: 2-ядро пусто <=> существует линейная последовательность;
  * проверка гипотезы о локализации: H стягиваем <=> (нет деталей без базы) и ядро стягиваемо.
Результат: results/exp2_models.csv, results/exp2_summary.csv
"""
import csv
import os
import random
import time
from collections import defaultdict

from hypercycles import (Hypergraph, berge_mu, contractible, even_covers, gyo_alpha_acyclic,
                         inject_defect, peel, random_balanced, random_hierarchical_design,
                         random_linear_design)

OUT = os.path.join(os.path.dirname(__file__), "results")
os.makedirs(OUT, exist_ok=True)

GENS = {
    "LIN": lambda n, r: random_linear_design(n, r),
    "HIER": lambda n, r: random_hierarchical_design(n, r),
    "DEF": lambda n, r: inject_defect(random_hierarchical_design(n, r), r),
    "RND": lambda n, r: random_balanced(n, r),
}


def core_hypergraph(H: Hypergraph, pr):
    idx = {v: i for i, v in enumerate(pr.core_vertices)}
    return Hypergraph(len(idx), [[idx[v] for v in H.edges[j]] for j in pr.core_edges])


def run(n, samples=400, seed=7):
    """Одна серия для размера n -> results/exp2_models_n{n}.csv"""
    rng = random.Random(seed * 1000 + n)
    rows = []
    for g, gen in GENS.items():
        for s in range(samples):
            H = gen(n, rng)
            t0 = time.perf_counter()
            pr = peel(H)
            ec = even_covers(H, pr.core_edges)
            t_vgc = time.perf_counter() - t0
            t0 = time.perf_counter()
            lin = contractible(H, linear=True) is not None
            full = contractible(H) is not None
            t_exact = time.perf_counter() - t0
            left = len(pr.leftover) - (1 if pr.empty else 0)
            if pr.empty:
                core_ok = True
            else:
                C = core_hypergraph(H, pr)
                core_ok = (C.n == C.m + 1) and contractible(C) is not None
            hyp = (left == 0) and core_ok
            rows.append(dict(n=n, gen=g, sample=s, m=H.m, size=H.size, mu_B=berge_mu(H),
                             core_edges=len(pr.core_edges), core_vertices=len(pr.core_vertices),
                             leftover_extra=left, mu2=ec.mu2, alpha=int(gyo_alpha_acyclic(H)),
                             core_empty=int(pr.empty), linear=int(lin), contractible=int(full),
                             claim_ok=int(pr.empty == lin), hyp_ok=int(hyp == full),
                             t_vgc_us=t_vgc * 1e6, t_exact_ms=t_exact * 1e3))
        print(f"n={n:2d} {g:4s} готово", flush=True)
    with open(os.path.join(OUT, f"exp2_models_n{n}.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def summarize():
    """Сводка по всем сериям -> results/exp2_summary.csv"""
    import glob
    rows = []
    for fn in sorted(glob.glob(os.path.join(OUT, "exp2_models_n*.csv"))):
        with open(fn, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                for k, v in r.items():
                    if k != "gen":
                        r[k] = float(v)
                rows.append(r)
    agg = defaultdict(list)
    for r in rows:
        agg[(r["gen"], int(r["n"]))].append(r)
    summ = []
    for (g, n), lst in sorted(agg.items(), key=lambda t: (list(GENS).index(t[0][0]), t[0][1])):
        k = len(lst)
        f = lambda key: sum(r[key] for r in lst) / k
        summ.append(dict(gen=g, n=n, samples=k,
                         berge=sum(r["mu_B"] > 0 for r in lst) / k, mu_B_mean=f("mu_B"),
                         core_nonempty=1 - f("core_empty"),
                         core_edges_mean_if_nonempty=(sum(r["core_edges"] for r in lst if r["core_edges"] > 0)
                                                      / max(1, sum(r["core_edges"] > 0 for r in lst))),
                         even=sum(r["mu2"] > 0 for r in lst) / k,
                         alpha_acyclic=f("alpha"), linear=f("linear"), contractible=f("contractible"),
                         nonlinear_s=sum(r["contractible"] and not r["linear"] for r in lst) / k,
                         hidden_defect=sum((not r["contractible"]) for r in lst) / k,
                         claim_agreement=f("claim_ok"), hyp_agreement=f("hyp_ok"),
                         t_vgc_us=f("t_vgc_us"), t_exact_ms=f("t_exact_ms"),
                         t_exact_ms_max=max(r["t_exact_ms"] for r in lst)))
    with open(os.path.join(OUT, "exp2_summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summ[0].keys()))
        w.writeheader()
        w.writerows(summ)
    for s in summ:
        print("{gen:4s} n={n:2d} Berge={berge:4.2f} muB={mu_B_mean:4.1f} core={core_nonempty:4.2f} "
              "|R_C|={core_edges_mean_if_nonempty:4.1f} even={even:4.2f} alpha={alpha_acyclic:4.2f} "
              "lin={linear:4.2f} s={contractible:4.2f} N={nonlinear_s:4.2f} | core<=>lin {claim_agreement:5.3f} "
              "| hyp {hyp_agreement:5.3f} | t_vgc={t_vgc_us:6.1f} мкс t_exact={t_exact_ms:8.2f} мс "
              "(max {t_exact_ms_max:8.1f})".format(**s))
    print("Всего моделей:", len(rows), " совпадений ядро<=>линейность:", int(sum(r["claim_ok"] for r in rows)),
          " совпадений гипотезы локализации:", int(sum(r["hyp_ok"] for r in rows)))


if __name__ == "__main__":
    import sys
    sizes = [int(a) for a in sys.argv[1:]] or [8, 10, 12, 14, 16]
    for n in sizes:
        run(n)
    summarize()
