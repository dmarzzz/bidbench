"""Score bid tables against the seven rivals. No model calls, no network.

python3 -m bidbench.score                  rebuild the leaderboard from results/answers.json
python3 -m bidbench.score mine.json        score your own answers, {date: answer text}
python3 -m bidbench.score --example half.json
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import fmean

import numpy as np

from .core import ANCHORS, MODELS, RIVALS, VALUES, compact, curve, interpreted, legal, scripts, unit_size

ROOT = Path(__file__).resolve().parent.parent
HISTORY = 32


def load(name):
    return json.loads((ROOT / name).read_text())


class Day:
    """One date: the first 32 slots build the rivals, the other 480 settle the bids."""

    def __init__(self, market):
        _, high, close = np.array(market["rows"][HISTORY:], dtype=np.int64).T
        self.high = high[:, None]
        self.gap = (close - high)[:, None]
        self.values = self.ticks(VALUES)
        self.rules = scripts(curve(market["rows"][:HISTORY]))

    def ticks(self, bids):
        return np.maximum(1, self.high * np.array(bids) // 10000)

    def play(self, own, rival):
        """Mean profit in bp over every slot and all 144 pairs of private values."""
        if own is None:
            return 0.0
        if not legal(own):
            raise ValueError("illegal bid table")
        mine = self.ticks(own)
        # An invalid rival table never wins, so any bid beats it.
        theirs = np.zeros_like(mine) if rival is None else self.ticks(rival)
        beaten = (mine[:, :, None] > theirs[:, None, :]).sum(axis=2)
        tied = (mine[:, :, None] == theirs[:, None, :]).sum(axis=2)
        wins = (beaten + tied / 2) / len(VALUES) * (mine > self.gap)
        return float(np.mean((self.values - mine) / self.high * wins) * 10000)

    def field(self, bids):
        return {r: self.play(bids, self.rules[r]) for r in RIVALS}


def score(days, units, answers):
    """answers is {date: text}. An illegal answer earns zero."""
    if set(answers) != set(days):
        raise ValueError(f"need one answer for each of the {len(days)} dates")
    tables = {d: interpreted(answers[d], units[d]) for d in days}
    fields = [days[d].field(tables[d]) for d in days]
    return {
        "valid": sum(t is not None for t in tables.values()),
        "answers": len(days),
        "profit": fmean(fmean(f.values()) for f in fields),
        "rivals": {r: fmean(f[r] for f in fields) for r in RIVALS},
    }


def script_profit(days, name):
    return fmean(fmean(d.field(d.rules[name]).values()) for d in days.values())


def head_to_head(days, units, saved, a, b):
    """Mean profit of a minus b when they bid against each other."""
    gaps = []
    for n in (1, 2):
        for date, day in days.items():
            x, y = (interpreted(saved[m][n][date], units[date]) for m in (a, b))
            gaps.append(day.play(x, y) - day.play(y, x))
    return fmean(gaps)


def saved_answers():
    out = defaultdict(lambda: defaultdict(dict))
    for x in load("results/answers.json"):
        out[x["model"]][x["pass"]][x["date"]] = x["answer"]
    return out


def leaderboard(days, units):
    half = script_profit(days, "half")
    rows = []
    for model, passes in saved_answers().items():
        runs = [score(days, units, p) for p in passes.values()]
        profit = fmean(r["profit"] for r in runs)
        valid = f"{sum(r['valid'] for r in runs)}/{sum(r['answers'] for r in runs)}"
        rows.append((MODELS[model], profit, profit - half, valid))
    for name, label in ANCHORS.items():
        profit = script_profit(days, name)
        rows.append((f"{label} (script)", profit, profit - half, ""))
    return sorted(rows, key=lambda r: -r[1])


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    cli.add_argument("answers", nargs="?", type=Path)
    cli.add_argument("--example", type=Path, metavar="FILE", help="write a sample answer file")
    args = cli.parse_args()
    units = {p["date"]: p["display"] for p in load("data/prompts.json")}

    if args.example:
        table = {
            d: compact({str(v // unit_size(u)): v // 2 // unit_size(u) for v in VALUES})
            for d, u in units.items()
        }
        with args.example.open("x") as f:
            f.write(json.dumps(table, indent=1) + "\n")
        return

    days = {m["date"]: Day(m) for m in load("data/markets.json")}
    if args.answers:
        result = score(days, units, json.loads(args.answers.read_text()))
        print(f"valid answers  {result['valid']}/{result['answers']}")
        print(f"mean profit    {result['profit']:.2f} bp")
        print(f"score vs Half  {result['profit'] - script_profit(days, 'half'):+.2f} bp")
        for r, x in result["rivals"].items():
            print(f"  against {RIVALS[r]:<10}{x:8.2f}")
        return
    print(f"{'Bidder':<24}{'Profit bp':>10}{'vs Half':>10}{'Valid':>10}")
    for name, profit, gap, valid in leaderboard(days, units):
        print(f"{name:<24}{profit:>10.2f}{gap:>+10.2f}{valid:>10}")


if __name__ == "__main__":
    main()
