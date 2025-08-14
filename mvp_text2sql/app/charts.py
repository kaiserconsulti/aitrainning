# app/charts.py
import time
from pathlib import Path
import matplotlib
matplotlib.use("Agg")  # backend sem GUI
import matplotlib.pyplot as plt

STATIC_DIR = Path("static/charts")
STATIC_DIR.mkdir(parents=True, exist_ok=True)

def bar_chart(filename_prefix: str, title: str, rows: list[dict]) -> str:
    """
    rows: [{"chave": "<categoria>", "qtd": <int>}, ...]
    retorna: URL /static/charts/<arquivo>.png
    """
    labels = [str(r["chave"]) for r in rows]
    values = [int(r["qtd"]) for r in rows]

    # Altura ajustada ao nº de categorias
    fig_h = max(2, 0.5 * len(labels))
    fig, ax = plt.subplots(figsize=(8, fig_h))
    ax.barh(labels, values)
    ax.set_xlabel("Respondentes")
    ax.set_title(title)

    if values:
        dx = max(values) * 0.01
        for i, v in enumerate(values):
            ax.text(v + dx, i, str(v), va="center")

    plt.tight_layout()
    fname = f"{filename_prefix}_{int(time.time())}.png"
    out = STATIC_DIR / fname
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return f"/static/charts/{fname}"
