"""Inspect a Fusion 360 Gallery assembly in KOMPAS-3D."""

import argparse
import hashlib
import importlib.util
import json
import math
import re
import subprocess
import sys
import sysconfig
from collections import Counter, defaultdict
from pathlib import Path

from dataset import component_catalog, find_metadata, load_dataset, paired_step, step_names

HERE = Path(__file__).resolve().parent
SAMPLE = "28908_ecdb7553"
WHEEL = HERE / "vendor" / "pywin32-312-cp314-cp314-win_amd64.whl"
WHEEL_SHA256 = "a4dd3a848290ef724347b19f301045831d8e802fa4464f491b98b1e0a081432e"


def install_pywin32():
    if sys.version_info[:2] != (3, 14) or sysconfig.get_platform() != "win-amd64":
        raise RuntimeError("Для комплектного pywin32 нужен Python 3.14 x64 для Windows.")
    if not WHEEL.is_file() or hashlib.sha256(WHEEL.read_bytes()).hexdigest() != WHEEL_SHA256:
        raise RuntimeError(f"Файл {WHEEL.name} отсутствует или повреждён. Обновите копию репозитория.")
    print("Устанавливаю pywin32 из wheel в репозитории…", flush=True)
    subprocess.run(
        [sys.executable, "-m", "pip", "--disable-pip-version-check", "install",
         "--no-index", "--no-deps", "--user", str(WHEEL)],
        check=True,
    )
    subprocess.run([sys.executable, "-c", "import win32com.client"], check=True)


def load_demo():
    fixture = HERE / "fixtures" / SAMPLE
    mapping = json.loads((fixture / "selection.json").read_text(encoding="utf-8"))
    example = HERE / "examples" / SAMPLE
    report = json.loads((example / "diagnostic.json").read_text(encoding="utf-8"))
    if (mapping["assembly"], mapping["strategy"], mapping["class"], mapping["core_bases"]) != (
        report["assembly"], report["strategy"], report["class"], report["core_bases"]
    ):
        raise ValueError("Карта выделения и отчёт относятся к разным результатам.")
    if [entry["part"] for entry in mapping["selection"]] != report["core_parts"]:
        raise ValueError("Карта выделения не совпадает с деталями ядра.")
    expected = step_names(fixture / mapping["step"])
    names = {part["no"]: part["name"] for part in report["parts"]}
    names.update({entry["part"]: entry["body"] for entry in mapping["selection"]})
    return report, expected, names


API7_TYPELIB = "{69AC2981-37C0-4379-84FD-5DD2F3C0A520}"
API5_TYPELIB = "{0422828C-F174-495E-AC5D-D31014DBBE87}"


def load_kompas_typelib(guid, label):
    from win32com.client import gencache

    try:
        return gencache.EnsureModule(guid, 0, 1, 0, bForDemand=False)
    except Exception as exc:
        raise RuntimeError(f"Не удалось загрузить библиотеку типов КОМПАС {label}: {exc}") from exc


def wrap_kompas_interface(module, target, obj):
    interface = getattr(module, target, None)
    if not callable(interface):
        from win32com.client import gencache

        # A demand-generated cache exposes submodules under the interface names.
        # Resolve by IID so pywin32 can import or generate the actual wrapper.
        iid = module.NamesToIIDMap.get(target)
        interface = gencache.GetClassForCLSID(iid) if iid else None
    interface = getattr(interface, "default_interface", interface)
    if not callable(interface):
        raise RuntimeError(f"В библиотеке типов КОМПАС не найден класс интерфейса {target}.")
    # makepy accepts an existing IDispatch when a KOMPAS proxy declines the
    # specific interface IID. Calling QueryInterface first bypasses that fallback.
    return interface(getattr(obj, "_oleobj_", obj))


def document_path(document):
    value = document.PathName
    path = Path(value) if value else None
    if path and path.is_absolute():
        return path
    folder = document.Path
    name = document.Name or (path.name if path else "")
    if folder and Path(folder).is_absolute() and name:
        return Path(folder) / name
    return path


def document_key(document):
    if document is None:
        return None
    path = document_path(document)
    if path and path.is_absolute():
        return str(path).casefold()
    reference = getattr(document, "Reference", None)
    return (document.Name, reference) if reference else None


def dispatch_items(raw):
    if raw is None:
        return ()
    return raw if isinstance(raw, (tuple, list)) else (raw,)


def unnumbered_occurrence(path):
    return tuple(re.sub(r":\d+$", "", part) for part in path)


def find_assembly_body(name, catalogue, occurrence_counts):
    path = tuple(name.split("/"))
    candidates = catalogue.get(path)
    if candidates is None and len(path) > 1:
        owner, body = path[:-1], path[-1]
        # Fusion sometimes stores only the occurrence name, without its ancestors.
        candidates = [candidate for key, items in catalogue.items()
                      if len(key) > 1 and key[-len(path):] == path for candidate in items]
        if not candidates:
            owner = unnumbered_occurrence(owner)
            if occurrence_counts[owner] == 1:
                candidates = [candidate for key, items in catalogue.items()
                              if len(key) > 1 and key[-len(path):] == (*owner, body)
                              for candidate in items]
    return candidates[0] if candidates and len(candidates) == 1 else None


def managed_moniker(owner):
    import pythoncom
    from win32process import GetWindowThreadProcessId

    _, pid = GetWindowThreadProcessId(owner)
    return pythoncom.CreateItemMoniker("!", f"Vgc.Kompas.{pid}")


def managed_legacy(owner):
    if not owner:
        return None
    import pythoncom
    from pywintypes import com_error

    try:
        table = pythoncom.GetRunningObjectTable()
        raw = table.GetObject(managed_moniker(owner))
        return raw.QueryInterface(pythoncom.IID_IDispatch)
    except com_error:
        return None


class KompasSelection:
    def __init__(self, owner):
        self.owner = owner
        self.app = None
        self.api7 = None
        self.api5_app = None

    def cast(self, obj, interface):
        return wrap_kompas_interface(self.api7, interface, obj)

    def verify_legacy_window(self, legacy):
        from win32gui import IsWindow
        from win32process import GetWindowThreadProcessId

        if not self.owner:
            return
        window = legacy.ksGetHWindow() & 0xFFFFFFFF
        if not window or not IsWindow(window):
            raise RuntimeError("API 5 не вернул дескриптор видимого окна КОМПАС")
        actual = GetWindowThreadProcessId(window)[1]
        expected = GetWindowThreadProcessId(self.owner)[1]
        if actual != expected:
            raise RuntimeError(f"API 5 вернул процесс {actual}, видимое окно принадлежит процессу {expected}")

    def connect(self):
        if self.app is not None:
            return
        from pywintypes import com_error
        from win32com.client import GetActiveObject

        self.api7 = load_kompas_typelib(API7_TYPELIB, "API 7")
        failures = []
        managed = managed_legacy(self.owner)
        sources = [(5, managed), (5, None), (7, None)] if managed is not None else [(5, None), (7, None)]
        for version, known in sources:
            stage = "получение объекта сеанса ВГЦ" if known is not None else "получение активного объекта"
            try:
                raw = known if known is not None else GetActiveObject(f"Kompas.Application.{version}")
                if version == 5:
                    api5 = load_kompas_typelib(API5_TYPELIB, "API 5")
                    legacy = wrap_kompas_interface(api5, "KompasObject", raw)
                    stage = "проверка окна API 5"
                    self.verify_legacy_window(legacy)
                    stage = "получение API 7 из API 5"
                    raw = legacy.ksGetApplication7()
                    if raw is None:
                        raise RuntimeError("ksGetApplication7 не вернула объект")
                stage = "проверка IApplication.Documents"
                candidate = self.cast(raw, "IApplication")
                if candidate.Documents is None:
                    raise RuntimeError("коллекция документов недоступна")
                if version == 7 and self.owner:
                    stage = "проверка видимого экземпляра API 7"
                    if not candidate.Visible:
                        raise RuntimeError("API 7 вернул фоновый экземпляр КОМПАС")
                if version == 5:
                    self.api5_app = legacy
                self.app = candidate
                return
            except (com_error, AttributeError, TypeError, RuntimeError) as exc:
                code = getattr(exc, "hresult", None)
                detail = f"0x{code & 0xFFFFFFFF:08X}" if code is not None else str(exc)
                failures.append(f"API {version}, {stage}: {detail}")
        raise RuntimeError("Не удалось подключиться к открытому КОМПАС.\n" + "\n".join(failures))

    def legacy_application(self):
        from win32com.client import GetActiveObject

        if self.api5_app is None:
            api5 = load_kompas_typelib(API5_TYPELIB, "API 5")
            raw = managed_legacy(self.owner)
            if raw is None:
                raw = GetActiveObject("Kompas.Application.5")
            candidate = wrap_kompas_interface(api5, "KompasObject", raw)
            self.verify_legacy_window(candidate)
            self.api5_app = candidate
        return self.api5_app

    def open_documents(self):
        self.connect()
        collection = self.cast(self.app.Documents, "IDocuments")
        documents = []
        for i in range(collection.Count):
            raw = collection.Item(i)
            if raw is not None:
                documents.append(self.cast(raw, "IKompasDocument"))
        return documents

    def active_document(self):
        from pywintypes import com_error

        self.connect()
        document = self.app.ActiveDocument
        if document is not None:
            return self.cast(document, "IKompasDocument")
        documents = self.open_documents()
        for candidate in documents:
            if candidate.Active:
                return candidate
        try:
            import pythoncom

            legacy = self.legacy_application()
            model = legacy.ActiveDocument3D()
            if model is not None:
                # ksAPI7Dual, with automatic selection of the document interface.
                transferred = legacy.TransferInterface(model, 2, 0)
                if transferred is not None:
                    unknown = getattr(transferred, "_oleobj_", transferred)
                    dispatch = unknown.QueryInterface(pythoncom.IID_IDispatch)
                    return self.cast(dispatch, "IKompasDocument")
        except (AttributeError, RuntimeError, TypeError, com_error):
            pass
        if len(documents) == 1 and documents[0].DocumentType in {4, 5, 7}:
            return documents[0]
        return None

    def part_bodies(self, top):
        pending = [top]
        result = []
        while pending:
            part = pending.pop()
            feature = self.cast(part, "IFeature7")
            bodies = dispatch_items(feature.ResultBodies)
            if bodies:
                result.extend(self.cast(body, "IBody7") for body in bodies)
                continue  # ResultBodies may already include this part's tree.
            component = self.cast(part, "IPart7")
            if component.Parts is not None:
                children = self.cast(component.Parts, "IParts7")
                pending.extend(children.Part(i) for i in reversed(range(children.Count)))
        return result

    def document_3d(self, active=None):
        if active is None:
            active = self.active_document()
        if active is None:
            raise ValueError("Откройте нужную сборку в подключённом окне КОМПАС.")
        return self.cast(active, "IKompasDocument3D")

    def document_bodies(self):
        document = self.document_3d()
        return document, self.part_bodies(document.TopPart)

    def active_body_names(self):
        _, bodies = self.document_bodies()
        return [body.Name for body in bodies]

    def assembly_bodies(self, document):
        from pywintypes import com_error

        catalogue = defaultdict(list)
        owners = defaultdict(set)
        pending = [((), self.cast(document.TopPart, "IPart7"), False)]
        while pending:
            path, part, expanded = pending.pop()
            if not expanded:
                pending.append((path, part, True))
                try:
                    # ksAllParts includes repeated insertions and copies.
                    children = dispatch_items(part.PartsEx(0))
                except (AttributeError, TypeError, com_error):
                    children = self.child_parts(part)
                for child in reversed(children):
                    child = self.cast(child, "IPart7")
                    pending.append(((*path, child.Name), child, False))
                continue
            for raw in dispatch_items(self.cast(part, "IFeature7").ResultBodies):
                body = self.cast(raw, "IBody7")
                reference = getattr(body, "Reference", None)
                if reference:
                    if any(owner[:len(path)] == path and len(owner) > len(path)
                           for owner in owners[reference]):
                        continue  # An ancestor can also return its components' bodies.
                    owners[reference].add(path)
                catalogue[(*path, body.Name)].append((body, part if path else None))
        return catalogue

    def child_parts(self, part):
        collection = self.cast(part, "IPart7").Parts
        if collection is None:
            return []
        collection = self.cast(collection, "IParts7")
        return [self.cast(collection.Part(i), "IPart7") for i in range(collection.Count)]

    def document_components(self, active=None):
        document = self.document_3d(active)
        pending = [("", item) for item in reversed(self.child_parts(document.TopPart))]
        leaves = []
        while pending:
            parent, part = pending.pop()
            name = part.Name
            path = f"{parent}/{name}" if parent else name
            descendants = self.child_parts(part)
            if descendants:
                pending.extend((path, item) for item in reversed(descendants))
            else:
                leaves.append((path, name, part))
        counts = Counter(name for _, name, _ in leaves)
        items = [(name if counts[name] == 1 else path, part) for path, name, part in leaves]
        return document, items

    def active_component_names(self):
        _, items = self.document_components()
        return [name for name, _ in items]

    def open_step(self, path):
        self.connect()
        try:
            document = self.app.Documents.Open(str(path.resolve()), True, False)
            if document is None:
                raise RuntimeError("КОМПАС не вернул открытый документ. Проверьте результат импорта STEP.")
            return self.cast(document, "IKompasDocument")
        except Exception as exc:
            raise RuntimeError(f"Импорт {path.name} в КОМПАС: {exc}") from exc

    def highlight(self, parts, expected, occurrence_counts, *, components=False, bound_document=None):
        from pywintypes import com_error
        stage = "чтение открытого 3D-документа"
        try:
            active = self.active_document()
            if bound_document is not None and document_key(active) != bound_document:
                raise ValueError("Откройте документ КОМПАС, для которого построен этот граф.")
            if components:
                document, items = self.document_components(active)
            else:
                document = self.document_3d(active)
                bodies = self.part_bodies(document.TopPart)
                items = [(body.Name, body) for body in bodies]
            counts = Counter(name for name, _ in items)
            flat_match = counts == Counter(expected)
            if not flat_match and bound_document is None:
                raise ValueError("Активный документ КОМПАС не совпадает с графом по именам объектов.")
            indexed = {name: obj for name, obj in items if counts[name] == 1}
            hierarchy = None
            selected = []
            missing = []
            for graph_name, alias in parts:
                target = indexed.get(alias) if flat_match else None
                owner = None
                if target is None and bound_document is not None:
                    if components:
                        target = indexed.get(graph_name)
                    else:
                        if hierarchy is None:
                            hierarchy = self.assembly_bodies(document)
                        match = find_assembly_body(graph_name, hierarchy, occurrence_counts)
                        if match is not None:
                            target, owner = match
                if target is None:
                    missing.append(graph_name)
                else:
                    selected.append((graph_name, target, owner))
            stage = "выделение объектов через SelectionManager"
            selection = document.SelectionManager
            selection.UnselectAll()
            refused = []
            selected_components = set()
            for name, target, owner in selected:
                if selection.Select(target) is False:
                    if owner is not None and selection.Select(owner) is not False:
                        selected_components.add(owner.Name)
                    else:
                        refused.append(name)
            return missing, refused, sorted(selected_components)
        except ValueError:
            raise
        except com_error as exc:
            if exc.hresult in {-2147417848, -2147023174}:  # RPC_E_DISCONNECTED, RPC server unavailable
                self.app = None
                self.api5_app = None
            raise RuntimeError(f"{stage}: {exc}") from exc
        except Exception as exc:
            raise RuntimeError(f"{stage}: {exc}") from exc


def make_panel(root, dataset, connection, choose_dataset, bound_document=None):
    import tkinter as tk
    from tkinter import ttk

    from graph_view import GraphView

    report, expected, cad_names = dataset
    source_names = {part["no"]: part["name"] for part in report["parts"]}
    source_owners = {tuple(name.split("/")[:-1]) for name in source_names.values() if "/" in name}
    occurrence_counts = Counter(map(unnumbered_occurrence, source_owners))
    names = {part["no"]: cad_names.get(part["no"], part["name"]) for part in report["parts"]}
    frame = ttk.Frame(root, padding=8)
    frame.grid(row=0, column=0, sticky="nsew")
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(4, weight=1)
    title = f"{report['class']}  {report['title']}" if report["class"] else report["title"]
    ttk.Label(frame, text=title, font=("", 12, "bold"), wraplength=350).grid(sticky="w")
    ttk.Label(frame, text=f"Сборка {report['assembly']}    Модель {report['strategy']}").grid(
        sticky="w", pady=(3, 5)
    )
    status = tk.StringVar()
    detail = tk.StringVar()
    selected_scope = tk.StringVar()

    def select(parts, bases, label):
        graph.choose(parts, bases)
        selected_scope.set(label)
        detail.set(", ".join(names[i] for i in parts))
        if connection is None:
            status.set("Предварительный просмотр")
            return
        try:
            missing, refused, selected_components = connection.highlight(
                [(source_names[i], cad_names.get(i)) for i in parts], expected, occurrence_counts,
                components=report.get("selection_scope") == "components", bound_document=bound_document,
            )
        except (ImportError, ValueError, RuntimeError) as exc:
            status.set(f"Выделение в КОМПАС: {exc}")
        else:
            messages = []
            if missing:
                messages.append("Нет однозначного соответствия: " + ", ".join(missing))
            if refused:
                messages.append("КОМПАС отклонил выделение: " + ", ".join(refused))
            if selected_components:
                messages.append("Выделены компоненты: " + ", ".join(selected_components))
            status.set("\n".join(messages))

    def select_base_group(bases, label):
        parts = sorted({part for i in bases for part in report["bases"][i - 1]})
        select(parts, bases, label)

    def select_node(node):
        index = int(node[1:])
        if node.startswith("b"):
            select_base_group([index], f"База Б{index}")
        else:
            bases = [i for i, base in enumerate(report["bases"], 1) if index in base]
            suffix = ", ".join(f"Б{i}" for i in bases)
            label = f"{names[index]}  {suffix}" if bases else names[index]
            select([index], bases, label)

    def select_core():
        if report["core_bases"]:
            select_base_group(report["core_bases"], "Базы 2-ядра")
        else:
            select(report["review_parts"], [], "Детали для проверки")

    toolbar = ttk.Frame(frame)
    toolbar.grid(row=2, sticky="ew", pady=(0, 4))
    ttk.Button(toolbar, text="Сборка…", command=choose_dataset).pack(side="left")
    core = ttk.Button(toolbar, text="2-ядро", command=select_core)
    core.pack(side="left")
    if not (report["core_bases"] or report["review_parts"]):
        core.state(["disabled"])
    cycle = ttk.Button(toolbar, text="Гиперцикл", command=lambda: select_base_group(
        report["even_cover_bases"], "Чётный гиперцикл"
    ))
    cycle.pack(side="left")
    if not report["even_cover_bases"]:
        cycle.state(["disabled"])
    ttk.Button(toolbar, text="Снять", command=lambda: select([], [], "")).pack(side="left")
    controls = ttk.Frame(frame)
    controls.grid(row=3, sticky="ew")
    graph = GraphView(frame, report, names, select_node)
    for label, command in (("↶", lambda: graph.rotate(-math.pi / 12)),
                           ("↷", lambda: graph.rotate(math.pi / 12)),
                           ("Вписать", graph.reset)):
        ttk.Button(controls, text=label, width=8, command=command).pack(side="left")
    graph.grid(row=4, sticky="nsew", pady=6)
    ttk.Label(frame, textvariable=selected_scope, font=("", 10, "bold"), wraplength=350).grid(sticky="w")
    ttk.Label(frame, textvariable=detail, wraplength=350).grid(sticky="w")
    ttk.Label(frame, textvariable=status, wraplength=350).grid(sticky="w", pady=(3, 0))
    action = report["action"]
    if report["linear_order"]:
        action += "\nПорядок сборки: " + " → ".join(names[i] for i in report["linear_order"])
    ttk.Label(frame, text=action, wraplength=350).grid(sticky="w", pady=(5, 0))
    if report["core_bases"] or report["review_parts"]:
        select_core()
    elif connection is None:
        status.set("Предварительный просмотр")
    return frame


def load_active_dataset(document, strategy, active_body_names=None):
    if document and document.name.casefold() == "assembly-body11-check.step":
        return load_demo()
    source = find_metadata(document)
    if source:
        step = None
        if document.suffix.casefold() in {".step", ".stp"} and document.is_file():
            step = document
        names = None
        if not (step or paired_step(source)) and active_body_names:
            names = active_body_names()
        return load_dataset(source, strategy, step=step, body_names=names)
    if (document is None or not document.is_absolute()) and active_body_names:
        demo = load_demo()
        if Counter(active_body_names()) == Counter(demo[1]):
            return demo
    return None


def show_report(dataset, preview, strategy, tree_width, toolbar_height, source=None, request_file=None,
                *, session=None):
    import tkinter as tk
    from tkinter import filedialog, messagebox

    owner = None
    connection = session
    if not preview:
        from dock import attach, find_kompas_window
        owner = session.owner if session else find_kompas_window()
        connection = session or KompasSelection(owner)
        try:
            connection.connect()
        except (ImportError, RuntimeError):
            pass  # The panel reports the error and retries on selection.

    root = tk.Tk()
    initial_document = None
    if source and connection is not None:
        try:
            initial_document = document_key(connection.open_step(paired_step(source)))
        except (ImportError, RuntimeError) as exc:
            messagebox.showerror("Открытие сборки", str(exc), parent=root)
            root.destroy()
            return 1
    root.title("Проверка собираемости")
    root.geometry("405x580")
    root.minsize(375, 370)
    root.rowconfigure(0, weight=1)
    root.columnconfigure(0, weight=1)
    icons = [tk.PhotoImage(master=root, file=str(HERE / "native" / f"Vgc-{size}.png")) for size in (16, 32)]
    root.iconphoto(False, *icons)

    def enrich_catalog(current):
        if current is None or connection is None or current[0]["class"] is not None or current[0]["bases"]:
            return current
        try:
            components = connection.active_component_names()
        except Exception:
            return current
        return component_catalog(current, components) if components else current

    def choose_dataset():
        filename = filedialog.askopenfilename(parent=root, title="Открыть сборку Fusion 360 Gallery",
                                              filetypes=[("Данные Fusion", "*.json")])
        if not filename:
            return
        try:
            source_file = Path(filename)
            selected_dataset = load_dataset(source_file, strategy)
            bound_document = None
            if connection is not None:
                bound_document = document_key(connection.open_step(paired_step(source_file)))
        except (OSError, ValueError, TypeError, KeyError, ImportError, RuntimeError) as exc:
            messagebox.showerror("Данные сборки", str(exc), parent=root)
            return
        replace_panel(enrich_catalog(selected_dataset), bound_document=bound_document)

    panel = None

    def replace_panel(current, message=None, bound_document=None):
        nonlocal panel
        if panel is not None:
            panel.destroy()
        if current is None:
            from tkinter import ttk
            panel = ttk.Frame(root, padding=14)
            panel.grid(row=0, column=0, sticky="nsew")
            ttk.Label(
                panel,
                text=message or "Рядом с открытой сборкой не найден JSON Fusion 360 Gallery.",
                wraplength=340,
            ).grid(sticky="w", pady=(0, 10))
            ttk.Button(panel, text="Сборка…", command=choose_dataset).grid(sticky="w")
        else:
            panel = make_panel(root, current, connection, choose_dataset, bound_document)

    def use_active(path):
        try:
            bound_document = None
            if connection is not None:
                try:
                    active = connection.active_document()
                except (ImportError, RuntimeError):
                    active = None
                if active is not None:
                    active_path = document_path(active)
                    active_source = find_metadata(active_path) if path is not None else None
                    if path is None or path == active_path or (
                        active_source is not None and active_source == find_metadata(path)
                    ):
                        path = active_path
                        bound_document = document_key(active)
            names = connection.active_body_names if connection is not None else None
            return enrich_catalog(load_active_dataset(path, strategy, names)), None, bound_document
        except Exception as exc:
            return None, f"Данные открытой сборки: {exc}", None

    def dock_panel():
        if owner:
            try:
                attach(root, owner, tree_width, toolbar_height)
            except Exception:
                # Docking is optional even when the owner changes during startup.
                import logging
                logging.exception("Не удалось закрепить окно ВГЦ")

    if request_file or session:
        last_payload = None
        last_active = None
        shown = False
        root.protocol("WM_DELETE_WINDOW", root.withdraw)

        def current_assembly():
            from autostart import assembly_source

            document = session.active_document()
            source = assembly_source(document) if document is not None else None
            if source is None:
                return None, None
            return source or document.Name, Path(source) if source else None

        def watch():
            nonlocal last_payload, last_active, shown
            try:
                payload = request_file.read_text(encoding="utf-16") if request_file else None
            except (OSError, UnicodeError):
                payload = None
            try:
                if payload is not None and payload != last_payload:
                    last_payload = payload
                    _, _, document = payload.partition("\n")
                    path = Path(document) if document else None
                    if session:
                        last_active, active_path = current_assembly()
                        if last_active is not None:
                            path = active_path
                    current, message, bound_document = use_active(path)
                    if current is not None or document or panel is None:
                        replace_panel(current, message, bound_document)
                    root.deiconify()
                    root.lift()
                    if not shown:
                        shown = True
                        dock_panel()
                elif session:
                    key, path = current_assembly()
                    if key != last_active:
                        last_active = key
                        if key is not None:
                            replace_panel(*use_active(path))
                            root.deiconify()
                        else:
                            replace_panel(None, "Откройте сборку Fusion 360 Gallery в КОМПАС.")
            except Exception:
                import logging
                logging.exception("Не удалось обновить панель ВГЦ")
            finally:
                root.after(1000 if session else 300, watch)

        if session:
            replace_panel(None, "Откройте сборку Fusion 360 Gallery в КОМПАС.")
            dock_panel()
            shown = True
        else:
            root.withdraw()
        root.after(350, watch)
    elif dataset is None:
        replace_panel(*use_active(None))
    else:
        replace_panel(enrich_catalog(dataset), bound_document=initial_document)
    if not request_file and not session:
        dock_panel()
    root.mainloop()
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", action="store_true", help="Показать окно без подключения к КОМПАС.")
    parser.add_argument("--assembly", type=Path, help="Путь к assembly.json рядом с assembly.step.")
    parser.add_argument("--strategy", choices=["S1", "S2", "S3"], default="S2")
    parser.add_argument("--tree-width", type=int, help="Ширина дерева КОМПАС в пикселях.")
    parser.add_argument("--toolbar-height", type=int, help="Высота верхней панели КОМПАС в пикселях.")
    parser.add_argument("--native-request", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not args.preview and sys.platform != "win32":
        parser.error("Для выделения нужен КОМПАС‑3D на Windows. Для просмотра окна используйте --preview.")
    if not args.preview and importlib.util.find_spec("win32com") is None:
        try:
            install_pywin32()
        except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
            print(f"Установка pywin32 не выполнена: {exc}", file=sys.stderr)
            return 1
        return subprocess.call([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]])

    if args.strategy != "S2" and not (args.assembly or args.native_request):
        parser.error("Для S1 и S3 укажите --assembly.")
    try:
        dataset = load_dataset(args.assembly, args.strategy) if args.assembly else None
        if args.preview and not args.native_request and dataset is None:
            dataset = load_demo()
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
    if args.native_request and not args.preview:
        from autostart import singleton

        with singleton(f"VgcPanel-{args.native_request.stem}") as acquired:
            if not acquired:
                return 0
            return show_report(dataset, False, args.strategy, args.tree_width, args.toolbar_height,
                               args.assembly, args.native_request)
    return show_report(dataset, args.preview, args.strategy, args.tree_width, args.toolbar_height,
                       args.assembly, args.native_request)


if __name__ == "__main__":
    sys.exit(main())
