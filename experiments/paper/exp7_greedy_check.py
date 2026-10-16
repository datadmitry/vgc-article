# -*- coding: utf-8 -*-
"""Проверка утверждения 5: жадная проверка стягиваемости (contractible_greedy) совпадает с точным
перебором (contractible). Полный перебор связных гиперграфов с 3 ≤ n ≤ 5, |R| = n − 1, базами из 2–4 деталей,
и случайные модели генераторов (линейные, иерархические, случайные и с внесённой ошибкой), n = 6…14.
Результат: results/exp7_greedy_check.txt."""
import itertools, os, random, time
from hypercycles import (Hypergraph, components, contractible, contractible_greedy, random_linear_design,
                         random_hierarchical_design, random_balanced, inject_defect)

HERE = os.path.dirname(os.path.abspath(__file__))


def compare(models):
    agree = pos = 0
    t_ex = t_gr = 0.0
    for H in models:
        t0 = time.perf_counter(); a = contractible(H) is not None; t_ex += time.perf_counter() - t0
        t0 = time.perf_counter(); b = contractible_greedy(H) is not None; t_gr += time.perf_counter() - t0
        agree += a == b
        pos += a
    return len(models), agree, pos, t_ex, t_gr


def main(seed=7, per=1500):
    lines = []
    small = []
    for n in range(3, 6):
        cand = [c for s in (2, 3, 4) if s <= n for c in itertools.combinations(range(n), s)]
        for E in itertools.combinations_with_replacement(cand, n - 1):
            H = Hypergraph(n, [list(e) for e in E])
            if components(H) == 1:
                small.append(H)
    rng = random.Random(seed)
    rnd = []
    for _ in range(per):
        n = rng.randint(6, 14)
        for gen in (random_linear_design, random_hierarchical_design, random_balanced):
            H = gen(n, rng)
            rnd += [H, inject_defect(H, rng)]
    for name, ms in (("полный перебор, 3 ≤ n ≤ 5", small), ("случайные модели, n = 6…14", rnd)):
        k, agree, pos, t_ex, t_gr = compare(ms)
        lines.append(f"{name}: моделей {k}, совпадений {agree}, стягиваемых {pos}, "
                     f"время перебора {t_ex:.2f} с, жадной проверки {t_gr:.2f} с")
    out = "\n".join(lines)
    print(out)
    with open(os.path.join(HERE, "results", "exp7_greedy_check.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
