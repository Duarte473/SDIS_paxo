"""
Automated experiment runner: 3 configurations x RUNS runs (seeds 1..RUNS).

  python experiment/run_experiments.py            # default 10 runs each
  python experiment/run_experiments.py --runs 5

Outputs (in results/):
  runs.csv         one row per run
  summary.csv      mean / std / min / max per configuration
  summary.md       the same table in Markdown (for the report and slides)
  comparison.png   comparison plot (messages and decision time)
  traces/          the simulator's own printed trace for every run
"""
import argparse
import csv
import json
import os
import statistics as st
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
OUT = os.path.join(ROOT, "results")

CONFIGS = [
    # name, acceptors, proposers
    ("Baseline", 3, 1),
    ("Escenario 1", 5, 1),
    ("Escenario 2", 3, 2),
]
LEARNERS = 1
DELAY_MS = 10.0
JITTER_MS = 2.0
OFFSET_MS = 30.0


def theory_msgs(n_acc, learners=LEARNERS):
    # prepare N + promise N + accept N + accepted N*(1+L)
    return n_acc * (4 + learners)


def run_one(name, n_acc, n_prop, seed):
    tag = "{}_a{}_p{}_s{}".format(name.replace(" ", "").lower(), n_acc, n_prop, seed)
    trace = os.path.join(OUT, "traces", tag + ".txt")
    cmd = [sys.executable, os.path.join(HERE, "single_run.py"),
           "--acceptors", str(n_acc), "--proposers", str(n_prop),
           "--learners", str(LEARNERS), "--seed", str(seed),
           "--delay-ms", str(DELAY_MS), "--jitter-ms", str(JITTER_MS),
           "--offset-ms", str(OFFSET_MS), "--trace", trace]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    res = json.loads(out.strip().splitlines()[-1])
    res["config"] = name
    return res


def summarize(rows):
    def stats(xs):
        return (st.mean(xs), st.stdev(xs) if len(xs) > 1 else 0.0, min(xs), max(xs))
    out = []
    for name, n_acc, n_prop in CONFIGS:
        rs = [r for r in rows if r["config"] == name]
        m = stats([r["msgs_sent"] for r in rs])
        t = stats([r["decision_time_ms"] for r in rs if r["decided"]])
        out.append({
            "config": name, "acceptors": n_acc, "proposers": n_prop,
            "runs": len(rs),
            "decided_runs": sum(r["decided"] for r in rs),
            "safety_ok_runs": sum(r["safety_ok"] for r in rs),
            "theory_msgs_1proposer": theory_msgs(n_acc),
            "msgs_mean": round(m[0], 1), "msgs_std": round(m[1], 1),
            "msgs_min": m[2], "msgs_max": m[3],
            "time_ms_mean": round(t[0], 1), "time_ms_std": round(t[1], 1),
            "time_ms_min": t[2], "time_ms_max": t[3],
            "winner_counts": {v: sum(1 for r in rs if r["winner_value"] == v)
                              for v in sorted({r["winner_value"] for r in rs})},
        })
    return out


def write_outputs(rows, summary):
    fields = ["config", "acceptors", "proposers", "learners", "seed",
              "decided", "decision_time_ms", "msgs_sent", "msgs_delivered",
              "prepare", "promise", "accept", "accepted",
              "chosen_values", "learned_values", "safety_ok", "winner_value",
              "proposers_reaching_phase2", "second_request_ms"]
    with open(os.path.join(OUT, "runs.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            bt = r["msgs_by_type"]
            w.writerow({
                **{k: r[k] for k in fields if k in r},
                "prepare": bt.get("prepare", 0), "promise": bt.get("promise", 0),
                "accept": bt.get("accept", 0), "accepted": bt.get("accepted", 0),
                "chosen_values": "|".join(r["chosen_values"]),
                "learned_values": "|".join(r["learned_values"]),
                "proposers_reaching_phase2": "|".join(map(str, r["proposers_reaching_phase2"])),
                "second_request_ms": round(r["requests"][1]["t"] * 1000, 1)
                if len(r["requests"]) > 1 else "",
            })
    with open(os.path.join(OUT, "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        w.writeheader()
        for s in summary:
            w.writerow({**s, "winner_counts": json.dumps(s["winner_counts"])})
    lines = ["| Configuración | Aceptadores | Proponentes | Ejecuciones | Mensajes (media ± desv.) | Mín–máx | Teoría 1 proponente | Tiempo de decisión ms (media ± desv.) | Seguridad OK |",
             "|---|---|---|---|---|---|---|---|---|"]
    for s in summary:
        lines.append("| {config} | {acceptors} | {proposers} | {runs} | {msgs_mean} ± {msgs_std} | {msgs_min}–{msgs_max} | {theory_msgs_1proposer} | {time_ms_mean} ± {time_ms_std} | {safety_ok_runs}/{runs} |".format(**s))
    with open(os.path.join(OUT, "summary.md"), "w") as f:
        f.write("\n".join(lines) + "\n")


def plot(rows, summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = [s["config"] for s in summary]
    labels = ["{}\n{}A / {}P".format(s["config"], s["acceptors"], s["proposers"]) for s in summary]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2))
    grey, accent = "#9aa0a6", "#1f6feb"
    for ax, key, mkey, skey, title, unit in [
        (axes[0], "msgs_sent", "msgs_mean", "msgs_std", "Mensajes del protocolo por decisión", "mensajes"),
        (axes[1], "decision_time_ms", "time_ms_mean", "time_ms_std", "Tiempo hasta el valor elegido", "ms"),
    ]:
        for i, name in enumerate(names):
            ys = [r[key] for r in rows if r["config"] == name and r[key] is not None]
            color = accent if name == "Escenario 2" else grey
            ax.bar(i, summary[i][mkey], yerr=summary[i][skey], color=color,
                   alpha=0.35, capsize=6, edgecolor=color)
            jit = [i + (k - (len(ys) - 1) / 2) * 0.03 for k in range(len(ys))]
            ax.scatter(jit, ys, s=14, color=color, zorder=3)
        if key == "msgs_sent":
            for i, s in enumerate(summary):
                ax.hlines(s["theory_msgs_1proposer"], i - 0.4, i + 0.4,
                          colors="black", linestyles="dashed", linewidth=1)
            ax.text(-0.38, summary[0]["theory_msgs_1proposer"] + 0.6,
                    "teoría N(4+L)", fontsize=8)
            two = 2 * summary[2]["theory_msgs_1proposer"]
            ax.hlines(two, 1.6, 2.4, colors="black", linestyles="dotted", linewidth=1)
            ax.text(1.62, two + 0.6, "2 rondas completas", fontsize=8)
        ax.set_xticks(range(len(names)), labels, fontsize=9)
        ax.set_ylabel(unit)
        ax.set_ylim(bottom=0)
        ax.set_title(title, fontsize=11)
        ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle("Paxos de decisión única: media ± desv. típica, puntos = ejecuciones "
                 "(retardo {:.0f} ms + U(0,{:.0f}) ms)".format(DELAY_MS, JITTER_MS), fontsize=10)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "comparison.png"), dpi=160)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--plot-only", action="store_true",
                    help="redo table and plot from results/runs.json")
    args = ap.parse_args()
    if args.plot_only:
        rows = json.load(open(os.path.join(OUT, "runs.json")))
        summary = summarize(rows)
        write_outputs(rows, summary)
        plot(rows, summary)
        return
    os.makedirs(os.path.join(OUT, "traces"), exist_ok=True)
    rows = []
    for name, n_acc, n_prop in CONFIGS:
        for seed in range(1, args.runs + 1):
            r = run_one(name, n_acc, n_prop, seed)
            rows.append(r)
            print("{:12s} seed={:2d}  msgs={:3d}  t={:6.1f} ms  chosen={}  safety={}".format(
                name, seed, r["msgs_sent"], r["decision_time_ms"] or -1,
                r["chosen_values"], "OK" if r["safety_ok"] else "VIOLATED"))
    with open(os.path.join(OUT, "runs.json"), "w") as f:
        json.dump(rows, f, indent=1)
    summary = summarize(rows)
    write_outputs(rows, summary)
    plot(rows, summary)
    print()
    print(open(os.path.join(OUT, "summary.md")).read())


if __name__ == "__main__":
    main()
