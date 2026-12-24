#!/usr/bin/env python3
"""Regresión #13: parse_course_config debe ignorar la anotación `Course[]`."""

import importlib.util
import pathlib
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / ".github" / "scripts" / "update_profile_stats.py"
spec = importlib.util.spec_from_file_location("update_profile_stats", SCRIPT)
ups = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ups)

CUERPO = """[
  {
    id: "curso-uno",
    price: 10,
    rating: 4.5,
    enrollments: 7133,
    thumbnailUrl: "img/uno.png",
    level: "beginner",
    language: "es",
    status: "live",
    udemyUrl: "https://udemy.example/uno",
  },
  {
    id: "curso-dos",
    price: 20,
    rating: 4.2,
    enrollments: 4261,
    thumbnailUrl: "img/dos.png",
    level: "advanced",
    language: "en",
    status: "live",
    udemyUrl: "https://udemy.example/dos",
  },
]"""


class ParseCourseConfigTest(unittest.TestCase):
    def test_con_anotacion_course(self):
        source = f"export const courses: Course[] = {CUERPO}\n"
        courses = ups.parse_course_config(source)
        self.assertEqual([c["id"] for c in courses], ["curso-uno", "curso-dos"])
        self.assertEqual(courses[0]["enrollments"], 7133)
        self.assertEqual(courses[1]["rating"], 4.2)

    def test_sin_anotacion(self):
        source = f"export const courses = {CUERPO}\n"
        courses = ups.parse_course_config(source)
        self.assertEqual(len(courses), 2)

    def test_load_courses_falla_cerrado_con_fuente_vacia_de_cursos(self):
        original = ups.fetch_repo_file
        ups.fetch_repo_file = lambda repo, path, token: "export const courses: Course[] = []\n"
        try:
            with self.assertRaises(ups.GitHubError):
                ups.load_courses("token")
        finally:
            ups.fetch_repo_file = original


if __name__ == "__main__":
    unittest.main()
