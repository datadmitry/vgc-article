"""Register the native VGC application in the current KOMPAS profile."""

import importlib.util
import subprocess
import sys
from pathlib import Path

from show_in_kompas import HERE, KompasSelection, install_pywin32


def main():
    if sys.platform != "win32":
        print("Установку ВГЦ нужно запустить на компьютере с КОМПАС‑3D для Windows.", file=sys.stderr)
        return 1
    try:
        if importlib.util.find_spec("win32com") is None:
            install_pywin32()
            return subprocess.call([sys.executable, str(Path(__file__).resolve())])
        import winreg

        from pywintypes import com_error
        from win32com.client import CastTo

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
        manager = CastTo(session.app.LibraryManager, "ILibraryManager")
        libraries = CastTo(manager.ProceduresLibraries, "IProceduresLibraries")
        path = str(native / "Vgc.rtw")
        try:
            registered = libraries.Item(path)
        except com_error:
            registered = None
        if registered is None:
            registered = libraries.Add(path, "ВГЦ")
        if registered is None:
            raise RuntimeError("КОМПАС не зарегистрировал Vgc.rtw в менеджере приложений.")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\VgcAssemblyCheck") as key:
            winreg.SetValueEx(key, "Python", 0, winreg.REG_SZ, str(Path(sys.executable).absolute()))
    except Exception as exc:
        print(f"Регистрация ВГЦ: {exc}", file=sys.stderr)
        return 1
    print("ВГЦ зарегистрирован. Перезапустите КОМПАС‑3D и откройте сборку.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
