"""Inspect a Fusion 360 Gallery assembly in KOMPAS-3D."""

import argparse
import hashlib
import importlib.util
import json
import math
import subprocess
import sys
import sysconfig
from collections import Counter
from pathlib import Path

from dataset import load_dataset, step_names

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


class KompasSelection:
    def __init__(self, owner):
        self.owner = owner
        self.app = None

    def connect(self):
        from pywintypes import com_error
        from win32com.client import GetActiveObject, gencache

        if self.app is not None:
            return
        try:
            try:
                active = GetActiveObject("Kompas.Application.7")
            except com_error as exc:
                if exc.hresult != -2147221021:  # MK_E_UNAVAILABLE
                    raise
                try:
                    legacy = GetActiveObject("Kompas.Application.5")
                except com_error as legacy_error:
                    if legacy_error.hresult != -2147221021 or not self.owner:
                        raise
                    from win32gui import IsWindow
                    if not IsWindow(self.owner):
                        raise
                    # The running KOMPAS window is present, but neither class is in the ROT.
                    legacy = gencache.EnsureDispatch("Kompas.Application.5")
                active = gencache.EnsureDispatch(legacy).ksGetApplication7()
            self.app = gencache.EnsureDispatch(active)
        except com_error as exc:
            if exc.hresult == -2147221021:
                raise RuntimeError(
                    "КОМПАС не предоставил COM-подключение. Запустите панель и КОМПАС "
                    "от одного пользователя с одинаковыми правами."
                ) from exc
            raise RuntimeError(f"Подключение к КОМПАС: {exc}") from exc
        except Exception as exc:
            raise RuntimeError(f"Подключение к КОМПАС: {exc}") from exc

    def open_step(self, path):
        self.connect()
        try:
            document = self.app.Documents.Open(str(path.resolve()), True, False)
            if document is None:
                raise RuntimeError("КОМПАС не вернул открытый документ. Проверьте результат импорта STEP.")
        except Exception as exc:
            raise RuntimeError(f"Импорт {path.name} в КОМПАС: {exc}") from exc

    def highlight(self, body_names, expected):
        from pywintypes import com_error
        from win32com.client import CastTo

        self.connect()
        stage = "получение открытого 3D-документа"
        try:
            active = self.app.ActiveDocument
            if active is None:
                raise ValueError("Откройте нужный STEP в подключённом окне КОМПАС.")
            document = CastTo(active, "IKompasDocument3D")
            stage = "чтение результирующих тел документа"
            feature = CastTo(document.TopPart, "IFeature7")
            bodies = [CastTo(body, "IBody7") for body in (feature.ResultBodies or ())]
            indexed = {body.Name: body for body in bodies}
            if Counter(body.Name for body in bodies) != Counter(expected):
                raise ValueError("Активный документ КОМПАС не совпадает с выбранным STEP по именам тел.")
            selected = [indexed[name] for name in body_names]
            stage = "выделение тел через SelectionManager"
            selection = document.SelectionManager
            selection.UnselectAll()
            for body in selected:
                if selection.Select(body) is False:
                    raise RuntimeError(f"КОМПАС отклонил выделение {body.Name}.")
        except ValueError:
            raise
        except com_error as exc:
            if exc.hresult in {-2147417848, -2147023174}:  # RPC_E_DISCONNECTED, RPC server unavailable
                self.app = None
            raise RuntimeError(f"{stage}: {exc}") from exc
        except Exception as exc:
            raise RuntimeError(f"{stage}: {exc}") from exc


def make_panel(root, dataset, connection, choose_dataset):
    import tkinter as tk
    from tkinter import ttk

    from graph_view import GraphView

    report, expected, cad_names = dataset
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
        missing = [names[i] for i in parts if i not in cad_names]
        try:
            connection.highlight([cad_names[i] for i in parts if i in cad_names], expected)
        except (ImportError, ValueError, RuntimeError) as exc:
            status.set(f"Выделение в КОМПАС: {exc}")
        else:
            status.set("Нет однозначного соответствия: " + ", ".join(missing) if missing else "")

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
    elif preview:
        status.set("Предварительный просмотр")
    return frame


def show_report(dataset, preview, strategy, tree_width, toolbar_height, source=None):
    import tkinter as tk
    from tkinter import filedialog, messagebox

    owner = None
    connection = None
    if not preview:
        from dock import attach, find_kompas_window
        owner = find_kompas_window()
        connection = KompasSelection(owner)
        try:
            connection.connect()
        except (ImportError, RuntimeError):
            pass  # The panel reports the error and retries on selection.

    root = tk.Tk()
    if source and connection is not None:
        try:
            connection.open_step(source.with_suffix(".step"))
        except (ImportError, RuntimeError) as exc:
            messagebox.showerror("Открытие сборки", str(exc), parent=root)
            root.destroy()
            return 1
    root.title("Проверка собираемости")
    root.geometry("405x580")
    root.minsize(375, 370)
    root.rowconfigure(0, weight=1)
    root.columnconfigure(0, weight=1)
    icon = tk.PhotoImage(width=16, height=16)
    root.iconphoto(False, icon)

    def choose_dataset():
        filename = filedialog.askopenfilename(parent=root, title="Открыть сборку Fusion 360 Gallery",
                                              filetypes=[("Данные Fusion", "*.json")])
        if not filename:
            return
        try:
            source_file = Path(filename)
            selected_dataset = load_dataset(source_file, strategy)
            if connection is not None:
                connection.open_step(source_file.with_suffix(".step"))
        except (OSError, ValueError, TypeError, KeyError, ImportError, RuntimeError) as exc:
            messagebox.showerror("Данные сборки", str(exc), parent=root)
            return
        nonlocal panel
        panel.destroy()
        panel = make_panel(root, selected_dataset, connection, choose_dataset)

    panel = make_panel(root, dataset, connection, choose_dataset)
    if owner:
        attach(root, owner, tree_width, toolbar_height)
    root.mainloop()
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", action="store_true", help="Показать окно без подключения к КОМПАС.")
    parser.add_argument("--assembly", type=Path, help="Путь к assembly.json рядом с assembly.step.")
    parser.add_argument("--strategy", choices=["S1", "S2", "S3"], default="S2")
    parser.add_argument("--tree-width", type=int, help="Ширина дерева КОМПАС в пикселях.")
    parser.add_argument("--toolbar-height", type=int, help="Высота верхней панели КОМПАС в пикселях.")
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

    if args.strategy != "S2" and not args.assembly:
        parser.error("Для S1 и S3 укажите --assembly.")
    try:
        dataset = load_dataset(args.assembly, args.strategy) if args.assembly else load_demo()
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
    return show_report(dataset, args.preview, args.strategy, args.tree_width, args.toolbar_height, args.assembly)


if __name__ == "__main__":
    sys.exit(main())
