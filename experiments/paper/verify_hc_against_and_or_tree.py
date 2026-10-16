# -*- coding: utf-8 -*-
"""
Проверка реконструкции гиперграфа H_c (рис. 14 автореферата А.Н. Божко, 2018) по И–ИЛИ-дереву
разрезаний того же гиперграфа (рис. 15). Разрезание (A, B) — удаление одной базы, после которого
гиперграф распадается на две части, каждая из которых является s-гиперграфом.
Сравниваются три прочтения рисунка; совпадение с рис. 15 даёт только вариант с базой {4, 5, 8}.
"""
from hypercycles import Hypergraph, components, contractible

# Разрезания, видимые на рис. 15 [2] (меньшая часть каждого разрезания)
FIG15 = {
    (1, 2, 3, 4, 5, 6, 7, 8): {(1,), (3,), (6,), (7,), (1, 2, 6, 7)},
    (3, 4, 5, 8): {(3,)},
    (2, 4, 5, 8): {(2,), (4,)},
    (4, 5, 8): {(4,)},
    (2, 3, 4, 5, 7, 8): {(7,), (2, 7), (3,)},
}
READINGS = {
    "база {4,8} (контур вокруг 8 и 4)": [(1, 2), (2, 6), (2, 7), (2, 5), (5, 8), (4, 8), (3, 4, 8)],
    "база {4,5,8} (нижний контур)": [(1, 2), (2, 6), (2, 7), (2, 5), (5, 8), (4, 5, 8), (3, 4, 8)],
    "базы {4,8} и {4,5,8}": [(1, 2), (2, 6), (2, 7), (2, 5), (5, 8), (4, 8), (4, 5, 8), (3, 4, 8)],
}


def sub(E, S):
    S = sorted(S)
    idx = {v: i for i, v in enumerate(S)}
    return Hypergraph(len(S), [[idx[v] for v in e] for e in E if set(e) <= set(S)])


def is_s(E, S):
    if len(S) == 1:
        return True
    H = sub(E, S)
    return H.n == H.m + 1 and components(H) == 1 and contractible(H) is not None


def cuts(E, S):
    Es = [e for e in E if set(e) <= set(S)]
    out = set()
    for r in Es:
        par = {v: v for v in S}

        def f(a):
            while par[a] != a:
                a = par[a]
            return a
        for e in Es:
            if e is r:
                continue
            for v in e[1:]:
                par[f(v)] = f(e[0])
        comps = {}
        for v in S:
            comps.setdefault(f(v), []).append(v)
        if len(comps) == 2:
            A, B = comps.values()
            if is_s(E, A) and is_s(E, B):
                out.add(tuple(sorted(min(A, B, key=lambda t: (len(t), t)))))
    return out


if __name__ == "__main__":
    for name, E in READINGS.items():
        ok = all(cuts(E, S) == ref for S, ref in FIG15.items())
        print(f"{name:36s}: {'СОВПАДАЕТ с рис. 15' if ok else 'не совпадает'}")
        for S, ref in FIG15.items():
            c = cuts(E, S)
            if c != ref:
                print(f"     узел {S}: получено {sorted(c)}, на рис. 15 {sorted(ref)}")
