#!/usr/bin/env python3
"""Regression #17: the Portfolio icon must be a square asset, and README must use the configured icons."""

import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / ".github" / "scripts" / "update_profile_stats.py"
spec = importlib.util.spec_from_file_location("update_profile_stats", SCRIPT)
ups = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ups)


def portfolio_product():
    return next(p for p in ups.PRODUCTS if p["name"] == "Portfolio")


class PortfolioIconTest(unittest.TestCase):
    def test_portfolio_icon_is_a_square_asset(self):
        icon = portfolio_product()["icon"]
        self.assertNotIn("og.png", icon)
        self.assertTrue(icon.endswith("/favicon.svg"), icon)

    def test_readme_apps_block_uses_configured_icons(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        start = readme.index(ups.BLOCKS["apps"][0])
        end = readme.index(ups.BLOCKS["apps"][1])
        apps_block = readme[start:end]
        for product in ups.PRODUCTS:
            self.assertIn(f'src="{product["icon"]}" alt="{product["name"]} icon"', apps_block)


if __name__ == "__main__":
    unittest.main()