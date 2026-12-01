"""Load Fusion metadata and map graph vertices to names in the matching STEP."""

from collections import Counter

from analyze import STEP_SOLID, analyze
from run_all_experiments import build_strategies, load_fusion_assembly


def step_names(path):
    return [name.replace("''", "'") for _, name in STEP_SOLID.findall(path.read_text(encoding="utf-8-sig"))]


def paired_step(source):
    for suffix in (".step", ".stp"):
        candidate = source.with_suffix(suffix)
        if candidate.is_file():
            return candidate
    return None


def find_metadata(document):
    if document is None or not document.is_absolute():
        return None
    for candidate in (document.with_suffix(".json"), document.parent / "assembly.json"):
        if candidate.is_file():
            return candidate
    candidates = [path for path in document.parent.glob("*.json") if path.is_file()]
    return candidates[0] if len(candidates) == 1 else None


def load_dataset(path, strategy, *, step=None, body_names=None):
    if body_names is None:
        step = step or paired_step(path)
        if step is None:
            raise ValueError(f"Рядом с {path.name} отсутствует STEP с таким же именем.")
        body_names = step_names(step)
    expected = body_names
    if not expected:
        raise ValueError("Не удалось получить имена тел из модели.")
    assembly = load_fusion_assembly(path, resolve_occurrence_bodies=True)
    graph = None
    requested = strategy
    if assembly["parts"]:
        strategies, nodes = build_strategies(assembly, "volume", all_components=True)
        graph = strategies[strategy]
        if graph is None and strategy == "S2" and strategies["S1"] is not None:
            strategy, graph = "S1", strategies["S1"]
    if graph is None:
        parts = [{"no": i, "name": name or f"Тело {i}"}
                 for i, name in enumerate(expected, 1)]
        report = {
            "assembly": path.parent.name, "strategy": strategy, "class": None,
            "title": f"Недостаточно данных для модели {strategy}",
            "action": (
                f"Контакты в JSON: {assembly['raw_counts']['contacts']}. "
                f"Сопряжения в JSON: {assembly['raw_counts']['joints'] + assembly['raw_counts']['as_built_joints']}. "
                f"Распознано контактов: {len(assembly['contacts'])}, сопряжений: {len(assembly['joints'])}."
                "\nДля расчёта ВГЦ нужны связи между телами."
            ),
            "parts": parts, "bases": [], "core_parts": [], "core_bases": [],
            "review_parts": [], "linear_order": None, "even_cover_bases": [],
        }
    else:
        parts = [{"no": i, "id": pid, "name": assembly["parts"][pid]["name"]}
                 for i, pid in enumerate(nodes, 1)]
        report = analyze({"assembly": path.parent.name, "strategy": strategy, "parts": parts,
                          "bases": [[part + 1 for part in base] for base in graph.edges]})
        if strategy != requested:
            report["action"] = "Контакты для S2 отсутствуют. Показана модель S1 по сопряжениям. " + report["action"]
    return report, expected, match_names(parts, expected)


def component_catalog(dataset, component_names):
    report, _, _ = dataset
    parts = [{"no": i, "name": name} for i, name in enumerate(component_names, 1)]
    report = dict(report, parts=parts, selection_scope="components",
                  action=report["action"] + "\nНа графе показаны компоненты из дерева КОМПАС.")
    return report, component_names, match_names(parts, component_names)


def match_names(parts, expected):
    by_name = Counter(expected)
    # A full occurrence/body name takes precedence over a simple body name.
    candidates = {}
    for part in parts:
        name = part["name"]
        candidate = name if name in by_name else name.rsplit("/", 1)[-1]
        candidates[part["no"]] = candidate
    claims = Counter(candidates.values())
    return {i: name for i, name in candidates.items() if by_name[name] == claims[name] == 1}
