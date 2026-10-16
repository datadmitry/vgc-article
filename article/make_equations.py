# Формулы (1)–(6) картинками 600 dpi для PDF-версии (LibreOffice не рисует формулы Word).
# Запуск: python make_equations.py  -> equations/eqimg1.png … eqimg6.png
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams.update({"mathtext.fontset": "stix", "font.family": "STIXGeneral"})
EQS = {1: r"$\mu(G) = m - n + c.$", 2: r"$|X| = |R| + 1.$",
       3: r"$\mu_B(H) = \sum_{r\in R}\,(|r|-1) - n + c,$", 4: r"$\mu_2(H) = m - \mathrm{rank}_2\,B.$",
       5: r"$|X| - |R| - 1 = \ell + (|X_C| - |R_C| - 1).$",
       6: r"$c^{*} = \min_{x>0}\ \dfrac{x}{k\,(1-e^{-x})^{k-1}} \approx 0{,}8185\quad (k=3),$"}
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "equations")
os.makedirs(out, exist_ok=True)
for k, t in EQS.items():
    fig = plt.figure(figsize=(0.01, 0.01))
    fig.text(0, 0, t, fontsize=11)
    fig.savefig(os.path.join(out, f"eqimg{k}.png"), dpi=600, bbox_inches="tight", pad_inches=0.02, facecolor="white")
    plt.close(fig)
print("formulas ok")
