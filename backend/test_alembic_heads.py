"""
Migration chain guard (Dispatch plan, section 6, rule 3).

Fuel and Dispatch are built in parallel. Whichever merges second must
re-point its first migration onto the other's head, so the chain stays
linear with exactly one head.

Run from backend/:
    python -m unittest test_alembic_heads -v
"""

from __future__ import annotations

import unittest
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


BACKEND = Path(__file__).resolve().parent


def script_directory() -> ScriptDirectory:
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    return ScriptDirectory.from_config(config)


class AlembicChainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = script_directory()
        cls.revisions = list(cls.script.walk_revisions())

    def test_exactly_one_head(self):
        heads = self.script.get_heads()
        self.assertEqual(len(heads), 1, f"Expected one alembic head, found {sorted(heads)}")

    def test_chain_is_linear(self):
        for revision in self.revisions:
            down = revision.down_revision
            if isinstance(down, (tuple, list)):
                self.fail(f"{revision.revision} merges {down}; keep the history linear")

    def test_revision_ids_are_unique(self):
        ids = [revision.revision for revision in self.revisions]
        self.assertEqual(len(ids), len(set(ids)))

    def test_dispatch_chains_after_fuel_phase5(self):
        dispatch_d0 = self.script.get_revision("e6b8d0f2a4c7")
        self.assertEqual(dispatch_d0.down_revision, "e6b8d0f2a4c5")


if __name__ == "__main__":
    unittest.main()
