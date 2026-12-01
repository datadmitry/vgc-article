"""Start one visible KOMPAS COM session and make it available to VGC."""

import importlib.util
import subprocess
import sys
import time
from pathlib import Path

from show_in_kompas import (
    API5_TYPELIB, API7_TYPELIB, KompasSelection, load_kompas_typelib, install_pywin32,
    managed_moniker, show_report, wrap_kompas_interface,
)


def no_running_kompas():
    from win32com.client import GetObject

    wmi = GetObject(r"winmgmts:\\.\root\cimv2")
    processes = wmi.ExecQuery(
        "SELECT ProcessId FROM Win32_Process WHERE Name='kompas.exe' OR Name='kompas3d.exe' OR Name='kompas-3d.exe'"
    )
    return not any(True for _ in processes)


def run_visible_session(inspect_layout=False):
    import pythoncom
    from win32com.client import Dispatch
    from pywintypes import com_error
    from win32gui import IsWindow, IsWindowVisible
    from win32process import GetWindowThreadProcessId

    from autostart import request_path, restart_previous_monitor, singleton, startup_command
    from install_vgc import main as install

    if not no_running_kompas():
        raise RuntimeError(
            "КОМПАС уже запущен. Сохраните документы, полностью закройте КОМПАС и повторите запуск ВГЦ."
        )

    warning = restart_previous_monitor(startup_command())
    if warning:
        print(f"Прежний монитор ВГЦ: {warning}", flush=True)
    api5 = load_kompas_typelib(API5_TYPELIB, "API 5")
    api7 = load_kompas_typelib(API7_TYPELIB, "API 7")
    print("Открываю видимый сеанс КОМПАС‑3D…", flush=True)
    raw = Dispatch("Kompas.Application.5", clsctx=pythoncom.CLSCTX_LOCAL_SERVER)
    legacy = wrap_kompas_interface(api5, "KompasObject", raw)
    app = wrap_kompas_interface(api7, "IApplication", legacy.ksGetApplication7())
    app.Visible = True
    owner = 0
    for _ in range(40):
        owner = legacy.ksGetHWindow() & 0xFFFFFFFF
        if owner and IsWindow(owner) and IsWindowVisible(owner):
            break
        pythoncom.PumpWaitingMessages()
        time.sleep(0.25)
    else:
        raise RuntimeError("Запущенный через COM КОМПАС не показал главное окно.")

    session = KompasSelection(owner)
    session.api7, session.api5_app, session.app = api7, legacy, app
    if inspect_layout:
        from ribbon_layout import inspect_ribbon

        inspect_ribbon(session)
    _, pid = GetWindowThreadProcessId(owner)
    mailbox = request_path(pid)
    with singleton(f"VgcPanel-{mailbox.stem}") as acquired:
        if not acquired:
            raise RuntimeError("Панель ВГЦ для этого окна уже запущена.")
        table = pythoncom.GetRunningObjectTable()
        cookie = None
        try:
            # This publication is optional for external tools. The panel and installer have the object.
            try:
                cookie = table.Register(1, getattr(raw, "_oleobj_", raw), managed_moniker(owner))
            except com_error as exc:
                print(f"Внешняя публикация COM недоступна: {exc}", flush=True)
            print(f"Подключён видимый КОМПАС PID {pid}. Открываю панель ВГЦ.", flush=True)
            status = install(restart_required=False, session=session)
            if status:
                print("Регистрация команды на ленте не подтверждена. Открываю панель для текущего сеанса.",
                      flush=True)
            return show_report(None, False, "S2", None, None, request_file=mailbox, session=session)
        finally:
            if cookie is not None:
                table.Revoke(cookie)


def main():
    if sys.platform != "win32":
        print("Запустите команду на компьютере с КОМПАС‑3D для Windows.")
        return 1
    try:
        if importlib.util.find_spec("win32com") is None:
            install_pywin32()
            return subprocess.call([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]])
        from autostart import singleton

        with singleton("VgcKompasLauncher") as acquired:
            if not acquired:
                raise RuntimeError("Сеанс КОМПАС через ВГЦ уже запускается или открыт.")
            return run_visible_session(inspect_layout="--inspect-ribbon" in sys.argv[1:])
    except Exception as exc:
        print(f"Запуск КОМПАС через ВГЦ: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
