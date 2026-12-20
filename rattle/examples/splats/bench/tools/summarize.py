#!/usr/bin/env python3
"""Summarise bench.py CSV output: per scene x system x threads, the mean over cameras of
best and median ms, the worst max byte error and worst count of pixels off by >1.

Usage: summarize.py results.csv
"""
import csv
import sys
from collections import OrderedDict, defaultdict


def main():
    rows = list(csv.DictReader(open(sys.argv[1])))
    systems = list(OrderedDict.fromkeys(r["system"] for r in rows))
    scenes = list(OrderedDict.fromkeys(r["scene"] for r in rows))
    threads = sorted({int(r["threads"]) for r in rows}, reverse=True)
    agg = defaultdict(list)
    for r in rows:
        agg[(r["scene"], r["system"], int(r["threads"]))].append(r)
    for th in threads:
        print(f"\n### {th} thread{'s' if th > 1 else ''}: mean over cameras of median ms (best ms)\n")
        print("| scene | " + " | ".join(systems) + " |")
        print("|---|" + "---|" * len(systems))
        for sc in scenes:
            cells = []
            for sy in systems:
                rs = [r for r in agg[(sc, sy, th)] if r["best_ms"] not in ("FAIL", "")]
                if not rs:
                    cells.append("FAIL" if agg[(sc, sy, th)] else "-")
                    continue
                med = sum(float(r["median_ms"]) for r in rs) / len(rs)
                best = sum(float(r["best_ms"]) for r in rs) / len(rs)
                cells.append(f"{med:.1f} ({best:.1f})")
            print(f"| {sc} | " + " | ".join(cells) + " |")
    print("\n### Image error vs refsplat (worst over cameras): max byte diff / pixels off by >1\n")
    print("| scene | " + " | ".join(systems) + " |")
    print("|---|" + "---|" * len(systems))
    for sc in scenes:
        cells = []
        for sy in systems:
            rs = [r for r in agg[(sc, sy, threads[0])] if r["max_err"] not in ("", "size")]
            cells.append(f"{max(int(r['max_err']) for r in rs)} / "
                         f"{max(int(r['px_gt1']) for r in rs)}" if rs else "-")
        print(f"| {sc} | " + " | ".join(cells) + " |")
    print("\n### Stage breakdown, all threads (mean over cameras of per-stage median ms)\n")
    for sy in systems:
        for sc in scenes:
            rs = [r for r in agg[(sc, sy, threads[0])] if r["stages"]]
            if not rs:
                continue
            st = defaultdict(list)
            for r in rs:
                for kv in r["stages"].split(";"):
                    if "=" in kv:
                        k, v = kv.split("=")
                        st[k].append(float(v))
            print(f"- {sy} / {sc}: " + ", ".join(f"{k} {sum(v)/len(v):.1f}" for k, v in st.items()))


if __name__ == "__main__":
    main()
