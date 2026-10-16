# -*- coding: utf-8 -*-
"""Пересобрать статью: .docx (формулы Word) + .pdf (формулы-картинки) и посчитать знаки.
Запуск из корня репозитория:  python tools/build_all.py
Нужны: Node.js (npm install в папке article), Python с matplotlib, LibreOffice (soffice) для PDF."""
import os, shutil, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ART = os.path.join(ROOT, "article")
OUT = os.path.join(ART, "out")
os.makedirs(OUT, exist_ok=True)


def run(cmd, env=None):
    print(">", " ".join(cmd))
    subprocess.run(cmd, cwd=ART, check=True, env=env, shell=(os.name == "nt"))


run([sys.executable, "make_equations.py"])
run(["node", "build_article.js", os.path.join(OUT, "article.docx")])
env = dict(os.environ, EQIMG="1")
run(["node", "build_article.js", os.path.join(OUT, "article_forpdf.docx")], env=env)
soffice = shutil.which("soffice") or shutil.which("soffice.exe") or r"C:\Program Files\LibreOffice\program\soffice.exe"
if os.path.exists(soffice) or shutil.which("soffice"):
    subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", OUT,
                    os.path.join(OUT, "article_forpdf.docx")], check=True)
    pdf = os.path.join(OUT, "article_forpdf.pdf")
    if os.path.exists(pdf):
        shutil.move(pdf, os.path.join(OUT, "article.pdf"))
    os.remove(os.path.join(OUT, "article_forpdf.docx"))
    print("PDF: article/out/article.pdf")
else:
    print("LibreOffice не найден — PDF не собран (docx готов).")
subprocess.run([sys.executable, os.path.join(ROOT, "tools", "count_chars.py")], check=True)
