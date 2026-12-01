"""Register the native VGC application in the current KOMPAS profile."""

import importlib.util
import subprocess
import sys
from pathlib import Path

from show_in_kompas import HERE, KompasSelection, install_pywin32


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
            if user.GetMenuItemID(menu, 0) != 1:
                raise RuntimeError(f"в ресурсе меню {menu_id} не найдена команда ВГЦ")
        finally:
            user.DestroyMenu(menu)
    except (AttributeError, OSError, RuntimeError) as exc:
        raise RuntimeError(f"Проверка {path.name}: {exc}") from exc


def register_library(session, path):
    from pywintypes import com_error

    manager = session.cast(session.app.LibraryManager, "ILibraryManager")
    libraries = session.cast(manager.ProceduresLibraries, "IProceduresLibraries")
    try:
        registered = libraries.Item(str(path))
    except com_error:
        registered = None
    if registered is not None:
        return

    folders = [""]
    try:
        active_folder = manager.ActiveFolder
    except (AttributeError, com_error):
        active_folder = ""
    if active_folder:
        folders.append(active_folder)

    failures = []
    for folder in folders:
        try:
            if libraries.Add(str(path), folder) is not None:
                return
            error = session.app.KompasError
            code, description = (error.Code, error.Description) if error is not None else (None, "")
            failures.append(f"{folder or 'корень'}: КОМПАС {code or 'без кода'} {description or ''}".rstrip())
        except (AttributeError, com_error) as exc:
            failures.append(f"{folder or 'корень'}: {exc}")
    raise RuntimeError(f"Windows загрузила библиотеку и меню, но КОМПАС отклонил регистрацию {path}. "
                       + " | ".join(failures))


def main():
    if sys.platform != "win32":
        print("Установку ВГЦ нужно запустить на компьютере с КОМПАС‑3D для Windows.", file=sys.stderr)
        return 1
    try:
        if importlib.util.find_spec("win32com") is None:
            install_pywin32()
            return subprocess.call([sys.executable, str(Path(__file__).resolve())])
        import winreg

        from dock import find_kompas_window
        owner = find_kompas_window()
        if not owner:
            raise RuntimeError("Откройте один экземпляр КОМПАС‑3D перед регистрацией приложения.")
        native = HERE / "native"
        for name in ("Vgc.rtw", "Vgc.xml", "Vgc-Base.otf"):
            if not (native / name).is_file():
                raise RuntimeError(f"В папке native отсутствует {name}. Обновите копию репозитория.")
        session = KompasSelection(owner)
        session.connect()
        path = native / "Vgc.rtw"
        verify_native_menu(path)
        register_library(session, path)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\VgcAssemblyCheck") as key:
            winreg.SetValueEx(key, "Python", 0, winreg.REG_SZ, str(Path(sys.executable).absolute()))
    except Exception as exc:
        print(f"Регистрация ВГЦ: {exc}", file=sys.stderr)
        return 1
    print("ВГЦ зарегистрирован. Перезапустите КОМПАС‑3D и откройте сборку.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
