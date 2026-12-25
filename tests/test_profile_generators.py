#!/usr/bin/env python3
"""Regression tests for the live profile generators."""
from __future__ import annotations
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import generate_live_widgets as live
import generate_project_cards as cards

class ContributionTokenTests(unittest.TestCase):
    def test_live_generator_prefers_contributions_token_for_all_github_reads(self) -> None:
        with patch.dict("os.environ", {"CONTRIBUTIONS_TOKEN": "contribution-token"}):
            self.assertEqual(live.resolve_github_api_token("actions-token"), "contribution-token")

    def test_live_generator_falls_back_only_when_custom_token_is_missing(self) -> None:
        with patch.dict("os.environ", {"CONTRIBUTIONS_TOKEN": "   "}):
            self.assertEqual(live.resolve_github_api_token("actions-token"), "actions-token")

    def test_project_cards_prefer_the_same_contributions_token(self) -> None:
        with patch.dict("os.environ", {"CONTRIBUTIONS_TOKEN": "contribution-token"}):
            self.assertEqual(cards.resolve_github_api_token("actions-token"), "contribution-token")


class LanguageBreakdownTests(unittest.TestCase):
    def test_c_is_kept_even_when_it_is_not_in_the_top_three(self) -> None:
        result = live.build_language_breakdown(
            {"Lua": 1000, "Shell": 900, "Python": 800, "C": 100, "Rust": 50}
        )
        names = {name for name, _ in result}
        self.assertIn("C", names)
        self.assertIn("Other", names)
        self.assertEqual(sum(value for _, value in result), 100)

    def test_small_language_sets_are_not_collapsed(self) -> None:
        result = live.build_language_breakdown({"C": 100, "Lua": 50, "Shell": 25})
        self.assertEqual({name for name, _ in result}, {"C", "Lua", "Shell"})
        self.assertEqual(sum(value for _, value in result), 100)

    def test_empty_language_data_is_explicit(self) -> None:
        self.assertEqual(live.build_language_breakdown({}), [("No language data", 100)])

    def test_private_language_metadata_is_aggregate_and_separate_from_byte_percentages(self) -> None:
        data = {
            "username": "soulz3r", "stars": 4, "repos": 5, "followers": 6, "prs": 58,
            "langs": [("Lua", 70), ("Shell", 18), ("Python", 11), ("Other", 1)],
            "language_scope": "PUBLIC SOURCE REPOS",
            "private_language_note": "PRIVATE REPO LANGUAGES · C",
        }
        svg = live.render_github_stats_svg(data, "crt-terminal", "dark", 2, "", False)
        self.assertIn("LANGUAGE SHARE · PUBLIC SOURCE REPOS · SOURCE BYTES", svg)
        self.assertIn("PRIVATE REPO LANGUAGES · C", svg)
        self.assertNotIn("medit", svg.lower())
        self.assertNotIn("yap", svg.lower())

class GitHubStatsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.user_url = "https://api.github.com/users/soulz3r"
        self.public_url = "https://api.github.com/users/soulz3r/repos?per_page=100&sort=updated&page=1"
        self.pr_url = "https://api.github.com/search/issues?q=author:soulz3r+type:pr&per_page=1"
        self.private_url = "https://api.github.com/user/repos?visibility=all&affiliation=owner&per_page=100&sort=updated&page=1"
        self.public_lang_url = "https://api.github.com/repos/soulz3r/public/languages"
        self.private_lang_url = "https://api.github.com/repos/soulz3r/medit/languages"
        self.payloads = {
            self.user_url: {"login": "soulz3r", "public_repos": 1, "followers": 2},
            self.public_url: [{
                "full_name": "soulz3r/public", "fork": False, "private": False,
                "stargazers_count": 3, "languages_url": self.public_lang_url,
            }],
            self.pr_url: {"total_count": 4},
            self.private_url: [{
                "full_name": "soulz3r/medit", "owner": {"login": "soulz3r"},
                "private": True, "fork": False, "languages_url": self.private_lang_url,
            }],
            self.public_lang_url: {"Lua": 100},
            self.private_lang_url: {"C": 900},
        }

    def fake_http(self, url: str, headers: dict[str, str] | None = None) -> object:
        if url == self.private_lang_url:
            self.assertEqual((headers or {}).get("Authorization"), "Bearer private-test-token")
        if url not in self.payloads:
            raise AssertionError(f"Unexpected API request: {url}")
        return self.payloads[url]

    def test_private_owned_language_data_is_counted_but_repo_names_stay_private(self) -> None:
        with (
            patch.dict("os.environ", {"CONTRIBUTIONS_TOKEN": "private-test-token", "PROFILE_GITHUB_TOKEN": ""}),
            patch.object(live, "http_get_json", side_effect=self.fake_http),
        ):
            result = live.fetch_github_stats("soulz3r", "public-test-token", False)
        self.assertEqual(result["language_scope"], "OWNED SOURCE REPOS")
        self.assertEqual(result["stars"], 3)
        self.assertEqual(result["prs"], 4)
        self.assertIn("C", {name for name, _ in result["langs"]})
        self.assertEqual(sum(value for _, value in result["langs"]), 100)
        self.assertNotIn("medit", repr(result))

    def test_contributions_token_without_private_repositories_reports_access_scope(self) -> None:
        def public_only_http(url: str, headers: dict[str, str] | None = None) -> object:
            if url == self.private_url:
                return self.payloads[self.public_url]
            return self.payloads[url]

        with (
            patch.dict("os.environ", {"PROFILE_GITHUB_TOKEN": "contributions-test-token"}),
            patch.object(live, "http_get_json", side_effect=public_only_http),
            patch("builtins.print") as printed,
        ):
            result = live.fetch_github_stats("soulz3r", "public-test-token", False)

        self.assertEqual(result["language_scope"], "PUBLIC SOURCE REPOS")
        self.assertIn("Lua", {name for name, _ in result["langs"]})
        diagnostic = " ".join(str(call.args[0]) for call in printed.call_args_list if call.args)
        self.assertIn("0 owned private repositories", diagnostic)
        self.assertIn("Metadata: read", diagnostic)
        self.assertIn("repo scope", diagnostic)
        self.assertNotIn("medit", diagnostic)

    def test_missing_private_token_keeps_public_scope_explicit(self) -> None:
        def public_http(url: str, headers: dict[str, str] | None = None) -> object:
            if url in (self.private_url, self.private_lang_url):
                raise AssertionError("Private endpoint called without a token.")
            return self.payloads[url]
        with (
            patch.dict("os.environ", {"PROFILE_GITHUB_TOKEN": ""}),
            patch.object(live, "http_get_json", side_effect=public_http),
        ):
            result = live.fetch_github_stats("soulz3r", "", False)
        self.assertEqual(result["language_scope"], "PUBLIC SOURCE REPOS")
        self.assertEqual(result["langs"], [("Lua", 100)])

class GeneratorValidationTests(unittest.TestCase):
    def test_public_repo_counter_and_language_scope_are_distinct(self) -> None:
        data = {
            "username": "soulz3r",
            "stars": 4,
            "repos": 5,
            "followers": 6,
            "prs": 58,
            "langs": [("Lua", 70), ("Shell", 30)],
            "language_scope": "PUBLIC SOURCE REPOS",
        }
        svg = live.render_github_stats_svg(data, "crt-terminal", "dark", 2, "", False)
        self.assertIn(">PUBLIC REPOS</text>", svg)
        self.assertIn("LANGUAGE SHARE · PUBLIC SOURCE REPOS · SOURCE BYTES", svg)

    def test_widget_parser_fails_fast_on_invalid_input(self) -> None:
        self.assertEqual(
            live.parse_widget_specs("github-stats:2,recent-activity"),
            [("github-stats", 2), ("recent-activity", 2)],
        )
        for invalid in ("github-stat:2", "github-stats:wide", "github-stats:5"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                live.parse_widget_specs(invalid)

    def test_contribution_streak_dates(self) -> None:
        live.validate_streak_date_handling()

    def test_project_cards(self) -> None:
        self.assertEqual(cards.validate_cards(), 12)

    def test_new_android_projects_are_in_the_featured_registry(self) -> None:
        projects = {project["repo"]: project for project in cards.PROJECTS}
        self.assertEqual(len(projects), 6)
        self.assertEqual(projects["nvim-android"]["asset"], "card-neovim-android")
        self.assertEqual(projects["soulkeys"]["asset"], "card-soulkeys")
        self.assertIn("MessagePack-RPC", " ".join(projects["nvim-android"]["description"]))
        self.assertIn("Readline-style", " ".join(projects["soulkeys"]["description"]))

    def test_section_header_count_tracks_the_project_registry(self) -> None:
        self.assertIn("06 FEATURED REPOS", cards.render_section_header("dark"))
        self.assertIn("06 FEATURED REPOS", cards.render_section_header("light"))

    def test_private_featured_repository_uses_metadata_fallback_on_404(self) -> None:
        private_project = {
            "repo": "dotfiles",
            "asset": "card-gitskins",
            "title": "[3] dotfiles",
            "url": "https://github.com/soulz3r/dotfiles/tree/beta",
            "description": ("Private project description.", "Only repository metadata is rendered."),
            "accent": {"dark": "#60A5FA", "light": "#1D5FD6"},
            "branch": "beta",
            "metadata_fallback": {
                "full_name": "soulz3r/dotfiles",
                "private": True,
                "archived": False,
                "language": "Shell",
                "stars": 0,
                "forks": 0,
                "branch": "beta",
                "pushed_at": "2026-12-23T15:51:28Z",
            },
        }
        with (
            patch.object(cards, "PROJECTS", (private_project,)),
            patch.object(
                cards,
                "http_get_json",
                side_effect=RuntimeError("GitHub returned HTTP 404 for private repository"),
            ),
            patch("builtins.print") as printed,
        ):
            result = cards.fetch_project_metadata("soulz3r", "test-token")
        self.assertEqual(result["dotfiles"]["language"], "Shell")
        self.assertEqual(result["dotfiles"]["stars"], 0)
        self.assertEqual(result["dotfiles"]["forks"], 0)
        self.assertEqual(result["dotfiles"]["branch"], "beta")
        diagnostic = " ".join(str(call.args[0]) for call in printed.call_args_list if call.args)
        self.assertIn("metadata fallback", diagnostic)

    def test_private_fallback_does_not_hide_non_404_errors(self) -> None:
        private_project = {
            "repo": "dotfiles",
            "asset": "card-gitskins",
            "title": "[3] dotfiles",
            "url": "https://github.com/soulz3r/dotfiles/tree/beta",
            "description": ("Private project description.", "Only repository metadata is rendered."),
            "accent": {"dark": "#60A5FA", "light": "#1D5FD6"},
            "branch": "beta",
            "metadata_fallback": {"full_name": "soulz3r/dotfiles", "private": True, "archived": False,
                "language": "Shell", "stars": 0, "forks": 0, "branch": "beta",
                "pushed_at": "2026-12-23T15:51:28Z"},
        }
        with (
            patch.object(cards, "PROJECTS", (private_project,)),
            patch.object(cards, "http_get_json", side_effect=RuntimeError("GitHub returned HTTP 403")),
            self.assertRaisesRegex(RuntimeError, "HTTP 403"),
        ):
            cards.fetch_project_metadata("soulz3r", "test-token")

    def test_optional_widgets_never_substitute_demo_values_for_missing_live_data(self) -> None:
        rss_missing = live.fetch_rss_feed("", False)
        self.assertEqual(rss_missing["source"], "RSS NOT CONFIGURED")
        self.assertNotIn("Designing Deterministic", repr(rss_missing))

        with patch.object(live, "http_get_json", side_effect=RuntimeError("offline")):
            weather = live.fetch_live_weather("Dhaka", "C", False)
            wakatime_error = live.fetch_wakatime_weekly("test-api-key", False)
        self.assertEqual(weather["label"], "UNAVAILABLE")
        self.assertEqual(weather["temp"], "—")
        self.assertEqual(wakatime_error["total"], "UNAVAILABLE")

        wakatime_missing = live.fetch_wakatime_weekly("", False)
        spotify_missing = live.fetch_spotify_recent("", "", "", False)
        self.assertEqual(wakatime_missing["total"], "NOT CONNECTED")
        self.assertEqual(spotify_missing["status"], "NOT CONNECTED")
        self.assertNotEqual(spotify_missing["track"], "Aruarian Dance")

        with patch.object(live.urllib.request, "urlopen", side_effect=OSError("offline")):
            rss_error = live.fetch_rss_feed("https://example.invalid/feed.xml", False)
            spotify_error = live.fetch_spotify_recent("id", "secret", "refresh", False)
        self.assertEqual(rss_error["items"][0][0], "FEED UNAVAILABLE")
        self.assertEqual(spotify_error["status"], "UNAVAILABLE")

    def test_recent_activity_ignores_profile_repo_events(self) -> None:
        events = [
            {
                "actor": {"login": "soulz3r"},
                "type": "PushEvent",
                "repo": {"name": "soulz3r/soulz3r"},
                "payload": {
                    "ref": "refs/heads/main",
                    "head": "abcdef0",
                    "commits": [{"message": "Generated profile refresh"}],
                },
                "created_at": "2026-12-13T09:00:00Z",
            },
            {
                "actor": {"login": "soulz3r"},
                "type": "PushEvent",
                "repo": {"name": "soulz3r/dotfiles"},
                "payload": {
                    "ref": "refs/heads/beta",
                    "head": "2234567",
                    "commits": [{"message": "Latest shell update"}],
                },
                "created_at": "2026-12-13T08:30:00Z",
            },
            {
                "actor": {"login": "soulz3r"},
                "type": "PushEvent",
                "repo": {"name": "soulz3r/dotfiles"},
                "payload": {
                    "ref": "refs/heads/beta",
                    "head": "3234567",
                    "commits": [{"message": "Older shell update"}],
                },
                "created_at": "2026-12-13T08:15:00Z",
            },
            {
                "actor": {"login": "soulz3r"},
                "type": "PushEvent",
                "repo": {"name": "soulz3r/cvim"},
                "payload": {
                    "ref": "refs/heads/main",
                    "head": "1234567",
                    "commits": [{"message": "Improve C workflow"}],
                },
                "created_at": "2026-12-13T08:00:00Z",
            },
        ]
        with patch.object(live, "http_get_json", return_value=events):
            result = live.fetch_recent_activity("soulz3r", "public-test-token", False)
        self.assertEqual(len(result["events"]), 2)
        self.assertIn("soulz3r/dotfiles", result["events"][0][1])
        self.assertIn("Latest shell update", result["events"][0][1])
        self.assertIn("soulz3r/cvim", result["events"][1][1])
        self.assertNotIn("Older shell update", repr(result))
        self.assertNotIn("soulz3r/soulz3r", repr(result))

    def test_coding_rhythm_ignores_profile_repo_events(self) -> None:
        events = [
            {
                "actor": {"login": "soulz3r"},
                "repo": {"name": "soulz3r/soulz3r"},
                "created_at": "2026-12-13T00:00:00Z",
            },
            {
                "actor": {"login": "soulz3r"},
                "repo": {"name": "soulz3r/cvim"},
                "created_at": "2026-12-13T04:00:00Z",
            },
        ]
        with patch.object(live, "http_get_json", return_value=events):
            result = live.fetch_coding_rhythm("soulz3r", 6, "public-test-token", False)
        self.assertEqual(result["sample_count"], 1)
        self.assertEqual(result["hours"][10], 1)
        self.assertEqual(result["hours"][6], 0)

    def test_recently_played_spotify_track_is_not_animated_as_current(self) -> None:
        data = {
            "track": "Test track", "artist": "Test artist", "album": "Test album",
            "status": "RECENTLY PLAYED", "progress": 100, "duration": "3:00",
        }
        svg = live.render_spotify_recent_svg(data, "crt-terminal", "dark", 2, "", True)
        self.assertNotIn("@keyframes spin_", svg)

if __name__ == "__main__":
    unittest.main()
