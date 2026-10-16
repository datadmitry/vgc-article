# -*- coding: utf-8 -*-
"""Пересобрать статью: .docx (все формулы — объекты формул Word) + .pdf и посчитать знаки.
Запуск из корня репозитория:  python tools/build_all.py
Нужны: Node.js (npm install в папке article); LibreOffice с модулем формул (soffice; в Linux — пакеты
libreoffice-writer и libreoffice-math) для PDF. Рисунки берутся из experiments/paper/figures
(пересобираются командой: cd experiments/paper && python make_figures.py)."""
import os, shutil, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ART = os.path.join(ROOT, "article")
OUT = os.path.join(ART, "out")
os.makedirs(OUT, exist_ok=True)


def run(cmd, env=None):
    print(">", " ".join(cmd))
    subprocess.run(cmd, cwd=ART, check=True, env=env, shell=(os.name == "nt"))


docx = os.path.join(OUT, "article.docx")
run(["node", "build_article.js", docx])
soffice = shutil.which("soffice") or shutil.which("soffice.exe") or r"C:\Program Files\LibreOffice\program\soffice.exe"
if os.path.exists(soffice) or shutil.which("soffice"):
    subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", OUT, docx], check=True)
    print("PDF: article/out/article.pdf")
else:
    print("LibreOffice не найден — PDF не собран (docx готов).")
subprocess.run([sys.executable, os.path.join(ROOT, "tools", "count_chars.py")], check=True)
