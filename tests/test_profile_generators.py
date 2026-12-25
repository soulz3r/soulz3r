#!/usr/bin/env python3
"""Regression tests for the profile's static project-card generator."""

from __future__ import annotations

import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import generate_project_cards as cards


class ProjectRegistryTests(unittest.TestCase):
    def test_only_public_projects_are_listed(self) -> None:
        self.assertEqual(
            {project["repo"] for project in cards.PROJECTS},
            {"cvim", "yap", "yap.nvim", "minmax.nvim", "nvim-android", "soulkeys"},
        )
        self.assertNotIn("dotfiles", {project["repo"] for project in cards.PROJECTS})

    def test_project_names_assets_and_urls_are_unique(self) -> None:
        self.assertEqual(cards.validate_cards(), 12)
        self.assertEqual(len({project["repo"] for project in cards.PROJECTS}), 6)
        self.assertEqual(len({project["asset"] for project in cards.PROJECTS}), 6)
        self.assertEqual(len({project["url"] for project in cards.PROJECTS}), 6)

    def test_descriptions_fit_the_card_layout(self) -> None:
        for project in cards.PROJECTS:
            self.assertEqual(len(project["description"]), 2)
            for line in project["description"]:
                self.assertLessEqual(len(line), 56, project["repo"])

    def test_project_cards_are_xml_valid_and_accessible(self) -> None:
        for project in cards.PROJECTS:
            for mode in ("light", "dark"):
                with self.subTest(repo=project["repo"], mode=mode):
                    svg = cards.render_card(project, mode)
                    root = ET.fromstring(svg)
                    self.assertEqual(root.attrib["viewBox"], "0 0 417 144")
                    self.assertTrue(root.attrib.get("aria-label"))
                    self.assertIsNotNone(root.find("{http://www.w3.org/2000/svg}title"))
                    self.assertIn(project["title"], svg)

    def test_cards_do_not_display_rankings_or_activity_metrics(self) -> None:
        for project in cards.PROJECTS:
            for mode in ("light", "dark"):
                svg = cards.render_card(project, mode).lower()
                for term in ("stars", "forks", "followers", "streak", "rank", "flagship", "pushed"):
                    self.assertNotIn(term, svg)

    def test_section_header_is_plain_and_unranked(self) -> None:
        for mode in ("light", "dark"):
            svg = cards.render_section_header(mode)
            root = ET.fromstring(svg)
            self.assertEqual(root.attrib["viewBox"], "0 0 846 36")
            self.assertIn("PROJECTS &amp; EXPERIMENTS", svg)
            self.assertNotIn("FEATURED", svg)
            self.assertNotIn("RANK", svg)


if __name__ == "__main__":
    unittest.main()
