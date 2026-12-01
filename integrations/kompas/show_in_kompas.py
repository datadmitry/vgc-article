"""Run the S2 demo against the tagged STEP already open in KOMPAS-3D."""

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import sysconfig
from collections import Counter
from pathlib import Path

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
    return mapping, report, example / "hypergraph.png"


def import_body_names():
    # The tagged fixture gives a stronger check than the document caption,
    # which the STEP importer can set to Untitled.
    fixture = HERE / "fixtures" / SAMPLE / "assembly-body11-check.step"
    return re.findall(r"MANIFOLD_SOLID_BREP\('([^']+)'", fixture.read_text(encoding="ascii"))


def match_bodies(bodies, mapping, expected_names):
    indexed = {body.Name: body for body in bodies}
    if Counter(body.Name for body in bodies) != Counter(expected_names):
        raise ValueError("Откройте проверочный STEP с 15 телами и метками Body11_STEP_131/132.")
    return [indexed[entry["body"]] for entry in mapping["selection"]]


def highlight(mapping):
    from pywintypes import com_error
    from win32com.client import CastTo, GetActiveObject, gencache

    stage = "подключение к открытому КОМПАС‑3D"
    try:
        try:
            active_app = GetActiveObject("Kompas.Application.7")
        except com_error:
            legacy_app = gencache.EnsureDispatch(GetActiveObject("Kompas.Application.5"))
            active_app = legacy_app.ksGetApplication7()
        app = gencache.EnsureDispatch(active_app)
        stage = "получение открытого 3D-документа"
        document = CastTo(app.ActiveDocument, "IKompasDocument3D")
        stage = "чтение результирующих тел документа"
        feature = CastTo(document.TopPart, "IFeature7")
        bodies = [CastTo(body, "IBody7") for body in (feature.ResultBodies or ())]
        selected = match_bodies(bodies, mapping, import_body_names())
        stage = "выделение тел через SelectionManager"
        selection = document.SelectionManager
        selection.UnselectAll()
        for body in selected:
            if selection.Select(body) is False:
                raise RuntimeError(f"КОМПАС отклонил выделение {body.Name}.")
    except ValueError:
        raise
    except Exception as exc:
        raise RuntimeError(f"{stage}: {exc}") from exc


def show_report(mapping, report, image_path, status=None):
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("Проверка собираемости")
    icon = tk.PhotoImage(width=16, height=16)
    root.iconphoto(False, icon)
    frame = ttk.Frame(root, padding=16)
    frame.grid()
    ttk.Label(frame, text=f"{report['class']}  {report['title']}", font=("", 13, "bold"),
              wraplength=480).grid(sticky="w")
    ttk.Label(frame, text=f"Сборка {report['assembly']}    Модель {report['strategy']}").grid(
        sticky="w", pady=(4, 0)
    )
    if status:
        ttk.Label(frame, text=status, wraplength=480).grid(sticky="w", pady=(6, 0))

    graph = tk.PhotoImage(file=str(image_path)).subsample(2)
    ttk.Label(frame, image=graph).grid(pady=8, sticky="w")
    body_names = {part["no"]: part["name"] for part in report["parts"]}
    body_names.update({entry["part"]: entry["body"] for entry in mapping["selection"]})
    ttk.Label(frame, text="Базы 2-ядра", font=("", 10, "bold")).grid(sticky="w", pady=(0, 4))
    bases = "\n".join(
        f"Б{i}    " + ", ".join(body_names[part] for part in report["bases"][i - 1])
        for i in report["core_bases"]
    )
    ttk.Label(frame, text=bases, wraplength=480, justify="left").grid(sticky="w")
    ttk.Label(frame, text=report["action"], wraplength=480, justify="left").grid(
        sticky="w", pady=(10, 0)
    )
    ttk.Button(frame, text="Закрыть", command=root.destroy).grid(sticky="e", pady=(12, 0))
    root.mainloop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", action="store_true", help="Показать окно без подключения к КОМПАС.")
    args = parser.parse_args()
    mapping, report, image_path = load_demo()
    if args.preview:
        show_report(mapping, report, image_path, "Предварительный просмотр")
        return 0
    if sys.platform != "win32":
        parser.error("Для выделения нужен КОМПАС‑3D на Windows. Для просмотра окна используйте --preview.")
    if importlib.util.find_spec("win32com") is None:
        try:
            install_pywin32()
        except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
            print(f"Установка pywin32 не выполнена: {exc}", file=sys.stderr)
            return 1
        # A fresh interpreter processes the wheel's .pth file.
        return subprocess.call([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]])

    try:
        highlight(mapping)
    except (ImportError, ValueError, RuntimeError) as exc:
        print(f"Выделение не выполнено: {exc}", file=sys.stderr)
        show_report(mapping, report, image_path, f"Выделение не выполнено: {exc}")
        return 1
    show_report(mapping, report, image_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
