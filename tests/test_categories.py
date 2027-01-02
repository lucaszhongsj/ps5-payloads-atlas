"""Tests for categories."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from catalog.categories import (
    CATEGORY_DEFAULT,
    CATEGORY_MONITORING,
    CATEGORY_NAMES,
    CATEGORY_NETWORK,
    CATEGORY_SYSTEM,
    derive_category,
)


class DeriveCategory(unittest.TestCase):
    def test_name_rules_take_precedence_over_description(self):
        self.assertEqual(derive_category("kstuff", "An FTP server"), CATEGORY_SYSTEM)
        self.assertEqual(derive_category("ftpsrv", "An FTP server"), CATEGORY_NETWORK)

    def test_description_rules_apply_when_the_name_is_unknown(self):
        self.assertEqual(derive_category("tool", "Live hardware monitoring"), CATEGORY_MONITORING)

    def test_unrecognised_entries_fall_back_to_the_default_category(self):
        self.assertEqual(derive_category("mystery", "does something"), CATEGORY_DEFAULT)

    def test_the_catalogue_exposes_seven_categories(self):
        self.assertEqual(len(CATEGORY_NAMES), 7)
        self.assertIn(CATEGORY_DEFAULT, CATEGORY_NAMES)


if __name__ == "__main__":
    unittest.main()
