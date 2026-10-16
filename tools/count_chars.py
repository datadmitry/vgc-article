# -*- coding: utf-8 -*-
"""Подсчёт объёма статьи (лимит журнала — 25 000 знаков с пробелами) и числа источников (≤ 10)."""
import os, re, sys, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fn = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "article", "out", "article.docx")
x = zipfile.ZipFile(fn).read("word/document.xml").decode("utf-8")
x = re.sub(r"<m:oMath>.*?</m:oMath>", "", x, flags=re.S)          # формулы не считаем
text = re.sub(r"<[^>]+>", "", re.sub(r"</w:p>", "\n", x))
total = len(text.strip())
body = text.split("Список литературы")[0]
print(f"Всего знаков с пробелами: {total}  (лимит 25 000) {'OK' if total <= 25000 else 'ПРЕВЫШЕН'}")
nospace = len(re.sub(r"\s", "", text))
print(f"Без пробелов: {nospace}")
print(f"До списка литературы: {len(body.strip())}")
refs = text.split("Список литературы")[-1].split("Сведения об авторах")[0]
n = len([l for l in refs.split("\n") if l.strip()])
print(f"Источников в списке литературы: {n} (лимит 10)")
nfig = len(re.findall(r"Рисунок \d+ —", text))
ntab = len(re.findall(r"Таблица \d+ —", text))
print(f"Рисунков: {nfig}, таблиц: {ntab}")
