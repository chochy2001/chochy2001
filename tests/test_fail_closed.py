#!/usr/bin/env python3
"""Regresión #10: con token caducado o sin acceso el script falla cerrado.

Cada escenario corre el script real en un subproceso (README en un directorio
temporal) con `urllib.request.urlopen` sustituido por un stub de la API, y
comprueba el código de salida y que el README no cambió.
"""

import base64
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / ".github" / "scripts" / "update_profile_stats.py"
spec = importlib.util.spec_from_file_location("update_profile_stats", SCRIPT)
ups = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ups)

README = """# profile

<!-- APPS:START -->
old apps
<!-- APPS:END -->

<!-- COURSES:START -->
old courses
<!-- COURSES:END -->

<!-- PROFILE-STATS:START -->
old stats
<!-- PROFILE-STATS:END -->

<!-- PRIVATE-ACTIVITY:START -->
old activity
<!-- PRIVATE-ACTIVITY:END -->
"""

COURSES_TS = """export const courses: Course[] = [
  { id: "curso-uno", price: 10, rating: 4.5, enrollments: 3, thumbnailUrl: "img/uno.png",
    level: "beginner", language: "es", status: "live", udemyUrl: "https://udemy.example/uno" },
]
"""

LOCALE_JSON = json.dumps(
    {"services": {"courses": {"list": {"curso-uno": {"title": "Curso Uno Titulo", "description": "Descripcion uno"}}}}}
)

# Stub de la API de GitHub. SCENARIO llega por argv[1] (JSON): mapea un
# prefijo de ruta a un codigo HTTP de error; sin entrada responde 200.
DRIVER = r"""
import importlib.util, io, json, sys, urllib.error, urllib.request

script, scenario = sys.argv[1], json.loads(sys.argv[2])
spec = importlib.util.spec_from_file_location("ups", script)
ups = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ups)

def repo(full_name):
    return {
        "full_name": full_name,
        "html_url": "https://github.com/" + full_name,
        "private": False,
        "stargazers_count": 1,
        "forks_count": 0,
        "updated_at": "2026-12-01T00:00:00Z",
        "pushed_at": "2026-12-02T00:00:00Z",
        "language": "Go",
        "languages_url": "https://api.github.com/repos/" + full_name + "/languages",
    }

class Resp:
    def __init__(self, payload):
        self.body = json.dumps(payload).encode()
        self.headers = {}
    def read(self):
        return self.body
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False

def fake_urlopen(request, timeout=30):
    path = request.full_url.replace("https://api.github.com", "")
    for prefix, status in scenario["errors"].items():
        if path.startswith(prefix):
            raise urllib.error.HTTPError(request.full_url, status, "err", None, io.BytesIO(b'{"message":"nope"}'))
    if path.startswith("/users/"):
        return Resp(scenario["user_repos"] and [repo(n) for n in scenario["user_repos"]])
    if path.startswith("/orgs/"):
        return Resp([repo(n) for n in scenario["org_repos"]])
    if "/contents/" in path:
        if path.endswith("courses.ts"):
            return Resp({"path": "courses.ts", "encoding": "base64", "content": scenario["courses_b64"]})
        if path.endswith("es.json"):
            return Resp({"path": "es.json", "encoding": "base64", "content": scenario["locale_b64"]})
        raise urllib.error.HTTPError(request.full_url, 404, "missing", None, io.BytesIO(b"{}"))
    if path.endswith("/languages"):
        return Resp({"Go": 100})
    if "/contributors" in path:
        return Resp([{"login": ups.GITHUB_USER, "contributions": 4}])
    raise AssertionError("unexpected request: " + path)

urllib.request.urlopen = fake_urlopen
sys.exit(ups.main())
"""


class FailClosedTest(unittest.TestCase):
    def run_script(self, errors=None, user_repos=None, org_repos=None, token="tok"):
        scenario = {
            "errors": errors or {},
            "user_repos": ["chochy2001/ingenieria-demo"] if user_repos is None else user_repos,
            "org_repos": [] if org_repos is None else org_repos,
            "courses_b64": base64.b64encode(COURSES_TS.encode()).decode(),
            "locale_b64": base64.b64encode(LOCALE_JSON.encode()).decode(),
        }
        with tempfile.TemporaryDirectory() as tmp:
            readme = pathlib.Path(tmp) / "README.md"
            readme.write_text(README, encoding="utf-8")
            env = {k: v for k, v in os.environ.items() if k not in {"PROFILE_STATS_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"}}
            if token:
                env["PROFILE_STATS_TOKEN"] = token
            proc = subprocess.run(
                [sys.executable, "-c", DRIVER, str(SCRIPT), json.dumps(scenario)],
                cwd=tmp, env=env, capture_output=True, text=True, timeout=60,
            )
            return proc, readme.read_text(encoding="utf-8")

    def assert_fails_closed(self, proc, readme_after):
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(readme_after, README)

    def test_token_caducado_en_ambas_fuentes(self):
        proc, after = self.run_script(errors={"/users/": 401, "/orgs/": 401})
        self.assert_fails_closed(proc, after)

    def test_una_fuente_con_401_basta_para_fallar(self):
        proc, after = self.run_script(errors={"/orgs/": 401})
        self.assert_fails_closed(proc, after)

    def test_rate_limit_403_en_una_fuente_falla(self):
        proc, after = self.run_script(errors={"/users/": 403})
        self.assert_fails_closed(proc, after)

    def test_organizacion_invisible_404_falla(self):
        proc, after = self.run_script(errors={"/orgs/": 404})
        self.assert_fails_closed(proc, after)

    def test_cero_repos_con_token_falla(self):
        proc, after = self.run_script(user_repos=[], org_repos=[])
        self.assert_fails_closed(proc, after)

    def test_repos_sin_ningun_producto_reconocido_falla(self):
        proc, after = self.run_script(user_repos=["chochy2001/unrelated"], org_repos=[])
        self.assert_fails_closed(proc, after)

    def test_401_al_leer_cursos_falla_en_vez_de_usar_respaldo(self):
        proc, after = self.run_script(errors={"/repos/CAPDESIS/CapdesisWebLanding/contents/": 401})
        self.assert_fails_closed(proc, after)

    def test_403_al_leer_cursos_falla_en_vez_de_usar_respaldo(self):
        proc, after = self.run_script(errors={"/repos/CAPDESIS/CapdesisWebLanding/contents/": 403})
        self.assert_fails_closed(proc, after)

    def test_org_solo_con_repos_publicos_y_cursos_404_falla(self):
        # Token valido que ya no ve los repos privados de la organizacion:
        # las fuentes de repos responden 200 (solo publicos) y GitHub responde
        # 404 (no 403) al leer los ficheros del repo privado de cursos.
        proc, after = self.run_script(
            user_repos=[],
            org_repos=["CAPDESIS/omnimon"],
            errors={"/repos/CAPDESIS/CapdesisWebLanding/contents/": 404},
        )
        self.assert_fails_closed(proc, after)
        self.assertIn("CapdesisWebLanding", proc.stderr)
        self.assertIn("src/config/courses.ts", proc.stderr)

    def test_404_solo_en_el_fichero_de_idioma_falla(self):
        proc, after = self.run_script(
            errors={"/repos/CAPDESIS/CapdesisWebLanding/contents/src/i18n/locales/es.json": 404},
        )
        self.assert_fails_closed(proc, after)
        self.assertIn("src/i18n/locales/es.json", proc.stderr)

    def test_404_solo_en_la_config_de_cursos_falla(self):
        proc, after = self.run_script(
            errors={"/repos/CAPDESIS/CapdesisWebLanding/contents/src/config/courses.ts": 404},
        )
        self.assert_fails_closed(proc, after)
        self.assertIn("src/config/courses.ts", proc.stderr)

    def _detalle_falla(self, endpoint, status):
        proc, after = self.run_script(
            org_repos=["CAPDESIS/CapLiving"],
            errors={f"/repos/CAPDESIS/CapLiving/{endpoint}": status},
        )
        self.assert_fails_closed(proc, after)

    def test_detalles_de_un_repo_con_401_403_404_fallan(self):
        for endpoint in ("contributors", "languages"):
            for status in (401, 403, 404):
                with self.subTest(endpoint=endpoint, status=status):
                    self._detalle_falla(endpoint, status)

    def test_respuestas_validas_actualizan_el_readme(self):
        proc, after = self.run_script(org_repos=["CAPDESIS/CapLiving"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotEqual(after, README)
        self.assertIn("tracked repos: 2", after)
        self.assertIn("CAPDESIS/CapLiving", after)
        self.assertNotIn("old stats", after)
        self.assertIn("Curso Uno Titulo", after)

    def test_sin_token_privado_no_toca_el_readme(self):
        proc, after = self.run_script(token="")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(after, README)


class InProcessGuardsTest(unittest.TestCase):
    def test_fetch_accessible_repos_rechaza_lista_vacia(self):
        original = ups.api_pages
        ups.api_pages = lambda path, token: []
        try:
            with self.assertRaises(RuntimeError):
                ups.fetch_accessible_repos("tok")
        finally:
            ups.api_pages = original

    def test_main_rechaza_repos_inaccesibles_con_cualquier_token_privado(self):
        # Antes solo se comprobaba con PROFILE_STATS_TOKEN; con GH_TOKEN a secas
        # los repos privados caidos se omitian y el README se reescribia.
        saved = {k: os.environ.get(k) for k in ("PROFILE_STATS_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")}
        original_collect = ups.collect
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            pathlib.Path(tmp, "README.md").write_text(README, encoding="utf-8")
            try:
                os.chdir(tmp)
                os.environ.pop("PROFILE_STATS_TOKEN", None)
                os.environ.pop("GITHUB_TOKEN", None)
                os.environ["GH_TOKEN"] = "tok"
                ups.collect = lambda token: ({"Capdesis": [{"full_name": "CAPDESIS/x"}]}, ["CAPDESIS/private-one"])
                with self.assertRaises(RuntimeError):
                    ups.main()
                self.assertEqual(pathlib.Path("README.md").read_text(encoding="utf-8"), README)
            finally:
                ups.collect = original_collect
                os.chdir(cwd)
                for key, value in saved.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value


if __name__ == "__main__":
    unittest.main()
