import unittest
import json
from pathlib import Path
from providers.tinyfish import normalize
from src.engine import rank

class TinyFishTests(unittest.TestCase):
    def test_live_observations_not_rankable(self):
        rows = json.loads((Path(__file__).resolve().parents[1] / "examples/tinyfish_2026-12-08.json").read_text())
        self.assertEqual(rank([normalize(r, "0451103314") for r in rows], "0451103314"), [])
