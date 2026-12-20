#!/usr/bin/env python3
"""Regenerate the charts used in the deck and print the data behind them.

    python3 tools/make_charts.py levels    page-table bytes against levels
    python3 tools/make_charts.py tlb       TLB hit rate against TLB size, per pattern
    python3 tools/make_charts.py fault     fault rate per pattern and policy
    python3 tools/make_charts.py all

The tables print with the standard library only.  Writing the PNG files needs
matplotlib; without it the numbers are still printed.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vm import AddressConfig, Simulator, make_trace          # noqa: E402
from vm.policies import POLICY_NAMES                          # noqa: E402

BG = "#0A1628"
TXT = "#E6EEF8"
GRID = "#24394F"
BAR = "#8FA3B8"
POLICY_COL = {"FIFO": "#8FA3B8", "LRU": "#3B82F6", "Optimal": "#22D3EE",
              "Clock": "#A78BFA", "LFU": "#F59E0B"}
PATTERN_COL = {"sequential": "#8FA3B8", "random": "#3B82F6", "loop": "#22D3EE",
               "locality": "#A78BFA", "zipf": "#F59E0B"}
PATTERNS = ("sequential", "random", "loop", "locality", "zipf")
SIZES = (1, 2, 4, 8, 16, 32, 64)
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "charts")

ACCESSES, WORKING_SET, FRAMES, SEED = 800, 60, 10, 42


def table(headers, rows):
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) for i, h in enumerate(headers)]
    print("  ".join(f"{str(h):<{widths[i]}}" for i, h in enumerate(headers)))
    print("  ".join("-" * w for w in widths))
    for row in rows:
        print("  ".join(f"{str(c):<{widths[i]}}" for i, c in enumerate(row)))


def levels_data():
    trace = make_trace("zipf", seed=SEED, working_set=50, accesses=500, frames=10)
    rows = []
    for levels in (1, 2, 3, 4):
        config = AddressConfig.build(levels=levels)
        sim = Simulator(config, frames=10, policy="lru", tlb_size=8)
        sim.run(trace)
        rows.append([levels, "+".join(str(b) for b in config.level_bits),
                     sim.page_table.table_count, sim.page_table_bytes, sim.stats.faults])
    return rows


def tlb_data():
    rows = []
    for pattern in PATTERNS:
        trace = make_trace(pattern, seed=SEED, working_set=WORKING_SET,
                           accesses=ACCESSES, frames=FRAMES)
        rates = []
        page_hit = None
        for size in SIZES:
            sim = Simulator(AddressConfig(), frames=FRAMES, policy="lru", tlb_size=size)
            sim.run(trace)
            rates.append(round(sim.stats.tlb_hit_rate * 100, 2))
            page_hit = round(sim.stats.hit_rate * 100, 2)
        rows.append([pattern, page_hit] + rates)
    return rows


def fault_data():
    rows = []
    for pattern in PATTERNS:
        trace = make_trace(pattern, seed=SEED, working_set=WORKING_SET,
                           accesses=ACCESSES, frames=FRAMES)
        row = [pattern]
        for policy in POLICY_NAMES:
            sim = Simulator(AddressConfig(), frames=FRAMES, policy=policy, tlb_size=8)
            sim.run(trace)
            row.append(round(sim.stats.fault_rate * 100, 2))
        rows.append(row)
    return rows


def _style(ax, tickfs):
    ax.set_facecolor(BG)
    ax.grid(True, axis="y", linestyle=":", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TXT, labelsize=tickfs, length=2)


def _save(fig, name):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    fig.tight_layout(pad=0.25)
    fig.savefig(path, facecolor=BG)
    print(f"\nwrote {path}")


def chart_levels(rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    fig, ax = plt.subplots(figsize=(4.45, 2.27), dpi=320, facecolor=BG)
    labels = [f"{r[0]} level" + ("s" if r[0] > 1 else "") for r in rows]
    values = [r[3] for r in rows]
    ax.bar(np.arange(len(rows)), values, 0.55, color=BAR, edgecolor=BG, linewidth=0.4)
    for i, v in enumerate(values):
        ax.text(i, v + 40, str(v), ha="center", color=TXT, fontsize=6.6)
    ax.set_xticks(np.arange(len(rows)))
    ax.set_xticklabels(labels, fontsize=7)
    ax.set_ylim(0, 2400)
    ax.set_yticks([0, 500, 1000, 1500, 2000])
    ax.set_ylabel("bytes of page table", color=TXT, fontsize=6.8, labelpad=1)
    _style(ax, 6.2)
    ax.set_title("Page table memory for the same workload, by number of levels",
                 color=TXT, fontsize=7.4, fontweight="bold", loc="left", pad=8)
    _save(fig, "levels.png")
    plt.close(fig)


def chart_tlb(rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(4.25, 1.9), dpi=320, facecolor=BG)
    for row in rows:
        ax.plot(SIZES, row[2:], marker="o", markersize=2.2, linewidth=1.3,
                color=PATTERN_COL[row[0]], label=row[0])
    ax.set_xscale("log", base=2)
    ax.set_xticks(SIZES)
    ax.set_xticklabels([str(s) for s in SIZES])
    ax.set_xlabel("TLB entries", color=TXT, fontsize=6.5, labelpad=1)
    ax.set_ylabel("TLB hit rate", color=TXT, fontsize=6.5, labelpad=1)
    ax.set_ylim(0, 95)
    ax.set_yticks([0, 20, 40, 60, 80])
    ax.set_yticklabels(["0%", "20%", "40%", "60%", "80%"])
    _style(ax, 6)
    ax.set_title("TLB hit rate against TLB size (800 accesses, 60 pages)",
                 color=TXT, fontsize=7.4, fontweight="bold", loc="left", pad=15)
    legend = ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=5, frameon=False,
                       fontsize=6.2, handlelength=1.2, columnspacing=0.9, handletextpad=0.4)
    for text in legend.get_texts():
        text.set_color(TXT)
    _save(fig, "tlb.png")
    plt.close(fig)


def chart_fault(rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    fig, ax = plt.subplots(figsize=(4.55, 2.14), dpi=320, facecolor=BG)
    x = np.arange(len(rows))
    width = 0.16
    for i, policy in enumerate(POLICY_NAMES):
        ax.bar(x + (i - 2) * width, [row[i + 1] for row in rows], width,
               label=policy.upper(), color=POLICY_COL[policy], edgecolor=BG, linewidth=0.4)
    ax.set_xticks(x)
    ax.set_xticklabels([row[0] for row in rows], fontsize=7)
    ax.set_ylim(0, 108)
    ax.set_yticks([0, 20, 40, 60, 80, 100])
    ax.set_yticklabels(["0%", "20%", "40%", "60%", "80%", "100%"])
    ax.set_ylabel("page fault rate", color=TXT, fontsize=6.8, labelpad=1)
    _style(ax, 6.2)
    ax.set_title("Page fault rate by pattern and policy (10 frames)",
                 color=TXT, fontsize=7.8, fontweight="bold", loc="left", pad=15)
    legend = ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=5, frameon=False,
                       fontsize=6.4, handlelength=1.0, columnspacing=0.8, handletextpad=0.35)
    for text in legend.get_texts():
        text.set_color(TXT)
    _save(fig, "fault.png")
    plt.close(fig)


def main(argv):
    kind = (argv[1] if len(argv) > 1 else "all").lower()
    if kind not in ("levels", "tlb", "fault", "all"):
        print(f"unknown chart {kind!r}; use levels, tlb, fault or all", file=sys.stderr)
        return 2
    if kind in ("levels", "all"):
        rows = levels_data()
        print("page table memory by number of levels "
              "(500 accesses, 50 pages, 10 frames, seed 42, policy LRU)")
        table(["levels", "level-bits", "tables", "bytes", "faults"], rows)
        chart_levels(rows)
    if kind in ("tlb", "all"):
        rows = tlb_data()
        print("\nTLB hit rate by TLB size (800 accesses, 60 pages, 10 frames, policy LRU)")
        table(["pattern", "page hit rate"] + [str(s) for s in SIZES], rows)
        chart_tlb(rows)
    if kind in ("fault", "all"):
        rows = fault_data()
        print("\nfault rate by pattern and policy (800 accesses, 60 pages, 10 frames)")
        table(["pattern"] + POLICY_NAMES, rows)
        chart_fault(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
