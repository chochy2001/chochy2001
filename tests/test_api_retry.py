#!/usr/bin/env python3
"""Regresión #15: reintentos acotados ante 5xx/429 y reúso del objeto repo."""

import importlib.util
import io
import json
import pathlib
import unittest
import urllib.error

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / ".github" / "scripts" / "update_profile_stats.py"
spec = importlib.util.spec_from_file_location("update_profile_stats", SCRIPT)
ups = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ups)


class FakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")
        self.headers = {}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def http_error(code, url="https://api.github.com/x"):
    return urllib.error.HTTPError(url, code, "error", hdrs=None, fp=io.BytesIO(b"boom"))


class ApiRequestRetryTest(unittest.TestCase):
    def setUp(self):
        self.calls = 0
        self.sleeps = []
        self._orig_urlopen = ups.urllib.request.urlopen
        self._orig_sleep = ups.time.sleep
        ups.time.sleep = lambda seconds: self.sleeps.append(seconds)

    def tearDown(self):
        ups.urllib.request.urlopen = self._orig_urlopen
        ups.time.sleep = self._orig_sleep

    def test_503_luego_200_recupera(self):
        def fake_urlopen(request, timeout=None):
            self.calls += 1
            if self.calls == 1:
                raise http_error(503)
            return FakeResponse({"ok": True})

        ups.urllib.request.urlopen = fake_urlopen
        data, _ = ups.api_request("/repos/CAPDESIS/omnimon", "token")
        self.assertEqual(data, {"ok": True})
        self.assertEqual(self.calls, 2)

    def test_401_no_reintenta(self):
        def fake_urlopen(request, timeout=None):
            self.calls += 1
            raise http_error(401)

        ups.urllib.request.urlopen = fake_urlopen
        with self.assertRaises(ups.GitHubError) as ctx:
            ups.api_request("/repos/CAPDESIS/omnimon", "token")
        self.assertEqual(ctx.exception.status, 401)
        self.assertEqual(self.calls, 1)
        self.assertEqual(self.sleeps, [])

    def test_503_persistente_agota_intentos(self):
        def fake_urlopen(request, timeout=None):
            self.calls += 1
            raise http_error(503)

        ups.urllib.request.urlopen = fake_urlopen
        with self.assertRaises(ups.GitHubError):
            ups.api_request("/repos/CAPDESIS/omnimon", "token")
        self.assertEqual(self.calls, ups.MAX_API_ATTEMPTS)


class FetchRepoDetailsReuseTest(unittest.TestCase):
    def test_no_pide_get_repos_redundante(self):
        paths = []

        def fake_api_json(path, token):
            paths.append(path)
            if path.endswith("/languages"):
                return {"Go": 100}
            return [{"login": ups.GITHUB_USER, "contributions": 7}]

        original = ups.api_json
        ups.api_json = fake_api_json
        try:
            details = ups.fetch_repo_details(
                {
                    "full_name": "CAPDESIS/omnimon",
                    "html_url": "https://github.com/CAPDESIS/omnimon",
                    "private": False,
                    "stargazers_count": 3,
                    "forks_count": 1,
                    "updated_at": "2026-12-01T00:00:00Z",
                    "pushed_at": "2026-12-02T00:00:00Z",
                    "language": "Rust",
                    "languages_url": "https://api.github.com/repos/CAPDESIS/omnimon/languages",
                },
                "token",
            )
        finally:
            ups.api_json = original

        self.assertNotIn("/repos/CAPDESIS/omnimon", paths)
        self.assertEqual(details["languages"], {"Go": 100})
        self.assertEqual(details["user_commits"], 7)
        self.assertEqual(details["stars"], 3)


class FetchRepoDetailsErrorsTest(unittest.TestCase):
    REPO = {
        "full_name": "CAPDESIS/omnimon",
        "html_url": "https://github.com/CAPDESIS/omnimon",
        "private": True,
        "languages_url": "https://api.github.com/repos/CAPDESIS/omnimon/languages",
    }

    def details_with(self, fake_api_json):
        original = ups.api_json
        ups.api_json = fake_api_json
        try:
            return ups.fetch_repo_details(dict(self.REPO), "token")
        finally:
            ups.api_json = original

    def test_repo_vacio_204_sigue_valiendo(self):
        details = self.details_with(lambda path, token: None)
        self.assertEqual(details["languages"], {})
        self.assertEqual(details["user_commits"], 0)

    def test_404_marca_el_repo_como_inaccesible(self):
        def fake(path, token):
            raise ups.GitHubError(path, 404, "Not Found")

        self.assertIsNone(self.details_with(fake))

    def test_otros_errores_se_propagan(self):
        for status in (401, 403, 429, 500):
            for failing in ("/languages", "/contributors"):
                with self.subTest(status=status, failing=failing):
                    def fake(path, token, failing=failing, status=status):
                        if failing in path:
                            raise ups.GitHubError(path, status, "nope")
                        return {} if failing == "/contributors" else []

                    with self.assertRaises(ups.GitHubError):
                        self.details_with(fake)


if __name__ == "__main__":
    unittest.main()
