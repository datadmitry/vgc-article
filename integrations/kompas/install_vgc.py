"""Register the native VGC application in the current KOMPAS profile."""

import importlib.util
import ntpath
import subprocess
import sys
import tempfile
from pathlib import Path

from show_in_kompas import HERE, KompasSelection, install_pywin32

RIBBON_SET = "Vgc_DiagnosticsSet"
OPEN_COMMAND = 1


def verify_native_menu(path):
    import ctypes
    from ctypes import wintypes

    try:
        native = ctypes.WinDLL(str(path), winmode=0x1100)
        resource_id = native.LIBRARYID
        resource_id.argtypes = []
        resource_id.restype = ctypes.c_uint
        user = ctypes.WinDLL("user32", use_last_error=True)
        user.LoadMenuW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
        user.LoadMenuW.restype = wintypes.HMENU
        user.GetMenuItemID.argtypes = [wintypes.HMENU, ctypes.c_int]
        user.GetMenuItemID.restype = ctypes.c_uint
        user.DestroyMenu.argtypes = [wintypes.HMENU]
        menu_id = resource_id()
        menu = user.LoadMenuW(native._handle, menu_id)
        if not menu:
            raise OSError(f"ресурс меню {menu_id} недоступен, Win32 {ctypes.get_last_error()}")
        try:
            if user.GetMenuItemID(menu, 0) != OPEN_COMMAND:
                raise RuntimeError(f"в ресурсе меню {menu_id} не найдена команда ВГЦ")
        finally:
            user.DestroyMenu(menu)
    except (AttributeError, OSError, RuntimeError) as exc:
        raise RuntimeError(f"Проверка {path.name}: {exc}") from exc


def find_registered_library(session, libraries, path):
    from pywintypes import com_error

    try:
        by_path = libraries.Item(str(path))
    except com_error:
        by_path = None
    target = ntpath.normcase(ntpath.normpath(str(path)))

    def matching_library(raw):
        if raw is not None:
            item = session.cast(raw, "IProceduresLibrary")
            name = item.PathName
            if name and ntpath.normcase(ntpath.normpath(name)) == target:
                return item
        return None

    try:
        match = matching_library(by_path)
        if match is not None:
            return match
        count = libraries.Count
    except (AttributeError, RuntimeError, TypeError, com_error):
        return None
    for index in range(count):
        try:
            match = matching_library(libraries.Item(index))
            if match is not None:
                return match
        except (AttributeError, RuntimeError, TypeError, com_error):
            continue
    return None


def connect_library(session, raw):
    library = session.cast(raw, "IProceduresLibrary")
    if not library.Attach:
        library.Attach = True
    if not library.Attach:
        return "registered", ["КОМПАС не подключил библиотеку (Attach=False)."]
    if not library.AddIns:
        return "registered", ["КОМПАС подключил библиотеку без расширения ленты (AddIns=False)."]
    procedures = session.cast(library.Procedures, "IProcedures")
    if procedures.ItemByID(OPEN_COMMAND) is None:
        return "registered", [f"КОМПАС не нашёл команду ВГЦ (ID {OPEN_COMMAND})."]
    return "ribbon", []


def register_library(session, path):
    from pywintypes import com_error

    manager = session.cast(session.app.LibraryManager, "ILibraryManager")
    libraries = session.cast(manager.ProceduresLibraries, "IProceduresLibraries")
    failures = []
    library = None
    try:
        library = find_registered_library(session, libraries, path)
        if library is None:
            library = libraries.Add(str(path), "")
            if library is None:
                library = find_registered_library(session, libraries, path)
        if library is None:
            error = session.app.KompasError
            code, description = (error.Code, error.Description) if error is not None else (None, "")
            failures.append(f"Конфигуратор: {code or 'без кода'} {description or ''}".rstrip())
    except (AttributeError, RuntimeError, TypeError, com_error) as exc:
        failures.append(f"Конфигуратор: {exc}")
    if library is not None:
        try:
            return connect_library(session, library)
        except (AttributeError, RuntimeError, TypeError, com_error) as exc:
            return "registered", [f"Подключение расширения ленты: {exc}"]

    try:
        library_id = session.legacy_application().ksAttachKompasLibrary(str(path))
        if library_id:
            return "attached", failures
        failures.append("API 5: подключение вернуло 0")
    except (AttributeError, TypeError, RuntimeError, com_error) as exc:
        failures.append(f"API 5: {exc}")
    return "manual", failures


def activate_ribbon(session, document):
    from pywintypes import com_error

    try:
        ribbon = session.cast(document, "IKompasDocument1")
        if ribbon.ActivateToolbarSet(RIBBON_SET):
            print("КОМПАС активировал набор ленты «ВГЦ».", flush=True)
            return True
        reason = "КОМПАС отклонил активацию набора"
    except (AttributeError, RuntimeError, TypeError, com_error) as exc:
        reason = str(exc)
    print(f"Лента ВГЦ: {reason} ({RIBBON_SET}).", flush=True)
    return False


def trace_offset(log):
    try:
        return log.stat().st_size
    except OSError:
        return 0


def read_trace(log, offset):
    try:
        with log.open("rb") as stream:
            stream.seek(min(offset, log.stat().st_size))
            return stream.read(4096).decode("ascii", errors="replace").strip()
    except OSError:
        return ""


def main(restart_required=True, *, session=None):
    if sys.platform != "win32":
        print("Установку ВГЦ нужно запустить на компьютере с КОМПАС‑3D для Windows.", file=sys.stderr)
        return 1
    try:
        if importlib.util.find_spec("win32com") is None:
            install_pywin32()
            return subprocess.call([sys.executable, str(Path(__file__).resolve())])
        import winreg
        from win32process import GetWindowThreadProcessId

        from dock import find_kompas_window
        owner = session.owner if session else find_kompas_window()
        if not owner:
            raise RuntimeError("Откройте один экземпляр КОМПАС‑3D перед регистрацией приложения.")
        native = HERE / "native"
        for name in ("Vgc.rtw", "Vgc.xml", "Vgc-Base.otf"):
            if not (native / name).is_file():
                raise RuntimeError(f"В папке native отсутствует {name}. Обновите копию репозитория.")
        direct_session = session is not None
        session = session or KompasSelection(owner)
        session.connect()
        path = native / "Vgc.rtw"
        verify_native_menu(path)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\VgcAssemblyCheck") as key:
            winreg.SetValueEx(key, "Python", 0, winreg.REG_SZ, str(Path(sys.executable).absolute()))
        _, process_id = GetWindowThreadProcessId(owner)
        trace_log = Path(tempfile.gettempdir()) / f"vgc-rtw-{process_id}.log"
        trace_start = trace_offset(trace_log)
        if not direct_session:
            from autostart import enable_monitor
            print("Запускаю резервный монитор ВГЦ…", flush=True)
            restart_warning = enable_monitor()
            if restart_warning:
                print(f"Перезапуск прежнего монитора: {restart_warning}")
            print("Резервное открытие панели для сборок включено.", flush=True)
        status, details = register_library(session, path)
        if status == "ribbon" and restart_required:
            document = session.active_document()
            if document is not None and document.DocumentType in {4, 5, 7}:
                activate_ribbon(session, document)
    except Exception as exc:
        print(f"Регистрация ВГЦ: {exc}", file=sys.stderr)
        return 1
    if status == "ribbon":
        print("КОМПАС распознал расширение ленты и команду «Проверка собираемости (ВГЦ)».")
        if restart_required:
            print("После перезапуска КОМПАС откройте 3D-модель и выберите на ленте набор «ВГЦ».")
        else:
            print("Откройте сборку в запущенном окне.")
        return 0
    if status == "registered":
        print("Библиотека сохранена в конфигураторе. Загрузка команды на ленту не подтверждена.")
    elif status == "attached":
        print("Библиотека подключена на текущий сеанс через API 5. Загрузка команды на ленту не подтверждена.")
    else:
        print("КОМПАС не подтвердил подключение библиотеки. Файл для Конфигуратора приложений:")
        print(path)
    for detail in details:
        print(f"  {detail}")
    trace = read_trace(trace_log, trace_start)
    print(f"Журнал Vgc.rtw, процесс КОМПАС {process_id}:")
    print(trace or "Записей о вызовах Vgc.rtw в процессе КОМПАС за эту попытку нет.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
