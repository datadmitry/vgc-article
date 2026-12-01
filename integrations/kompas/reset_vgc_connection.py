"""Close a verified empty background KOMPAS session registered in COM."""

import sys

from show_in_kompas import (
    API5_TYPELIB, API7_TYPELIB, KompasSelection, load_kompas_typelib, wrap_kompas_interface,
)


def close_empty_background(owner, legacy, application, api7):
    from pywintypes import com_error
    from win32api import OpenProcess
    from win32gui import IsWindow, IsWindowVisible
    from win32process import GetWindowThreadProcessId

    hidden = legacy.ksGetHWindow() & 0xFFFFFFFF
    if not owner or not IsWindow(owner) or not IsWindowVisible(owner):
        raise RuntimeError("Сначала откройте нужное окно КОМПАС‑3D.")
    if not hidden or not IsWindow(hidden):
        raise RuntimeError("COM не предоставил окно фонового процесса для проверки.")
    pid = GetWindowThreadProcessId(hidden)[1]
    if pid == GetWindowThreadProcessId(owner)[1]:
        raise RuntimeError("COM уже указывает на выбранный КОМПАС. Завершение не требуется.")
    if IsWindowVisible(hidden) or application.Visible:
        raise RuntimeError("Второй экземпляр видим. Закройте его вручную после сохранения документов.")
    raw = application.Documents
    if raw is None:
        raise RuntimeError("Невозможно проверить список открытых документов фонового КОМПАС.")
    documents = wrap_kompas_interface(api7, "IDocuments", raw)
    if documents.Count != 0 or application.ActiveDocument is not None:
        raise RuntimeError("В фоне открыты документы. Фоновый экземпляр оставлен запущенным.")
    handle = OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    try:
        try:
            application.Quit()
        except com_error as exc:
            if exc.hresult not in {-2147417848, -2147023174}:  # RPC disconnected or unavailable
                raise
    except Exception:
        handle.Close()
        raise
    return handle, pid


def request_background_exit(owner):
    from win32com.client import GetActiveObject

    api5 = load_kompas_typelib(API5_TYPELIB, "API 5")
    api7 = load_kompas_typelib(API7_TYPELIB, "API 7")
    legacy = wrap_kompas_interface(api5, "KompasObject", GetActiveObject("Kompas.Application.5"))
    raw = legacy.ksGetApplication7()
    if raw is None:
        raise RuntimeError("Не удалось подтвердить, что фоновый экземпляр пуст.")
    application = wrap_kompas_interface(api7, "IApplication", raw)
    # Release all COM wrappers upon return, before waiting for the server to exit.
    return close_empty_background(owner, legacy, application, api7)


def wait_for_background_exit(handle, pid):
    from win32event import WaitForSingleObject

    try:
        if WaitForSingleObject(handle, 12000) != 0:
            raise RuntimeError(f"Фоновый КОМПАС PID {pid} не завершился за 12 секунд. "
                               "Запрос штатного выхода отправлен, принудительное завершение не выполнялось.")
    finally:
        handle.Close()



def main():
    if sys.platform != "win32":
        print("Подключение ВГЦ восстанавливается на компьютере с КОМПАС‑3D для Windows.")
        return 1
    from autostart import restart_previous_monitor, startup_command
    from dock import find_kompas_window
    from install_vgc import main as install

    try:
        owner = find_kompas_window()
        if not owner:
            raise RuntimeError("Оставьте открытым одно основное окно КОМПАС‑3D.")
        try:
            KompasSelection(owner).connect()
        except RuntimeError:
            print("Останавливаю прежний монитор ВГЦ перед сбросом COM…", flush=True)
            warning = restart_previous_monitor(startup_command())
            if warning:
                raise RuntimeError(f"Не удалось подтвердить остановку прежнего монитора: {warning}")
            handle, pid = request_background_exit(owner)
            print(f"Ожидаю завершения пустого фонового КОМПАС PID {pid}…", flush=True)
            wait_for_background_exit(handle, pid)
            print(f"Фоновый КОМПАС PID {pid} завершился.", flush=True)
            try:
                KompasSelection(owner).connect()
            except RuntimeError as exc:
                print(f"COM ещё не привязан к видимому КОМПАС: {exc}")
                print("Сохраните документы, штатно закройте видимый КОМПАС и откройте его снова.")
                print("Откройте сборку и запустите install_vgc.cmd.")
                return 1
        print("Подключение к видимому КОМПАС подтверждено. Запускаю установку ВГЦ.", flush=True)
        return install()
    except Exception as exc:
        print(f"Восстановление COM: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
