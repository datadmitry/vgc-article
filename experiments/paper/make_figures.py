# -*- coding: utf-8 -*-
"""
Рисунки статьи (11 шт.). Требования журнала «Автоматизация в промышленности» и ГОСТ 2.105:
только чёрно-белая гамма (чёрный и оттенки серого), белый фон, надписи шрифтом с метрикой Arial,
обозначения частей рисунка «а)», «б)» … под каждой частью. Ширина 165 мм.
Форматы: .tif (300 dpi, без сжатия), .jpg (300 dpi), .pdf (вектор), .png (600 dpi для вёрстки).
Запуск: python3 make_figures.py [номера рисунков]
"""
import csv
import glob
import math
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
from matplotlib.patches import Ellipse, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle
from scipy.spatial import ConvexHull

from hypercycles import HC_BASES, example_shaft_mount

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "figures")
RES = os.path.join(HERE, "results")
os.makedirs(FIG, exist_ok=True)

plt.rcParams.update({
    "font.family": ["Liberation Sans", "DejaVu Sans"], "mathtext.fontset": "custom",
    "mathtext.rm": "Liberation Sans", "mathtext.it": "Liberation Sans:italic",
    "mathtext.bf": "Liberation Sans:bold", "font.size": 8.5, "axes.linewidth": 0.7,
    "lines.linewidth": 1.0, "axes.edgecolor": "black", "text.color": "black",
    "axes.labelcolor": "black", "xtick.color": "black", "ytick.color": "black",
    "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.direction": "in",
    "ytick.direction": "in", "savefig.facecolor": "white", "figure.facecolor": "white",
    "hatch.linewidth": 0.5, "legend.fontsize": 7.5,
})
W = 165 / 25.4
G1, G2, G3 = "0.35", "0.6", "0.86"   # оттенки серого
COMMA = mticker.FuncFormatter(lambda v, _: f"{v:g}".replace(".", ","))


def save(fig, name):
    for ext, dpi in (("png", 600), ("pdf", 300), ("jpg", 300), ("tif", 300)):
        kw = dict(dpi=dpi, bbox_inches="tight", pad_inches=0.03)
        if ext == "jpg":
            kw["pil_kwargs"] = {"quality": 95}
        if ext == "tif":
            kw["pil_kwargs"] = {"compression": None}
        fig.savefig(os.path.join(FIG, f"{name}.{ext}"), **kw)
    plt.close(fig)


def _noop(*a, **k):
    """Надписи вынесены в подрисуночный текст (требование: без текста на рисунке)."""
    return None


def sub(ax, text, y=-0.06):
    """Подпись части рисунка по ГОСТ: под изображением, по центру."""
    return None


def clean(ax, xl=None, yl=None):
    ax.set_aspect("equal")
    ax.axis("off")
    if xl:
        ax.set_xlim(*xl)
    if yl:
        ax.set_ylim(*yl)


def hull(ax, pts, r=0.18, ls="-", lw=0.9, fc="none", ec="black", z=1, alpha=1.0):
    """Контур гиперребра — выпуклая оболочка окружностей радиуса r вокруг вершин; заливка с прозрачностью."""
    from matplotlib.colors import to_rgba
    t = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    P = np.vstack([np.c_[x + r * np.cos(t), y + r * np.sin(t)] for x, y in pts])
    h = ConvexHull(P)
    face = to_rgba(fc, alpha) if fc != "none" else "none"
    ax.add_patch(Polygon(P[h.vertices], closed=True, fill=(fc != "none"), facecolor=face, edgecolor=ec,
                         linestyle=ls, linewidth=lw, zorder=z, joinstyle="round"))


# Единый стиль баз из трёх и более деталей: (тип линии, заливка, прозрачность, радиус)
ESTYLE = {(3, 4, 8): ("-", "0.55", 0.22, 0.30), (4, 5, 8): ((0, (4, 2)), "0.35", 0.22, 0.24),
          ("А", "Б", "В", "Г"): ((0, (4, 2)), "0.55", 0.18, 0.26), (1, 2, 6): ("-", "0.45", 0.35, 0.30)}


def node(ax, x, y, label=None, dx=0.0, dy=0.24, fill="black", s=22, fs=8.5, z=6, ec="black"):
    ax.scatter([x], [y], s=s, c=fill, edgecolors=ec, linewidths=0.7, zorder=z)
    if label is not None:
        ax.text(x + dx, y + dy, label, ha="center", va="center", fontsize=fs, zorder=z + 1)


def seg(ax, a, b, lw=1.0, ls="-", c="black", z=2):
    ax.plot([a[0], b[0]], [a[1], b[1]], color=c, lw=lw, ls=ls, zorder=z, solid_capstyle="round")


def arrow(ax, a, b, lw=0.8, c="black", ms=7, z=3, rad=0.0):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=ms, color=c, lw=lw, zorder=z,
                                 connectionstyle=f"arc3,rad={rad}", shrinkA=4, shrinkB=4))


# ============================================================================ рис. 1
def fig1():
    fig = plt.figure(figsize=(W, 2.2))
    gs = fig.add_gridspec(1, 4, width_ratios=[1.4, 0.95, 1.05, 1.05], wspace=0.18)
    ax = fig.add_subplot(gs[0])
    ax.add_patch(Polygon([(0, 0), (6, 0), (6, 1.0), (0.9, 1.0), (0.9, 3.0), (0, 3.0)], closed=True,
                         fc="white", ec="black", lw=1.0, hatch="////"))
    ax.add_patch(Rectangle((0.9, 1.0), 2.4, 1.1, fc="white", ec="black", lw=1.0, hatch="\\\\\\\\"))
    ax.add_patch(Rectangle((3.3, 1.0), 2.2, 1.5, fc="white", ec="black", lw=1.0, hatch="xx"))
    for a, b in [((0.9, 1.0), (3.3, 1.0)), ((0.9, 1.0), (0.9, 2.1))]:
        seg(ax, a, b, lw=2.8, z=4)
    for a, b in [((3.3, 1.0), (5.5, 1.0)), ((3.3, 1.0), (3.3, 2.1))]:
        seg(ax, a, b, lw=2.8, c=G1, z=4)
    for (px, py), (tx, ty), t in [((0.45, 2.4), (1.4, 3.3), "1"), ((2.1, 1.55), (2.6, 3.3), "2"),
                                  ((4.4, 1.75), (4.4, 3.3), "3")]:
        seg(ax, (px, py), (tx, ty - 0.08), lw=0.5)
        seg(ax, (tx, ty - 0.08), (tx + 0.45, ty - 0.08), lw=0.5)
        ax.scatter([px], [py], s=5, c="black", zorder=6)
        ax.text(tx + 0.22, ty + 0.1, t, ha="center", fontsize=8.5)
    _noop(3.0, -0.4, "жирные линии — базовые поверхности", ha="center", fontsize=7)
    clean(ax, (-0.3, 6.3), (-0.7, 3.7))
    sub(ax, "а) узел из трёх деталей", y=0.0)
    P = {3: (0.0, 1.0), 2: (0.85, -0.25), 1: (-0.85, -0.25)}
    ax = fig.add_subplot(gs[1])
    for a, b in [(3, 2), (2, 1), (3, 1)]:
        seg(ax, P[a], P[b], lw=1.1)
    for v, p in P.items():
        node(ax, *p, str(v), *{3: (0, 0.3), 2: (0.33, 0), 1: (-0.33, 0)}[v])
    _noop(0, -0.8, "цикл, μ = 1", ha="center", fontsize=7.5)
    clean(ax, (-1.35, 1.35), (-1.15, 1.6))
    sub(ax, "б) граф связей", y=0.0)
    ax = fig.add_subplot(gs[2])
    hull(ax, [P[2], P[1]], r=0.13, lw=1.0)
    hull(ax, [P[3], P[2], P[1]], r=0.3, ls=(0, (4, 2)), lw=1.0)
    for v, p in P.items():
        node(ax, *p, str(v), *{3: (0, 0.68), 2: (0.62, 0), 1: (-0.62, 0)}[v])
    _noop(0, -0.8, "|X| = |R| + 1", ha="center", fontsize=7.5)
    clean(ax, (-1.35, 1.35), (-1.15, 1.6))
    sub(ax, "в) корректная модель", y=0.0)
    ax = fig.add_subplot(gs[3])
    for (a, b), ls in zip([(3, 2), (2, 1), (3, 1)], ["-", (0, (4, 2)), (0, (1, 1.5))]):
        hull(ax, [P[a], P[b]], r=0.14, ls=ls, lw=1.0)
    for v, p in P.items():
        node(ax, *p, str(v), *{3: (0, 0.56), 2: (0.56, 0), 1: (-0.56, 0)}[v])
    _noop(0, -0.8, "|X| < |R| + 1", ha="center", fontsize=7.5)
    clean(ax, (-1.35, 1.35), (-1.15, 1.6))
    sub(ax, "г) избыточная модель", y=0.0)
    save(fig, "fig01_product_graph_hypergraph")


# ============================================================================ рис. 2
def fig2():
    fig, axs = plt.subplots(2, 3, figsize=(W, 3.5))
    plt.subplots_adjust(wspace=0.06, hspace=0.08)
    P = {1: (0, 1.2), 2: (1.2, 1.2), 3: (2.4, 1.2), 4: (0, 0), 5: (1.2, 0), 6: (2.4, 0)}
    E = [(1, 2), (2, 3), (1, 4), (2, 5), (3, 6), (4, 5), (5, 6), (2, 6)]
    T = [(1, 2), (2, 3), (1, 4), (2, 5), (3, 6)]
    lb = lambda p: 0.27 if p[1] > 0.5 else -0.27
    ax = axs[0, 0]
    ax.add_patch(Polygon([P[1], P[2], P[5], P[4]], closed=True, fc=G3, ec="none", zorder=0))
    for e in E:
        seg(ax, P[e[0]], P[e[1]], lw=2.2 if e in T else 1.0, ls="-" if e in T else (0, (4, 2)))
    for v, p in P.items():
        node(ax, *p, str(v), dy=lb(p))
    _noop(1.2, -0.75, "μ = m − n + c = 8 − 6 + 1 = 3", ha="center", fontsize=7.5)
    clean(ax, (-0.5, 2.9), (-1.0, 1.6))
    sub(ax, "а) остов и хорды", y=0.0)
    ax = axs[0, 1]
    Q = {1: (0.4, 1.2), 2: (1.4, 1.2), 3: (1.4, 0.2), 4: (0.4, 0.2), 5: (2.4, 1.2), 6: (3.1, 1.6), 7: (3.1, 0.8),
         8: (-0.5, 0.2)}
    for e in [(1, 2), (2, 3), (3, 4), (4, 1)]:
        seg(ax, Q[e[0]], Q[e[1]], lw=2.2)
    for e in [(2, 5), (5, 6), (5, 7), (4, 8)]:
        seg(ax, Q[e[0]], Q[e[1]], lw=0.9, c=G2, ls=(0, (3, 2)))
    for v, p in Q.items():
        inc = v <= 4
        node(ax, *p, str(v), dy=0.27 if p[1] > 0.7 else -0.27, fill="black" if inc else "white",
             ec="black" if inc else G1)
    _noop(1.3, -0.65, "ядро {1, 2, 3, 4}", ha="center", fontsize=7.5)
    clean(ax, (-0.9, 3.5), (-1.0, 1.9))
    sub(ax, "б) 2-ядро графа", y=0.0)
    ax = axs[0, 2]
    R = {1: (0, 0), 2: (1.2, 0), 3: (2.4, 0), 4: (0.6, 1.1), 5: (1.8, 1.1)}
    EE = [(1, 2), (2, 5), (5, 3), (3, 2), (2, 4), (4, 1)]
    offs = [(0, -0.18), (0.17, 0.02), (0.2, 0.06), (0, -0.18), (-0.17, 0.02), (-0.2, 0.06)]
    for i, (a, b) in enumerate(EE):
        arrow(ax, R[a], R[b], lw=1.0, ms=8, rad=0.12 if i == 3 else 0)
        mx, my = (R[a][0] + R[b][0]) / 2, (R[a][1] + R[b][1]) / 2
        ax.text(mx + offs[i][0], my + offs[i][1], str(i + 1), fontsize=7, ha="center", va="center", color=G1)
    for v, p in R.items():
        node(ax, *p, str(v), dy=0.27 if p[1] > 0.5 else -0.27)
    _noop(1.2, -0.75, "все степени чётны", ha="center", fontsize=7.5)
    clean(ax, (-0.5, 2.9), (-1.0, 1.6))
    sub(ax, "в) эйлеров цикл", y=0.0)
    ax = axs[1, 0]
    ang = lambda i: 2 * math.pi * i / 6 + math.pi / 2
    S = {i: (1.1 * math.cos(ang(i)), 1.1 * math.sin(ang(i))) for i in range(6)}
    for a, b in [(0, 2), (1, 4), (3, 5)]:
        seg(ax, S[a], S[b], lw=0.8, c=G2)
    for i in range(6):
        seg(ax, S[i], S[(i + 1) % 6], lw=2.2)
    for i, p in S.items():
        node(ax, *p, str(i + 1), dx=0.3 * math.cos(ang(i)), dy=0.3 * math.sin(ang(i)))
    _noop(0, -1.85, "δ = 3 ≥ n/2: условие Дирака", ha="center", fontsize=7.5)
    clean(ax, (-1.9, 1.9), (-1.95, 1.55))
    sub(ax, "г) гамильтонов цикл", y=0.0)
    ax = axs[1, 1]
    for e in E:
        seg(ax, P[e[0]], P[e[1]], lw=0.9, c=G1)
    for e in [(2, 3), (3, 6), (5, 6), (2, 5)]:
        seg(ax, P[e[0]], P[e[1]], lw=2.2)
    ys = np.linspace(-0.4, 1.6, 60)
    ax.plot(1.8 + 0.12 * np.sin(ys * 3), ys, color="black", lw=1.0, ls=(0, (6, 2, 1, 2)))
    for v, p in P.items():
        node(ax, *p, str(v), dy=lb(p))
    _noop(1.2, -0.75, "2 пересечения цикла", ha="center", fontsize=7.5)
    clean(ax, (-0.5, 2.9), (-1.0, 1.75))
    sub(ax, "д) разрез и цикл", y=0.0)
    ax = axs[1, 2]
    D = {1: (0, 0.6), 2: (1.0, 1.25), 3: (1.0, -0.05), 4: (2.0, 0.6), 5: (3.0, 0.6)}
    ax.add_patch(Ellipse((1.0, 0.6), 1.0, 2.05, fc=G3, ec="black", lw=0.7, ls=(0, (3, 2)), zorder=0))
    for a, b, r in [(1, 2, 0), (1, 3, 0), (2, 3, 0.4), (3, 2, 0.4), (2, 4, 0), (3, 4, 0), (4, 5, 0)]:
        arrow(ax, D[a], D[b], rad=r, ms=8)
    for v, p in D.items():
        node(ax, *p, str(v), *({2: (0.3, 0.22), 3: (0.3, -0.24)}.get(v, (0.0, 0.27))))
    _noop(1.5, -0.8, "КСС {2, 3} = СЕ", ha="center", fontsize=7.5)
    clean(ax, (-0.5, 3.4), (-1.0, 1.75))
    sub(ax, "е) орграф предшествования", y=0.0)
    save(fig, "fig02_graph_cycles")


# ============================================================================ рис. 3
def draw_state(ax, pos, blocks, edges):
    bpos = {}
    for B in blocks:
        bpos[B] = (np.mean([pos[v][0] for v in B]), np.mean([pos[v][1] for v in B]))
    vb = {v: B for B in blocks for v in B}
    for e in edges:
        pts = sorted({bpos[vb[v]] for v in e})
        if len(pts) == 2:
            seg(ax, pts[0], pts[1], lw=1.4)
        else:
            st = ESTYLE.get(tuple(e), ((0, (4, 2)), "0.55", 0.2, 0.24))
            hull(ax, pts, r=st[3], ls=st[0], lw=0.9, fc=st[1], alpha=st[2])
    cx = np.mean([p[0] for p in pos.values()])
    cy = np.mean([p[1] for p in pos.values()])
    for B, p in bpos.items():
        big = len(B) > 1
        node(ax, *p, None, s=70 if big else 22, fill=G2 if big else "black")
        dx, dy = p[0] - cx, p[1] - cy
        L = math.hypot(dx, dy)
        dx, dy = (dx / L, dy / L) if L > 1e-6 else (0.0, 1.0)
        if big:
            dx, dy = 0.0, -1.0
        ax.text(p[0] + 0.6 * dx, p[1] + 0.6 * dy, "+".join(str(v) for v in B), ha="center", va="center",
                fontsize=7.5)


def fig3():
    fig, axs = plt.subplots(2, 4, figsize=(W, 3.1))
    plt.subplots_adjust(wspace=0.04, hspace=0.18)
    pos = {3: (0, 1.0), 8: (-0.85, 0.05), 4: (0.85, 0.05), 5: (0, -0.9)}
    E = [(5, 8), (4, 5, 8), (3, 4, 8)]
    seq = [([(3,), (4,), (5,), (8,)], E, "исходное состояние"),
           ([(3,), (4,), (5, 8)], E[1:], "стянута {5, 8}"),
           ([(3,), (4, 5, 8)], E[2:], "стянута {4, 5, 8}"),
           ([(3, 4, 5, 8)], [], "стянута {3, 4, 8}")]
    for k, (ax, (bl, ed, t)) in enumerate(zip(axs[0], seq)):
        draw_state(ax, pos, bl, ed)
        clean(ax, (-1.6, 1.6), (-1.5, 1.6))
        sub(ax, f"{'абвг'[k]}) {t}", y=0.0)
    pos2 = {"А": (-0.9, 0.5), "Б": (-0.9, -0.5), "В": (0.9, 0.5), "Г": (0.9, -0.5)}
    E2 = [("А", "Б"), ("В", "Г"), ("А", "Б", "В", "Г")]
    seq2 = [([("А",), ("Б",), ("В",), ("Г",)], E2, "исходное состояние"),
            ([("А", "Б"), ("В",), ("Г",)], E2[1:], "подсборка А+Б"),
            ([("А", "Б"), ("В", "Г")], E2[2:], "подсборка В+Г"),
            ([("А", "Б", "В", "Г")], [], "соединение подсборок")]
    for k, (ax, (bl, ed, t)) in enumerate(zip(axs[1], seq2)):
        draw_state(ax, pos2, bl, ed)
        clean(ax, (-1.6, 1.6), (-1.15, 1.2))
        sub(ax, f"{'деёж'[k]}) {t}", y=0.0)
    save(fig, "fig03_contraction")


# ============================================================================ рис. 4
HC_POS = {3: (0, 3.1), 8: (-0.55, 2.25), 4: (0.55, 2.25), 5: (0, 1.45), 2: (0, 0.7),
          7: (-0.8, 0.0), 1: (0, 0.0), 6: (0.8, 0.0)}


def hc_order(root=2):
    from hypercycles import linear_sequence
    H = example_shaft_mount()
    seq = linear_sequence(H, root=root - 1)
    return {v + 1: k + 1 for k, (v, _) in enumerate(seq)}


def draw_hc(ax, edges, style=None, nodefill=None, labels=True, numbers=None, faded=(), lscale=1.0, lover=None):
    """Гиперграф H_c: базы из 2 деталей — отрезки, из 3 и более — замкнутые контуры."""
    pos = HC_POS
    style = style or {}
    for e in edges:
        ec, ls, lw, fc = style.get(e, ("black", None, None, "none"))
        if len(e) == 2:
            seg(ax, pos[e[0]], pos[e[1]], lw=lw or 1.15, c=ec, ls=ls or "-")
        else:
            st = ESTYLE.get(tuple(e), ("-", "0.5", 0.2, 0.28))
            faded_e = fc == "none" and ec != "black"
            hull(ax, [pos[v] for v in e], r=st[3], ls=ls or st[0], lw=lw or 0.95, ec=ec,
                 fc="none" if faded_e else st[1], alpha=st[2])
    lab = {3: (0.0, 0.5), 8: (-0.55, 0.05), 4: (0.55, 0.05), 5: (0.36, -0.16), 2: (0.45, 0.06),
           7: (0, -0.45), 1: (0, -0.45), 6: (0, -0.45)}
    num = {3: (0.45, 0.32), 8: (-0.55, -0.3), 4: (0.55, -0.3), 5: (-0.42, -0.1), 2: (-0.4, 0.0),
           7: (-0.3, 0.18), 1: (0.28, 0.18), 6: (0.3, 0.18)}
    for v, p in pos.items():
        fill = (nodefill or {}).get(v, "black")
        ec = G2 if v in faded else "black"
        node(ax, *p, None, fill=fill, ec=ec, s=34 if fill not in ("black", "white") else 22)
        if labels:
            lx, ly = (lover or {}).get(v, (lab[v][0] * lscale, lab[v][1] * lscale))
            ax.text(p[0] + lx, p[1] + ly, str(v), ha="center", va="center", fontsize=8.5,
                    color=G2 if v in faded else "black")
        if numbers and v in numbers:
            ax.text(p[0] + num[v][0], p[1] + num[v][1], f"({numbers[v]})", fontsize=6.8, ha="center",
                    va="center", color=G1)


def fig4():
    H = example_shaft_mount()
    fig = plt.figure(figsize=(W, 3.0))
    gs = fig.add_gridspec(1, 2, width_ratios=[1, 1.75], wspace=0.06)
    ax = fig.add_subplot(gs[0])
    draw_hc(ax, [tuple(e) for e in HC_BASES], numbers=hc_order(2))
    clean(ax, (-1.35, 1.35), (-0.5, 3.75))
    sub(ax, "а) гиперграф $H_c$", y=0.0)
    ax = fig.add_subplot(gs[1])
    xs = {v: i for i, v in enumerate(range(1, 9))}
    ex = {j: 0.25 + j * 1.1 for j in range(H.m)}
    labels = [H.edge_label(j) for j in range(H.m)]
    j58, j458 = labels.index("{5, 8}"), labels.index("{4, 5, 8}")
    bold = {(5, j58), (8, j58), (5, j458), (8, j458)}
    for j, e in enumerate(H.edges):
        for v in e:
            hl = (v + 1, j) in bold
            seg(ax, (xs[v + 1], 1), (ex[j], 0), lw=2.4 if hl else 0.6, c="black" if hl else G1)
    for v in xs:
        node(ax, xs[v], 1, str(v), dy=0.14)
    for j in range(H.m):
        ax.scatter([ex[j]], [0], s=55, marker="s", c="white", edgecolors="black", linewidths=0.8, zorder=5)
        ax.text(ex[j], -0.13, labels[j], ha="center", va="top", fontsize=6.6)
    _noop(-0.6, 1, "детали $X$", fontsize=7.5, va="center", ha="right")
    _noop(-0.6, 0, "базы $R$", fontsize=7.5, va="center", ha="right")
    ax.set_xlim(-1.9, 7.6)
    ax.set_ylim(-0.45, 1.25)
    ax.axis("off")
    sub(ax, "б) граф Кёнига $K(H_c)$; выделен цикл Бержа 5–{5, 8}–8–{4, 5, 8}–5", y=0.0)
    save(fig, "fig04_shaft_mount")


# ============================================================================ рис. 5
def mini(ax, pts, edges, names=None, lab=None, radii=None, deg=None):
    styles = ["-", (0, (4, 2)), (0, (1, 1.5)), (0, (5, 2, 1, 2))]
    for i, e in enumerate(edges):
        r = (radii or [0.14 + 0.07 * i for i in range(len(edges))])[i]
        hull(ax, [pts[v] for v in e], r=r, ls=styles[i % 4], lw=0.9)
    for k, (x, y) in pts.items():
        dx, dy = (lab or {}).get(k, (0, 0.25))
        node(ax, x, y, (names or {}).get(k, str(k)), dx=dx, dy=dy)
        if False:
            ax.text(x + 0.12, y - 0.12, str(deg[k]), fontsize=6.5, color=G1, ha="left", va="top")


def fig5():
    fig = plt.figure(figsize=(W, 3.55))
    gs = fig.add_gridspec(2, 3, height_ratios=[1.05, 0.62], hspace=0.22, wspace=0.06)
    ax = fig.add_subplot(gs[0, 0])
    Pa = {4: (0, 0.95), 8: (-0.9, -0.35), 5: (0.9, -0.35)}
    mini(ax, Pa, [(5, 8), (4, 5, 8)], lab={4: (0, 0.66), 8: (-0.58, 0), 5: (0.58, 0)},
         radii=[0.12, 0.32])
    arrow(ax, (0.82, -0.22), (-0.82, -0.22), rad=0.5, lw=1.3, ms=9)
    arrow(ax, (-0.82, -0.48), (0.82, -0.48), rad=0.5, lw=1.3, ms=9)
    clean(ax, (-1.55, 1.55), (-1.55, 1.7))
    sub(ax, "а) цикл Бержа", y=0.0)
    ax = fig.add_subplot(gs[0, 1])
    mini(ax, {1: (0, 1.0), 2: (-1.0, 0.1), 3: (1.0, 0.1), 4: (0, -0.8)}, [(1, 2, 3), (1, 2, 4), (1, 3, 4)],
         lab={1: (0, 0.6), 2: (-0.52, 0), 3: (0.52, 0), 4: (0.5, -0.22)}, radii=[0.14, 0.22, 0.22],
         deg={1: 3, 2: 2, 3: 2, 4: 2})
    clean(ax, (-1.55, 1.55), (-1.45, 1.7))
    sub(ax, "б) блокирующий гиперцикл", y=0.0)
    ax = fig.add_subplot(gs[0, 2])
    mini(ax, {1: (-0.8, 0.5), 2: (-0.8, -0.35), 3: (0.8, 0.5), 4: (0.8, -0.35)}, [(1, 2), (3, 4), (1, 2, 3, 4)],
         names={1: "А", 2: "Б", 3: "В", 4: "Г"}, lab={1: (-0.5, 0), 2: (-0.5, 0), 3: (0.5, 0), 4: (0.5, 0)},
         radii=[0.12, 0.12, 0.3], deg={1: 2, 2: 2, 3: 2, 4: 2})
    _noop(0, -1.0, "{А,Б} ⊕ {В,Г} ⊕ {А,Б,В,Г} = ∅", ha="center", fontsize=7.5)
    clean(ax, (-1.55, 1.55), (-1.45, 1.35))
    sub(ax, "в) чётный гиперцикл", y=0.0)
    ax = fig.add_subplot(gs[1, :])
    boxes = [(0.0, 0.0, 10.0, 2.2, "Циклы Бержа: $\\mu_B > 0$ — норма многоточечного базирования (а)", "-"),
             (2.3, 0.15, 7.55, 1.55, "Блокирующие гиперциклы: $C(H) \\neq \\varnothing$ — нет линейной сборки (б)",
              (0, (4, 2))),
             (5.0, 0.3, 4.7, 0.85, "Чётные гиперциклы: $\\mu_2 > 0$ (в)", "-")]
    for x, y, w, h, t, ls in boxes:
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12", fill=False,
                                    ec="black", lw=0.9, ls=ls))
        ax.text(x + 0.15, y + h - 0.13, str([b[4] for b in boxes].index(t) + 1), fontsize=8.5, va="top")
    _noop(1.15, 0.7, "для графов\nуровни\nсовпадают", ha="center", va="center", fontsize=7, color=G1)
    ax.set_xlim(-0.1, 10.1)
    ax.set_ylim(-0.1, 2.3)
    ax.axis("off")
    sub(ax, "г) иерархия уровней", y=0.0)
    save(fig, "fig05_hypercycles")


# ============================================================================ рис. 6
def fig6():
    E = [tuple(e) for e in HC_BASES]
    gone = lambda: ("0.78", (0, (2, 2)), 0.8, "none")

    def frame(ax, removed_v, removed_e, mark=(), title=""):
        st = {e: gone() for e in removed_e}
        nf = {v: "white" for v in removed_v}
        nf.update({v: G2 for v in mark})
        draw_hc(ax, E, style=st, nodefill=nf, faded=removed_v, lscale=1.2)
        clean(ax, (-1.65, 1.65), (-0.75, 3.75))
        sub(ax, title, y=0.0)

    fig, axs = plt.subplots(1, 5, figsize=(W, 2.5))
    plt.subplots_adjust(wspace=0.0)
    frame(axs[0], (), (), mark=(1, 6, 7, 3), title="а) шаг 1")
    frame(axs[1], (1, 6, 7, 3), [(1, 2), (2, 6), (2, 7), (3, 4, 8)], mark=(4,),
          title="б) шаг 2")
    frame(axs[2], (1, 6, 7, 3, 4), [(1, 2), (2, 6), (2, 7), (3, 4, 8), (4, 5, 8)], mark=(8,),
          title="в) шаг 3")
    frame(axs[3], (1, 6, 7, 3, 4, 8, 5), E, title="г) итог: ядро пусто")
    ax = axs[4]
    E4 = [(1, 2), (2, 6), (2, 7), (2, 5), (5, 8), (3, 4, 8), (1, 2, 6)]
    pos = HC_POS
    st = {e: gone() for e in E4 if e not in ((1, 2), (2, 6), (1, 2, 6))}
    draw_hc(ax, E4, style=st,
            nodefill={v: "white" for v in (3, 5, 7, 8)} | {4: G1}, faded=(3, 5, 7, 8), lscale=1.2,
            lover={2: (-0.62, 0.12), 1: (-0.2, -0.62), 6: (0.2, -0.62)})
    _noop("без базы", xy=(pos[4][0] + 0.08, pos[4][1] + 0.08), xytext=(0.85, 3.3), fontsize=7,
                ha="center", arrowprops=dict(arrowstyle="-", lw=0.5))
    clean(ax, (-1.65, 1.65), (-0.75, 3.75))
    sub(ax, "д) вариант V4", y=0.0)
    save(fig, "fig06_peeling")


# ============================================================================ рис. 7
def fig7():
    fig, ax = plt.subplots(figsize=(W, 4.7))
    ax.set_xlim(0, 10.6)
    ax.set_ylim(-0.3, 11.2)
    ax.axis("off")

    def block(x, y, w, h, text, kind="proc", fs=7.4):
        if kind == "dec":
            ax.add_patch(Polygon([(x + w / 2, y + h), (x + w, y + h / 2), (x + w / 2, y), (x, y + h / 2)],
                                 closed=True, fill=False, ec="black", lw=0.9))
        elif kind == "term":
            ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={h / 2}", fill=False,
                                        ec="black", lw=0.9))
        elif kind == "io":
            s = 0.25
            ax.add_patch(Polygon([(x + s, y + h), (x + w, y + h), (x + w - s, y), (x, y)], closed=True,
                                 fill=False, ec="black", lw=0.9))
        else:
            ax.add_patch(Rectangle((x, y), w, h, fill=False, ec="black", lw=0.9))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, linespacing=1.2)

    def ar(a, b, t=None, tx=0.0, ty=0.0):
        ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="-|>", lw=0.8, color="black", mutation_scale=8,
                                                       shrinkA=0, shrinkB=0))
        if t:
            ax.text((a[0] + b[0]) / 2 + tx, (a[1] + b[1]) / 2 + ty, t, fontsize=7.2, ha="center", va="center")

    cx, w = 0.3, 6.0
    mid = cx + w / 2
    block(cx + 1.8, 10.35, w - 3.6, 0.65, "Начало", "term")
    block(cx, 9.15, w, 0.8, "Гиперграф связей H = (X, R) из гиперсети изделия [2];\nбазовая деталь x₀ (необязательно)",
          "io")
    block(cx, 7.95, w, 0.8, "1. Связность H обходом графа Кёнига K(H), O(N)")
    block(cx, 6.75, w, 0.8, "2. Баланс δ = |X| − |R| − 1 (теорема 1 [2])")
    block(cx, 5.55, w, 0.8, "3. Уровень 1: $\\mu_B$ по (3), кратчайший цикл Бержа")
    block(cx, 4.35, w, 0.8, "4. Уровень 2: очистка, 2-ядро C(H), детали без баз ℓ; O(N)")
    block(cx + 1.25, 2.75, w - 2.5, 1.2, "C(H) = ∅\nи δ = 0 ?", "dec")
    block(cx, 1.4, w, 0.8, "5. Уровень 3: GF(2) на рёбрах ядра, $\\mu_2$ по (4)")
    block(cx, 0.2, w, 0.8, "6. Точная проверка стягиваемости ядра (утверждение 4);\nлокализация дефектов по (5)")
    for y1, y2 in [(10.35, 9.95), (9.15, 8.75), (7.95, 7.55), (6.75, 6.35), (5.55, 5.15), (4.35, 3.95), (1.4, 1.0)]:
        ar((mid, y1), (mid, y2))
    ar((mid, 2.75), (mid, 2.2), "нет", tx=0.3)
    ox, ow = 7.0, 3.4
    block(ox, 7.95, ow, 0.8, "D: несвязная модель")
    block(ox, 6.75, ow, 0.8, "U: δ > 0, недоопределённость\nR: δ < 0, перебазирование", fs=7.0)
    block(ox, 2.95, ow, 0.8, "L: линейная сборка;\nсертификат — последовательность", fs=7.0)
    block(ox, 0.2, ow, 0.8, "N: только через подсборки\nX: скрытый дефект", fs=7.0)
    ar((cx + w, 8.35), (ox, 8.35), "c > 1", ty=0.17)
    ar((cx + w, 7.15), (ox, 7.15), "δ ≠ 0", ty=0.17)
    ar((cx + w - 1.25, 3.35), (ox, 3.35), "да", ty=0.17)
    ar((cx + w, 0.6), (ox, 0.6))
    _noop(ox + ow / 2, 6.45, "анализ продолжается\nдля локализации дефекта", ha="center", va="top", fontsize=6.8,
            color=G1)
    save(fig, "fig07_algorithm")


# ============================================================================ рис. 8
def read_csv(fn):
    with open(fn, encoding="utf-8") as f:
        return [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]


def fig8():
    with open(os.path.join(RES, "exp1_theory.csv"), encoding="utf-8") as f:
        lines = list(csv.reader(f))
    c_b, c_core, c_xor = float(lines[1][1]), float(lines[1][2]), float(lines[1][3])
    th = [(float(a), float(b), float(c)) for a, b, c in (l for l in lines[4:] if len(l) == 3)]
    data = {int(fn.split("_n")[-1][:-4]): read_csv(fn) for fn in glob.glob(os.path.join(RES, "exp1_thresholds_n*.csv"))}
    nb, ns = max(data), min(data)
    fig, axs = plt.subplots(1, 2, figsize=(W, 2.7))
    plt.subplots_adjust(wspace=0.3)
    ax = axs[0]
    for key, mk, lab in [("P_berge", "o", "цикл Бержа"), ("P_core", "s", "блокирующий гиперцикл"),
                         ("P_even", "^", "чётный гиперцикл")]:
        d = data[nb]
        ax.plot([r["c"] for r in d], [r[key] for r in d], "k-", marker=mk, ms=3.2, mfc="white", mew=0.7, lw=0.9,
                label=lab)
        d = data[ns]
        ax.plot([r["c"] for r in d], [r[key] for r in d], color=G2, ls=(0, (3, 1.5)), lw=0.9)
    for cc, t in [(c_b, "1/6"), (c_core, f"{c_core:.3f}".replace(".", ",")), (c_xor, f"{c_xor:.3f}".replace(".", ","))]:
        ax.axvline(cc, color="black", ls=(0, (1, 2)), lw=0.7)
        ax.text(cc, 1.13 if t.startswith("0,9") else 1.05, t, fontsize=7, ha="center", va="bottom", clip_on=False)
    ax.set_xlabel("Плотность c = |R| / |X|")
    ax.set_ylabel("Вероятность появления")
    ax.set_xlim(0, 1.22)
    ax.set_ylim(-0.03, 1.05)
    _noop(frameon=False, loc="center", bbox_to_anchor=(0.56, 0.47), handlelength=1.6)
    sub(ax, "а) вероятности появления", y=-0.22)
    ax = axs[1]
    d = data[nb]
    ax.plot([t[0] for t in th], [t[1] for t in th], "k-", lw=1.0, label="$|X_C|/n$, теория")
    ax.plot([t[0] for t in th], [t[2] for t in th], "k--", lw=1.0, label="$|R_C|/n$, теория")
    ax.plot([r["c"] for r in d], [r["core_vertex_frac"] for r in d], "ko", ms=3.2, mfc="white", mew=0.7,
            label="$|X_C|/n$, эксперимент")
    ax.plot([r["c"] for r in d], [r["core_edge_frac_per_n"] for r in d], "k^", ms=3.2,
            label="$|R_C|/n$, эксперимент")
    ax.axvline(c_xor, color="black", ls=(0, (1, 2)), lw=0.7)
    ax.set_xlabel("Плотность c = |R| / |X|")
    ax.set_ylabel("Доля в 2-ядре")
    ax.set_xlim(0.6, 1.22)
    _noop(frameon=False, loc="upper left")
    sub(ax, "б) размер 2-ядра", y=-0.22)
    for a in axs:
        a.xaxis.set_major_formatter(COMMA)
        a.yaxis.set_major_formatter(COMMA)
    save(fig, "fig08_thresholds")


# ============================================================================ рис. 9
def fig9():
    with open(os.path.join(RES, "exp5_summary.csv"), encoding="utf-8") as f:
        S = list(csv.DictReader(f))
    names = {"G": "циклы графа связей", "B": "баланс (теорема 1)", "GYO": "α-ацикличность (GYO)",
             "BRG": "циклы Бержа", "CORE": "скрининг ВГЦ (2-ядро)", "VGC": "полный ВГЦ"}
    fig, axs = plt.subplots(1, 2, figsize=(W, 3.0), gridspec_kw={"width_ratios": [1.4, 1]})
    plt.subplots_adjust(wspace=0.55)
    ax = axs[0]
    y = np.arange(len(S))[::-1]
    h = 0.26
    for i, (key, fc, lab) in enumerate([("Se", "black", "чувствительность"), ("Sp", "white", "специфичность"),
                                        ("Se_hidden", G2, "скрытые дефекты")]):
        v = np.array([float(r[key]) for r in S])
        lo = np.array([float(r[key + "_lo"]) for r in S])
        hi = np.array([float(r[key + "_hi"]) for r in S])
        yy = y + (1 - i) * h
        ax.barh(yy, v, height=h, color=fc, edgecolor="black", lw=0.6, label=lab)
        ax.errorbar(v, yy, xerr=[v - lo, hi - v], fmt="none", ecolor=G1 if fc == "black" else "black",
                    elinewidth=0.6, capsize=1.5)
        for vv, hh, yv in zip(v, hi, yy):
            ax.text(min(hh, 1.0) + 0.015, yv, f"{vv:.2f}".replace(".", ","), va="center", ha="left", fontsize=6.2)
    ax.set_yticks(y)
    ax.set_yticklabels([str(i + 1) for i in range(len(S))], fontsize=8)
    ax.set_xlim(0, 1.16)
    ax.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_xlabel("Доля (95%-ный интервал Уилсона)")
    _noop(frameon=False, loc="lower center", bbox_to_anchor=(0.4, 1.0), ncol=3, fontsize=7, handlelength=1.2)
    ax.xaxis.set_major_formatter(COMMA)
    sub(ax, "а) обнаружение дефектов", y=-0.2)
    ax = axs[1]
    with open(os.path.join(RES, "exp2_models_n16.csv"), encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    gens = ["LIN", "HIER", "DEF", "RND"]
    L = np.array([np.mean([int(r["linear"]) for r in rows if r["gen"] == g]) for g in gens])
    S_ = np.array([np.mean([int(r["contractible"]) for r in rows if r["gen"] == g]) for g in gens])
    N, X = S_ - L, 1 - S_
    x = np.arange(len(gens))
    ax.bar(x, L, 0.6, color="white", edgecolor="black", lw=0.6, label="L — линейная сборка")
    ax.bar(x, N, 0.6, bottom=L, color=G2, edgecolor="black", lw=0.6, label="N — через подсборки")
    ax.bar(x, X, 0.6, bottom=L + N, color="black", edgecolor="black", lw=0.6, label="X — не стягивается")
    ax.set_xticks(x)
    ax.set_xticklabels(["Л", "И", "Д", "С"])
    ax.set_ylim(0, 1.0)
    ax.set_ylabel("Доля моделей")
    _noop(frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=1, fontsize=7)
    ax.yaxis.set_major_formatter(COMMA)
    sub(ax, "б) классы моделей", y=-0.2)
    save(fig, "fig09_detection")


# ============================================================================ рис. 10
def fig10():
    sc = read_csv(os.path.join(RES, "exp3_scaling.csv"))
    fig, axs = plt.subplots(1, 2, figsize=(W, 2.7))
    plt.subplots_adjust(wspace=0.32)
    ax = axs[0]
    for key, mk, fc, lab in [("t_level1_ms", "o", "white", "уровень 1 ($\\mu_B$)"),
                             ("t_peel_ms", "s", "black", "уровень 2 (очистка)"),
                             ("t_gf2_ms", "^", G2, "уровень 3 (GF(2))")]:
        ax.loglog([r["N"] for r in sc], [r[key] for r in sc], ls="none", marker=mk, ms=3.6, mfc=fc, mec="black",
                  mew=0.7, label=lab)
    x = np.array([1.8e3, 3e5])
    ax.loglog(x, 0.45e-3 * x, color="black", ls=(0, (1, 2)), lw=0.8, label="∝ N")
    ax.set_xlabel("Объём модели N = Σ|r|")
    ax.set_ylabel("Время, мс")
    _noop(frameon=False, loc="upper left")
    sub(ax, "а) масштабируемость ВГЦ", y=-0.22)
    ax = axs[1]
    rows = []
    for fn in glob.glob(os.path.join(RES, "exp2_models_n*.csv")):
        with open(fn, encoding="utf-8") as f:
            rows += list(csv.DictReader(f))
    ns = sorted({int(r["n"]) for r in rows})
    for g, ls, mk in [("HIER", "-", "o"), ("DEF", (0, (4, 2)), "s")]:
        ex = [np.mean([float(r["t_exact_ms"]) for r in rows if r["gen"] == g and int(r["n"]) == n]) for n in ns]
        vg = [np.mean([float(r["t_vgc_us"]) for r in rows if r["gen"] == g and int(r["n"]) == n]) / 1e3 for n in ns]
        ax.semilogy(ns, ex, color="black", ls=ls, marker=mk, ms=3.6, mfc="white", mew=0.7, label=f"перебор, {g}")
        ax.semilogy(ns, vg, color=G1, ls=ls, marker=mk, ms=3.6, mfc=G1, mew=0.7, label=f"ВГЦ, {g}")
    ax.set_xlabel("Число деталей n")
    ax.set_ylabel("Время, мс")
    _noop(frameon=False, loc="center right", bbox_to_anchor=(1.0, 0.42))
    ax.yaxis.set_major_formatter(COMMA)
    sub(ax, "б) ВГЦ и полный перебор", y=-0.22)
    save(fig, "fig10_runtime")


# ============================================================================ рис. 11
SEL = os.path.join(HERE, "..", "..", "candidates_selected")
# Реальные сборки (номера деталей — как в справка.txt) и ручная раскладка вершин гиперграфа S2
REAL = [
    ("3_стул_23127_38d73061",
     {2: (1.5, 4.1), 1: (1.5, 3.0), 6: (1.5, 2.0), 7: (1.5, 1.0), 3: (1.5, 0.0), 4: (1.5, -1.1),
      5: (0.0, 1.5), 8: (3.0, 1.5)}),
    ("замена_паровая_машина_21816_3891a442",
     {7: (1.2, 3.25), 1: (1.2, 3.95), 5: (0.2, 4.7), 6: (-0.1, 3.0), 10: (0.5, 1.2), 8: (1.55, 1.75),
      9: (2.3, 1.05), 2: (3.0, 5.0), 3: (3.0, 3.6), 4: (3.0, 2.2), 14: (4.8, 3.25), 11: (4.8, 3.95),
      12: (5.8, 4.7), 13: (6.1, 3.0), 15: (5.5, 1.2), 16: (3.0, 0.0), 17: (1.8, -0.9), 18: (2.6, -1.15),
      19: (3.4, -1.15), 20: (4.2, -0.9)}),
]


def _hull_poly(pts, r):
    t = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    P = np.vstack([np.c_[x + r * np.cos(t), y + r * np.sin(t)] for x, y in pts])
    return P[ConvexHull(P).vertices]


def _seg_dist(p, a, b):
    p, a, b = map(np.asarray, (p, a, b))
    d = b - a
    t = 0.0 if not d.any() else float(np.clip(np.dot(p - a, d) / np.dot(d, d), 0, 1))
    return float(np.linalg.norm(p - (a + t * d)))


def _thumb(ax, fn):
    """Миниатюра изделия: оттенки серого, белые поля обрезаны."""
    im = plt.imread(fn)[..., :3].mean(axis=2)
    ys, xs = np.where(im < 0.97)
    pad = 8
    im = im[max(ys.min() - pad, 0):ys.max() + pad, max(xs.min() - pad, 0):xs.max() + pad]
    ax.imshow(im, cmap="gray", vmin=0, vmax=1, interpolation="lanczos")
    ax.axis("off")


def _real_hypergraph(ax, folder, pos, r=0.2, lab_r=0.36):
    import json
    from hypercycles import Hypergraph, peel
    d = json.load(open(os.path.join(SEL, folder, "гиперграф_S2.json"), encoding="utf-8"))
    bases = [tuple(b) for b in d["bases"]]
    H = Hypergraph(len(d["parts"]), [[v - 1 for v in b] for b in bases])
    core = {bases[j] for j in peel(H).core_edges}
    lines = []                                   # геометрия для расстановки номеров
    for b in sorted(bases, key=len, reverse=True):
        pts = [pos[v] for v in b]
        if len(b) == 2:
            seg(ax, *pts, lw=2.6 if b in core else 1.0)
            lines.append(tuple(pts))
        else:
            hull(ax, pts, r=r, ls="-" if b in core else (0, (4, 2)), lw=1.6 if b in core else 0.8,
                 fc=G2 if b in core else "none", alpha=0.28)
            P = _hull_poly(pts, r)
            lines += [(P[i], P[i - 1]) for i in range(len(P))]
    for v, p in pos.items():
        node(ax, *p, None, s=26)
    placed = []                                  # центры и полуразмеры уже поставленных номеров
    for v in sorted(pos):                        # номер — там, где рамка дальше всего от линий и вершин
        p = np.asarray(pos[v])
        hw, hh = 0.075 * len(str(v)) + 0.03, 0.11
        best = None
        for rad in (lab_r, lab_r + 0.1, lab_r + 0.22):
            for k in range(24):
                a = np.pi / 2 - k * 2 * np.pi / 24
                c = p + rad * np.array([np.cos(a), np.sin(a)])
                box = [c + np.array([sx * hw, sy * hh]) for sx in (-1, 0, 1) for sy in (-1, 0, 1)]
                dl = min([_seg_dist(q, a_, b_) for q in box for a_, b_ in lines] or [9])
                dn = min(np.linalg.norm(q - np.asarray(w)) for q in box for w in pos.values()) - 0.06
                dp = min([max(abs(c[0] - o[0]) - hw - o[2], abs(c[1] - o[1]) - hh - o[3])
                          for o in placed] or [9])
                do = min([np.linalg.norm(c - np.asarray(w)) for u, w in pos.items() if u != v] or [9])
                amb = min(0.0, do - rad - 0.25)  # номер ближе к чужой вершине — штраф
                score = min(dl, dn, dp + 0.02) + amb - 0.15 * (rad - lab_r) - 0.001 * k
                if best is None or score > best[0]:
                    best = (score, c)
        placed.append((*best[1], hw, hh))
        ax.text(*best[1], str(v), ha="center", va="center", fontsize=8.5, zorder=8)
    xs, ys = zip(*pos.values())
    clean(ax, (min(xs) - 0.7, max(xs) + 0.7), (min(ys) - 0.7, max(ys) + 0.7))


def fig11():
    fig = plt.figure(figsize=(W, 6.6))
    gs = fig.add_gridspec(2, 2, width_ratios=[1, 1.45], height_ratios=[1, 1.15], wspace=0.04, hspace=0.06)
    for i, (folder, pos) in enumerate(REAL):
        _thumb(fig.add_subplot(gs[i, 0]), os.path.join(SEL, folder, "assembly.png"))
        _real_hypergraph(fig.add_subplot(gs[i, 1]), folder, pos)
    save(fig, "fig11_real")


ALL = [fig1, fig2, fig3, fig4, fig5, fig6, fig7, fig8, fig9, fig10, fig11]

if __name__ == "__main__":
    import sys
    sel = [int(a) for a in sys.argv[1:]] or range(1, 12)
    for i in sel:
        ALL[i - 1]()
    print("Готово:", FIG)
