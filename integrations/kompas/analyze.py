"""Generate a diagnostic report and incidence diagram for one saved Fusion hypergraph."""

import argparse
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path
from textwrap import fill

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments" / "local"))
from hypercycles import Hypergraph, components, contractible, even_covers, linear_sequence, min_even_cover, peel
from run_all_experiments import core_hypergraph

MESSAGES = {
    "D": ("К1", "Модель несвязна", "Проверьте отсутствующие базы между независимыми группами деталей."),
    "U": ("К2", "Модель недоопределена", "Проверьте, каким деталям не хватает баз и какие контакты должны определять их положение."),
    "R": ("К3", "Модель перебазирована", "Проверьте повторное базирование и избыточные базы в отмеченной области."),
    "L": ("К4", "Сборка возможна по одной детали", "Следуйте порядку установки деталей из отчёта."),
    "N": ("К5", "Сборка возможна через подсборки", "Сначала соедините детали ядра в подсборки по указанной последовательности стягиваний."),
    "X": ("К6", "В модели обнаружен скрытый дефект", "Проверьте состав баз 2-ядра и отдельно перечисленные детали без баз."),
    "?": (None, "Стягиваемость не установлена", "Проверьте базы 2-ядра. Для окончательного вывода нужна точная проверка."),
}


def classify(graph, core, groups, balance, outside, order):
    if groups > 1:
        return "D", None
    if balance > 0:
        return "U", None
    if balance < 0:
        return "R", None
    if order is not None:
        return "L", None
    if outside:
        return "X", None
    try:
        sequence = contractible(core_hypergraph(graph, core), max_states=400_000)
    except RuntimeError:
        return "?", None
    if sequence is None:
        return "X", None
    return "N", [core.core_edges[index] + 1 for index in sequence]


def analyze(model):
    parts = model["parts"]
    if not parts or [part["no"] for part in parts] != list(range(1, len(parts) + 1)):
        raise ValueError("Ожидается экспорт из results_real/real_hypergraphs с деталями 1…n.")
    if any(not base for base in model["bases"]):
        raise ValueError("Входная модель содержит пустую базу.")
    graph = Hypergraph(len(parts), [[n - 1 for n in base] for base in model["bases"]])
    core = peel(graph)
    groups = components(graph)
    balance = graph.n - graph.m - 1
    order = linear_sequence(graph, core)
    outside = core.leftover if not core.empty or len(core.leftover) > 1 else []
    code, contraction = classify(graph, core, groups, balance, outside, order)
    class_id, title, action = MESSAGES[code]
    if code == "X" and not outside:
        action = ("Проверьте, какие базы ядра замыкают контур. Рассмотрите изменение "
                  "базирования или порядка установки узлов и повторите проверку модели.")
    cover = min_even_cover(even_covers(graph, core.core_edges))
    review = set(core.core_vertices) | set(outside)
    if code == "D" or (code in {"R", "U", "X"} and not review):
        review = set(range(graph.n))
    return {
        "assembly": model["assembly"],
        "strategy": model["strategy"],
        "class": class_id,
        "experiment_code": code,
        "assemblable": True if code in {"L", "N"} else None if code == "?" else False,
        "title": title,
        "action": action,
        "balance": balance,
        "components": groups,
        "parts": parts,
        "bases": model["bases"],
        "core_parts": [i + 1 for i in core.core_vertices],
        "core_bases": [i + 1 for i in core.core_edges],
        "outside_core_without_base": [i + 1 for i in outside],
        "review_parts": sorted(i + 1 for i in review) if code != "L" else [],
        "linear_order": [part + 1 for part, _ in order] if order else None,
        "core_contraction_order": contraction,
        "even_cover_bases": [i + 1 for i in core.core_edges if cover and cover & (1 << i)],
    }


# This audit reads the simple named solid entities emitted by the Fusion STEP exporter.
STEP_SOLID = re.compile(
    r"#(\d+)\s*=\s*(?:MANIFOLD_SOLID_BREP|BREP_WITH_VOIDS)\s*\(\s*'((?:''|[^'])*)'",
    re.IGNORECASE,
)


def audit_step(path, report):
    content = path.read_text(encoding="utf-8-sig")
    header, separator, data = content.partition("DATA;")
    if not separator or report["assembly"] not in "".join(header.splitlines()):
        raise ValueError("ID сборки в заголовке STEP не совпадает с гиперграфом.")
    solids = defaultdict(list)
    for entity, name in STEP_SOLID.findall(data):
        solids[name.replace("''", "'")].append(f"#{entity}")
    if not solids:
        raise ValueError("В STEP не найдены именованные тела B-Rep.")
    names = [part["name"] for part in report["parts"]]
    return {
        "file": path.name,
        "solid_count": sum(map(len, solids.values())),
        "parts": [
            {
                "no": part["no"],
                "name": name,
                "step_candidates": solids.get(name, []),
                "name_match": (
                    "missing" if name not in solids
                    else "unique" if len(solids[name]) == 1 and names.count(name) == 1
                    else "ambiguous"
                ),
            }
            for part, name in zip(report["parts"], names)
        ],
    }


def render(report, target, body_names=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 5))
    count = len(report["parts"])
    angles = [math.pi / 2 - 2 * math.pi * i / count for i in range(count)]
    positions = {i: (math.cos(angle), math.sin(angle)) for i, angle in enumerate(angles, 1)}
    core_bases = set(report["core_bases"])
    review = set(report["review_parts"])
    # The incidence representation shows every base explicitly, including identical bases.
    for index, base in enumerate(report["bases"], 1):
        x = sum(positions[n][0] for n in base) / len(base)
        y = sum(positions[n][1] for n in base) / len(base)
        offset = 0.045 * ((index % 5) - 2)
        x, y = x + offset, y - offset
        color = "#b42318" if index in core_bases else "#87919d"
        for part in base:
            px, py = positions[part]
            ax.plot([x, px], [y, py], color=color, lw=1.8 if index in core_bases else 0.8, zorder=1)
        ax.text(x, y, f"Б{index}", ha="center", va="center", color=color, zorder=2,
                fontsize=8, bbox={"facecolor": "white", "edgecolor": color, "pad": 2})
    body_names = body_names or {}
    for part in report["parts"]:
        n = part["no"]
        name = body_names.get(n, part["name"])
        x, y = positions[n]
        alignment = "center"
        if len(name) > 23 and abs(x) > 0.1:
            alignment = "left" if x > 0 else "right"
        name = fill(name, width=23, break_long_words=False)
        color = "#b42318" if n in review else "#344054"
        ax.text(x, y, name, ha=alignment, va="center", color="white", zorder=3, fontsize=9,
                bbox={"boxstyle": "round,pad=0.35", "facecolor": color, "edgecolor": color})
    ax.set(xlim=(-1.2, 1.2), ylim=(-1.2, 1.2), aspect="equal")
    ax.axis("off")
    label = report["class"] or "Требуется проверка"
    ax.set_title(f'{report["assembly"]} · {report["strategy"]}\n{label} · {report["title"]}')
    fig.savefig(target, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--step", type=Path, help="Сверить имена тел из STEP этой сборки.")
    parser.add_argument("--selection-map", type=Path, help="Использовать имена тел из карты выделения.")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = analyze(json.loads(args.model.read_text(encoding="utf-8")))
    if args.step:
        report["step_audit"] = audit_step(args.step, report)
    body_names = {}
    if args.selection_map:
        mapping = json.loads(args.selection_map.read_text(encoding="utf-8"))
        if any(mapping[key] != report[key] for key in ("assembly", "strategy")):
            parser.error("Карта выделения относится к другой сборке или стратегии.")
        body_names = {entry["part"]: entry["body"] for entry in mapping["selection"]}
        if not body_names.keys() <= {part["no"] for part in report["parts"]}:
            parser.error("В карте выделения есть неизвестная вершина.")
    args.out.mkdir(parents=True, exist_ok=True)
    render(report, args.out / "hypergraph.png", body_names)
    (args.out / "diagnostic.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f'{report["class"] or "?"}: {report["title"]}. {report["action"]}')


if __name__ == "__main__":
    main()
