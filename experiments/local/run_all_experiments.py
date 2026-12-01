# -*- coding: utf-8 -*-
"""
run_all_experiments.py — все эксперименты статьи «Верификация гиперграфовых моделей сборки:
алгоритм поиска гиперциклов» одним скриптом, локально, без интернета (кроме скачивания данных вручную).

Нужен файл hypercycles.py в той же папке (библиотека алгоритма из статьи).

Примеры запуска:
    python run_all_experiments.py --quick                      # быстрая проверка, 2–5 минут
    python run_all_experiments.py                               # стандартный прогон, 20–40 минут
    python run_all_experiments.py --full                        # как в статье, несколько часов
    python run_all_experiments.py --only real --data ПАПКА      # только реальные сборки
    python run_all_experiments.py --inspect ПАПКА               # показать устройство assembly.json

Результаты: папка results/ (CSV-таблицы), figures/ (рисунки), REPORT.md (сводка простым языком).
"""
import argparse
import csv
import glob
import itertools
import json
import math
import os
import random
import sys
import time
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    from hypercycles import (Hypergraph, berge_mu, components, contractible, even_covers, gyo_alpha_acyclic,
                             linear_sequence, min_even_cover, peel, random_hierarchical_design,
                             random_linear_design, random_uniform, verify)
except ImportError:
    sys.exit("Не найден hypercycles.py. Положите его в ту же папку, что и этот скрипт.")

RES = os.path.join(HERE, "results")
FIG = os.path.join(HERE, "figures")
REPORT = []          # строки итогового отчёта


# ============================================================================ общие функции
def log(msg):
    print(msg, flush=True)


def note(msg):
    """Строка в отчёт REPORT.md и на экран."""
    REPORT.append(msg)
    log(msg)


def save_csv(name, rows):
    if not rows:
        return
    os.makedirs(RES, exist_ok=True)
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(os.path.join(RES, name), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def wilson(k, n, z=1.96):
    """Доля и 95%-ный интервал Уилсона."""
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def fmt(x, nd=3):
    return f"{x:.{nd}f}".replace(".", ",") if isinstance(x, float) and not math.isnan(x) else str(x)


def core_hypergraph(H, pr):
    idx = {v: i for i, v in enumerate(pr.core_vertices)}
    return Hypergraph(len(idx), [[idx[v] for v in H.edges[j]] for j in pr.core_edges])


def safe_contractible(H, linear=False, limit=400_000):
    """Точный перебор стягиваний с ограничением; None — если не уложились в лимит."""
    try:
        return contractible(H, linear=linear, max_states=limit) is not None
    except RuntimeError:
        return None


def graph_mu(H):
    """Цикломатическое число 2-сечения (графа связей)."""
    E = {tuple(sorted((a, b))) for e in H.edges for i, a in enumerate(e) for b in e[i + 1:]}
    par = list(range(H.n))

    def f(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for a, b in E:
        par[f(a)] = f(b)
    return len(E) - H.n + len({f(v) for v in range(H.n)})


def random_balanced(n, rng):
    sizes = (2, 2, 2, 3, 3, 4)
    while True:
        H = Hypergraph(n, [rng.sample(range(n), min(rng.choice(sizes), n)) for _ in range(n - 1)])
        if components(H) == 1:
            return H


def defect(H, kind, rng):
    """Ошибки проектирования: extra — посторонняя деталь в базе; add — лишняя база;
    drop — утеряна база; move — база перенесена; dup — база заменена копией другой."""
    E = [list(e) for e in H.edges]
    j = rng.randrange(len(E))
    if kind == "extra":
        free = [v for v in range(H.n) if v not in E[j]]
        if free:
            E[j] = E[j] + [rng.choice(free)]
    elif kind == "add":
        E.append(rng.sample(range(H.n), rng.choice((2, 2, 3))))
        j = len(E) - 1
    elif kind == "drop":
        E.pop(j)
        j = None
    elif kind == "move":
        E[j] = rng.sample(range(H.n), rng.choice((2, 2, 3)))
    elif kind == "dup":
        k = rng.choice([k for k in range(len(E)) if k != j])
        E[j] = list(E[k])
    return Hypergraph(H.n, E), j


# ============================================================================ Э1. Исчерпывающая проверка
def exp_exhaustive(nmax):
    note(f"\n## Э1. Исчерпывающая проверка утверждений (все гиперграфы с n ≤ {nmax})\n")
    rows = []
    for n in range(3, nmax + 1):
        cand = [c for k in range(2, min(4, n) + 1) for c in itertools.combinations(range(n), k)]
        total = ok2 = okl = ok4 = 0
        t0 = time.time()
        for E in itertools.combinations_with_replacement(cand, n - 1):
            H = Hypergraph(n, [list(e) for e in E])
            if components(H) != 1:
                continue
            total += 1
            pr = peel(H)
            lin = safe_contractible(H, linear=True)
            full = safe_contractible(H)
            ok2 += (pr.empty == lin)
            # лемма об очистке: удаление детали степени 1 с её базой сохраняет стягиваемость
            lemma = True
            if full:
                for v in range(n):
                    if H.degree(v) == 1:
                        j = H.inc[v][0]
                        rest = [u for u in range(n) if u != v]
                        idx = {u: i for i, u in enumerate(rest)}
                        H2 = Hypergraph(n - 1, [[idx[u] for u in e] for k, e in enumerate(H.edges) if k != j])
                        lemma = (components(H2) == 1 and safe_contractible(H2)) if H2.m else True
                        break
            okl += bool(lemma)
            left = len(pr.leftover) - (1 if pr.empty else 0)
            if pr.empty:
                core_ok = True
            else:
                C = core_hypergraph(H, pr)
                core_ok = C.n == C.m + 1 and bool(safe_contractible(C))
            ok4 += ((left == 0 and core_ok) == full)
        rows.append(dict(n=n, hypergraphs=total, claim2_ok=ok2, lemma_ok=okl, claim4_ok=ok4))
        note(f"- n = {n}: проверено {total} гиперграфов; утверждение 2 верно в {ok2}, лемма — в {okl}, "
             f"утверждение 4 — в {ok4} случаях ({time.time() - t0:.0f} с)")
    save_csv("E1_exhaustive.csv", rows)


# ============================================================================ Э2. Случайные гиперграфы
def exp_thresholds(n, trials, step):
    note(f"\n## Э2. Пороги гиперциклов в случайных 3-однородных гиперграфах (n = {n}, {trials} повторов)\n")
    rng = random.Random(2026 + n)
    k = 3
    xs = [i / 1000 for i in range(1, 20001)]
    cfun = [x / (k * (1 - math.exp(-x)) ** (k - 1)) for x in xs]
    c_core = min(cfun)
    note(f"Теория: циклы Бержа при c > {1 / 6:.3f}; 2-ядро при c > {c_core:.4f}; чётные гиперциклы при c ≈ 0,918.")
    rows = []
    c = step
    while c <= 1.2001:
        m = int(round(c * n))
        nb = nc = ne = 0
        for _ in range(trials):
            H = random_uniform(n, m, k, rng)
            nb += berge_mu(H) > 0
            pr = peel(H)
            if not pr.empty:
                nc += 1
                if len(pr.core_edges) > len(pr.core_vertices) or even_covers(H, pr.core_edges).mu2 > 0:
                    ne += 1
        rows.append(dict(c=round(c, 3), P_berge=nb / trials, P_core=nc / trials, P_even=ne / trials))
        c += step
    save_csv("E2_thresholds.csv", rows)
    for r in rows:
        if r["c"] in (0.1, 0.15, 0.2, 0.75, 0.8, 0.85, 0.9, 0.95) or abs(r["c"] - 0.825) < 1e-9:
            note(f"- c = {fmt(r['c'], 3)}: цикл Бержа {fmt(r['P_berge'], 2)}, 2-ядро {fmt(r['P_core'], 2)}, "
                 f"чётный гиперцикл {fmt(r['P_even'], 2)}")
    return rows


# ============================================================================ Э3. Модели сборки
GENS = {"Л": lambda n, r: random_linear_design(n, r),
        "И": lambda n, r: random_hierarchical_design(n, r),
        "Д": lambda n, r: defect(random_hierarchical_design(n, r), "extra", r)[0],
        "С": lambda n, r: random_balanced(n, r)}


def exp_models(sizes, per):
    note(f"\n## Э3. Модели сборки: Л — линейные, И — иерархические, Д — с ошибкой, С — случайные "
         f"(n = {sizes[0]}…{sizes[-1]}, по {per} моделей)\n")
    rng = random.Random(7)
    rows = []
    for n in sizes:
        for g, gen in GENS.items():
            for _ in range(per):
                H = gen(n, rng)
                t0 = time.perf_counter()
                pr = peel(H)
                ec = even_covers(H, pr.core_edges)
                t_vgc = (time.perf_counter() - t0) * 1e6
                t0 = time.perf_counter()
                lin = safe_contractible(H, linear=True)
                full = safe_contractible(H)
                t_ex = (time.perf_counter() - t0) * 1e3
                left = len(pr.leftover) - (1 if pr.empty else 0)
                core_ok = True if pr.empty else (lambda C: C.n == C.m + 1 and bool(safe_contractible(C)))(
                    core_hypergraph(H, pr))
                rows.append(dict(n=n, type=g, mu_B=berge_mu(H), core_edges=len(pr.core_edges), mu2=ec.mu2,
                                 alpha=int(gyo_alpha_acyclic(H)), linear=int(bool(lin)), contractible=int(bool(full)),
                                 claim2_ok=int(pr.empty == bool(lin)),
                                 claim4_ok=int(((left == 0) and core_ok) == bool(full)),
                                 t_vgc_us=round(t_vgc, 1), t_exact_ms=round(t_ex, 3)))
        log(f"  n = {n} готово")
    save_csv("E3_models.csv", rows)
    note(f"Совпадение «2-ядро пусто ⇔ есть линейная сборка»: {sum(r['claim2_ok'] for r in rows)} из {len(rows)}; "
         f"утверждение 4: {sum(r['claim4_ok'] for r in rows)} из {len(rows)}.")
    nmax = max(sizes)
    note(f"\nКлассы при n = {nmax} (доли): L — линейная сборка, N — только через подсборки, X — не собирается\n")
    note("| Тип | Циклы Бержа | 2-ядро непусто | L | N | X | Время ВГЦ, мкс | Время перебора, мс |")
    note("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for g in GENS:
        s = [r for r in rows if r["n"] == nmax and r["type"] == g]
        k = len(s)
        L = sum(r["linear"] for r in s) / k
        S = sum(r["contractible"] for r in s) / k
        note(f"| {g} | {fmt(sum(r['mu_B'] > 0 for r in s) / k, 2)} | {fmt(sum(r['core_edges'] > 0 for r in s) / k, 2)} | "
             f"{fmt(L, 2)} | {fmt(S - L, 2)} | {fmt(1 - S, 2)} | {fmt(sum(r['t_vgc_us'] for r in s) / k, 1)} | "
             f"{fmt(sum(r['t_exact_ms'] for r in s) / k, 2)} |")


# ============================================================================ Э4. Сравнение критериев
def exp_detection(n, per):
    note(f"\n## Э4. Кто лучше находит ошибки (n = {n}, по {per} моделей на сочетание)\n")
    rng = random.Random(31)
    rows = []
    for base in ("Л", "И"):
        for kind in ("none", "extra", "add", "drop", "move"):
            for _ in range(per):
                H0 = random_linear_design(n, rng) if base == "Л" else random_hierarchical_design(n, rng)
                H = H0 if kind == "none" else defect(H0, kind, rng)[0]
                bal = components(H) == 1 and H.n == H.m + 1
                truth = not (bal and bool(safe_contractible(H)))
                pr = peel(H)
                if not bal:
                    vgc = True
                elif pr.empty:
                    vgc = False
                elif pr.leftover:
                    vgc = True
                else:
                    C = core_hypergraph(H, pr)
                    vgc = not (C.n == C.m + 1 and bool(safe_contractible(C)))
                rows.append(dict(base=base, kind=kind, truth=int(truth), hidden=int(truth and bal),
                                 m1_graph_cycles=int(graph_mu(H) > 0), m2_balance=int(not bal),
                                 m3_alpha=int(not gyo_alpha_acyclic(H)), m4_berge=int(berge_mu(H) > 0),
                                 m5_core=int(not bal or not pr.empty), m6_vgc=int(vgc)))
    save_csv("E4_detection.csv", rows)
    names = {"m1_graph_cycles": "1 — циклы графа связей", "m2_balance": "2 — баланс (теорема 1)",
             "m3_alpha": "3 — α-ацикличность (GYO)", "m4_berge": "4 — циклы Бержа",
             "m5_core": "5 — 2-ядро", "m6_vgc": "6 — полный ВГЦ"}
    pos = [r for r in rows if r["truth"]]
    neg = [r for r in rows if not r["truth"]]
    hid = [r for r in rows if r["hidden"]]
    note(f"Моделей {len(rows)}: с ошибкой {len(pos)} (из них скрытых {len(hid)}), правильных {len(neg)}.\n")
    note("| Критерий | Чувствительность | Специфичность | Скрытые ошибки |")
    note("| --- | --- | --- | --- |")
    summ = []
    for m, nm in names.items():
        se = wilson(sum(r[m] for r in pos), len(pos))
        sp = wilson(sum(1 - r[m] for r in neg), len(neg))
        sh = wilson(sum(r[m] for r in hid), len(hid))
        summ.append(dict(method=nm, Se=se[0], Se_lo=se[1], Se_hi=se[2], Sp=sp[0], Sp_lo=sp[1], Sp_hi=sp[2],
                         hidden=sh[0]))
        note(f"| {nm} | {fmt(se[0], 2)} [{fmt(se[1], 2)}; {fmt(se[2], 2)}] | {fmt(sp[0], 2)} [{fmt(sp[1], 2)}; "
             f"{fmt(sp[2], 2)}] | {fmt(sh[0], 2)} |")
    save_csv("E4_detection_summary.csv", summ)


# ============================================================================ Э5. Локализация
def exp_localization(sizes, per):
    note(f"\n## Э5. Точно ли алгоритм указывает место ошибки (n = {', '.join(map(str, sizes))})\n")
    rng = random.Random(41)
    rows = []
    hit = tot = 0
    fr = []
    for n in sizes:
        for base in ("Л", "И"):
            for kind in ("extra", "move", "dup"):
                for _ in range(per):
                    H0 = random_linear_design(n, rng) if base == "Л" else random_hierarchical_design(n, rng)
                    H, j = defect(H0, kind, rng)
                    if components(H) != 1 or safe_contractible(H) is not False:
                        continue
                    pr = peel(H)
                    left = set(pr.leftover) if not pr.empty else set()
                    h = (j in pr.core_edges) or bool(left & set(H.edges[j]))
                    hit += h
                    tot += 1
                    fr.append(len(pr.core_edges) / H.m)
                    rows.append(dict(n=n, base=base, kind=kind, hit=int(h), core_frac=round(len(pr.core_edges) / H.m, 3)))
    save_csv("E5_localization.csv", rows)
    p, lo, hi = wilson(hit, tot)
    note(f"Модели, ставшие несобираемыми: {tot}. Искажённая база найдена в 2-ядре (или её деталь — без базы) "
         f"в {hit} случаях: {fmt(p, 3)} [{fmt(lo, 3)}; {fmt(hi, 3)}]. "
         f"Ядро в среднем содержит {fmt(sum(fr) / max(len(fr), 1), 2)} баз модели.")


# ============================================================================ Э6. Быстродействие
def exp_scaling(sizes):
    note(f"\n## Э6. Скорость на больших моделях\n")
    rng = random.Random(11)
    rows = []
    note("| Деталей n | Объём N | μ_B, мс | Очистка, мс | GF(2) по ядру, мс |")
    note("| --- | --- | --- | --- | --- |")
    for n in sizes:
        H0 = random_hierarchical_design(n, rng)
        E = [list(e) for e in H0.edges]
        for _ in range(max(1, n // 200)):
            j, v = rng.randrange(len(E)), rng.randrange(n)
            if v not in E[j]:
                E[j].append(v)
        H = Hypergraph(n, E)
        t0 = time.perf_counter(); berge_mu(H); t1 = (time.perf_counter() - t0) * 1e3
        t0 = time.perf_counter(); pr = peel(H); t2 = (time.perf_counter() - t0) * 1e3
        t0 = time.perf_counter(); even_covers(H, pr.core_edges); t3 = (time.perf_counter() - t0) * 1e3
        rows.append(dict(n=n, N=H.size, t_level1_ms=round(t1, 2), t_peel_ms=round(t2, 2), t_gf2_ms=round(t3, 2)))
        note(f"| {n} | {H.size} | {fmt(t1, 1)} | {fmt(t2, 1)} | {fmt(t3, 1)} |")
    save_csv("E6_scaling.csv", rows)


# ============================================================================ Э7. Примеры H_c
def exp_cases():
    note("\n## Э7. Узел крепления вала H_c и его варианты (таблица 2 статьи)\n")
    base = [(1, 2), (2, 6), (2, 7), (2, 5), (5, 8), (4, 5, 8), (3, 4, 8)]

    def var(add=(), remove=()):
        E = [e for e in base if e not in remove] + list(add)
        return Hypergraph(8, [[a - 1 for a in e] for e in E])
    cases = [("V1 исходный", var()), ("V2 + база {3,8}", var(add=[(3, 8)])),
             ("V3 {4,5,8} → копия {3,4,8}", var(add=[(3, 4, 8)], remove=[(4, 5, 8)])),
             ("V4 {4,5,8} утеряна, + {1,2,6}", var(add=[(1, 2, 6)], remove=[(4, 5, 8)])),
             ("V5 {2,5} → {2,4,5}", var(add=[(2, 4, 5)], remove=[(2, 5)]))]
    rows = []
    note("| Вариант | δ | μ_B | 2-ядро | Без базы | Вердикт |")
    note("| --- | --- | --- | --- | --- | --- |")
    for name, H in cases:
        r = verify(H)
        pr = peel(H)
        core = ", ".join(H.edge_label(j) for j in pr.core_edges) or "пусто"
        left = pr.leftover[1:] if pr.empty else pr.leftover
        lb = ", ".join(H.names[v] for v in left) or "—"
        rows.append(dict(case=name, delta=r.balance, mu_B=r.mu_B, core=core, no_base=lb, verdict=r.verdict))
        note(f"| {name} | {r.balance} | {r.mu_B} | {core} | {lb} | {r.verdict} |")
    seq = linear_sequence(cases[0][1], root=1)
    note("\nПоследовательность сборки H_c от детали 2: " + " → ".join(str(v + 1) for v, _ in seq))
    save_csv("E7_cases.csv", rows)


# ============================================================================ Э8. Реальные сборки
def walk(obj):
    """Обход всех вложенных словарей JSON."""
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v)


def entity_part(ent):
    """Деталь, к которой относится элемент контакта/сопряжения: (вхождение, тело)."""
    if not isinstance(ent, dict):
        return None
    for d in walk(ent):
        if isinstance(d.get("body"), str):
            occ = d.get("occurrence")
            return f"{occ if isinstance(occ, str) else 'root'}:{d['body']}"
    occ = ent.get("occurrence")
    return f"{occ}:*" if isinstance(occ, str) else None


def two_entities(item):
    """Два элемента пары: поля, в имени которых есть one/two (entity_one, geometry_or_origin_two …)."""
    one = [v for k, v in item.items() if "one" in k.lower() and isinstance(v, dict)]
    two = [v for k, v in item.items() if "two" in k.lower() and isinstance(v, dict)]
    return (one[0] if one else None), (two[0] if two else None)


def load_fusion_assembly(path, *, resolve_occurrence_bodies=False):
    """Читает assembly.json набора Fusion 360 Gallery Assembly Dataset.
    Возвращает dict: parts (id -> {name, volume, order}), contacts (множество пар), joints (множество пар)."""
    with open(path, encoding="utf-8") as f:
        A = json.load(f)
    if not isinstance(A, dict):
        raise ValueError("assembly.json должен содержать объект Fusion 360 Gallery.")
    bodies = A.get("bodies", {}) if isinstance(A.get("bodies"), dict) else {}
    contacts, joints = set(), set()
    parts = {}

    def add_part(pid):
        if pid and pid not in parts:
            body = pid.split(":", 1)[1]
            info = bodies.get(body, {}) if isinstance(bodies.get(body, {}), dict) else {}
            vol = None
            for d in walk(info):
                if isinstance(d.get("volume"), (int, float)):
                    vol = float(d["volume"])
                    break
            occ = pid.split(":", 1)[0]
            occs = A.get("occurrences") if isinstance(A.get("occurrences"), dict) else {}
            comps = A.get("components") if isinstance(A.get("components"), dict) else {}
            oinfo = occs.get(occ) if isinstance(occs.get(occ), dict) else {}
            oname = oinfo.get("name")
            if not oname and isinstance(oinfo.get("component"), str):
                cinfo = comps.get(oinfo["component"], {})
                oname = cinfo.get("name") if isinstance(cinfo, dict) else None
            bname = info.get("name", body[:8])
            parts[pid] = dict(name=f"{oname}/{bname}" if oname else bname, volume=vol, order=len(parts))

    def sole_body(occ):
        if not isinstance(occ, str):
            return None
        occurrences = A.get("occurrences")
        instance = occurrences.get(occ, {}) if isinstance(occurrences, dict) else {}
        if occ == "root":
            instance = A.get("root", {})
        if not isinstance(instance, dict):
            return None
        body_ids = instance.get("bodies")
        if not body_ids:
            components = A.get("components")
            component = components.get(instance.get("component"), {}) if isinstance(components, dict) else {}
            body_ids = component.get("bodies", []) if isinstance(component, dict) else []
        if not isinstance(body_ids, (list, dict)):
            return None
        known = [body for body in body_ids if body in bodies]
        return f"{occ}:{known[0]}" if len(body_ids) == len(known) == 1 else None

    # порядок деталей по дереву сборки (если есть) — как «хронология»
    occ_order = {}
    tree = A.get("tree")
    if isinstance(tree, dict):
        def tw(node):
            if isinstance(node, dict):
                for k, v in node.items():
                    occ_order.setdefault(k, len(occ_order))
                    tw(v)
        tw(tree)
    for item in A.get("contacts", []) or []:
        if isinstance(item, dict):
            a, b = (entity_part(e) for e in two_entities(item))
            if a and b and a != b:
                add_part(a); add_part(b)
                contacts.add(tuple(sorted((a, b))))
    J = A.get("joints", {}) or {}
    jitems = J.values() if isinstance(J, dict) else J
    AJ = A.get("as_built_joints", {}) or {}
    jitems = list(jitems) + list(AJ.values() if isinstance(AJ, dict) else AJ)
    for item in jitems:
        if not isinstance(item, dict):
            continue
        ents = []
        for k, v in item.items():
            if isinstance(v, dict) and ("one" in k.lower() or "two" in k.lower() or "geometry" in k.lower()):
                p = entity_part(v)
                if p and p not in ents:
                    ents.append(p)
        if resolve_occurrence_bodies:
            # Joint origins may identify just an occurrence, even without any contacts.
            # Resolve the two sides independently and avoid guessing for multi-body occurrences.
            ents = []
            for side in ("one", "two"):
                geometry = next((value for key, value in item.items()
                                 if side in key.lower() and isinstance(value, dict)), None)
                part = entity_part(geometry)
                occurrence, _, body = part.partition(":") if part else ("", "", "")
                occ = item.get(f"occurrence_{side}") or occurrence
                if body and body != "*":
                    ents.append(f"{occ}:{body}")
                else:
                    resolved = sole_body(occ)
                    if resolved:
                        ents.append(resolved)
        elif len(ents) < 2:
            o1, o2 = item.get("occurrence_one"), item.get("occurrence_two")
            if isinstance(o1, str) and isinstance(o2, str):
                cand1 = [p for p in parts if p.startswith(o1 + ":")]
                cand2 = [p for p in parts if p.startswith(o2 + ":")]
                if cand1 and cand2:
                    ents = [cand1[0], cand2[0]]
        if len(ents) >= 2 and ents[0] != ents[1]:
            add_part(ents[0]); add_part(ents[1])
            joints.add(tuple(sorted(ents[:2])))
    for pid, p in parts.items():
        occ = pid.split(":", 1)[0]
        p["tree_order"] = occ_order.get(occ, 10 ** 6 + p["order"])
    raw_counts = {key: len(A[key]) if isinstance(A.get(key), (list, dict)) else 0
                  for key in ("contacts", "joints", "as_built_joints")}
    return dict(parts=parts, contacts=contacts, joints=joints, raw_keys=list(A.keys()), raw_counts=raw_counts)


def largest_component(nodes, pairs):
    par = {v: v for v in nodes}

    def f(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for a, b in pairs:
        par[f(a)] = f(b)
    comp = defaultdict(list)
    for v in nodes:
        comp[f(v)].append(v)
    return max(comp.values(), key=len)


def max_cliques(adj):
    """Максимальные клики (Брон–Кербош с опорной вершиной)."""
    out = []

    def bk(R, P, X):
        if not P and not X:
            out.append(R)
            return
        u = max(P | X, key=lambda w: len(adj[w] & P))
        for v in list(P - adj[u]):
            bk(R | {v}, P & adj[v], X & adj[v])
            P = P - {v}
            X = X | {v}
    bk(set(), set(adj), set())
    return out


def build_strategies(asm, order_mode, *, all_components=False):
    """Три способа получить гиперграф связей из контактов и сопряжений.
    S1 — каждое сопряжение даёт базу из двух деталей;
    S2 — максимальные клики графа контактов (2–4 детали) — аналог метода Божко без подтверждения инженером;
    S3 — «опорные контакты»: база детали = она сама + контактирующие с ней детали, поставленные раньше."""
    parts = asm["parts"]
    nodes = list(parts)
    if not all_components:
        nodes = largest_component(nodes, asm["contacts"] | asm["joints"])
    idx = {p: i for i, p in enumerate(nodes)}
    n = len(nodes)
    C = [(idx[a], idx[b]) for a, b in asm["contacts"] if a in idx and b in idx]
    J = [(idx[a], idx[b]) for a, b in asm["joints"] if a in idx and b in idx]
    res = {}
    res["S1"] = Hypergraph(n, [list(e) for e in sorted(set(J))]) if J else None
    adj = {i: set() for i in range(n)}
    for a, b in C:
        adj[a].add(b); adj[b].add(a)
    bases = []
    for q in max_cliques(adj):
        q = sorted(q)
        if len(q) < 2:
            continue
        if len(q) <= 4:
            bases.append(q)
        else:
            for k in range(0, len(q) - 1, 3):
                chunk = q[k:k + 4]
                if len(chunk) >= 2:
                    bases.append(chunk)
    res["S2"] = Hypergraph(n, bases) if bases else None
    # порядок установки: обход в ширину по контактам от «корпуса» (самой крупной детали или первой в дереве);
    # среди соседей раньше ставятся более крупные (или более ранние в дереве сборки) детали
    if order_mode == "tree":
        key = lambda p: parts[p]["tree_order"]
    else:
        key = lambda p: -(parts[p]["volume"] or 0.0)
    start = min(nodes, key=key)
    order, seen, frontier = [], {start}, [start]
    while frontier:
        frontier.sort(key=key)
        p = frontier.pop(0)
        order.append(p)
        for y in sorted(adj[idx[p]]):
            q = nodes[y]
            if q not in seen:
                seen.add(q)
                frontier.append(q)
    order += [p for p in nodes if p not in seen]
    rank = {idx[p]: k for k, p in enumerate(order)}
    E3 = []
    for p in order[1:]:
        x = idx[p]
        prev = [y for y in adj[x] if rank[y] < rank[x]]
        if prev:
            E3.append([x] + prev[:3])
    res["S3"] = Hypergraph(n, E3) if E3 else None
    return res, nodes


def collect(src, dst):
    """Копирует все assembly.json (и assembly.png) в одну папку: <папка_сборки>.json / .png"""
    import shutil
    files = sorted(glob.glob(os.path.join(src, "**", "assembly.json"), recursive=True))
    os.makedirs(dst, exist_ok=True)
    for k, fn in enumerate(files, 1):
        aid = os.path.basename(os.path.dirname(fn))
        shutil.copy2(fn, os.path.join(dst, f"{aid}.json"))
        png = os.path.join(os.path.dirname(fn), "assembly.png")
        if os.path.exists(png):
            shutil.copy2(png, os.path.join(dst, f"{aid}.png"))
        if k % 200 == 0:
            print(f"  скопировано {k} из {len(files)}")
    print(f"Готово: {len(files)} файлов assembly.json скопировано в {dst} (имя файла = имя папки сборки).")


def inspect(folder):
    files = sorted(glob.glob(os.path.join(folder, "**", "assembly.json"), recursive=True))
    print(f"Найдено файлов assembly.json: {len(files)}")
    if not files:
        print("Проверьте путь: внутри должны быть папки сборок с файлами assembly.json")
        return
    with open(files[0], encoding="utf-8") as f:
        A = json.load(f)
    print("Файл:", files[0])
    print("Ключи верхнего уровня:", list(A.keys()))
    for k in ("contacts", "joints", "as_built_joints", "bodies", "occurrences", "tree"):
        v = A.get(k)
        if v is None:
            continue
        sample = (v[0] if isinstance(v, list) and v else next(iter(v.values())) if isinstance(v, dict) and v else v)
        print(f"\n--- {k}: {type(v).__name__}, элементов {len(v) if hasattr(v, '__len__') else '-'}")
        print(json.dumps(sample, ensure_ascii=False, indent=1)[:900])
    asm = load_fusion_assembly(files[0])
    print(f"\nРезультат разбора: деталей {len(asm['parts'])}, контактов {len(asm['contacts'])}, "
          f"сопряжений {len(asm['joints'])}")


def draw_case(H, pr, title_file):
    """Чёрно-белый рисунок гиперграфа: базы из 2 деталей — отрезки, из 3+ — контуры, 2-ядро залито.
    Без текста, кроме номеров деталей."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import numpy as np
        from matplotlib.patches import Polygon
        from scipy.spatial import ConvexHull
    except ImportError:
        log("  (для рисунков нужны matplotlib, numpy, scipy — пропускаю)")
        return
    n = H.n
    # раскладка: пружинная модель по графу Кёнига (простая реализация без networkx)
    rng = np.random.default_rng(1)
    P = rng.uniform(-1, 1, (n + H.m, 2))
    links = [(v, n + j) for j, e in enumerate(H.edges) for v in e]
    for it in range(400):
        D = P[:, None, :] - P[None, :, :]
        d2 = (D ** 2).sum(-1) + 1e-3
        F = (D / d2[..., None]).sum(1) * 0.02
        for a, b in links:
            v = P[b] - P[a]
            F[a] += 0.05 * v
            F[b] -= 0.05 * v
        P += np.clip(F, -0.05, 0.05)
    X = P[:n]
    X = (X - X.mean(0)) / (np.abs(X).max() + 1e-9) * 3
    core = set(pr.core_edges)
    fig, ax = plt.subplots(figsize=(4.5, 4.5))
    t = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    for j, e in enumerate(H.edges):
        pts = X[list(e)]
        if len(e) == 2:
            ax.plot(pts[:, 0], pts[:, 1], color="black", lw=2.2 if j in core else 0.9, zorder=2)
        else:
            Q = np.vstack([np.c_[x + 0.22 * np.cos(t), y + 0.22 * np.sin(t)] for x, y in pts])
            h = ConvexHull(Q)
            ax.add_patch(Polygon(Q[h.vertices], closed=True, facecolor=(0.55, 0.55, 0.55, 0.35) if j in core else "none",
                                 edgecolor="black", lw=1.6 if j in core else 0.7, ls="-" if j in core else (0, (3, 2)),
                                 zorder=1))
    ax.scatter(X[:, 0], X[:, 1], s=26, c="black", zorder=5)
    for v in range(n):
        ax.annotate(str(v + 1), X[v], xytext=(6, 6), textcoords="offset points", fontsize=8, zorder=6)
    ax.set_aspect("equal")
    ax.axis("off")
    out = title_file if os.path.isabs(title_file) else os.path.join(FIG, title_file)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def name_quality(asm):
    """Доля деталей с «осмысленными» именами (не Body1, Body2…): признак инженерной модели."""
    import re
    names = [p["name"].split("/")[-1] for p in asm["parts"].values()]
    occ = [p["name"] for p in asm["parts"].values() if "/" in p["name"]]
    good = sum(1 for nm in names if not re.fullmatch(r"(?i)body\s*\d*", nm.strip()))
    return (good + len(occ)) / max(len(names), 1)


def contact_sheet(items, out_png, title):
    """Обзорный лист: миниатюры assembly.png с номером и именем папки — для быстрого отбора."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import matplotlib.image as mpimg
    except ImportError:
        return
    items = [it for it in items if it[1] and os.path.exists(it[1])]
    if not items:
        return
    cols = 5
    rows_ = (len(items) + cols - 1) // cols
    fig, axs = plt.subplots(rows_, cols, figsize=(cols * 3, rows_ * 3.2))
    axs = [axs] if rows_ * cols == 1 else list(getattr(axs, "flat", axs))
    for ax in axs:
        ax.axis("off")
    for ax, (label, png) in zip(axs, items):
        try:
            ax.imshow(mpimg.imread(png))
        except Exception:
            pass
        ax.set_title(label, fontsize=8)
    fig.suptitle(title, fontsize=11)
    fig.tight_layout()
    fig.savefig(out_png, dpi=110, facecolor="white")
    plt.close(fig)


def export_candidates(folder, rows, order_mode, out_dir, per):
    """Раскладывает подходящие для статьи сборки по папкам категорий."""
    import shutil
    by = defaultdict(dict)
    for r in rows:
        by[r["file"]][r["strategy"]] = r
    qual = {}
    for f in by:
        try:
            qual[f] = name_quality(load_fusion_assembly(os.path.join(folder, f)))
        except Exception:
            qual[f] = 0.0
    def pick(strategy, cond, key):
        lst = [d[strategy] for d in by.values() if strategy in d and cond(d[strategy])]
        return sorted(lst, key=key)[:per]
    cats = [
        ("1_линейная_сборка_много_циклов_Бержа",
         "S3: класс L (собирается по одной детали), но много циклов Бержа — пример ложной тревоги простых критериев",
         pick("S3", lambda r: r["cls"] == "L" and r["mu_B"] >= 3, lambda r: (-qual[r["file"]], -r["mu_B"]))),
        ("2_непустое_ядро_N_X",
         "S2: непустое 2-ядро, классы N (через подсборки) или X (не стягивается) — показать ядро",
         pick("S2", lambda r: r["cls"] in ("N", "X"), lambda r: (-qual[r["file"]], r["core_edges"], r["n"]))),
        ("3_кольца_деталей",
         "S2: ядро только из баз по 2 детали — замкнутый контур деталей",
         pick("S2", lambda r: r.get("core_pairs_only") == 1, lambda r: (-qual[r["file"]], r["core_edges"]))),
        ("4_перебазирование_или_нет_баз_R_U",
         "S2: баз больше или меньше, чем нужно (классы R, U) — ошибки автоматического построения баз",
         pick("S2", lambda r: r["cls"] in ("R", "U") and r["n"] <= 20, lambda r: (-qual[r["file"]], r["n"]))),
    ]
    if os.path.exists(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(out_dir)
    summary = []
    for cat, descr, lst in cats:
        cdir = os.path.join(out_dir, cat)
        os.makedirs(cdir, exist_ok=True)
        sheet = []
        for k, r in enumerate(lst, 1):
            fn = os.path.join(folder, r["file"])
            src = os.path.dirname(fn)
            aid = os.path.basename(src)
            d = os.path.join(cdir, f"{k:02d}_{aid}")
            os.makedirs(d, exist_ok=True)
            for nm in ("assembly.png", "assembly.json"):
                if os.path.exists(os.path.join(src, nm)):
                    shutil.copy2(os.path.join(src, nm), os.path.join(d, nm))
            asm = load_fusion_assembly(fn)
            strat, nodes = build_strategies(asm, order_mode)
            lines = [f"Сборка: {aid}", f"Папка с исходными файлами: {src}", f"Категория: {descr}",
                     f"Качество имён деталей (доля осмысленных): {qual[r['file']]:.2f}", ""]
            lines.append("Детали (номер — имя):")
            lines += [f"  {i + 1} — {asm['parts'][p]['name']}" for i, p in enumerate(nodes)]
            for s_ in ("S2", "S3"):
                H = strat.get(s_)
                rr = by[r["file"]].get(s_)
                if H is None or rr is None:
                    continue
                pr = peel(H)
                draw_case(H, pr, os.path.join(d, f"гиперграф_{s_}.png"))
                with open(os.path.join(d, f"гиперграф_{s_}.json"), "w", encoding="utf-8") as fh:
                    json.dump(dict(parts=[asm["parts"][p]["name"] for p in nodes],
                                   bases=[[v + 1 for v in e] for e in H.edges]), fh, ensure_ascii=False, indent=1)
                seq = linear_sequence(H)
                lines += ["", f"=== Способ {s_} ===",
                          f"деталей {rr['n']}, баз {rr['m']}, δ = {rr['delta']}, μ_B = {rr['mu_B']}, μ2 = {rr['mu2']}, "
                          f"класс {rr['cls']}",
                          "базы: " + "; ".join("{" + ", ".join(str(v + 1) for v in e) + "}" for e in H.edges),
                          "2-ядро: " + ("; ".join("{" + ", ".join(str(v + 1) for v in H.edges[j]) + "}"
                                                  for j in pr.core_edges) or "пусто"),
                          "детали без баз: " + (", ".join(str(v + 1) for v in (pr.leftover if not pr.empty else pr.leftover[1:])) or "нет")]
                if seq:
                    lines.append("последовательность сборки: " + " → ".join(str(v + 1) for v, _ in seq))
            lines += ["", "ВОПРОСЫ ДЛЯ РУЧНОЙ ПРОВЕРКИ (откройте assembly.png и гиперграф_S2.png):",
                      "  1. Что это за изделие? Узнаваемо ли оно как механический узел?",
                      "  2. Совпадает ли число деталей на картинке с числом в списке? (одинаковые детали могли склеиться)",
                      "  3. Найденное 2-ядро — настоящая особенность конструкции (детали держат друг друга, нужна",
                      "     подсборка, замыкание контура), ошибка модели или артефакт автоматического построения баз?",
                      "  4. Подходит ли для рисунка в статье? (да / нет / запасной вариант)"]
            with open(os.path.join(d, "справка.txt"), "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
            sheet.append((f"{k:02d} {aid}  n={r['n']} {r['cls']}", os.path.join(d, "assembly.png")))
            summary.append(dict(category=cat, rank=k, assembly=aid, strategy=r["strategy"], n=r["n"], m=r["m"],
                                delta=r["delta"], mu_B=r["mu_B"], core_edges=r["core_edges"], cls=r["cls"],
                                name_quality=round(qual[r["file"]], 2), folder=d, selected_for_paper=""))
        contact_sheet(sheet, os.path.join(out_dir, f"обзор_{cat}.png"), descr)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "кандидаты.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0].keys()) if summary else ["category"], delimiter=";")
        w.writeheader()
        w.writerows(summary)
    note(f"\n### Кандидаты для статьи разложены в папку `{out_dir}`\n")
    for cat, descr, lst in cats:
        note(f"- `{cat}` — {len(lst)} сборок. {descr}.")
    note("\nВ каждой папке сборки: assembly.png (изделие), гиперграф_S2.png / гиперграф_S3.png (жирное и залитое — "
         "2-ядро), справка.txt (детали, базы, ядро, вопросы для проверки). Обзорные листы миниатюр — "
         "`обзор_*.png`; таблица всех кандидатов — `кандидаты.csv` (столбец selected_for_paper — для ваших отметок).")


def exp_real(folder, limit, order_mode, seed=5, cand_dir=None, per=20):
    note(f"\n## Э8. Реальные сборки Fusion 360 Gallery\n")
    files = sorted(glob.glob(os.path.join(folder, "**", "assembly.json"), recursive=True))
    if not files:
        note(f"В папке {folder} не найдено файлов assembly.json — эксперимент пропущен.")
        return
    note(f"Найдено сборок: {len(files)}.")
    # 1) разбор и фильтр
    good = []
    t0 = time.time()
    for k, fn in enumerate(files):
        try:
            asm = load_fusion_assembly(fn)
        except Exception as ex:          # битые файлы пропускаем
            continue
        if not asm["contacts"]:
            continue
        n = len(largest_component(list(asm["parts"]), asm["contacts"]))   # размер связной части по контактам
        if 6 <= n <= 40:
            sig = (n, len(asm["contacts"]), tuple(sorted(p["name"] for p in asm["parts"].values())))
            good.append((fn, asm, n, sig))
        if (k + 1) % 500 == 0:
            log(f"  разобрано {k + 1} файлов, подходящих {len(good)} ({time.time() - t0:.0f} с)")
    # удаляем дубликаты по составу деталей и делаем стратифицированную выборку
    seen, uniq = set(), []
    for g in good:
        if g[3] not in seen:
            seen.add(g[3])
            uniq.append(g)
    rng = random.Random(seed)
    groups = {"6–10": [], "11–20": [], "21–40": []}
    for g in uniq:
        groups["6–10" if g[2] <= 10 else "11–20" if g[2] <= 20 else "21–40"].append(g)
    sample = []
    for name, lst in groups.items():
        rng.shuffle(lst)
        sample += [(name, g) for g in (lst if limit <= 0 else lst[:max(1, limit // 3)])]
    note(f"Подходящих сборок (связная по контактам часть 6–40 деталей, без дублей): {len(uniq)}; "
         f"в выборке {len(sample)} (6–10: {sum(g == '6–10' for g, _ in sample)}, "
         f"11–20: {sum(g == '11–20' for g, _ in sample)}, 21–40: {sum(g == '21–40' for g, _ in sample)}). "
         f"Сопряжения (joints) есть в {sum(1 for _, g in sample if g[1]['joints'])} из них.")
    if not sample:
        return
    # 2) прогон ВГЦ
    rows = []
    for grp, (fn, asm, n, _) in sample:
        strat, nodes = build_strategies(asm, order_mode)
        Gc = Hypergraph(len(nodes), [[nodes.index(a), nodes.index(b)] for a, b in asm["contacts"]
                                     if a in nodes and b in nodes]) if nodes else None
        mu_graph = graph_mu(Gc) if Gc else None
        hdir = os.path.join(RES, "real_hypergraphs")
        os.makedirs(hdir, exist_ok=True)
        aid = os.path.basename(os.path.dirname(fn))
        for s, H in strat.items():
            if H is None or H.m == 0:
                continue
            with open(os.path.join(hdir, f"{aid}_{s}.json"), "w", encoding="utf-8") as fh:
                json.dump(dict(assembly=aid, strategy=s,
                               parts=[dict(no=i + 1, name=asm["parts"][p]["name"], id=p) for i, p in enumerate(nodes)],
                               bases=[[v + 1 for v in e] for e in H.edges]), fh, ensure_ascii=False, indent=1)
            t1 = time.perf_counter()
            pr = peel(H)
            ec = even_covers(H, pr.core_edges)
            t_vgc = (time.perf_counter() - t1) * 1e3
            c = components(H)
            delta = H.n - H.m - 1
            left = len(pr.leftover) - (1 if pr.empty else 0)
            if c > 1:
                cls = "D"
            elif delta > 0:
                cls = "U"
            elif delta < 0:
                cls = "R"
            elif pr.empty:
                cls = "L"
            elif left > 0:
                cls = "X"
            elif len(pr.core_edges) <= 16:
                C = core_hypergraph(H, pr)
                ok = C.n == C.m + 1 and safe_contractible(C)
                cls = "N" if ok else ("X" if ok is False else "?")
            else:
                cls = "?"
            rows.append(dict(file=os.path.relpath(fn, folder), group=grp, strategy=s, n=H.n, m=H.m, delta=delta,
                             components=c, mu_B=berge_mu(H), mu2=ec.mu2, core_edges=len(pr.core_edges),
                             core_vertices=len(pr.core_vertices), no_base=left, cls=cls,
                             core_pairs_only=int(bool(pr.core_edges) and all(len(H.edges[j]) == 2 for j in pr.core_edges)),
                             graph_cycles=int((mu_graph or 0) > 0), berge=int(berge_mu(H) > 0),
                             alpha=int(gyo_alpha_acyclic(H)), t_vgc_ms=round(t_vgc, 3)))
    save_csv("E8_real.csv", rows)
    if cand_dir:
        export_candidates(folder, rows, order_mode, cand_dir, per)
    # 3) сводка
    note("\nРаспределение классов по способам построения баз (доли):\n")
    note("| Способ | Сборок | L | N | X | R | U | D | ? | Медиана μ_B | Доля баз в ядре |")
    note("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for s in ("S1", "S2", "S3"):
        R_ = [r for r in rows if r["strategy"] == s]
        if not R_:
            continue
        k = len(R_)
        cnt = {c: sum(r["cls"] == c for r in R_) / k for c in "LNXRUD?"}
        mub = sorted(r["mu_B"] for r in R_)[k // 2]
        cf = sum(r["core_edges"] / max(r["m"], 1) for r in R_) / k
        note(f"| {s} | {k} | " + " | ".join(fmt(cnt[c], 2) for c in "LNXRUD?") + f" | {mub} | {fmt(cf, 2)} |")
    gc = [r for r in rows if r["strategy"] == "S3"]
    if gc:
        note(f"\nКритерий «циклы в графе контактов» сработал бы на {fmt(sum(r['graph_cycles'] for r in gc) / len(gc), 2)} "
             f"сборок, «циклы Бержа» (S3) — на {fmt(sum(r['berge'] for r in gc) / len(gc), 2)}; "
             f"доля линейно собираемых по ВГЦ (S3) — {fmt(sum(r['cls'] == 'L' for r in gc) / len(gc), 2)}.")
    s2c = [r for r in rows if r["strategy"] == "S2" and r["core_edges"] > 0]
    if s2c:
        note(f"\nУ способа S2 непустое 2-ядро в {len(s2c)} сборках; в {sum(r['core_pairs_only'] for r in s2c)} из них ядро "
             f"состоит только из баз по 2 детали — это «кольца» контактов (замкнутые контуры деталей), "
             f"в остальных есть многоточечные базы.")
    note("\n### Кандидаты для ручного разбора (откройте assembly.png в папке сборки и выберите узнаваемые изделия)\n")
    cats = [("а) линейная сборка (S3, класс L) при многих циклах Бержа",
             sorted([r for r in rows if r["strategy"] == "S3" and r["cls"] == "L"], key=lambda r: -r["mu_B"])),
            ("б) непустое 2-ядро (S2, классы N/X)",
             sorted([r for r in rows if r["strategy"] == "S2" and r["cls"] in ("N", "X")], key=lambda r: (r["core_edges"], r["n"]))),
            ("в) перебазирование или детали без баз (S2, классы R/U)",
             sorted([r for r in rows if r["strategy"] == "S2" and r["cls"] in ("R", "U")], key=lambda r: r["n"]))]
    for title, lst in cats:
        note(f"**{title}:** найдено {len(lst)}. Первые: " +
             ", ".join(f"`{os.path.dirname(r['file'])}` (n={r['n']}, μ_B={r['mu_B']}, ядро {r['core_edges']})" for r in lst[:8]) + "\n")
    note("Гиперграф любой сборки: `results/real_hypergraphs/<папка>_S2.json` (номера деталей и базы).\n")
    # 4) показательные случаи
    note("\n### Показательные сборки (проверьте их глазами в Fusion 360 или по картинкам из датасета)\n")
    picks = []
    s3 = [r for r in rows if r["strategy"] == "S3" and r["cls"] == "L"]
    if s3:
        picks.append(("а) собирается линейно, но много циклов Бержа", max(s3, key=lambda r: r["mu_B"])))
    s2 = [r for r in rows if r["strategy"] == "S2" and r["cls"] in ("N", "X") and r["core_edges"] >= 2]
    if s2:
        picks.append(("б) непустое 2-ядро", min(s2, key=lambda r: (r["core_edges"], r["n"]))))
    s_bad = [r for r in rows if r["cls"] in ("R", "U") or r["no_base"] > 0]
    if s_bad:
        picks.append(("в) нарушен баланс или есть детали без баз", min(s_bad, key=lambda r: r["n"])))
    for k, (title, r) in enumerate(picks, 1):
        fn = os.path.join(folder, r["file"])
        asm = load_fusion_assembly(fn)
        strat, nodes = build_strategies(asm, order_mode)
        H = strat[r["strategy"]]
        pr = peel(H)
        draw_case(H, pr, f"real_case_{k}.png")
        pngs = [x for x in [os.path.join(os.path.dirname(fn), "assembly.png")] if os.path.exists(x)] or \
            sorted(glob.glob(os.path.join(os.path.dirname(fn), "*.png")))
        names = [asm["parts"][p]["name"] for p in nodes]
        core = "; ".join("{" + ", ".join(f"{v + 1}" for v in H.edges[j]) + "}" for j in pr.core_edges) or "пусто"
        note(f"**{title}.** Файл `{r['file']}`, способ {r['strategy']}: деталей {r['n']}, баз {r['m']}, "
             f"δ = {r['delta']}, μ_B = {r['mu_B']}, класс {r['cls']}. 2-ядро: {core}. "
             f"Рисунок: `figures/real_case_{k}.png`" + (f"; изображение изделия: `{os.path.relpath(pngs[0], HERE)}`" if pngs else "") + ".")
        note("Детали: " + ", ".join(f"{i + 1} — {nm}" for i, nm in enumerate(names)) + "\n")


# ============================================================================ запуск
def main():
    ap = argparse.ArgumentParser(description="Все эксперименты статьи о гиперциклах")
    ap.add_argument("--quick", action="store_true", help="быстрый прогон (2–5 минут)")
    ap.add_argument("--full", action="store_true", help="объёмы как в статье (несколько часов)")
    ap.add_argument("--only", default="all", help="all или список через запятую: exhaustive,thresholds,models,"
                                                   "detection,localization,scaling,cases,real")
    ap.add_argument("--data", default=None, help="папка с распакованными сборками Fusion 360 (assembly.json)")
    ap.add_argument("--limit", type=int, default=0, help="сколько реальных сборок брать (0 — все подходящие)")
    ap.add_argument("--order", default="volume", choices=["volume", "tree"],
                    help="порядок деталей для способа S3: по объёму (крупные раньше) или по дереву сборки")
    ap.add_argument("--inspect", default=None, help="показать устройство assembly.json в папке и выйти")
    ap.add_argument("--collect", default=None, help="скопировать все assembly.json из папки в отдельную папку и выйти")
    ap.add_argument("--to", default=os.path.join(HERE, "grafs"), help="куда копировать для --collect (по умолчанию grafs)")
    ap.add_argument("--candidates", default=os.path.join(HERE, "candidates"),
                    help="папка, куда раскладываются подходящие для статьи сборки (по умолчанию candidates)")
    ap.add_argument("--per", type=int, default=20, help="сколько сборок класть в каждую категорию")
    a = ap.parse_args()
    if a.collect:
        collect(a.collect, a.to)
        return
    if a.inspect:
        inspect(a.inspect)
        return
    only = set(a.only.split(",")) if a.only != "all" else None
    run = lambda name: only is None or name in only
    Q, F = a.quick, a.full
    t0 = time.time()
    note("# Отчёт: эксперименты ВГЦ\n")
    note(f"Режим: {'быстрый' if Q else 'полный' if F else 'стандартный'}. Дата: {time.strftime('%Y-%m-%d %H:%M')}.")
    if run("cases"):
        exp_cases()
    if run("exhaustive"):
        exp_exhaustive(4 if Q else 6 if F else 5)
    if run("thresholds"):
        exp_thresholds(250 if Q else 4000 if F else 1000, 20 if Q else 50 if F else 60, 0.05 if Q else 0.025)
    if run("models"):
        exp_models([8, 10] if Q else [8, 10, 12, 14, 16] if F else [8, 10, 12, 14], 30 if Q else 400 if F else 100)
    if run("detection"):
        exp_detection(12, 30 if Q else 300 if F else 100)
    if run("localization"):
        exp_localization([12] if Q else [12, 16], 60 if Q else 400 if F else 150)
    if run("scaling"):
        exp_scaling([1000, 3000] if Q else [1000, 3000, 10000, 30000, 100000] if F else [1000, 3000, 10000, 30000])
    if run("real"):
        if a.data:
            exp_real(a.data, a.limit, a.order, cand_dir=a.candidates, per=a.per)
        else:
            note("\n## Э8. Реальные сборки — пропущено (не указана папка --data)\n")
    note(f"\nОбщее время: {time.time() - t0:.0f} с.")
    with open(os.path.join(HERE, "REPORT.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(REPORT) + "\n")
    log(f"\nГотово. Сводка: {os.path.join(HERE, 'REPORT.md')}; таблицы: {RES}; рисунки: {FIG}")


if __name__ == "__main__":
    main()
