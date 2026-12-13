"""Regression tests for the offline demo. No API credentials or network needed."""
import copy
import json
import unittest
from unittest.mock import patch

import build_demo as demo


class DemoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mapping = demo.engine.load_map(demo.ROOT / "single_storey_rear_extension.yaml")
        cls.fixtures = demo.yaml.safe_load(
            (demo.ROOT / "grounding_fixtures.yaml").read_text(encoding="utf-8")
        )["fixtures"]
        cls.results = json.loads(
            (demo.ROOT / "grounding_eval_results.json").read_text(encoding="utf-8")
        )

    def test_committed_demo_is_current(self):
        self.assertEqual((demo.ROOT / "demo.html").read_text(encoding="utf-8"), demo.render())

    def test_opt_in_requires_both_a_literal_one_and_a_key(self):
        for flag, key in (("0", "dummy"), ("false", "dummy"), ("1", ""), ("1", "dummy")):
            env = {"PLANNING_USE_ANTHROPIC": flag, "ANTHROPIC_API_KEY": key}
            with self.subTest(flag=flag, key=key), patch.dict("os.environ", env, clear=True), \
                    patch.object(demo.engine, "AnthropicLLM") as client:
                llm = demo.engine.default_llm()
                if flag == "1" and key:
                    client.assert_called_once_with()
                    self.assertIs(llm, client.return_value)
                else:
                    client.assert_not_called()
                    self.assertIsInstance(llm, demo.engine.DeterministicLLM)

    def test_examples_use_real_resolver(self):
        sites = demo.examples(self.mapping)
        self.assertEqual([s["focus"] for s in sites], ["P20", "P68", "P21"])
        for site in sites:
            expected = demo.engine.resolve(self.mapping, set(site["constraints"]))
            self.assertEqual(site["policies"], expected["policies"])
            self.assertIn(site["focus"], {p["id"] for p in site["policies"]})

    def test_saved_decisions_and_label_disagreement(self):
        data = copy.deepcopy(self.results)
        data["rows"].reverse()
        cards = demo.align(self.fixtures, data, self.mapping)
        self.assertEqual(len(cards), 18)
        self.assertEqual([c["id"] for c in cards if c["gold"] != c["pred"]], ["P56-insuf-1"])
        for c in cards:
            self.assertEqual(c["gold"] == "SUPPORTED", c["pred"] == "SUPPORTED")

    def test_rejects_changed_source_text(self):
        broken = copy.deepcopy(self.fixtures)
        broken[0]["excerpt"] += " extra text"
        with self.assertRaises(ValueError):
            demo.align(broken, self.results, self.mapping)

    def test_rejects_duplicates_or_missing_results(self):
        for rows in (self.results["rows"][:-1], self.results["rows"] + self.results["rows"][:1]):
            with self.assertRaises(ValueError):
                demo.align(self.fixtures, dict(self.results, rows=rows), self.mapping)


if __name__ == "__main__":
    unittest.main()
