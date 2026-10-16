# -*- coding: utf-8 -*-
"""Копирует файлы отобранных сборок из папки candidates в эту папку (без assembly.json, notes.md не трогает).
Запуск:  python copy_selected.py            (по умолчанию C:\\vgc\\candidates)
         python copy_selected.py D:\\путь\\к\\candidates"""
import os, shutil, sys
SRC = sys.argv[1] if len(sys.argv) > 1 else r"C:\vgc\candidates"
HERE = os.path.dirname(os.path.abspath(__file__))
PICK = {
    "1_приспособление_24573_f09c67f3": r"1_линейная_сборка_много_циклов_Бержа\16_24573_f09c67f3",
    "2_амортизатор_25464_7e27d057": r"2_непустое_ядро_N_X\18_25464_7e27d057",
    "3_стул_23127_38d73061": r"3_кольца_деталей\03_23127_38d73061",
    "запасной_кран_24832_f37e4355": r"2_непустое_ядро_N_X\02_24832_f37e4355",
    "замена_паровая_машина_21816_3891a442": r"2_непустое_ядро_N_X\12_21816_3891a442",
    "D_стол_с_приводом_20176_a02bde39": r"3_кольца_деталей\07_20176_a02bde39",
}
for dst, rel in PICK.items():
    src = os.path.join(SRC, *rel.split("\\"))
    if not os.path.isdir(src):
        aid = rel.split("\\")[-1].split("_", 1)[1]           # ищем сборку в любой категории
        hits = [os.path.join(r, d) for r, ds, _ in os.walk(SRC) for d in ds if d.endswith(aid)]
        src = hits[0] if hits else None
    if not src:
        print(f"НЕ НАЙДЕНО: {rel} — проверьте путь к candidates")
        continue
    d = os.path.join(HERE, dst)
    os.makedirs(d, exist_ok=True)
    n = 0
    for f in os.listdir(src):
        if f in ("assembly.json", "notes.md"):
            continue
        shutil.copy2(os.path.join(src, f), os.path.join(d, f))
        n += 1
    print(f"{dst}: скопировано файлов {n} из {src}")
print("Готово. Теперь дозаполните места «…» в notes.md по справка.txt.")
