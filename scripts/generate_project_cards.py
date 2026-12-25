#!/usr/bin/env python3
"""Generate the profile's featured-repository cards from live GitHub metadata."""

from __future__ import annotations

import argparse
import html
import json
import os
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


PROJECTS = (
    {
        "repo": "cvim",
        "asset": "card-cloudlink",
        "title": "[1] cvim",
        "url": "https://github.com/soulz3r/cvim",
        "description": (
            "C-focused Neovim setup for Windows, WSL and Linux.",
            "C23 tooling, clangd, LLDB and project workflows.",
        ),
        "accent": {"dark": "#34D399", "light": "#0E7C5B"},
    },
    {
        "repo": "yap.nvim",
        "asset": "card-openpet",
        "title": "[2] yap.nvim",
        "url": "https://github.com/soulz3r/yap.nvim",
        "description": (
            "Build, run, test and clean C/C++ projects in Neovim.",
            "CMake, Meson, Make, Ninja and test-suite support.",
        ),
        "accent": {"dark": "#38BDF8", "light": "#0274A6"},
    },
    {
        "repo": "dotfiles",
        "asset": "card-gitskins",
        "title": "[3] dotfiles",
        "url": "https://github.com/soulz3r/dotfiles/tree/beta",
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
        "description": (
            "Platform-aware shell and terminal configuration.",
            "Arch, FreeBSD and Termux, with a modular installer.",
        ),
        "accent": {"dark": "#60A5FA", "light": "#1D5FD6"},
    },
    {
        "repo": "minmax.nvim",
        "asset": "card-virtual",
        "title": "[4] minmax.nvim",
        "url": "https://github.com/soulz3r/minmax.nvim",
        "description": (
            "Four Neovim palettes with matching terminal ports.",
            "Phosphor, mono, amber and oxide variants.",
        ),
        "accent": {"dark": "#FBBF24", "light": "#B45309"},
    },
    {
        "repo": "nvim-android",
        "asset": "card-neovim-android",
        "title": "[5] nvim-android",
        "url": "https://github.com/soulz3r/nvim-android",
        "description": (
            "Native Android host for embedded Neovim 0.13.",
            "MessagePack-RPC UI, Android IME and file access.",
        ),
        "accent": {"dark": "#A78BFA", "light": "#6D28D9"},
    },
    {
        "repo": "soulkeys",
        "asset": "card-soulkeys",
        "title": "[6] SoulKeys",
        "url": "https://github.com/soulz3r/soulkeys",
        "description": (
            "Compact Android keyboard for terminal and power users.",
            "Six-row layout, Fn layer and Readline-style editing.",
        ),
        "accent": {"dark": "#FBBF24", "light": "#B45309"},
    },
)

THEMES = {
    "dark": {
        "background": "#0E151A",
        "header": "#11181E",
        "border": "#22313D",
        "divider": "#19242D",
        "ink": "#E6F1F5",
        "body": "#A8BDC9",
        "muted": "#647B8A",
        "dot": "#34D399",
    },
    "light": {
        "background": "#FCFBF7",
        "header": "#EAE5D8",
        "border": "#C5BFAF",
        "divider": "#DDD8CA",
        "ink": "#182026",
        "body": "#44515C",
        "muted": "#6E7B85",
        "dot": "#0E7C5B",
    },
}

FONT = '"JetBrains Mono", "SFMono-Regular", Consolas, "Liberation Mono", Menlo, monospace'


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def http_get_json(url: str, token: str = "") -> object:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "soulz3r-profile-project-cards/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = Request(url, headers=headers)
    try:
        with urlopen(req, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"GitHub returned HTTP {exc.code} for {url}: {detail}") from exc
    except (URLError, TimeoutError) as exc:
        raise RuntimeError(f"Could not fetch {url}: {exc}") from exc


def pushed_age(value: str) -> str:
    try:
        pushed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"Invalid pushed_at timestamp: {value!r}") from exc
    seconds = max(0, int((datetime.now(timezone.utc) - pushed).total_seconds()))
    if seconds < 3600:
        return f"{max(1, seconds // 60)}m"
    if seconds < 86400:
        return f"{max(1, seconds // 3600)}h"
    return f"{max(1, seconds // 86400)}d"


def fetch_project_metadata(username: str, token: str) -> dict[str, dict[str, object]]:
    result: dict[str, dict[str, object]] = {}
    for project in PROJECTS:
        repo_name = f"{username}/{project['repo']}"
        url = f"https://api.github.com/repos/{quote(username)}/{quote(str(project['repo']))}"
        try:
            data = http_get_json(url, token)
        except RuntimeError as exc:
            fallback = project.get("metadata_fallback")
            if not isinstance(fallback, dict) or not str(exc).startswith("GitHub returned HTTP 404"):
                raise
            data = {
                **fallback,
                "stargazers_count": fallback.get("stars", 0),
                "forks_count": fallback.get("forks", 0),
            }
            print(
                f"[project-cards] INFO: {repo_name} is not readable by the workflow token; "
                "using its explicit metadata fallback.",
                file=sys.stderr,
            )
        if not isinstance(data, dict):
            raise RuntimeError(f"Unexpected repository response for {repo_name}.")
        if data.get("archived"):
            raise RuntimeError(f"Featured repository is archived: {repo_name}")
        if data.get("private"):
            print(
                f"[project-cards] INFO: {repo_name} is intentionally featured while private; "
                "only repository metadata is rendered.",
                file=sys.stderr,
            )
        pushed_at = str(data.get("pushed_at") or "")
        if not pushed_at:
            raise RuntimeError(f"GitHub did not return pushed_at for {repo_name}.")
        full_name = str(data.get("full_name") or repo_name)
        if full_name.casefold() != repo_name.casefold():
            raise RuntimeError(
                f"GitHub returned {full_name!r} while fetching {repo_name}."
            )
        result[str(project["repo"])] = {
            "language": str(data.get("language") or "Other"),
            "stars": int(data.get("stargazers_count") or 0),
            "forks": int(data.get("forks_count") or 0),
            "branch": str(project.get("branch") or data.get("default_branch") or "main"),
            "pushed": pushed_age(pushed_at),
            "full_name": str(data.get("full_name") or repo_name),
        }
    return result


def render_card(project: dict[str, object], metadata: dict[str, object], mode: str) -> str:
    theme = THEMES[mode]
    accent = project["accent"][mode]
    language = esc(metadata["language"])
    title = esc(project["title"])
    description = project["description"]

    url = esc(project["url"])
    footer = esc(
        f"STARS {metadata['stars']}  ·  FORKS {metadata['forks']}  ·  "
        f"{metadata['branch']}  ·  PUSHED {metadata['pushed']} AGO"
    )
    star_word = "star" if int(metadata["stars"]) == 1 else "stars"
    fork_word = "fork" if int(metadata["forks"]) == 1 else "forks"
    aria = esc(
        f"{project['repo']}: {metadata['language']}, {metadata['stars']} {star_word}, "
        f"{metadata['forks']} {fork_word}, pushed {metadata['pushed']} ago. "
        + " ".join(str(line) for line in description)
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="417" height="194" viewBox="0 0 417 194" role="img" aria-label="{aria}">
  <title>{title} · live repository metadata</title>
  <rect x="0.5" y="0.5" width="416" height="193" fill="{theme['background']}" stroke="{theme['border']}" stroke-width="1"/>
  <rect x="1" y="1" width="415" height="26" fill="{theme['header']}"/>
  <line x1="1" y1="27.5" x2="416" y2="27.5" stroke="{theme['border']}" stroke-width="1"/>
  <circle cx="14" cy="14" r="3" fill="{accent}"/>
  <text x="24" y="17.5" font-family='{FONT}' font-size="10.5" font-weight="700" fill="{theme['ink']}">{title}</text>
  <text x="403" y="17.5" text-anchor="end" font-family='{FONT}' font-size="9.5" fill="{theme['muted']}">{language}</text>
  <text x="16" y="54" font-family='{FONT}' font-size="10.5" fill="{accent}">&gt; {url}</text>
  <text x="16" y="82" font-family='{FONT}' font-size="11.5" fill="{theme['body']}">{esc(description[0])}</text>
  <text x="16" y="102" font-family='{FONT}' font-size="11.5" fill="{theme['body']}">{esc(description[1])}</text>
  <line x1="14" y1="146" x2="403" y2="146" stroke="{theme['divider']}" stroke-width="1"/>
  <text x="16" y="170" font-family='{FONT}' font-size="9.5" fill="{theme['muted']}">{footer}</text>
</svg>"""


def render_section_header(mode: str) -> str:
    if mode not in THEMES:
        raise ValueError(f"Unknown theme: {mode}")
    theme = THEMES[mode]
    count = len(PROJECTS)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="846" height="36" viewBox="0 0 846 36" role="img" aria-label="SELECTED REPOSITORIES">
  <rect x="0.5" y="0.5" width="845" height="35" fill="{theme['header']}" stroke="{theme['border']}" stroke-width="1"/>
  <text x="14" y="22" font-family='{FONT}' font-size="11.5" font-weight="700" fill="{theme['dot']}">[01]</text>
  <text x="74" y="22" font-family='{FONT}' font-size="11.5" font-weight="700" fill="{theme['ink']}">SELECTED REPOSITORIES</text>
  <text x="832" y="22" text-anchor="end" font-family='{FONT}' font-size="10" fill="{theme['muted']}">{count:02d} FEATURED REPOS</text>
</svg>"""


def validate_cards() -> int:
    repos = [str(project["repo"]) for project in PROJECTS]
    assets = [str(project["asset"]) for project in PROJECTS]
    urls = [str(project["url"]) for project in PROJECTS]
    if len(set(repos)) != len(repos) or len(set(assets)) != len(assets) or len(set(urls)) != len(urls):
        raise RuntimeError("Featured repository names, asset names and URLs must be unique.")

    count = 0
    for project in PROJECTS:
        if len(project["description"]) != 2:
            raise RuntimeError(f"{project['repo']} must have exactly two description lines.")
        if any(len(str(line)) > 56 for line in project["description"]):
            raise RuntimeError(f"Description line is too long for the card: {project['repo']}")
        fixture = {
            "language": "Lua",
            "stars": 3,
            "forks": 1,
            "branch": str(project.get("branch") or "main"),
            "pushed": "2d",
            "full_name": f"soulz3r/{project['repo']}",
        }
        for mode in ("light", "dark"):
            svg = render_card(project, fixture, mode)
            root = ET.fromstring(svg)
            if root.attrib.get("viewBox") != "0 0 417 194":
                raise RuntimeError(f"Unexpected SVG canvas for {project['repo']} ({mode}).")
            if str(project["url"]) not in svg:
                raise RuntimeError(f"Repository URL missing from {project['repo']} ({mode}).")
            if not root.attrib.get("aria-label") or root.find("{http://www.w3.org/2000/svg}title") is None:
                raise RuntimeError(f"Missing accessible title for {project['repo']} ({mode}).")
            count += 1

    for mode in ("light", "dark"):
        header = render_section_header(mode)
        root = ET.fromstring(header)
        if root.attrib.get("viewBox") != "0 0 846 36":
            raise RuntimeError(f"Unexpected section-header canvas ({mode}).")
        if f"{len(PROJECTS):02d} FEATURED REPOS" not in header:
            raise RuntimeError(f"Section-header count is incorrect ({mode}).")
    return count

def resolve_github_api_token(fallback_token: str = "") -> str:
    """Prefer the profile's personal token for GitHub metadata reads."""
    return os.environ.get("CONTRIBUTIONS_TOKEN", "").strip() or fallback_token


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate live GitHub metadata cards for featured projects.")
    parser.add_argument("--username", default=os.environ.get("GITHUB_REPOSITORY_OWNER", ""))
    parser.add_argument("--out-dir", default="assets")
    parser.add_argument("--check", action="store_true", help="Validate both themes without network access.")
    args = parser.parse_args()

    if args.check:
        print(f"[project-cards] Validated {validate_cards()} SVG project cards and both section headers.")
        return
    if not args.username:
        raise SystemExit("A GitHub username is required to generate live project cards.")

    metadata = fetch_project_metadata(
        args.username,
        resolve_github_api_token(os.environ.get("GITHUB_TOKEN", "")),
    )
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    written = 0
    for project in PROJECTS:
        project_data = metadata[str(project["repo"])]
        for mode in ("light", "dark"):
            svg = render_card(project, project_data, mode)
            ET.fromstring(svg)
            (out_dir / f"{project['asset']}-{mode}.svg").write_text(svg, encoding="utf-8")
            written += 1

    for mode in ("light", "dark"):
        svg = render_section_header(mode)
        ET.fromstring(svg)
        (out_dir / f"sec-work-{mode}.svg").write_text(svg, encoding="utf-8")
        written += 1

    print(
        f"[project-cards] Generated and XML-validated {written - 2} project cards "
        "and 2 section headers."
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[project-cards] ERROR: {exc}", file=sys.stderr)
        raise
