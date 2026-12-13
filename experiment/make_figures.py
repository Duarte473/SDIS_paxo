"""
Clear figures from results/runs.json, one metric per figure.

  python experiment/make_figures.py

Writes, in results/figures/:
  paper_mensajes.pdf, paper_tiempo.pdf   (Computer Modern, for the LaTeX report)
  slides_mensajes.png, slides_tiempo.png (large sans-serif, for the slides)
"""
import json
import os
import statistics as st

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
RES = os.path.join(ROOT, "results")
OUT = os.path.join(RES, "figures")

CONFIGS = [("Baseline", "Baseline\n(3A, 1P)"),
           ("Escenario 1", "Escenario 1\n(5A, 1P)"),
           ("Escenario 2", "Escenario 2\n(3A, 2P)")]
THEORY = {"Baseline": 15, "Escenario 1": 25, "Escenario 2": 15}
GREY, BLUE, INK = "#8A94A6", "#1F5FD6", "#14213D"


def es(x, nd=1):
    return f"{x:.{nd}f}".replace(".", ",")


def style(kind):
    plt.rcdefaults()
    if kind == "paper":
        plt.rcParams.update({
            # Same typeface as the LaTeX report: Computer Modern (CMU Serif, package fonts-cmu).
            "font.family": "serif", "font.serif": ["CMU Serif", "cmr10", "DejaVu Serif"],
            "mathtext.fontset": "cm", "pdf.fonttype": 42,
            "font.size": 10, "axes.labelsize": 10, "xtick.labelsize": 9,
            "ytick.labelsize": 9, "axes.unicode_minus": False,
        })
        return (3.4, 2.5), 8.5
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
        "font.size": 20, "axes.labelsize": 20, "xtick.labelsize": 18, "ytick.labelsize": 18,
    })
    return (13.4, 6.0), 20


def by_cfg(rows, name, key):
    return [r[key] for r in rows if r["config"] == name]


def fig_messages(rows, kind):
    size, lab = style(kind)
    fig, ax = plt.subplots(figsize=size)
    for i, (name, label) in enumerate(CONFIGS):
        xs = by_cfg(rows, name, "msgs_sent")
        m = st.mean(xs)
        c = BLUE if name == "Escenario 2" else GREY
        ax.bar(i, m, width=0.6, color=c, alpha=0.85, zorder=2)
        if max(xs) != min(xs):  # range of the runs
            ax.errorbar(i, m, yerr=[[m - min(xs)], [max(xs) - m]], fmt="none",
                        ecolor=INK, capsize=4 if kind == "paper" else 10,
                        lw=1 if kind == "paper" else 2, zorder=3)
        ax.text(i, m / 2, es(m), ha="center", va="center", fontsize=lab,
                color="white", fontweight="bold")
        ax.hlines(THEORY[name], i - 0.36, i + 0.36, colors=INK, linestyles="dashed",
                  lw=1 if kind == "paper" else 2, zorder=4)
    ax.hlines(30, 2 - 0.36, 2 + 0.36, colors=INK, linestyles="dotted",
              lw=1 if kind == "paper" else 2, zorder=4)
    ax.set_xticks(range(3), [l for _, l in CONFIGS])
    ax.set_ylabel("Mensajes por decisión")
    ax.set_ylim(0, 44)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#E3E7EE", zorder=0)
    from matplotlib.lines import Line2D
    handles = [Line2D([], [], color=INK, ls="dashed", lw=1.5, label="Teoría $N(4+L)$, 1 proponente"),
               Line2D([], [], color=INK, ls="dotted", lw=1.5, label="Dos rondas completas (30)"),
               Line2D([], [], color=INK, lw=1.5, marker="|", ms=8, label="Rango mín.–máx. (10 ejecuciones)")]
    ax.legend(handles=handles, loc="upper left", frameon=False,
              fontsize=7.5 if kind == "paper" else 16)
    fig.tight_layout()
    return fig


def fig_time(rows, kind):
    size, lab = style(kind)
    fig, ax = plt.subplots(figsize=size)
    data = [by_cfg(rows, n, "decision_time_ms") for n, _ in CONFIGS]
    bp = ax.boxplot(data, positions=range(3), widths=0.5, patch_artist=True,
                    showfliers=False, medianprops={"color": INK, "lw": 1.5 if kind == "paper" else 3},
                    whiskerprops={"color": INK}, capprops={"color": INK}, boxprops={"color": INK})
    for i, (patch, (name, _)) in enumerate(zip(bp["boxes"], CONFIGS)):
        c = BLUE if name == "Escenario 2" else GREY
        patch.set_facecolor(c)
        patch.set_alpha(0.35)
        ys = data[i]
        xs = [i + (k - 4.5) * 0.035 for k in range(len(ys))]
        ax.scatter(xs, ys, s=10 if kind == "paper" else 60, color=c, zorder=3,
                   edgecolor="white", linewidth=0.5)
        ax.scatter([i + 0.38], [st.mean(ys)], marker="D", s=18 if kind == "paper" else 110,
                   color=INK, zorder=4)
        ax.text(i + 0.38, st.mean(ys) + (1.6 if kind == "paper" else 1.6), es(st.mean(ys)),
                ha="center", va="bottom", fontsize=lab, color=INK)
    ax.set_xticks(range(3), [l for _, l in CONFIGS])
    ax.set_xlim(-0.5, 2.7)
    ax.set_ylabel("Tiempo hasta la decisión (ms)")
    ax.set_ylim(45, 80)
    from matplotlib.lines import Line2D
    ax.legend(handles=[Line2D([], [], color=INK, marker="D", ls="none", ms=4 if kind == "paper" else 9,
                              label="Media (valor en ms)"),
                       Line2D([], [], color=GREY, marker="o", ls="none", ms=4 if kind == "paper" else 9,
                              label="Ejecución individual")],
              loc="upper left", frameon=False, fontsize=7.5 if kind == "paper" else 16)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#E3E7EE", zorder=0)
    fig.tight_layout()
    return fig


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = json.load(open(os.path.join(RES, "runs.json")))
    for kind, ext in (("paper", "pdf"), ("slides", "png")):
        fig_messages(rows, kind).savefig(os.path.join(OUT, f"{kind}_mensajes.{ext}"), dpi=200)
        fig_time(rows, kind).savefig(os.path.join(OUT, f"{kind}_tiempo.{ext}"), dpi=200)
        plt.close("all")


if __name__ == "__main__":
    main()
