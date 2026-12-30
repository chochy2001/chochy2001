#!/usr/bin/env python3
"""Regresión #16: los badges del perfil mantienen contraste WCAG AA (>= 4.5:1) con texto blanco."""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
SCRIPT = ROOT / ".github" / "scripts" / "update_profile_stats.py"

BADGE_URL_COLOR = re.compile(r"badge/[^\s\"'<>]+-([0-9a-fA-F]{6})")
STATUS_COLOR = re.compile(r'"status_color":\s*"([0-9a-fA-F]{6})"')
BADGE_ARG_COLOR = re.compile(r'badge\([^)]*"([0-9a-fA-F]{6})"')
WCAG_AA_NORMAL_TEXT = 4.5


def relative_luminance(hex_color: str) -> float:
    channels = [int(hex_color[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_with_white(hex_color: str) -> float:
    return 1.05 / (relative_luminance(hex_color) + 0.05)


class BadgeContrastTest(unittest.TestCase):
    def test_colores_de_badges_alcanzan_wcag_aa(self):
        readme = README.read_text(encoding="utf-8")
        script = SCRIPT.read_text(encoding="utf-8")
        colors = set(BADGE_URL_COLOR.findall(readme))
        colors |= set(STATUS_COLOR.findall(script))
        colors |= set(BADGE_ARG_COLOR.findall(script))
        self.assertTrue(colors)
        failing = {
            color: round(contrast_with_white(color), 2)
            for color in sorted(colors)
            if contrast_with_white(color) < WCAG_AA_NORMAL_TEXT
        }
        self.assertEqual(failing, {})
