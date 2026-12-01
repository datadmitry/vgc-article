"""Per-user fallback for opening the VGC panel when a KOMPAS assembly becomes active."""

import ctypes
import logging
import os
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from ctypes import wintypes

HERE = Path(__file__).resolve().parent
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "VgcKompasMonitor"


@contextmanager
def singleton(name):
    import win32api
    import win32event

    handle = win32event.CreateMutex(None, False, f"Local\\{name}")
    try:
        yield win32api.GetLastError() != 183  # ERROR_ALREADY_EXISTS
    finally:
        handle.Close()


def startup_command():
    python = Path(sys.executable).absolute()
    pythonw = python.with_name("pythonw.exe")
    return [str(pythonw if pythonw.is_file() else python), str(HERE / "autostart.py")]


def restart_previous_monitor(command):
    from pywintypes import com_error, error
    from win32api import OpenProcess, TerminateProcess
    from win32com.client import GetObject
    from win32event import WaitForSingleObject

    # Restart only our old watcher for this exact checkout and interpreter.
    try:
        wmi = GetObject(r"winmgmts:\\.\root\cimv2")
        processes = wmi.ExecQuery("SELECT CommandLine, ExecutablePath, ProcessId FROM Win32_Process "
                                  "WHERE Name='python.exe' OR Name='pythonw.exe'")
        split = ctypes.windll.shell32.CommandLineToArgvW
        split.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
        split.restype = ctypes.POINTER(ctypes.c_wchar_p)
        release = ctypes.windll.kernel32.LocalFree
        release.argtypes = [ctypes.c_void_p]
        release.restype = ctypes.c_void_p
        query_image = ctypes.WinDLL("kernel32", use_last_error=True).QueryFullProcessImageNameW
        query_image.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        query_image.restype = wintypes.BOOL
        expected = [os.path.normcase(os.path.normpath(arg)) for arg in command]
        for process in processes:
            raw = process.CommandLine
            actual_exe = process.ExecutablePath
            if not raw or not actual_exe or os.path.normcase(os.path.normpath(actual_exe)) != expected[0]:
                continue
            count = ctypes.c_int()
            args = split(raw, ctypes.byref(count))
            if not args:
                continue
            try:
                actual = [os.path.normcase(os.path.normpath(args[i])) for i in range(count.value)]
                if actual == expected:
                    pid = process.ProcessId
                    # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_TERMINATE
                    handle = OpenProcess(0x00101001, False, pid)
                    try:
                        image = ctypes.create_unicode_buffer(32768)
                        size = wintypes.DWORD(len(image))
                        if not query_image(int(handle), 0, image, ctypes.byref(size)):
                            return f"Не удалось подтвердить путь процесса монитора (PID {pid})"
                        if os.path.normcase(os.path.normpath(image.value)) != expected[0]:
                            return f"Путь процесса PID {pid} изменился, завершение отменено"
                        TerminateProcess(handle, 0)
                        if WaitForSingleObject(handle, 5000) != 0:
                            return f"Прежний монитор ВГЦ (PID {pid}) ещё не завершился"
                    finally:
                        handle.Close()
            finally:
                release(args)
    except (AttributeError, OSError, TypeError, com_error, error) as exc:
        return str(exc)
    return None



def enable_monitor():
    import winreg

    command = startup_command()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(command))
    restart_warning = restart_previous_monitor(command)
    subprocess.Popen(command, creationflags=subprocess.CREATE_NO_WINDOW)
    return restart_warning


def request_path(pid):
    return Path(tempfile.gettempdir()) / f"vgc-kompas-{pid}.txt"


def publish_request(path, source):
    try:
        # Keep a fresh source path supplied by the native event, especially for Untitled STEP imports.
        stamp = path.stat().st_mtime
        sequence, _, original = path.read_text(encoding="utf-16").partition("\n")
        same_document = original and (not source or Path(source).with_suffix("") == Path(original).with_suffix(""))
        if same_document and sequence.isdecimal() and len(sequence) <= 10 and time.time() - stamp < 3:
            return
    except (OSError, UnicodeError):
        pass
    pending = path.with_suffix(".monitor.tmp")
    pending.write_text(f"{time.time_ns()}\n{source}", encoding="utf-16")
    os.replace(pending, path)


def assembly_source(document):
    from dataset import find_metadata
    from show_in_kompas import document_path

    path = document_path(document)
    suffix = path.suffix.casefold() if path else ""
    if document.DocumentType in {5, 7} or suffix in {".a3d", ".step", ".stp"}:
        return str(path or "")
    # KOMPAS can save an imported Fusion assembly as a multi-body part.
    if suffix == ".m3d" and find_metadata(path):
        return str(path)
    return None


def watch_kompas():
    from pywintypes import com_error
    from win32gui import IsWindowVisible
    from win32process import GetWindowThreadProcessId

    from dock import find_kompas_window
    from show_in_kompas import KompasSelection

    connection = None
    current = None
    child = None
    state = None

    def report(message):
        nonlocal state
        if message != state:
            logging.info(message)
            state = message

    while True:
        try:
            if connection is None or not IsWindowVisible(connection.owner):
                owner = find_kompas_window()
                connection = KompasSelection(owner) if owner else None
                current = None
                child = None
            if connection is not None:
                document = connection.active_document()
                source = assembly_source(document) if document is not None else None
                _, pid = GetWindowThreadProcessId(connection.owner)
                if source is None:
                    current = None
                    report("Активной сборки нет" if document is None else f"Активен документ другого типа: {document.DocumentType}")
                else:
                    # Use the document name for an unsaved assembly with no absolute path.
                    key = (pid, source or document.Name)
                    if key != current:
                        path = request_path(pid)
                        publish_request(path, source)
                        if child is None or child.poll() is not None:
                            console = Path(sys.executable).with_name("python.exe")
                            launcher = str(console) if console.is_file() else sys.executable
                            with monitor_log().open("ab") as output:
                                child = subprocess.Popen(
                                    [launcher, str(HERE / "show_in_kompas.py"), "--native-request", str(path)],
                                    creationflags=subprocess.CREATE_NO_WINDOW,
                                    stdout=output, stderr=output,
                                )
                        current = key
                        report(f"Запрос открытия окна для {source or document.Name}")
                    elif child is not None and child.poll() not in {None, 0}:
                        report(f"Окно завершилось с кодом {child.returncode}")
            else:
                report("Ожидание окна КОМПАС")
        except (AttributeError, OSError, RuntimeError, TypeError, com_error) as exc:
            report(f"{type(exc).__name__}: {exc}")
            if connection is not None:
                connection.app = None
                connection.api5_app = None
        time.sleep(1.5 if connection else 3)


def monitor_log():
    return Path(tempfile.gettempdir()) / "vgc-kompas-monitor.log"


def diagnose():
    from dock import find_kompas_window
    from dataset import find_metadata
    from show_in_kompas import KompasSelection

    path = monitor_log()
    print(f"Журнал автозапуска: {path}", flush=True)
    if path.is_file():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines()[-8:]:
            print(line)
    owner = find_kompas_window()
    if not owner:
        raise RuntimeError("Не найдено единственное главное окно КОМПАС.")
    session = KompasSelection(owner)
    document = session.active_document()
    if document is None:
        documents = session.open_documents()
        print(f"Открытых документов в подключённом КОМПАС: {len(documents)}", flush=True)
        for item in documents[:10]:
            print(f"  {item.Name}  тип {item.DocumentType}")
        raise RuntimeError("КОМПАС не указал активный документ.")
    from show_in_kompas import document_path

    source = document_path(document)
    metadata = find_metadata(source)
    print(f"Тип документа: {document.DocumentType}", flush=True)
    print(f"Путь документа: {source or 'КОМПАС не вернул путь'}", flush=True)
    print(f"Найденный JSON: {metadata or 'не найден по пути документа'}", flush=True)
    print("Открываю окно ВГЦ в диагностическом режиме.", flush=True)
    return subprocess.call([sys.executable, str(HERE / "show_in_kompas.py")])


if __name__ == "__main__" and sys.platform == "win32":
    if "--diagnose" in sys.argv:
        try:
            sys.exit(diagnose())
        except Exception as exc:
            print(f"Диагностика ВГЦ: {exc}", file=sys.stderr)
            sys.exit(1)
    logging.basicConfig(filename=monitor_log(), encoding="utf-8",
                        level=logging.INFO, format="%(asctime)s %(message)s")
    with singleton(RUN_NAME) as acquired:
        if acquired:
            logging.info("Монитор ВГЦ запущен")
            watch_kompas()
