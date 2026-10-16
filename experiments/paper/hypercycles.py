# -*- coding: utf-8 -*-
"""
hypercycles.py — верификация гиперграфовых моделей сборки и поиск гиперциклов.

Гиперграф H = (X, R): вершины X = {0..n-1} — детали, рёбра R — комплекты сборочных баз
(гиперграф связей по А.Н. Божко). Реализованы три уровня гиперциклов:

  1. Циклы Бержа            — циклы длины >= 4 в графе инцидентности (графе Кёнига) K(H);
                               мера: mu_B = sum(|r|-1) - |X| + c (цикломатическое число K(H)).
  2. Блокирующий гиперцикл  — 2-ядро: непустое S ⊆ R, в котором каждая вершина из ∪S
                               имеет степень >= 2; находится «очисткой» (peeling) за O(sum|r|).
                               Для связного H с |X| = |R| + 1: 2-ядро пусто <=> H линейно стягиваем
                               (теорема 5 А.Н. Божко); обратный порядок очистки = линейная
                               последовательность сборки.
  3. Чётный гиперцикл       — чётное покрытие: S ⊆ R, в котором каждая вершина покрыта чётное число
                               раз; S = ядро матрицы инцидентности над GF(2), mu_2 = |R| - rank_2(B).

Иерархия: чётное покрытие ⇒ 2-ядро ⇒ цикл Бержа.

Дополнительно: точная (переборная) проверка стягиваемости нормальными стягиваниями,
линейной стягиваемости, alpha-ацикличности (GYO).

Только стандартная библиотека Python 3.8+.
"""
from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


# ----------------------------------------------------------------------------- модель
class Hypergraph:
    """Гиперграф с n вершинами 0..n-1 и списком рёбер (кортежи вершин, |r| >= 1)."""

    def __init__(self, n: int, edges: Sequence[Sequence[int]], names: Optional[List[str]] = None):
        self.n = int(n)
        self.edges: List[Tuple[int, ...]] = [tuple(sorted(set(e))) for e in edges]
        for e in self.edges:
            for v in e:
                if not 0 <= v < self.n:
                    raise ValueError(f"вершина {v} вне диапазона 0..{self.n-1}")
        self.names = names or [str(i + 1) for i in range(self.n)]
        self.inc: List[List[int]] = [[] for _ in range(self.n)]  # вершина -> индексы рёбер
        for j, e in enumerate(self.edges):
            for v in e:
                self.inc[v].append(j)

    @property
    def m(self) -> int:
        return len(self.edges)

    @property
    def size(self) -> int:
        """Объём модели: сумма мощностей рёбер (число инциденций)."""
        return sum(len(e) for e in self.edges)

    def degree(self, v: int) -> int:
        return len(self.inc[v])

    def edge_label(self, j: int) -> str:
        return "{" + ", ".join(self.names[v] for v in self.edges[j]) + "}"

    def __repr__(self) -> str:
        return f"Hypergraph(n={self.n}, m={self.m}, edges={[self.edge_label(j) for j in range(self.m)]})"


# --------------------------------------------------------------- связность (граф Кёнига)
def components(H: Hypergraph) -> int:
    """Число компонент связности H (изолированные вершины считаются компонентами)."""
    parent = list(range(H.n))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for e in H.edges:
        for v in e[1:]:
            ra, rb = find(e[0]), find(v)
            if ra != rb:
                parent[ra] = rb
    return len({find(v) for v in range(H.n)})


def berge_mu(H: Hypergraph) -> int:
    """Цикломатическое число графа инцидентности: mu_B = sum(|r|-1) - n + c.
    mu_B > 0 <=> в H есть цикл Бержа (рёбра различны как объекты, повторы рёбер допускаются)."""
    return sum(len(e) - 1 for e in H.edges) - H.n + components(H)


def berge_girth(H: Hypergraph, limit_sources: Optional[int] = None) -> Optional[Tuple[int, List[int]]]:
    """Кратчайший цикл Бержа (длина = число рёбер цикла) через BFS в графе Кёнига.
    Возвращает (длина, последовательность узлов K(H)); узлы < n — вершины, >= n — рёбра.
    Сложность O(n * sum|r|)."""
    n = H.n
    N = n + H.m
    adj: List[List[int]] = [[] for _ in range(N)]
    for j, e in enumerate(H.edges):
        for v in e:
            adj[v].append(n + j)
            adj[n + j].append(v)
    best: Optional[Tuple[int, List[int]]] = None
    sources = range(n) if limit_sources is None else range(min(n, limit_sources))
    for s in sources:
        dist = {s: 0}
        par = {s: -1}
        dq = deque([s])
        found = False
        while dq and not found:
            u = dq.popleft()
            for w in adj[u]:
                if w not in dist:
                    dist[w] = dist[u] + 1
                    par[w] = u
                    dq.append(w)
                elif par[u] != w:
                    L = dist[u] + dist[w] + 1  # длина цикла в K(H) (чётна)
                    if best is None or L // 2 < best[0]:
                        # восстановить цикл
                        pu, pw = [u], [w]
                        while par[pu[-1]] != -1:
                            pu.append(par[pu[-1]])
                        while par[pw[-1]] != -1:
                            pw.append(par[pw[-1]])
                        # общий предок
                        su = set(pu)
                        lca = next(x for x in pw if x in su)
                        cyc = pu[: pu.index(lca) + 1][::-1] + pw[: pw.index(lca)]
                        best = (L // 2, cyc)
                    found = True
                    break
    return best


def fundamental_berge_cycles(H: Hypergraph) -> List[List[int]]:
    """Базис пространства циклов графа Кёнига: по одному циклу на каждую хорду остовного леса.
    Число циклов равно mu_B. Узлы < n — вершины, >= n — рёбра."""
    n = H.n
    N = n + H.m
    adj: List[List[int]] = [[] for _ in range(N)]
    for j, e in enumerate(H.edges):
        for v in e:
            adj[v].append(n + j)
            adj[n + j].append(v)
    par = [-2] * N
    depth = [0] * N
    tree = set()
    for root in range(N):
        if par[root] != -2:
            continue
        par[root] = -1
        dq = deque([root])
        while dq:
            u = dq.popleft()
            for w in adj[u]:
                if par[w] == -2:
                    par[w] = u
                    depth[w] = depth[u] + 1
                    tree.add((min(u, w), max(u, w)))
                    dq.append(w)
    cycles = []
    seen = set()
    for u in range(N):
        for w in adj[u]:
            key = (min(u, w), max(u, w))
            if key in tree or key in seen:
                continue
            seen.add(key)
            a, b = u, w
            pa, pb = [a], [b]
            while a != b:
                if depth[a] >= depth[b]:
                    a = par[a]
                    pa.append(a)
                else:
                    b = par[b]
                    pb.append(b)
            cycles.append(pa + pb[:-1][::-1])
    return cycles


# ------------------------------------------------------- уровень 2: 2-ядро (очистка)
@dataclass
class PeelResult:
    core_edges: List[int]                 # рёбра 2-ядра (блокирующего гиперцикла)
    core_vertices: List[int]              # вершины 2-ядра
    leftover: List[int]                   # вершины вне ядра, оставшиеся без рёбер
    order: List[Tuple[int, int]] = field(default_factory=list)  # (вершина, ребро) в порядке очистки

    @property
    def empty(self) -> bool:
        return not self.core_edges


def peel(H: Hypergraph, root: Optional[int] = None) -> PeelResult:
    """Очистка: пока есть вершина степени 1, удалить её вместе с единственным ребром.
    Остаток — единственное максимальное 2-ядро (не зависит от порядка). Время O(sum|r|).
    root — базовая деталь, которую запрещено удалять (проверка сборки «от базовой детали»)."""
    deg = [len(H.inc[v]) for v in range(H.n)]
    alive_e = [True] * H.m
    alive_v = [True] * H.n
    ptr = [0] * H.n
    dq = deque(v for v in range(H.n) if deg[v] == 1)
    order: List[Tuple[int, int]] = []
    while dq:
        v = dq.popleft()
        if not alive_v[v] or deg[v] != 1 or v == root:
            continue
        # найти единственное живое ребро вершины v (амортизированно O(deg))
        lst = H.inc[v]
        while not alive_e[lst[ptr[v]]]:
            ptr[v] += 1
        j = lst[ptr[v]]
        alive_e[j] = False
        alive_v[v] = False
        order.append((v, j))
        for w in H.edges[j]:
            deg[w] -= 1
            if alive_v[w] and deg[w] == 1:
                dq.append(w)
    core_e = [j for j in range(H.m) if alive_e[j]]
    core_v = sorted({v for j in core_e for v in H.edges[j]})
    cv = set(core_v)
    leftover = [v for v in range(H.n) if alive_v[v] and v not in cv]
    return PeelResult(core_e, core_v, leftover, order)


def linear_sequence(H: Hypergraph, pr: Optional[PeelResult] = None,
                    root: Optional[int] = None) -> Optional[List[Tuple[int, Optional[int]]]]:
    """Линейная последовательность сборки (деталь, база) — обращённый порядок очистки.
    Существует, если H связен, |X| = |R| + 1 и 2-ядро пусто. Иначе None.
    root — заданная базовая деталь (первая в последовательности)."""
    pr = pr if (pr is not None and root is None) else peel(H, root)
    if not pr.empty or H.n != H.m + 1 or components(H) != 1:
        return None
    first = pr.leftover[0]
    return [(first, None)] + [(v, j) for v, j in reversed(pr.order)]


# --------------------------------------------- уровень 3: чётные покрытия над GF(2)
@dataclass
class EvenCoverResult:
    rank: int
    mu2: int                       # размерность пространства чётных покрытий
    basis: List[int]               # базис ядра: битовые маски по рёбрам


def even_covers(H: Hypergraph, edges_subset: Optional[Sequence[int]] = None) -> EvenCoverResult:
    """Гауссово исключение над GF(2) на битовых масках (целые числа Python как битсеты).
    Столбец ребра j — маска вершин; комбинация столбцов с нулевой суммой — чётное покрытие."""
    idx = list(range(H.m)) if edges_subset is None else list(edges_subset)
    pivots: Dict[int, Tuple[int, int]] = {}  # старший бит -> (вектор, комбинация)
    kernel: List[int] = []
    for j in idx:
        vec = 0
        for v in H.edges[j]:
            vec ^= 1 << v
        comb = 1 << j
        while vec:
            hb = vec.bit_length() - 1
            if hb in pivots:
                pv, pc = pivots[hb]
                vec ^= pv
                comb ^= pc
            else:
                pivots[hb] = (vec, comb)
                break
        if vec == 0:
            kernel.append(comb)
    return EvenCoverResult(rank=len(pivots), mu2=len(kernel), basis=kernel)


def min_even_cover(ec: EvenCoverResult, max_enum_dim: int = 18) -> Optional[int]:
    """Чётное покрытие минимального числа рёбер: полный перебор при dim <= max_enum_dim,
    иначе — лучший элемент базиса и попарных сумм (эвристика)."""
    B = ec.basis
    if not B:
        return None
    d = len(B)
    if d <= max_enum_dim:
        best = None
        # перебор кодом Грея
        cur = 0
        for i in range(1, 1 << d):
            bit = (i & -i).bit_length() - 1
            cur ^= B[bit]
            if cur and (best is None or bin(cur).count("1") < bin(best).count("1")):
                best = cur
        return best
    cand = list(B) + [a ^ b for k, a in enumerate(B) for b in B[k + 1:]]
    return min((c for c in cand if c), key=lambda c: bin(c).count("1"))


def mask_to_list(mask: int) -> List[int]:
    out, j = [], 0
    while mask:
        if mask & 1:
            out.append(j)
        mask >>= 1
        j += 1
    return out


# ----------------------------------------------- стягиваемость (точный перебор)
def _blocks(n: int, edges: List[Tuple[int, ...]], contracted: int) -> List[int]:
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    j = 0
    c = contracted
    while c:
        if c & 1:
            e = edges[j]
            r0 = find(e[0])
            for v in e[1:]:
                rv = find(v)
                if rv != r0:
                    parent[rv] = r0
        c >>= 1
        j += 1
    return [find(v) for v in range(n)]


def contractible(H: Hypergraph, linear: bool = False, max_states: int = 2_000_000) -> Optional[List[int]]:
    """Поиск последовательности нормальных стягиваний (по А.Н. Божко) до точки.
    Нормальное стягивание: ребро, касающееся ровно двух блоков; после слияния ни одно
    другое нестянутое ребро не должно выродиться в петлю (иначе шаг удалил бы > 1 ребра).
    linear=True: один из двух сливаемых блоков обязан быть одиночной деталью.
    Возвращает порядок рёбер или None. Состояние = маска стянутых рёбер (мемоизация тупиков)."""
    n, edges, m = H.n, H.edges, H.m
    if n != m + 1:
        return None
    full = (1 << m) - 1
    dead = set()
    path: List[int] = []
    counter = [0]

    def dfs(state: int) -> bool:
        if state == full:
            return True
        if state in dead:
            return False
        counter[0] += 1
        if counter[0] > max_states:
            raise RuntimeError("превышен лимит состояний")
        blk = _blocks(n, edges, state)
        size: Dict[int, int] = {}
        for b in blk:
            size[b] = size.get(b, 0) + 1
        for j in range(m):
            if state >> j & 1:
                continue
            bs = {blk[v] for v in edges[j]}
            if len(bs) != 2:
                continue
            if linear and min(size[b] for b in bs) != 1:
                continue
            a, b = tuple(bs)
            ok = True
            for k in range(m):
                if k == j or state >> k & 1:
                    continue
                bk = {a if blk[v] == b else blk[v] for v in edges[k]}
                if len(bk) == 1:
                    ok = False
                    break
            if not ok:
                continue
            path.append(j)
            if dfs(state | (1 << j)):
                return True
            path.pop()
        dead.add(state)
        return False

    return list(path) if dfs(0) else None


def contractible_greedy(H: Hypergraph) -> Optional[List[int]]:
    """Точная проверка стягиваемости за полиномиальное время (утверждение 5 статьи).
    Пока есть нестянутые рёбра, стягивается любое ребро, касающееся ровно двух блоков. Если H — s-гиперграф,
    любой такой выбор сохраняет стягиваемость (по субмодулярности функции n − число блоков), поэтому
    остановка жадного процесса доказывает нестягиваемость. Ребро внутри одного блока («петля») не может
    стать нормальным, и модель тогда тоже нестягиваема. Возвращает порядок рёбер или None; время O(m·N)."""
    n, edges, m = H.n, H.edges, H.m
    if n != m + 1:
        return None
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    remaining = list(range(m))
    order: List[int] = []
    while remaining:
        rest: List[int] = []
        for j in remaining:
            roots = {find(v) for v in edges[j]}
            if len(roots) == 2:
                a, b = roots
                parent[a] = b
                order.append(j)
            else:
                rest.append(j)
        if len(rest) == len(remaining):
            return None                      # ни одного нормального ребра: модель нестягиваема
        if any(len({find(v) for v in edges[j]}) == 1 for j in rest):
            return None                      # ребро целиком внутри блока — петля
        remaining = rest
    return order


# ------------------------------------------------------- alpha-ацикличность (GYO)
def gyo_alpha_acyclic(H: Hypergraph) -> bool:
    """Алгоритм Грэма–Ю–Озсойоглу: удалять вершины, входящие ровно в одно ребро, и рёбра,
    содержащиеся в других рёбрах. alpha-ацикличен <=> остаётся не более одного (пустого) ребра."""
    E = [set(e) for e in H.edges]
    changed = True
    while changed:
        changed = False
        cnt: Dict[int, int] = {}
        for e in E:
            for v in e:
                cnt[v] = cnt.get(v, 0) + 1
        for e in E:
            rm = {v for v in e if cnt[v] == 1}
            if rm:
                e -= rm
                changed = True
        newE = []
        for i, e in enumerate(E):
            if not e:
                changed = True
                continue
            contained = any((i != k and e <= f and (e != f or k < i)) for k, f in enumerate(E))
            if contained:
                changed = True
                continue
            newE.append(e)
        E = newE
    return len(E) <= 1


# ------------------------------------------------------------------ верификация
@dataclass
class Report:
    n: int
    m: int
    components: int
    balance: int            # delta = |X| - |R| - 1 (условие (2): delta = 0)
    mu_B: int
    berge_girth: Optional[int]
    core_edges: int
    core_vertices: int
    leftover_extra: int     # детали без собственной базы (локальная недоопределённость)
    core_balance: Optional[int]
    mu2: int
    min_even: Optional[int]
    alpha_acyclic: Optional[bool]
    linear_seq: Optional[List[Tuple[int, Optional[int]]]]
    contractible: Optional[bool]
    verdict: str


def verify(H: Hypergraph, exact_contraction: bool = True, girth: bool = True,
           alpha: bool = True) -> Report:
    """Алгоритм ВГЦ: верификация гиперграфа связей по гиперциклам."""
    c = components(H)
    delta = H.n - H.m - 1
    muB = berge_mu(H)
    g = berge_girth(H)[0] if (girth and muB > 0) else None
    pr = peel(H)
    if pr.empty:
        extra = max(len(pr.leftover) - 1, 0)
        core_bal = None
    else:
        extra = len(pr.leftover)
        core_bal = len(pr.core_vertices) - len(pr.core_edges) - 1
    ec = even_covers(H, pr.core_edges)          # чётные покрытия лежат внутри 2-ядра
    me = min_even_cover(ec)
    seq = linear_sequence(H, pr)
    cont: Optional[bool] = None
    if seq is not None:
        cont = True
    elif exact_contraction and delta == 0 and c == 1:
        cont = contractible_greedy(H) is not None   # утверждение 5: жадно, за полиномиальное время
    # классификация
    if c > 1:
        verdict = "D: несвязная модель (нескоординированные фрагменты)"
    elif delta < 0:
        verdict = "R: перебазирование (|X| < |R|+1)"
    elif delta > 0:
        verdict = "U: недоопределённость (|X| > |R|+1)"
    elif seq is not None:
        verdict = "L: s-гиперграф, линейная сборка"
    elif cont:
        verdict = "N: s-гиперграф, только нелинейная сборка (нужны подсборки)"
    elif cont is False:
        verdict = "X: баланс (2) выполнен, но модель не стягивается (локальные дефекты)"
    else:
        verdict = "?: 2-ядро непусто, точная проверка не выполнялась"
    return Report(H.n, H.m, c, delta, muB, g, len(pr.core_edges), len(pr.core_vertices), extra,
                  core_bal, ec.mu2, (bin(me).count("1") if me else None),
                  (gyo_alpha_acyclic(H) if alpha else None), seq, cont, verdict)


# ------------------------------------------------------------- генераторы
def random_uniform(n: int, m: int, k: int, rng: random.Random) -> Hypergraph:
    """Случайный k-однородный гиперграф: m рёбер, каждое — случайное k-подмножество."""
    return Hypergraph(n, [rng.sample(range(n), k) for _ in range(m)])


def _size(rng: random.Random, probs=(0.55, 0.30, 0.15)) -> int:
    x = rng.random()
    acc = 0.0
    for s, p in zip((2, 3, 4), probs):
        acc += p
        if x < acc:
            return s
    return 4


def random_linear_design(n: int, rng: random.Random) -> Hypergraph:
    """Корректная линейная конструкция: каждая новая деталь базируется по 1..3 ранее установленным."""
    edges = []
    for k in range(1, n):
        s = min(_size(rng), k + 1)
        edges.append([k] + rng.sample(range(k), s - 1))
    return Hypergraph(n, edges)


def random_hierarchical_design(n: int, rng: random.Random) -> Hypergraph:
    """Корректная иерархическая конструкция: случайное слияние подсборок A и B,
    база соединения содержит детали обеих подсборок. Всегда s-гиперграф."""
    blocks = [[v] for v in range(n)]
    edges = []
    while len(blocks) > 1:
        i, j = rng.sample(range(len(blocks)), 2)
        A, B = blocks[i], blocks[j]
        s = _size(rng)
        a = rng.randint(1, min(len(A), s - 1))
        b = min(len(B), s - a)
        e = rng.sample(A, a) + rng.sample(B, max(b, 1))
        edges.append(e)
        if len(A) < len(B):
            A, B = B, A
        A.extend(B)                      # слияние подсборок (меньшая присоединяется к большей)
        hi, lo = max(i, j), min(i, j)
        last = blocks.pop()              # удаление за O(1): перестановка с последним
        if hi < len(blocks):
            blocks[hi] = last
        blocks[lo] = A
    return Hypergraph(n, edges)


def inject_defect(H: Hypergraph, rng: random.Random) -> Hypergraph:
    """Ошибка проектирования при сохранении баланса (2): в одну базу ошибочно включена деталь,
    которая в реальной конструкции не участвует в базировании (ссылка на «чужую» поверхность)."""
    edges = [list(e) for e in H.edges]
    for _ in range(50):
        j = rng.randrange(len(edges))
        v = rng.randrange(H.n)
        if v not in edges[j] and len(edges[j]) < 5:
            edges[j].append(v)
            return Hypergraph(H.n, edges)
    return Hypergraph(H.n, edges)


def random_balanced(n: int, rng: random.Random) -> Hypergraph:
    """Случайный связный гиперграф с |R| = |X| - 1 и рёбрами мощности 2..4 («без замысла»)."""
    while True:
        H = Hypergraph(n, [rng.sample(range(n), _size(rng)) for _ in range(n - 1)])
        if components(H) == 1:
            return H


# ------------------------------------------------------------ примеры из [2]
HC_BASES = [(1, 2), (2, 6), (2, 7), (2, 5), (5, 8), (4, 5, 8), (3, 4, 8)]


def example_shaft_mount() -> Hypergraph:
    """Гиперграф H_c узла крепления вала (рис. 14 автореферата А.Н. Божко, 2018).
    Прочтение рисунка подтверждено: множество разрезаний этого гиперграфа во всех проверенных узлах
    совпадает с И–ИЛИ-деревом разрезаний (рис. 15 там же); альтернативные прочтения
    ({4,8}+{3,4,8}, {4,8}+{3,4,5,8}, {4,8}+{4,5,8}+{3,4,8}) дают расхождения
    (см. verify_hc_against_and_or_tree.py)."""
    return Hypergraph(8, [[a - 1 for a in e] for e in HC_BASES])


def example_nonlinear() -> Hypergraph:
    """Конструкция А, Б, В, Г (рис. 4 автореферата): собирается только через подсборки."""
    return Hypergraph(4, [[0, 1], [2, 3], [0, 1, 2, 3]], names=["А", "Б", "В", "Г"])


if __name__ == "__main__":
    for name, H in [("H_c", example_shaft_mount()), ("АБВГ", example_nonlinear())]:
        r = verify(H)
        print(name, H)
        print("  ", r.verdict, "| mu_B =", r.mu_B, "| girth =", r.berge_girth,
              "| core =", r.core_edges, "| mu2 =", r.mu2, "| alpha =", r.alpha_acyclic)
        if r.linear_seq:
            print("   линейная последовательность:",
                  " -> ".join(H.names[v] + ("" if j is None else H.edge_label(j)) for v, j in r.linear_seq))
