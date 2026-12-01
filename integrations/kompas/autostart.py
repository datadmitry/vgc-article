"""Per-user fallback for opening the VGC panel when a KOMPAS assembly becomes active."""

import os
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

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


def enable_monitor():
    import winreg

    command = startup_command()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(command))
    subprocess.Popen(command, creationflags=subprocess.CREATE_NO_WINDOW)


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
    path = document.PathName or ""
    if document.DocumentType in {5, 7} or Path(path).suffix.casefold() in {".a3d", ".step", ".stp"}:
        return path
    return None


def watch_kompas():
    from pywintypes import com_error
    from win32gui import IsWindow
    from win32process import GetWindowThreadProcessId

    from dock import find_kompas_window
    from show_in_kompas import KompasSelection

    connection = None
    current = None
    child = None
    while True:
        try:
            if connection is None or not IsWindow(connection.owner):
                owner = find_kompas_window()
                connection = KompasSelection(owner) if owner else None
                current = None
                child = None
            if connection is not None:
                connection.connect()
                document = connection.app.ActiveDocument
                source = assembly_source(document) if document is not None else None
                _, pid = GetWindowThreadProcessId(connection.owner)
                if source is None:
                    current = None
                else:
                    # Use the document name for an unsaved assembly with no absolute path.
                    key = (pid, source or document.Name)
                    if key != current:
                        path = request_path(pid)
                        publish_request(path, source)
                        if child is None or child.poll() is not None:
                            child = subprocess.Popen(
                                [sys.executable, str(HERE / "show_in_kompas.py"), "--native-request", str(path)],
                                creationflags=subprocess.CREATE_NO_WINDOW,
                            )
                        current = key
        except (AttributeError, OSError, RuntimeError, com_error):
            if connection is not None:
                connection.app = None
        time.sleep(1.5 if connection else 3)


if __name__ == "__main__" and sys.platform == "win32":
    with singleton(RUN_NAME) as acquired:
        if acquired:
            watch_kompas()
