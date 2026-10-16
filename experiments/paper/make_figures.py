# -*- coding: utf-8 -*-
"""
Рисунки 1–12 статьи «Верификация гиперграфовых моделей сборки: алгоритм поиска гиперциклов».

Оформление (требования журнала «Автоматизация в промышленности» и ГОСТ 2.105):
  * только чёрно-белая гамма (чёрный и оттенки серого), белый фон, ширина 165 мм, шрифт с метрикой Arial;
  * части рисунка обозначены буквами «а)», «б)» … под каждой частью, расшифровка букв — в подрисуночной
    подписи статьи; у графиков — подписи обеих осей и легенда; на 3D-моделях — номера деталей с выносками;
  * при сохранении каждый рисунок проверяется функцией check(): номера и подписи не должны пересекать
    линии, контуры, маркеры и друг друга (результат печатается: «OK» или перечень пересечений).
Форматы: .png, .tif (LZW), .jpg — 600 dpi; .pdf — вектор.

Соответствие функций, файлов и номеров рисунков в статье:
  fig2()  -> figures/fig02_graph_cycles      -> Рисунок 1  (циклы в графе связей)
  fig1()  -> figures/fig01_product_graph_... -> Рисунок 2  (неоднозначность графа связей)
  fig3()  -> figures/fig03_contraction       -> Рисунок 3  (нормальные стягивания)
  fig4()  -> figures/fig04_shaft_mount       -> Рисунок 4  (узел крепления вала H_c, граф Кёнига)
  fig5()  -> figures/fig05_hypercycles       -> Рисунок 5  (три уровня гиперциклов)
  fig6()  -> figures/fig06_peeling           -> Рисунок 6  (последовательная разборка)
  fig7()  -> figures/fig07_algorithm         -> Рисунок 7  (схема алгоритма ВГЦ)
  fig8()  -> figures/fig08_thresholds        -> Рисунок 8  (данные: results/exp1_*.csv)
  fig9()  -> figures/fig09_detection         -> Рисунок 9  (данные: results/exp5_summary.csv, exp2_models_n16.csv)
  fig10() -> figures/fig10_runtime           -> Рисунок 10 (данные: results/exp3_scaling.csv, exp2_models_n*.csv)
  fig11() -> figures/fig11_real_chair        -> Рисунок 11 (реальная сборка: стул; данные: real/)
  fig12() -> figures/fig12_real_engine       -> Рисунок 12 (реальная сборка: паровая машина; данные: real/)

Запуск: python make_figures.py            — все рисунки
        python make_figures.py 4 6        — выборочно (номера функций fig1…fig12)
Зависимости: numpy, scipy, matplotlib, pillow; файл hypercycles.py рядом.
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


def _segments(art, ax):
    """Отрезки линий и контуров художника в координатах экрана."""
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    out = []
    if isinstance(art, Line2D):
        if art.get_linestyle() in ("None", "none", "", " ") or art.get_linewidth() == 0:
            return out
        xy = art.get_transform().transform(art.get_xydata())
        out += [(xy[i], xy[i + 1]) for i in range(len(xy) - 1)]
    elif isinstance(art, Patch):
        if art.get_edgecolor()[3] == 0 or art.get_linewidth() == 0:
            return out
        path = art.get_transform().transform_path(art.get_path())
        for poly in path.to_polygons(closed_only=False):
            out += [(poly[i], poly[i + 1]) for i in range(len(poly) - 1)]
    return out


def _hit(seg_, bb):
    """Пересекает ли отрезок прямоугольник bb (x0, y0, x1, y1)."""
    (x1, y1), (x2, y2) = seg_
    t0, t1 = 0.0, 1.0
    dx, dy = x2 - x1, y2 - y1
    for p_, q_ in ((-dx, x1 - bb[0]), (dx, bb[2] - x1), (-dy, y1 - bb[1]), (dy, bb[3] - y1)):
        if p_ == 0:
            if q_ < 0:
                return False
        else:
            r_ = q_ / p_
            if p_ < 0:
                t0 = max(t0, r_)
            else:
                t1 = min(t1, r_)
            if t0 > t1:
                return False
    return True


def check(fig, name, pad=1.0):
    """Контроль качества по всему рисунку: подписи (номера, буквы частей, надписи) не пересекают линии,
    контуры и маркеры любой части рисунка и друг друга. Подписи осей и легенды строит matplotlib без наложений."""
    from matplotlib.collections import PathCollection
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    bad, boxes, segs, marks = [], [], [], []
    for ia, ax in enumerate(fig.axes):
        for a in list(ax.lines) + list(ax.patches):
            segs += [(ia, a, sg) for sg in _segments(a, ax)]
        for c in ax.collections:
            if isinstance(c, PathCollection) and len(c.get_offsets()):
                offs = c.get_offset_transform().transform(c.get_offsets())
                sz = np.sqrt(c.get_sizes()) * fig.dpi / 72 / 2 if len(c.get_sizes()) else np.array([3.0])
                marks += [(ia, x, y, sz[k % len(sz)] + 0.5) for k, (x, y) in enumerate(offs)]
        for t in ax.texts:
            if t.get_visible() and t.get_text().strip():
                e = t.get_window_extent(rend)
                boxes.append((ia, t, (e.x0 - pad, e.y0 - pad, e.x1 + pad, e.y1 + pad)))
    for ia, t, bb in boxes:
        own = getattr(t, "_own", ())
        hit = {f"[{ja}]" for ja, a, sg in segs if not any(a is o for o in own) and _hit(sg, bb)}
        if hit:
            bad.append(f"[{ia}] «{t.get_text()}» × линия/контур {','.join(sorted(hit))}")
        if any(bb[0] - r < x < bb[2] + r and bb[1] - r < y < bb[3] + r for _, x, y, r in marks):
            bad.append(f"[{ia}] «{t.get_text()}» × маркер")
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a_, b_ = boxes[i][2], boxes[j][2]
            if a_[0] < b_[2] and b_[0] < a_[2] and a_[1] < b_[3] and b_[1] < a_[3]:
                bad.append(f"[{boxes[i][0]}] «{boxes[i][1].get_text()}» × [{boxes[j][0]}] «{boxes[j][1].get_text()}»")
    print(f"{name}: " + ("OK" if not bad else "ПЕРЕСЕЧЕНИЯ: " + "; ".join(sorted(set(bad)))))
    return bad


def autolabel(ax, x, y, text, radii=(7, 9, 11, 13, 16), angles=None, **kw):
    """Подпись точки (x, y): ближайшая к точке позиция (смещение в пунктах), где рамка подписи не задевает
    линии, контуры, маркеры и уже поставленные подписи рисунка. Вызывать после построения всех линий."""
    fig = ax.figure
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    from matplotlib.collections import PathCollection
    segs = [sg for a in fig.axes for art in list(a.lines) + list(a.patches) for sg in _segments(art, a)]
    marks = []
    for a in fig.axes:
        for c in a.collections:
            if isinstance(c, PathCollection) and len(c.get_offsets()):
                offs = c.get_offset_transform().transform(c.get_offsets())
                sz = np.sqrt(c.get_sizes()) * fig.dpi / 72 / 2
                marks += [(px, py, sz[k % len(sz)] + 0.5) for k, (px, py) in enumerate(offs)]
    others = [t.get_window_extent(rend) for a in fig.axes for t in a.texts if t.get_visible() and t.get_text()]
    angles = angles if angles is not None else [90, 0, 180, 270, 45, 135, 315, 225, 60, 120, 300, 240, 30, 150,
                                                330, 210]
    kw = {"fontsize": 8.5, **kw}
    t = ax.annotate(text, (x, y), xytext=(0, 0), textcoords="offset points", ha="center", va="center", **kw)
    for r in radii:
        for a_ in angles:
            dx, dy = r * math.cos(math.radians(a_)), r * math.sin(math.radians(a_))
            t.set_position((dx, dy))
            e = t.get_window_extent(rend)
            bb = (e.x0 - 1, e.y0 - 1, e.x1 + 1, e.y1 + 1)
            if any(_hit(sg, bb) for sg in segs):
                continue
            if any(bb[0] - rr < px < bb[2] + rr and bb[1] - rr < py < bb[3] + rr for px, py, rr in marks):
                continue
            if any(bb[0] < o.x1 and o.x0 < bb[2] and bb[1] < o.y1 and o.y0 < bb[3] for o in others):
                continue
            return t
    print(f"  autolabel: для «{text}» свободное место не найдено")
    return t


def letters_layout(fig, pad):
    """Ряды частей и центры частей в долях ширины сохранённого изображения (с учётом bbox_inches='tight')."""
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    bb = fig.get_tightbbox(rend)                      # дюймы
    X0, Y0, X1, Y1 = bb.x0 - pad, bb.y0 - pad, bb.x1 + pad, bb.y1 + pad
    rows = {}
    for ax in fig.axes:
        if not hasattr(ax, "_letter"):
            continue
        spec = ax.get_subplotspec()
        key = (id(spec.get_gridspec()), spec.rowspan.start) if spec is not None else id(ax)
        e = ax.get_tightbbox(rend).transformed(fig.dpi_scale_trans.inverted())
        # у графика буква стоит по центру подписи оси x (центр поля графика), у схемы — по центру изображения
        c = ax.get_window_extent(rend).transformed(fig.dpi_scale_trans.inverted()) if ax.get_xlabel() else e
        rows.setdefault(key, []).append((ax._letter, ((c.x0 + c.x1) / 2 - X0) / (X1 - X0),
                                         (Y1 - e.y1) / (Y1 - Y0), (Y1 - e.y0) / (Y1 - Y0)))
    out = []
    for key in sorted(rows, key=lambda k: min(t[2] for t in rows[k])):
        r = rows[key]
        out.append({"top": min(t[2] for t in r), "bottom": max(t[3] for t in r),
                    "letters": [[t[0], round(t[1], 4)] for t in sorted(r, key=lambda t: t[1])]})
    return out


def save(fig, name):
    """Сохранение в PNG/TIF/JPG (600 dpi) и PDF + файл <имя>.json с буквами частей; многорядный рисунок
    дополнительно режется на ряды <имя>_r1.png, <имя>_r2.png … (для вставки в статью с буквами под рядами)."""
    import json
    from PIL import Image
    pad = 0.03
    check(fig, name)
    rows = letters_layout(fig, pad)
    for ext in ("png", "pdf", "jpg", "tif"):
        kw = dict(dpi=600, bbox_inches="tight", pad_inches=pad)
        if ext == "jpg":
            kw["pil_kwargs"] = {"quality": 95}
        if ext == "tif":
            kw["pil_kwargs"] = {"compression": "tiff_lzw"}
        fig.savefig(os.path.join(FIG, f"{name}.{ext}"), **kw)
    plt.close(fig)
    Image.MAX_IMAGE_PIXELS = None
    P = int(pad * 600)

    def vtrim(im):
        """Срезает пустые белые поля сверху и снизу (оставляя поле pad), ширина не меняется."""
        g = im.convert("L").point(lambda v: 255 if v < 245 else 0)
        bb = g.getbbox()
        return im if bb is None else im.crop((0, max(0, bb[1] - P), im.width, min(im.height, bb[3] + P)))

    full = Image.open(os.path.join(FIG, f"{name}.png"))
    full.load()
    for ext in ("png", "jpg", "tif"):                    # растровые файлы для журнала — без пустых полос
        fn = os.path.join(FIG, f"{name}.{ext}")
        im = Image.open(fn)
        im.load()
        kw = {"dpi": (600, 600)}
        if ext == "jpg":
            kw["quality"] = 95
        if ext == "tif":
            kw["compression"] = "tiff_lzw"
        t = vtrim(im)
        (t.convert("RGB") if ext == "jpg" else t).save(fn, **kw)
    for old in glob.glob(os.path.join(FIG, f"{name}_r*.png")):
        os.remove(old)
    meta = {"rows": []}
    if rows:                                             # ряды для статьи: каждый без пустых полос сверху и снизу
        h = full.height
        cuts = [0] + [int(h * (rows[i]["bottom"] + rows[i + 1]["top"]) / 2) for i in range(len(rows) - 1)] + [h]
        for i, r in enumerate(rows):
            fn = f"{name}_r{i + 1}.png"
            vtrim(full.crop((0, cuts[i], full.width, cuts[i + 1]))).save(os.path.join(FIG, fn), dpi=(600, 600))
            meta["rows"].append({"img": fn, "letters": r["letters"]})
    with open(os.path.join(FIG, f"{name}.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)


def _noop(*a, **k):
    """Пояснения на поле рисунка не выводятся — они в подрисуночной подписи."""
    return None


def sub(ax, text, y=None):
    """Отмечает часть рисунка буквой («а)», «б)» …). На самом рисунке буква не рисуется: позиции частей
    записываются в <имя>.json, и build_article.js печатает буквы текстом под рисунком (строкой под каждым рядом)."""
    ax._letter = text.split(")")[0].strip()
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
def _out(p, c, d):
    """Точка на расстоянии d от p в направлении от центра c (для номеров вершин снаружи фигуры)."""
    v = np.asarray(p, float) - np.asarray(c, float)
    n = np.linalg.norm(v)
    return tuple(np.asarray(p) + d * (v / n if n > 1e-9 else np.array([0, 1.0])))


def fig1():
    fig = plt.figure(figsize=(W, 2.15))
    gs = fig.add_gridspec(1, 4, width_ratios=[1.45, 1, 1, 1], wspace=0.3)
    ax = fig.add_subplot(gs[0])
    ax.add_patch(Polygon([(0, 0), (6, 0), (6, 1.0), (0.9, 1.0), (0.9, 3.0), (0, 3.0)], closed=True,
                         fc="white", ec="black", lw=1.0))
    ax.add_patch(Rectangle((0.9, 1.0), 2.4, 1.1, fc="white", ec="black", lw=1.0))
    ax.add_patch(Rectangle((3.3, 1.0), 2.2, 1.5, fc="white", ec="black", lw=1.0))
    for a, b in [((0.9, 1.0), (3.3, 1.0)), ((0.9, 1.0), (0.9, 2.1))]:
        seg(ax, a, b, lw=2.8, z=4)
    for a, b in [((3.3, 1.0), (5.5, 1.0)), ((3.3, 1.0), (3.3, 2.1))]:
        seg(ax, a, b, lw=2.8, c=G1, z=4)
    for (px, py), (tx, ty), t in [((0.45, 2.4), (1.4, 3.3), "1"), ((2.1, 1.55), (2.6, 3.3), "2"),
                                  ((4.4, 1.75), (4.4, 3.3), "3")]:
        seg(ax, (px, py), (tx, ty - 0.08), lw=0.5)
        seg(ax, (tx, ty - 0.08), (tx + 0.45, ty - 0.08), lw=0.5)
        ax.scatter([px], [py], s=5, c="black", zorder=6)
        ax.text(tx + 0.22, ty + 0.12, t, ha="center", va="bottom", fontsize=8.5)
    clean(ax, (-0.3, 6.3), (-0.4, 3.85))
    sub(ax, "а)")
    P = {3: (0.0, 0.85), 2: (0.78, -0.3), 1: (-0.78, -0.3)}
    C = (0.0, 0.08)
    lim = ((-1.25, 1.25), (-0.95, 1.45))
    ax = fig.add_subplot(gs[1])
    for a, b in [(3, 2), (2, 1), (3, 1)]:
        seg(ax, P[a], P[b], lw=1.1)
    for v, p in P.items():
        node(ax, *p)
        ax.text(*_out(p, C, 0.31), str(v), ha="center", va="center", fontsize=8.5)
    clean(ax, *lim)
    sub(ax, "б)")
    ax = fig.add_subplot(gs[2])
    hull(ax, [P[2], P[1]], r=0.11, lw=1.0)
    hull(ax, [P[3], P[2], P[1]], r=0.23, ls=(0, (4, 2)), lw=1.0)
    for v, p in P.items():
        node(ax, *p)
        ax.text(*_out(p, C, 0.45), str(v), ha="center", va="center", fontsize=8.5)
    clean(ax, *lim)
    sub(ax, "в)")
    ax = fig.add_subplot(gs[3])
    for (a, b), ls in zip([(3, 2), (2, 1), (3, 1)], ["-", (0, (4, 2)), (0, (1, 1.5))]):
        hull(ax, [P[a], P[b]], r=0.12, ls=ls, lw=1.0)
    for v, p in P.items():
        node(ax, *p)
        ax.text(*_out(p, C, 0.36), str(v), ha="center", va="center", fontsize=8.5)
    clean(ax, *lim)
    sub(ax, "г)")
    save(fig, "fig01_product_graph_hypergraph")


# ============================================================================ рис. 2
def fig2():
    fig, axs = plt.subplots(2, 3, figsize=(0.86 * W, 0.86 * 3.8))   # в статье ×1,275 (~14 см): линии и шрифт как прежде
    plt.subplots_adjust(wspace=0.06, hspace=0.32)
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
        node(ax, *p, str(v), dy=0.34 if p[1] > 0.7 else -0.34, fill="black" if inc else "white",
             ec="black" if inc else G1)
    _noop(1.3, -0.65, "ядро {1, 2, 3, 4}", ha="center", fontsize=7.5)
    clean(ax, (-0.9, 3.5), (-1.0, 1.9))
    sub(ax, "б) 2-ядро графа", y=0.0)
    ax = axs[0, 2]
    R = {1: (0, 0), 2: (1.2, 0), 3: (2.4, 0), 4: (0.6, 1.1), 5: (1.8, 1.1)}
    EE = [(1, 2), (2, 5), (5, 3), (3, 2), (2, 4), (4, 1)]
    offs = [(0, -0.2), (0.22, 0.0), (0.22, 0.06), (0, -0.2), (-0.22, 0.0), (-0.22, 0.06)]
    for i, (a, b) in enumerate(EE):
        arrow(ax, R[a], R[b], lw=1.0, ms=8, rad=0.12 if i == 3 else 0)
        mx, my = (R[a][0] + R[b][0]) / 2, (R[a][1] + R[b][1]) / 2
        ax.text(mx + offs[i][0], my + offs[i][1], str(i + 1), fontsize=7, ha="center", va="center", color=G1)
    for v, p in R.items():
        node(ax, *p, str(v), dy=0.3 if p[1] > 0.5 else -0.3)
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
        node(ax, *p, str(i + 1), dx=0.37 * math.cos(ang(i)), dy=0.37 * math.sin(ang(i)))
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
    ax.add_patch(Ellipse((1.0, 0.6), 1.5, 2.55, fc=G3, ec="black", lw=0.7, ls=(0, (3, 2)), zorder=0))
    for a, b, r in [(1, 2, 0), (1, 3, 0), (2, 3, 0.4), (3, 2, 0.4), (2, 4, 0), (3, 4, 0), (4, 5, 0)]:
        arrow(ax, D[a], D[b], rad=r, ms=8)
    for v, p in D.items():
        node(ax, *p, str(v), *({2: (0.0, 0.3), 3: (0.0, -0.3)}.get(v, (0.0, 0.3))))
    _noop(1.5, -0.8, "КСС {2, 3} = СЕ", ha="center", fontsize=7.5)
    clean(ax, (-0.5, 3.4), (-1.0, 2.0))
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
        sub(ax, f"{'дежи'[k]}) {t}", y=0.0)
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
    YL = (-0.75, 3.55)                                  # общий диапазон высоты: обе части одинаковы по высоте
    fig = plt.figure(figsize=(W, 2.75))
    gs = fig.add_gridspec(1, 2, width_ratios=[2.6, 8.6], wspace=0.05)
    ax = fig.add_subplot(gs[0])
    draw_hc(ax, [tuple(e) for e in HC_BASES], labels=False)
    clean(ax, (-1.3, 1.3), YL)
    order = hc_order(2)
    for v, p in HC_POS.items():
        autolabel(ax, *p, str(v))
    for v, p in HC_POS.items():
        autolabel(ax, *p, f"({order[v]})", fontsize=6.8, color=G1, radii=(9, 11, 13, 15, 18))
    sub(ax, "а)")
    ax = fig.add_subplot(gs[1])
    yt, yb = HC_POS[3][1], 0.3        # ряд деталей — на уровне верхней вершины а), подписи баз — на уровне нижних вершин а)
    xs = {v: 0.3 + i * 1.0 for i, v in enumerate(range(1, 9))}
    ex = {j: 0.15 + j * 1.25 for j in range(H.m)}
    labels = [H.edge_label(j) for j in range(H.m)]
    j58, j458 = labels.index("{5, 8}"), labels.index("{4, 5, 8}")
    bold = {(5, j58), (8, j58), (5, j458), (8, j458)}
    for j, e in enumerate(H.edges):
        for v in e:
            hl = (v + 1, j) in bold
            seg(ax, (xs[v + 1], yt), (ex[j], yb), lw=2.4 if hl else 0.6, c="black" if hl else G1)
    for v in xs:
        node(ax, xs[v], yt)
        ax.text(xs[v], yt + 0.2, str(v), ha="center", va="bottom", fontsize=8.5)
    for j in range(H.m):
        ax.scatter([ex[j]], [yb], s=55, marker="s", c="white", edgecolors="black", linewidths=0.8, zorder=5)
        ax.text(ex[j], yb - 0.22, labels[j], ha="center", va="top", fontsize=6.8)
    clean(ax, (-0.55, 8.05), YL)
    sub(ax, "б)")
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
    fig = plt.figure(figsize=(4.2, 1.34))                 # компактный: в статье ×1,275 (~13,5 см), линии как на рис. 1–4
    gs = fig.add_gridspec(1, 3, wspace=0.02, left=0, right=1, bottom=0, top=1)
    ax = fig.add_subplot(gs[0, 0])
    Pa = {4: (0, 0.95), 8: (-0.9, -0.35), 5: (0.9, -0.35)}
    mini(ax, Pa, [(5, 8), (4, 5, 8)], lab={4: (0, 0.5), 8: (-0.47, 0), 5: (0.47, 0)},
         radii=[0.12, 0.32])
    arrow(ax, (0.82, -0.22), (-0.82, -0.22), rad=0.5, lw=1.3, ms=9)
    arrow(ax, (-0.82, -0.48), (0.82, -0.48), rad=0.5, lw=1.3, ms=9)
    clean(ax, (-1.45, 1.45), (-1.25, 1.55))
    sub(ax, "а) цикл Бержа", y=0.0)
    ax = fig.add_subplot(gs[0, 1])
    mini(ax, {1: (0, 1.0), 2: (-1.0, 0.1), 3: (1.0, 0.1), 4: (0, -0.8)}, [(1, 2, 3), (1, 2, 4), (1, 3, 4)],
         lab={1: (0, 0.4), 2: (-0.37, 0), 3: (0.37, 0), 4: (0.28, -0.28)}, radii=[0.14, 0.22, 0.22],
         deg={1: 3, 2: 2, 3: 2, 4: 2})
    clean(ax, (-1.45, 1.45), (-1.25, 1.55))
    sub(ax, "б) блокирующий гиперцикл", y=0.0)
    ax = fig.add_subplot(gs[0, 2])
    mini(ax, {1: (-0.8, 0.5), 2: (-0.8, -0.35), 3: (0.8, 0.5), 4: (0.8, -0.35)}, [(1, 2), (3, 4), (1, 2, 3, 4)],
         names={1: "А", 2: "Б", 3: "В", 4: "Г"}, lab={1: (-0.44, 0), 2: (-0.44, 0), 3: (0.44, 0), 4: (0.44, 0)},
         radii=[0.12, 0.12, 0.3], deg={1: 2, 2: 2, 3: 2, 4: 2})
    clean(ax, (-1.45, 1.45), (-1.25, 1.55))
    sub(ax, "в) чётный гиперцикл", y=0.0)
    save(fig, "fig05_hypercycles")


# ============================================================================ рис. 6
def fig6():
    E = [tuple(e) for e in HC_BASES]
    gone = lambda: ("0.78", (0, (2, 2)), 0.8, "none")

    def frame(ax, removed_v, removed_e, mark=(), title=""):
        st = {e: gone() for e in removed_e}
        nf = {v: "white" for v in removed_v}
        nf.update({v: G2 for v in mark})
        draw_hc(ax, E, style=st, nodefill=nf, faded=removed_v, lscale=1.2, lover={5: (0.55, -0.18)})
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
            lover={2: (-0.62, 0.12), 1: (-0.2, -0.62), 6: (0.2, -0.62), 5: (0.55, -0.18)})
    _noop("без базы", xy=(pos[4][0] + 0.08, pos[4][1] + 0.08), xytext=(0.85, 3.3), fontsize=7,
                ha="center", arrowprops=dict(arrowstyle="-", lw=0.5))
    clean(ax, (-1.65, 1.65), (-0.75, 3.75))
    sub(ax, "д) вариант V4", y=0.0)
    save(fig, "fig06_peeling")


# ============================================================================ рис. 7
FIG7_W = 5.4       # ширина рис. 7, дюймы (13,7 см); вставляется в натуральную величину, шрифт 9 пт — как в таблицах


def fig7():
    """Схема алгоритма ВГЦ по ГОСТ 19.701 (данные, процессы, решение); справа — классы результата.
    Координаты — в дюймах; шрифт 9 пт, как в таблицах статьи (рисунок вставляется без масштабирования)."""
    FS, h1, h2, gap = 9, 0.3, 0.48, 0.16
    xm, wm = 0.02, 3.05                                  # основной столбец
    xr, wr = 3.52, FIG7_W - 3.52 - 0.02                   # столбец результатов
    blocks = [("io", h2, "Гиперграф связей $H$ = ($X$, $R$),\nбазовая деталь $x_0$ (необязательно)"),
              ("proc", h1, "1. Связность $H$: обход графа Кёнига, $O(N)$"),
              ("proc", h1, "2. Баланс δ = |$X$| − |$R$| − 1"),
              ("proc", h1, "3. Уровень 1: $\\mu_B$, кратчайший цикл Бержа"),
              ("proc", h2, "4. Уровень 2: последовательная разборка,\n2-ядро $C(H)$, детали без баз ℓ; $O(N)$"),
              ("dec", 0.56, "$C(H) = \\varnothing$ и δ = 0 ?"),
              ("proc", h1, "5. Уровень 3: $\\mu_2$ для ядра (исключение Гаусса)"),
              ("proc", h2, "6. Проверка стягиваемости ядра\n(утверждения 4, 5), локализация дефектов")]
    H_ = sum(b[1] for b in blocks) + gap * (len(blocks) - 1) + 0.12   # снизу запас под выходной блок N/X
    fig = plt.figure(figsize=(FIG7_W, H_))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, FIG7_W)
    ax.set_ylim(0, H_)
    ax.axis("off")

    def box(x, y, w, h, text, kind="proc", fc="white"):
        kw = dict(fill=True, fc=fc, ec="black", lw=0.8, zorder=2)
        if kind == "dec":
            ax.add_patch(Polygon([(x + w / 2, y + h), (x + w, y + h / 2), (x + w / 2, y), (x, y + h / 2)], closed=True, **kw))
        elif kind == "io":
            sl = 0.12
            ax.add_patch(Polygon([(x + sl, y + h), (x + w, y + h), (x + w - sl, y), (x, y)], closed=True, **kw))
        elif kind == "res":
            ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.06", **kw))
        else:
            ax.add_patch(Rectangle((x, y), w, h, **kw))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=FS, linespacing=1.15, zorder=3)

    def ar(a, b, t=None, dx=0.0, dy=0.0):
        ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="-|>", lw=0.7, color="black", mutation_scale=7,
                                                       shrinkA=0, shrinkB=0), zorder=1)
        if t:
            ax.text((a[0] + b[0]) / 2 + dx, (a[1] + b[1]) / 2 + dy, t, fontsize=FS, ha="center", va="center")

    y = H_ - 0.03
    pos = []
    for kind, h, t in blocks:
        y -= h
        if kind == "dec":
            box(xm + 0.45, y, wm - 0.9, h, t, "dec")
        else:
            box(xm, y, wm, h, t, kind)
        pos.append((y, h))
        y -= gap
    mid = xm + wm / 2
    for i in range(len(pos) - 1):
        ar((mid, pos[i][0]), (mid, pos[i + 1][0] + pos[i + 1][1]), "нет" if i == 5 else None, dx=0.2)
    G = "0.92"
    res = [(1, h1, "К1 — модель несвязна", "$p$ > 1"),
           (2, h2, "К2 — δ > 0: баз не хватает\nК3 — δ < 0: лишние базы", "δ ≠ 0"),
           (5, 0.56, "К4 — линейная сборка;\nобоснование —\nпорядок сборки", "да"),
           (7, 0.62, "при δ = 0: К5 — ℓ = 0 и ядро\nстягиваемо (подсборки);\nК6 — иначе (скрытый дефект)", None)]
    for i, h, t, lab in res:
        yb, hb = pos[i]
        yc = yb + hb / 2
        box(xr, yc - h / 2, wr, h, t, "res", fc=G)
        x0 = xm + wm - (0.45 if i == 5 else 0)
        ar((x0, yc), (xr, yc), lab, dy=0.085)
    save(fig, "fig07_algorithm")


# ============================================================================ рис. 8
def r2(v):
    """Доля с двумя знаками после запятой, округление половины вверх (0,225 → 0,23), запятая — десятичный знак."""
    from decimal import Decimal, ROUND_HALF_UP
    return str(Decimal(repr(round(float(v), 10))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)).replace(".", ",")


def read_csv(fn):
    with open(fn, encoding="utf-8") as f:
        return [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]


def fig8():
    from matplotlib.lines import Line2D
    with open(os.path.join(RES, "exp1_theory.csv"), encoding="utf-8") as f:
        lines = list(csv.reader(f))
    c_b, c_core, c_xor = float(lines[1][1]), float(lines[1][2]), float(lines[1][3])
    th = [(float(a), float(b), float(c)) for a, b, c in (l for l in lines[4:] if len(l) == 3)]
    data = {int(fn.split("_n")[-1][:-4]): read_csv(fn) for fn in glob.glob(os.path.join(RES, "exp1_thresholds_n*.csv"))}
    nb, ns = max(data), min(data)
    fig, axs = plt.subplots(1, 2, figsize=(W, 2.45), gridspec_kw={"width_ratios": [1.15, 1]})
    plt.subplots_adjust(wspace=0.28)
    fmt = lambda v: f"{v:.3f}".replace(".", ",")

    def thresholds(ax, items):
        for cc, t, ha in items:
            ax.axvline(cc, color="black", ls=(0, (1, 2)), lw=0.7, zorder=0)
            ax.text(cc + (0.01 if ha == "left" else -0.01 if ha == "right" else 0), 1.015, t, fontsize=7,
                    ha=ha, va="bottom", transform=ax.get_xaxis_transform())

    # а) вероятность наличия гиперцикла каждого уровня
    ax = axs[0]
    # стиль как на рис. 8, б: n = 4000 — тонкая чёрная линия с маркерами (уровень различается маркером),
    # n = 250 — широкая серая линия под ней
    LV = [("P_berge", "o", "none", 5.0, "цикл Бержа"),
          ("P_core", "s", "none", 4.6, "блокирующий гиперцикл"),
          ("P_even", "^", "black", 4.0, "чётный гиперцикл")]
    for key, mk, mfc, ms, lab in LV:
        d = data[ns]
        ax.plot([r["c"] for r in d], [r[key] for r in d], color="0.62", ls="-", lw=3.2, zorder=1,
                solid_capstyle="butt")
        d = data[nb]
        cs, ps = [r["c"] for r in d], [r[key] for r in d]
        ax.plot(cs, ps, color="black", ls="-", lw=0.9, zorder=2)
        tr = []                                   # без маркеров: уровни подписаны прямо у кривых
        ax.plot([cs[i] for i in tr], [ps[i] for i in tr], ls="none", marker=mk, ms=ms, mfc=mfc, mec="black",
                mew=0.9, zorder=4)
    thresholds(ax, [(c_b, "1/6", "center"), (c_core, fmt(c_core), "right"), (c_xor, fmt(c_xor), "left")])
    ax.set_xlabel("Плотность модели ρ = |R| / |X|")
    ax.set_ylabel("Вероятность наличия гиперцикла")
    ax.set_xlim(0, 1.22)
    ax.set_ylim(-0.03, 1.03)
    for x_, y_, t_, ha_ in [(0.215, 0.72, "цикл Бержа", "left"), (0.74, 0.5, "блокирующий\nгиперцикл", "right"),
                            (0.975, 0.62, "чётный\nгиперцикл", "left")]:     # подписи прямо у кривых
        ax.text(x_, y_, t_, ha=ha_, va="center", fontsize=7, linespacing=1.1)
    ax.legend([Line2D([], [], color="black", lw=0.9), Line2D([], [], color="0.62", lw=3.2, solid_capstyle="butt")],
              [f"n = {nb}", f"n = {ns}"], loc="center", bbox_to_anchor=(0.43, 0.24), frameon=True,
              framealpha=1, edgecolor="0.7", fontsize=6.8, handlelength=1.8, borderpad=0.4)
    sub(ax, "а)")
    # б) размер 2-ядра
    ax = axs[1]
    d = data[nb]
    # при совпадении кривых обе остаются видны: широкая серая линия баз под тонкой чёрной линией деталей,
    # крупный полый кружок деталей вокруг мелкого чёрного треугольника баз
    ax.plot([t[0] for t in th], [t[2] for t in th], color="0.62", ls="-", lw=3.2, zorder=1, solid_capstyle="butt")
    ax.plot([t[0] for t in th], [t[1] for t in th], color="black", ls="-", lw=0.9, zorder=2)
    ax.plot([r["c"] for r in d], [r["core_vertex_frac"] for r in d], ls="none", marker="o", ms=6.2, mfc="none",
            mec="black", mew=0.9, zorder=3)
    ax.plot([r["c"] for r in d], [r["core_edge_frac_per_n"] for r in d], ls="none", marker="^", ms=3.4,
            mfc="black", mec="black", mew=0.4, zorder=4)
    thresholds(ax, [(c_core, fmt(c_core), "right"), (c_xor, fmt(c_xor), "left")])
    ax.set_xlabel("Плотность модели ρ = |R| / |X|")
    ax.set_ylabel("Размер 2-ядра, отнесённый к n")
    ax.set_xlim(0.6, 1.22)
    ax.set_ylim(-0.03, 1.32)
    hs = [Line2D([], [], color="black", lw=0.9), Line2D([], [], ls="none", marker="o", ms=6.2, mfc="none", mec="black"),
          Line2D([], [], color="0.62", lw=3.2, solid_capstyle="butt"),
          Line2D([], [], ls="none", marker="^", ms=3.4, mfc="black", mec="black")]
    ax.legend(hs, ["детали |X$_C$|/n — теория", "детали |X$_C$|/n — эксперимент",
                   "базы |R$_C$|/n — теория", "базы |R$_C$|/n — эксперимент"],
              loc="upper left", frameon=True, framealpha=1, edgecolor="0.7", fontsize=6.6, handlelength=2.3,
              borderpad=0.4, labelspacing=0.35)
    sub(ax, "б)")
    for a in axs:
        a.xaxis.set_major_formatter(COMMA)
        a.yaxis.set_major_formatter(COMMA)
    save(fig, "fig08_thresholds")


# ============================================================================ рис. 9
def fig9():
    with open(os.path.join(RES, "exp5_summary.csv"), encoding="utf-8") as f:
        S = list(csv.DictReader(f))
    names = ["циклы графа связей", "баланс |X| = |R| + 1", "α-ацикличность", "циклы Бержа", "2-ядро",
             "полный ВГЦ"]
    fig, axs = plt.subplots(1, 2, figsize=(W, 4.0), gridspec_kw={"width_ratios": [1.3, 1]})
    plt.subplots_adjust(wspace=0.45, left=0.2)
    ax = axs[0]
    y = np.arange(len(S))[::-1]
    h = 0.26
    for i, (key, fc, lab) in enumerate([("Se", "black", "чувствительность Se"), ("Sp", "white", "специфичность Sp"),
                                        ("Se_hidden", G2, "обнаружение скрытых дефектов")]):
        v = np.array([float(r[key]) for r in S])
        lo = np.array([float(r[key + "_lo"]) for r in S])
        hi = np.array([float(r[key + "_hi"]) for r in S])
        yy = y + (1 - i) * h
        ax.barh(yy, v, height=h, color=fc, edgecolor="black", lw=0.6, label=lab)
        ax.errorbar(v, yy, xerr=[v - lo, hi - v], fmt="none", ecolor=G1 if fc == "black" else "black",
                    elinewidth=0.6, capsize=1.5)
        for vv, hh, yv in zip(v, hi, yy):
            ax.text(min(hh, 1.0) + 0.02, yv, r2(vv), va="center", ha="left", fontsize=6.2)
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=7.6)
    ax.set_ylim(-0.55, len(S) - 0.45)
    ax.set_xlim(0, 1.17)
    ax.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_xlabel("Доля верных решений критерия")
    ax.set_ylabel("Критерий проверки модели")
    ax.legend(loc="lower center", bbox_to_anchor=(0.4, 1.02), ncol=1, frameon=False, fontsize=7,
              handlelength=1.6)
    ax.xaxis.set_major_formatter(COMMA)
    sub(ax, "а)")
    ax = axs[1]
    with open(os.path.join(RES, "exp2_models_n16.csv"), encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    gens = ["LIN", "HIER", "DEF", "RND"]
    L = np.array([np.mean([int(r["linear"]) for r in rows if r["gen"] == g]) for g in gens])
    S_ = np.array([np.mean([int(r["contractible"]) for r in rows if r["gen"] == g]) for g in gens])
    N, X = S_ - L, 1 - S_
    x = np.arange(len(gens))
    for vals, bottom, fc, tc, lab in [(L, 0 * L, "white", "black", "К4 — собирается по одной детали"),
                                      (N, L, G2, "black", "К5 — собирается только через подсборки"),
                                      (X, L + N, "black", "white", "К6 — не собирается (скрытый дефект)")]:
        ax.bar(x, vals, 0.62, bottom=bottom, color=fc, edgecolor="black", lw=0.6, label=lab)
        for xi, v, b0 in zip(x, vals, bottom):
            if v >= 0.07:                                # доля класса — прямо на столбце
                ax.text(xi, b0 + v / 2, r2(v), ha="center", va="center", fontsize=6.6,
                        color=tc)
    ax.set_xticks(x)
    ax.set_xticklabels(["линейные", "иерархические", "с дефектом", "случайные"], fontsize=7, rotation=30,
                       ha="right", rotation_mode="anchor")
    ax.set_ylim(0, 1.0)
    ax.set_xlabel("Тип моделей")
    ax.set_ylabel("Доля моделей класса")
    ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1.02), ncol=1, frameon=False, fontsize=7,
              handlelength=1.6)
    ax.yaxis.set_major_formatter(COMMA)
    sub(ax, "б)")
    fig.align_xlabels(axs)                               # подписи осей x обеих частей — на одном уровне
    save(fig, "fig09_detection")


# ============================================================================ рис. 10
def fig10():
    sc = read_csv(os.path.join(RES, "exp3_scaling.csv"))
    fig, axs = plt.subplots(1, 2, figsize=(W, 2.95))
    plt.subplots_adjust(wspace=0.3)
    ax = axs[0]
    for key, mk, fc, lab in [("t_level1_ms", "o", "white", "уровень 1: $\\mu_B$"),
                             ("t_peel_ms", "s", "black", "уровень 2: последовательная разборка"),
                             ("t_gf2_ms", "^", G2, "уровень 3: GF(2)")]:
        ax.loglog([r["N"] for r in sc], [r[key] for r in sc], ls="none", marker=mk, ms=3.8, mfc=fc, mec="black",
                  mew=0.7, label=lab)
    x = np.array([1.8e3, 3e5])
    ax.loglog(x, 0.45e-3 * x, color="black", ls=(0, (1, 2)), lw=0.9, label="линейный рост ∝ N")
    ax.set_xlabel("Объём модели N = Σ|r|")
    ax.set_ylabel("Время проверки, мс")
    ax.set_ylim(0.25, 1.2e4)                        # легенда над точками, не закрывает их
    ax.legend(loc="upper left", frameon=True, framealpha=1, edgecolor="0.6", fontsize=6.8, handlelength=1.8)
    sub(ax, "а)")
    ax = axs[1]
    rows = []
    for fn in glob.glob(os.path.join(RES, "exp2_models_n*.csv")):
        with open(fn, encoding="utf-8") as f:
            rows += list(csv.DictReader(f))
    ns = sorted({int(r["n"]) for r in rows})
    for g, gl, ls, mk in [("HIER", "иерархические модели", "-", "o"), ("DEF", "модели с дефектом", (0, (4, 2)), "s")]:
        ex = [np.mean([float(r["t_exact_ms"]) for r in rows if r["gen"] == g and int(r["n"]) == n]) for n in ns]
        vg = [np.mean([float(r["t_vgc_us"]) for r in rows if r["gen"] == g and int(r["n"]) == n]) / 1e3 for n in ns]
        ax.semilogy(ns, ex, color="black", ls=ls, marker=mk, ms=3.8, mfc="white", mew=0.8,
                    label=f"полный перебор, {gl}")
        ax.semilogy(ns, vg, color=G1, ls=ls, marker=mk, ms=3.8, mfc=G1, mec=G1, mew=0.8,
                    label=f"ВГЦ, {gl}")
    ax.set_xlabel("Число деталей n")
    ax.set_ylabel("Среднее время проверки, мс")
    ax.set_ylim(4e-3, 6e4)
    ax.legend(loc="upper left", frameon=True, framealpha=1, edgecolor="0.6", fontsize=6.8, handlelength=2.2)
    # разряды — через пробел (10 000), десятичный знак — запятая
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(
        lambda v, _: f"{v:,.0f}".replace(",", "\u2009") if v >= 1 else f"{v:g}".replace(".", ",")))
    sub(ax, "б)")
    save(fig, "fig10_runtime")


# ============================================================================ рис. 11, 12
SEL = os.path.join(HERE, "..", "..", "candidates_selected")
if not os.path.isdir(SEL):                               # автономный пакет figures_code: данные в папке real/
    SEL = os.path.join(HERE, "real")
CHAIR, ENGINE = "3_стул_23127_38d73061", "замена_паровая_машина_21816_3891a442"
# Раскладка вершин гиперграфа S2 (номера деталей — как в справка.txt)
POS_CHAIR = {2: (1.5, 4.1), 1: (1.5, 3.0), 6: (1.5, 2.0), 7: (1.5, 1.0), 3: (1.5, 0.0), 4: (1.5, -1.1),
             5: (0.0, 1.5), 8: (3.0, 1.5)}
POS_ENGINE = {7: (1.2, 3.25), 1: (1.2, 3.95), 5: (0.2, 4.7), 6: (-0.1, 3.0), 10: (0.5, 1.2), 8: (1.55, 1.75),
              9: (2.3, 1.05), 2: (3.0, 5.0), 3: (3.0, 3.6), 4: (3.0, 2.2), 14: (4.8, 3.25), 11: (4.8, 3.95),
              12: (5.8, 4.7), 13: (6.1, 3.0), 15: (5.5, 1.2), 16: (3.0, 0.0), 17: (1.8, -0.9), 18: (2.6, -1.15),
              19: (3.4, -1.15), 20: (4.2, -0.9)}
# Номера деталей на 3D-модели: (номер, точка на детали, место номера) в пикселях assembly.png (1024×1024)
LAB_CHAIR = [("1", (285, 330), (120, 300)), ("2", (430, 160), (640, 80)), ("5", (300, 640), (120, 660)),
             ("4", (560, 470), (920, 360)), ("3", (725, 475), (920, 470)), ("8", (765, 720), (920, 720))]
LAB_ENGINE = [("1, 5, 6", (489, 491), (70, 300)), ("2–4", (393, 512), (70, 405)), ("11–13", (440, 601), (70, 505)),
              ("14", (375, 700), (70, 610)), ("15", (340, 785), (70, 715)), ("16", (260, 860), (70, 835)),
              ("8", (635, 330), (960, 230)), ("9", (805, 450), (960, 420)), ("7", (615, 505), (960, 545)),
              ("10", (785, 700), (960, 690))]


def _hull_poly(pts, r):
    t = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    P = np.vstack([np.c_[x + r * np.cos(t), y + r * np.sin(t)] for x, y in pts])
    return P[ConvexHull(P).vertices]


def _seg_dist(p, a, b):
    p, a, b = map(np.asarray, (p, a, b))
    d = b - a
    t = 0.0 if not d.any() else float(np.clip(np.dot(p - a, d) / np.dot(d, d), 0, 1))
    return float(np.linalg.norm(p - (a + t * d)))


def _model3d(ax, folder, labels):
    """Изображение изделия (оттенки серого) с номерами деталей на выносках; поля вокруг — под номера."""
    im = plt.imread(os.path.join(SEL, folder, "assembly.png"))[..., :3].mean(axis=2)
    ys, xs = np.where(im < 0.97)
    ax.imshow(im, cmap="gray", vmin=0, vmax=1, interpolation="lanczos")
    lx = [p[0] for _, _, p in labels]
    ly = [p[1] for _, _, p in labels]
    ax.set_xlim(min(xs.min(), min(lx)) - 45, max(xs.max(), max(lx)) + 45)
    ax.set_ylim(max(ys.max(), max(ly)) + 25, min(ys.min(), min(ly)) - 25)
    ax.set_aspect("equal")
    ax.axis("off")
    fig = ax.figure
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    inv = ax.transData.inverted()
    for txt, (ax_, ay_), (tx, ty) in labels:
        t = ax.text(tx, ty, txt, ha="center", va="center", fontsize=8.5, zorder=6)
        e = t.get_window_extent(rend)
        gap = 2.5 * fig.dpi / 72                       # зазор между номером и выноской
        edge = e.x1 + gap if ax_ > tx else e.x0 - gap
        sx = inv.transform((edge, (e.y0 + e.y1) / 2))[0]
        l1, = ax.plot([sx, ax_], [ty, ay_], color="white", lw=1.8, zorder=3, solid_capstyle="round")
        l2, = ax.plot([sx, ax_], [ty, ay_], color="black", lw=0.6, zorder=4)
        ax.scatter([ax_], [ay_], s=9, c="black", edgecolors="white", linewidths=0.6, zorder=5)
        t._own = (l1, l2)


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
    xs, ys = zip(*pos.values())
    clean(ax, (min(xs) - 0.7, max(xs) + 0.7), (min(ys) - 0.7, max(ys) + 0.7))
    cx, cy = np.mean(xs), np.mean(ys)
    for v in sorted(pos):                        # номер — ближайшая к вершине свободная позиция, снаружи фигуры
        x, y = pos[v]
        a0 = math.degrees(math.atan2(y - cy, x - cx))
        autolabel(ax, x, y, str(v), radii=(8, 10, 12, 14, 17, 20),
                  angles=[a0 + d for d in (0, 30, -30, 60, -60, 90, -90, 120, -120, 150, -150, 180)])


def _real_fig(folder, pos, labels, name, h, ratios):
    fig = plt.figure(figsize=(W, h))
    gs = fig.add_gridspec(1, 2, width_ratios=ratios, wspace=0.08)
    ax = fig.add_subplot(gs[0])
    _model3d(ax, folder, labels)
    sub(ax, "а)")
    ax = fig.add_subplot(gs[1])
    _real_hypergraph(ax, folder, pos)
    sub(ax, "б)")
    save(fig, name)


def fig11():
    _real_fig(CHAIR, POS_CHAIR, LAB_CHAIR, "fig11_real_chair", 3.4, [1.25, 1])


def fig12():
    _real_fig(ENGINE, POS_ENGINE, LAB_ENGINE, "fig12_real_engine", 3.5, [1.1, 1.2])


ALL = [fig1, fig2, fig3, fig4, fig5, fig6, fig7, fig8, fig9, fig10, fig11, fig12]

if __name__ == "__main__":
    import sys
    sel = [int(a) for a in sys.argv[1:]] or range(1, 13)
    for i in sel:
        ALL[i - 1]()
    print("Готово:", FIG)
