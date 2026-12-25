#!/usr/bin/env python3
"""Regresión #14: agrupación por producto sin prefijo de owner y sin doble conteo."""

import importlib.util
import pathlib
import unittest
from datetime import datetime, timezone

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / ".github" / "scripts" / "update_profile_stats.py"
spec = importlib.util.spec_from_file_location("update_profile_stats", SCRIPT)
ups = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ups)


def product(name):
    return next(p for p in ups.PRODUCTS if p["name"] == name)


def fake_repo(full_name, private=False, commits=10, stars=0, language="Go", day=1):
    when = datetime(2026, 12, day, tzinfo=timezone.utc)
    return {
        "full_name": full_name,
        "html_url": f"https://github.com/{full_name}",
        "private": private,
        "stars": stars,
        "forks": 0,
        "updated_at": when,
        "pushed_at": when,
        "language": language,
        "languages": {language: 100},
        "user_commits": commits,
    }


class RepoMatchesTest(unittest.TestCase):
    def test_capdesis_no_absorbe_landings_de_otros_productos_ni_de_clientes(self):
        capdesis = product("Capdesis")
        for name in (
            "CAPDESIS/captienda_landing",
            "CAPDESIS/jorgesalgadomiranda_landing",
            "CAPDESIS/artipublimexLanding",
            "CAPDESIS/capinventory-landing",
        ):
            self.assertFalse(ups.repo_matches(capdesis, name), name)

    def test_capdesis_conserva_sus_repos_propios(self):
        capdesis = product("Capdesis")
        for name in ("CAPDESIS/CapdesisWeb", "CAPDESIS/CapdesisWebLanding", "CAPDESIS/capdesis-landing"):
            self.assertTrue(ups.repo_matches(capdesis, name), name)

    def test_landings_van_a_su_propio_producto(self):
        self.assertTrue(ups.repo_matches(product("CapTienda"), "CAPDESIS/captienda_landing"))
        self.assertTrue(ups.repo_matches(product("Portfolio"), "CAPDESIS/jorgesalgadomiranda_landing"))

    def test_patrones_con_mayusculas_casan(self):
        # El patron r"CapTienda" nunca casaba contra el nombre en minusculas.
        probe = {"match": [r"CapTienda"]}
        self.assertTrue(ups.repo_matches(probe, "CAPDESIS/CapTienda"))

    def test_el_owner_no_cuenta_como_nombre_de_repo(self):
        probe = {"match": [r"capdesis"]}
        self.assertFalse(ups.repo_matches(probe, "CAPDESIS/otro-repo"))
        self.assertTrue(ups.repo_matches(probe, "someone/capdesis-tool"))

    def test_collect_asigna_cada_landing_a_un_solo_producto(self):
        names = [
            "CAPDESIS/captienda_landing",
            "CAPDESIS/jorgesalgadomiranda_landing",
            "CAPDESIS/artipublimexLanding",
            "CAPDESIS/CapdesisWebLanding",
        ]
        repos = [
            {"full_name": n, "html_url": f"https://github.com/{n}", "private": False, "languages_url": "x"}
            for n in names
        ]
        orig_fetch, orig_details = ups.fetch_accessible_repos, ups.fetch_repo_details
        ups.fetch_accessible_repos = lambda token: repos
        ups.fetch_repo_details = lambda repo, token: fake_repo(repo["full_name"])
        try:
            by_product, inaccessible = ups.collect("token")
        finally:
            ups.fetch_accessible_repos, ups.fetch_repo_details = orig_fetch, orig_details
        self.assertEqual(inaccessible, [])
        placed = {k: [r["full_name"] for r in v] for k, v in by_product.items()}
        self.assertEqual(placed["CapTienda"], ["CAPDESIS/captienda_landing"])
        self.assertEqual(placed["Portfolio"], ["CAPDESIS/jorgesalgadomiranda_landing"])
        self.assertEqual(placed["Capdesis"], ["CAPDESIS/CapdesisWebLanding"])
        self.assertNotIn("CAPDESIS/artipublimexLanding", sum(placed.values(), []))


class DedupTest(unittest.TestCase):
    def setUp(self):
        shared = fake_repo("CAPDESIS/shared", private=True, commits=294, stars=2, day=5)
        self.by_product = {
            "CapTienda": [shared, fake_repo("CAPDESIS/solo-a", day=2)],
            "Capdesis": [dict(shared), fake_repo("CAPDESIS/solo-b", commits=3, day=3)],
        }

    def test_render_stats_cuenta_cada_repo_una_vez(self):
        out = ups.render_stats(self.by_product)
        self.assertIn("tracked repos: 3", out)
        self.assertIn("private: 1", out)
        self.assertIn("public: 2", out)
        self.assertIn("stars: 2", out)
        self.assertIn("tracked commits: 307", out)

    def test_render_activity_no_repite_filas(self):
        out = ups.render_activity(self.by_product)
        rows = [line for line in out.splitlines() if line.startswith("- ")]
        self.assertEqual(len(rows), 3)
        for name in ("CAPDESIS/shared", "CAPDESIS/solo-a", "CAPDESIS/solo-b"):
            self.assertEqual(sum(1 for row in rows if f"**{name}**" in row or f"[{name}]" in row), 1, name)


if __name__ == "__main__":
    unittest.main()
