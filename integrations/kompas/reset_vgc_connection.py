"""Close a verified empty background KOMPAS session registered in COM."""

import sys

from show_in_kompas import API5_TYPELIB, API7_TYPELIB, load_kompas_typelib, wrap_kompas_interface


def close_empty_background(owner, legacy, application, api7):
    from win32gui import IsWindow, IsWindowVisible
    from win32process import GetWindowThreadProcessId

    hidden = legacy.ksGetHWindow() & 0xFFFFFFFF
    if not owner or not IsWindow(owner) or not IsWindowVisible(owner):
        raise RuntimeError("Сначала откройте нужное окно КОМПАС‑3D.")
    if not hidden or not IsWindow(hidden):
        raise RuntimeError("COM не предоставил окно фонового процесса для проверки.")
    if GetWindowThreadProcessId(hidden)[1] == GetWindowThreadProcessId(owner)[1]:
        raise RuntimeError("COM уже указывает на выбранный КОМПАС. Завершение не требуется.")
    if IsWindowVisible(hidden) or application.Visible:
        raise RuntimeError("Второй экземпляр видим. Закройте его вручную после сохранения документов.")
    raw = application.Documents
    if raw is None:
        raise RuntimeError("Невозможно проверить список открытых документов фонового КОМПАС.")
    documents = wrap_kompas_interface(api7, "IDocuments", raw)
    if documents.Count != 0 or application.ActiveDocument is not None:
        raise RuntimeError("В фоне открыты документы. Фоновый экземпляр оставлен запущенным.")
    application.Quit()


def main():
    if sys.platform != "win32":
        print("Подключение ВГЦ восстанавливается на компьютере с КОМПАС‑3D для Windows.")
        return 1
    try:
        from win32com.client import GetActiveObject

        from dock import find_kompas_window

        owner = find_kompas_window()
        if not owner:
            raise RuntimeError("Оставьте открытым одно основное окно КОМПАС‑3D.")
        api5 = load_kompas_typelib(API5_TYPELIB, "API 5")
        api7 = load_kompas_typelib(API7_TYPELIB, "API 7")
        legacy = wrap_kompas_interface(api5, "KompasObject", GetActiveObject("Kompas.Application.5"))
        raw = legacy.ksGetApplication7()
        if raw is None:
            raise RuntimeError("Не удалось подтвердить, что фоновый экземпляр пуст.")
        application = wrap_kompas_interface(api7, "IApplication", raw)
        close_empty_background(owner, legacy, application, api7)
    except Exception as exc:
        print(f"Восстановление COM: {exc}")
        return 1
    print("Запрошено штатное завершение пустого фонового экземпляра КОМПАС.")
    print("Переключитесь в видимое окно КОМПАС, затем запустите install_vgc.cmd.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
