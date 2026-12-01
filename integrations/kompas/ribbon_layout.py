"""Read ribbon declarations from the installed KOMPAS configuration."""

import re
from pathlib import Path
from xml.etree import ElementTree


TRAY_IDS = {"m3d_main", "a3d_main"}
DIAGNOSTICS = re.compile(r"diagnost|collision|диагност|коллизи", re.IGNORECASE)
LAYOUT_TAGS = {"toolbartray", "toolbarset", "toolbar", "appcommand"}


def describe_layout(path):
    root = ElementTree.parse(path).getroot()
    parents = {child: parent for parent in root.iter() for child in parent}
    for node in root.iter():
        tag = node.tag.rsplit("}", 1)[-1].casefold()
        if tag not in LAYOUT_TAGS:
            continue
        identifier = node.get("id", "")
        title = node.get("title", "")
        parent = parents.get(node)
        tray_binding = (
            tag == "toolbarset" and parent is not None
            and parent.tag.rsplit("}", 1)[-1].casefold() == "toolbartray"
            and parent.get("id", "").casefold() in TRAY_IDS
        )
        diagnostics = DIAGNOSTICS.search(f"{identifier} {title}")
        if not (tray_binding or identifier.casefold() in TRAY_IDS or diagnostics):
            continue
        chain = []
        ancestor = node
        while ancestor is not None:
            name = ancestor.tag.rsplit("}", 1)[-1]
            if name.casefold() in LAYOUT_TAGS:
                chain.append(f"{name} {ancestor.get('id', '')}".strip())
            ancestor = parents.get(ancestor)
        location = " / ".join(reversed(chain))
        yield f"{location} — {title}" if title else location


def registered_manifests(session):
    from pywintypes import com_error

    manager = session.cast(session.app.LibraryManager, "ILibraryManager")
    libraries = session.cast(manager.ProceduresLibraries, "IProceduresLibraries")
    for index in range(libraries.Count):
        try:
            raw = libraries.Item(index)
            if raw is not None:
                library = session.cast(raw, "IProceduresLibrary")
                if library.PathName:
                    yield Path(library.PathName).with_suffix(".xml")
        except (AttributeError, RuntimeError, TypeError, com_error):
            continue


def inspect_ribbon(session):
    from pywintypes import com_error

    legacy = session.legacy_application()
    scanned = set()
    hits = 0
    def report(path, name):
        nonlocal hits
        if path in scanned or not path.is_file():
            return
        scanned.add(path)
        try:
            if path.stat().st_size > 8 * 1024 * 1024:
                return
            matches = list(describe_layout(path))
        except (OSError, ElementTree.ParseError):
            return
        if matches:
            print(name, flush=True)
            for match in matches:
                print(f"  {match}", flush=True)
            hits += len(matches)

    # ksSystemFiles, ksApplications and ksConfigurations from ksSystemPathTypeEnum.
    for kind, label in ((0, "Системные файлы"), (1, "Приложения"), (3, "Конфигурация")):
        try:
            result = legacy.ksGetFullPathFromSystemPath(".", kind)
        except com_error as exc:
            print(f"{label}: {exc}", flush=True)
            continue
        directory = Path(result) if result else None
        if directory is None or not directory.is_absolute() or not directory.is_dir():
            print(f"{label}: КОМПАС не вернул каталог.", flush=True)
            continue
        directory = directory.resolve()
        print(f"{label}: {directory.name}", flush=True)
        for path in sorted(directory.rglob("*.xml")):
            path = path.resolve()
            if path.is_relative_to(directory):
                report(path, path.relative_to(directory))
    print("Манифесты зарегистрированных приложений:", flush=True)
    try:
        for path in registered_manifests(session):
            if path.is_absolute():
                report(path.resolve(), path.name)
    except (AttributeError, RuntimeError, TypeError, com_error) as exc:
        print(f"  КОМПАС не вернул список приложений: {exc}", flush=True)
    print(f"Лента КОМПАС: найдено объявлений {hits} в {len(scanned)} файлах XML.", flush=True)
