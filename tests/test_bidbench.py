import json
import unittest

from bidbench.core import MODELS, prompt
from bidbench.score import ROOT, Day, head_to_head, leaderboard, load, saved_answers, score


class BidBench(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.markets = load("data/markets.json")
        cls.prompts = load("data/prompts.json")
        cls.units = {p["date"]: p["display"] for p in cls.prompts}
        cls.days = {m["date"]: Day(m) for m in cls.markets}

    def test_prompts_come_from_the_first_32_slots(self):
        text = {p["date"]: p["prompt"] for p in self.prompts}
        for m in self.markets:
            self.assertEqual(text[m["date"]], prompt(m["rows"][:32], self.units[m["date"]]))

    def test_published_leaderboard(self):
        expected = json.loads((ROOT / "results/leaderboard.json").read_text())
        for name, profit, gap, _ in leaderboard(self.days, self.units):
            self.assertAlmostEqual(profit, expected[name]["profit"], places=9)
            self.assertAlmostEqual(gap, expected[name]["score"], places=9)

    def test_same_bids_head_to_head(self):
        gap = head_to_head(self.days, self.units, saved_answers(), "astra", "opus")
        self.assertAlmostEqual(gap, 30.50, places=2)

    def test_illegal_answers_earn_zero(self):
        result = score(self.days, self.units, dict.fromkeys(self.days, "not json"))
        self.assertEqual((result["valid"], result["profit"]), (0, 0.0))

    def test_answer_inventory(self):
        for model in MODELS:
            for n in (1, 2):
                self.assertEqual(set(saved_answers()[model][n]), set(self.days))


if __name__ == "__main__":
    unittest.main()
