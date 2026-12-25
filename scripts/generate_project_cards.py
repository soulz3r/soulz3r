#!/usr/bin/env python3
"""Generate simple, factual project cards for the profile README."""

from __future__ import annotations

import argparse
import html
import xml.etree.ElementTree as ET
from pathlib import Path


PROJECTS = (
    {
        "repo": "cvim",
        "asset": "card-cvim",
        "title": "cvim",
        "url": "https://github.com/soulz3r/cvim",
        "description": (
            "Neovim configuration for Windows, WSL and Linux.",
            "Includes C tooling and project settings.",
        ),
    },
    {
        "repo": "yap",
        "asset": "card-yap",
        "title": "yap",
        "url": "https://github.com/soulz3r/yap",
        "description": (
            "A C utility for creating starter project layouts.",
            "Some commands are still placeholders.",
        ),
    },
    {
        "repo": "yap.nvim",
        "asset": "card-yap-nvim",
        "title": "yap.nvim",
        "url": "https://github.com/soulz3r/yap.nvim",
        "description": (
            "Neovim plugin for C and C++ project workflows.",
            "Build, run, test and clean projects.",
        ),
    },
    {
        "repo": "minmax.nvim",
        "asset": "card-minmax",
        "title": "minmax.nvim",
        "url": "https://github.com/soulz3r/minmax.nvim",
        "description": (
            "Terminal-inspired colour palettes for Neovim.",
            "Phosphor, mono, amber and oxide variants.",
        ),
    },
    {
        "repo": "nvim-android",
        "asset": "card-nvim-android",
        "title": "nvim-android",
        "url": "https://github.com/soulz3r/nvim-android",
        "description": (
            "Android host for embedded Neovim 0.13.",
            "Uses MessagePack-RPC to draw the editor.",
        ),
    },
    {
        "repo": "soulkeys",
        "asset": "card-soulkeys",
        "title": "soulkeys",
        "url": "https://github.com/soulz3r/soulkeys",
        "description": (
            "Android keyboard with a six-row layout.",
            "Includes an Fn layer and editing shortcuts.",
        ),
    },
)

THEMES = {
    "dark": {
        "background": "#101713",
        "panel": "#161F19",
        "border": "#2B3B2F",
        "ink": "#DCE7D8",
        "body": "#B3C2AE",
        "muted": "#849481",
        "accent": "#B8E49B",
        "divider": "#27352A",
    },
    "light": {
        "background": "#F7F8F1",
        "panel": "#EAEFE4",
        "border": "#C9D3C1",
        "ink": "#263126",
        "body": "#4F5D4C",
        "muted": "#74816F",
        "accent": "#527B45",
        "divider": "#D8E0D2",
    },
}

FONT = '"Maple Mono", "SFMono-Regular", Consolas, "Liberation Mono", Menlo, monospace'


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def render_card(project: dict[str, object], mode: str) -> str:
    if mode not in THEMES:
        raise ValueError(f"Unknown theme: {mode}")
    theme = THEMES[mode]
    title = esc(project["title"])
    first, second = (esc(line) for line in project["description"])
    aria = esc(f"{project['repo']}. {project['description'][0]} {project['description'][1]}")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="417" height="144" viewBox="0 0 417 144" role="img" aria-label="{aria}">
  <title>{title}</title>
  <rect x="0.5" y="0.5" width="416" height="143" fill="{theme['background']}" stroke="{theme['border']}" stroke-width="1"/>
  <rect x="1" y="1" width="415" height="29" fill="{theme['panel']}"/>
  <line x1="1" y1="30.5" x2="416" y2="30.5" stroke="{theme['border']}" stroke-width="1"/>
  <circle cx="15" cy="15" r="3" fill="{theme['accent']}"/>
  <text x="27" y="19" font-family='{FONT}' font-size="11.5" font-weight="600" fill="{theme['ink']}">{title}</text>
  <text x="16" y="69" font-family='{FONT}' font-size="11" fill="{theme['body']}">{first}</text>
  <text x="16" y="91" font-family='{FONT}' font-size="11" fill="{theme['body']}">{second}</text>
  <line x1="14" y1="119" x2="403" y2="119" stroke="{theme['divider']}" stroke-width="1"/>
</svg>"""


def render_section_header(mode: str) -> str:
    if mode not in THEMES:
        raise ValueError(f"Unknown theme: {mode}")
    theme = THEMES[mode]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="846" height="36" viewBox="0 0 846 36" role="img" aria-label="PROJECTS AND EXPERIMENTS">
  <rect x="0.5" y="0.5" width="845" height="35" fill="{theme['panel']}" stroke="{theme['border']}" stroke-width="1"/>
  <text x="14" y="22" font-family='{FONT}' font-size="11.5" font-weight="600" fill="{theme['accent']}">[~/projects]</text>
  <text x="125" y="22" font-family='{FONT}' font-size="11.5" font-weight="600" fill="{theme['ink']}">PROJECTS &amp; EXPERIMENTS</text>
</svg>"""


def validate_cards() -> int:
    repos = [str(project["repo"]) for project in PROJECTS]
    assets = [str(project["asset"]) for project in PROJECTS]
    urls = [str(project["url"]) for project in PROJECTS]
    if len(set(repos)) != len(repos) or len(set(assets)) != len(assets) or len(set(urls)) != len(urls):
        raise RuntimeError("Project names, asset names and URLs must be unique.")
    if "dotfiles" in repos:
        raise RuntimeError("The public profile cards must not link to private repositories.")

    count = 0
    for project in PROJECTS:
        if len(project["description"]) != 2:
            raise RuntimeError(f"{project['repo']} must have exactly two description lines.")
        if any(len(str(line)) > 56 for line in project["description"]):
            raise RuntimeError(f"Description line is too long for {project['repo']}.")
        for mode in ("light", "dark"):
            svg = render_card(project, mode)
            root = ET.fromstring(svg)
            if root.attrib.get("viewBox") != "0 0 417 144":
                raise RuntimeError(f"Unexpected card canvas for {project['repo']} ({mode}).")
            if not root.attrib.get("aria-label") or root.find("{http://www.w3.org/2000/svg}title") is None:
                raise RuntimeError(f"Missing accessible title for {project['repo']} ({mode}).")
            lowered = svg.lower()
            if any(word in lowered for word in ("stars", "forks", "followers", "streak", "rank", "flagship")):
                raise RuntimeError(f"Promotional metric or ranking text found in {project['repo']} ({mode}).")
            count += 1

    for mode in ("light", "dark"):
        root = ET.fromstring(render_section_header(mode))
        if root.attrib.get("viewBox") != "0 0 846 36":
            raise RuntimeError(f"Unexpected section-header canvas ({mode}).")
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate neutral project cards for the profile README.")
    parser.add_argument("--out-dir", default="assets")
    parser.add_argument("--check", action="store_true", help="Validate generated SVGs without writing files.")
    args = parser.parse_args()

    count = validate_cards()
    if args.check:
        print(f"[project-cards] Validated {count} project cards and both section headers.")
        return

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for project in PROJECTS:
        for mode in ("light", "dark"):
            path = out_dir / f"{project['asset']}-{mode}.svg"
            path.write_text(render_card(project, mode), encoding="utf-8")

    for mode in ("light", "dark"):
        path = out_dir / f"sec-work-{mode}.svg"
        path.write_text(render_section_header(mode), encoding="utf-8")

    print(f"[project-cards] Wrote {count} project cards and 2 section headers to {out_dir}.")


if __name__ == "__main__":
    main()
