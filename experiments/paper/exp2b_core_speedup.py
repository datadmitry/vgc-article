# -*- coding: utf-8 -*-
"""
Эксперимент 2b. Ускорение точной проверки стягиваемости за счёт локализации в 2-ядре.
Сравнивается время перебора нормальных стягиваний для всего H и только для его 2-ядра
(для моделей HIER и DEF с непустым ядром). Результат: results/exp2b_core_speedup.csv
"""
import csv, os, random, sys, time
from hypercycles import contractible, inject_defect, peel, random_hierarchical_design
from exp2_assembly_models import core_hypergraph

OUT = os.path.join(os.path.dirname(__file__), "results")


def main(sizes=(10, 12, 14, 16), samples=60, seed=5):
    rng = random.Random(seed)
    rows = []
    for n in sizes:
        k = 0
        while k < samples:
            H = random_hierarchical_design(n, rng)
            if rng.random() < 0.5:
                H = inject_defect(H, rng)
            pr = peel(H)
            if pr.empty:
                continue
            k += 1
            t0 = time.perf_counter(); a = contractible(H) is not None; tf = time.perf_counter() - t0
            C = core_hypergraph(H, pr)
            t0 = time.perf_counter()
            left = len(pr.leftover)
            b = left == 0 and C.n == C.m + 1 and contractible(C) is not None
            tc = time.perf_counter() - t0
            rows.append(dict(n=n, m=H.m, core_m=C.m, full_ms=tf * 1e3, core_ms=tc * 1e3, agree=int(a == b)))
        sub = [r for r in rows if r["n"] == n]
        fm = sum(r["full_ms"] for r in sub) / len(sub); cm = sum(r["core_ms"] for r in sub) / len(sub)
        print(f"n={n}: |R|={n-1}, среднее |R_C|={sum(r['core_m'] for r in sub)/len(sub):.1f}; "
              f"перебор по H {fm:.2f} мс, по ядру {cm:.3f} мс, ускорение x{fm/max(cm,1e-9):.0f}; "
              f"совпадение {sum(r['agree'] for r in sub)}/{len(sub)}", flush=True)
    with open(os.path.join(OUT, "exp2b_core_speedup.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    main()
