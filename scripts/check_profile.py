#!/usr/bin/env python3
"""Offline integrity checks for the profile README and its SVG assets."""
from __future__ import annotations
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from generate_project_cards import PROJECTS

ASSETS = ROOT / "assets"
SVG_NS = "{http://www.w3.org/2000/svg}"

def fail(message: str) -> None:
    raise SystemExit(f"[profile-check] ERROR: {message}")

def parse_svg(path: Path) -> None:
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        fail(f"invalid SVG XML in {path.relative_to(ROOT)}: {exc}")
    if root.tag != f"{SVG_NS}svg":
        fail(f"wrong SVG root in {path.relative_to(ROOT)}")
    if not root.attrib.get("viewBox"):
        fail(f"missing viewBox in {path.relative_to(ROOT)}")
    title = root.find(f"{SVG_NS}title")
    if not root.attrib.get("aria-label") and (title is None or not (title.text or "").strip()):
        fail(f"missing accessible title/aria-label in {path.relative_to(ROOT)}")

def main() -> None:
    readme_path = ROOT / "README.md"
    if not readme_path.is_file() or not ASSETS.is_dir():
        fail("README.md or assets/ is missing.")
    readme = readme_path.read_text(encoding="utf-8")
    img_tags = re.findall(r"<img\b[^>]*>", readme, flags=re.IGNORECASE | re.DOTALL)
    if not img_tags:
        fail("README has no image fallbacks.")
    for index, tag in enumerate(img_tags, start=1):
        alt = re.search(r'\balt="([^"]*)"', tag, flags=re.IGNORECASE)
        if not alt or not alt.group(1).strip():
            fail(f"README image {index} has no alt text.")

    refs = set(re.findall(r'(?:srcset|src)="(\./assets/[^"]+)"', readme))
    if not refs:
        fail("README has no local SVG references.")

    card_references = re.findall(
        r'(?:srcset|src)="(\./assets/card-[^"]+\.svg)"', readme
    )
    expected_card_references = {
        f"./assets/{project['asset']}-{theme}.svg"
        for project in PROJECTS
        for theme in ("dark", "light")
    }
    if len(card_references) != len(expected_card_references) or set(card_references) != expected_card_references:
        fail("README featured-project card references do not match the project registry.")
    for project in PROJECTS:
        if f'href="{project["url"]}"' not in readme:
            fail(f"README is missing the featured project link: {project['repo']}")

    for reference in sorted(refs):
        path = ROOT / reference.removeprefix("./")
        if not path.is_file():
            fail(f"README references missing asset: {reference}")
        parse_svg(path)
        if path.name.endswith("-dark.svg"):
            paired = path.with_name(path.name.removesuffix("-dark.svg") + "-light.svg")
            if not paired.is_file():
                fail(f"missing light variant for {reference}")
        elif path.name.endswith("-light.svg"):
            paired = path.with_name(path.name.removesuffix("-light.svg") + "-dark.svg")
            if not paired.is_file():
                fail(f"missing dark variant for {reference}")

    svg_files = sorted(ASSETS.glob("*.svg"))
    for path in svg_files:
        parse_svg(path)

    for url in (
        "https://raw.githubusercontent.com/soulz3r/soulz3r/output/github-contribution-grid-snake.svg",
        "https://raw.githubusercontent.com/soulz3r/soulz3r/output/github-contribution-grid-snake-dark.svg",
    ):
        if url not in readme:
            fail(f"missing contribution animation URL: {url}")

    expected_schedules = {
        ".github/workflows/gitskins-widgets.yml": 'cron: "1-56/5 * * * *"',
        ".github/workflows/snake.yml": 'cron: "3-58/5 * * * *"',
    }
    if "refresh every six hours" in readme.lower():
        fail("README still contains the obsolete six-hour refresh note.")
    for filename in (".github/workflows/gitskins-widgets.yml", ".github/workflows/snake.yml"):
        workflow = (ROOT / filename).read_text(encoding="utf-8")
        if expected_schedules[filename] not in workflow:
            fail(f"{filename} must use the configured five-minute refresh schedule.")
        uses = [line.strip() for line in workflow.splitlines() if re.match(r"\s*uses:", line)]
        if not uses:
            fail(f"{filename} has no actions to validate.")
        for line in uses:
            if not re.search(r"uses:\s*[^@\s]+@[0-9a-f]{40}\b", line):
                fail(f"{filename} has an action not pinned to a full SHA: {line}")
        if (
            '"assets/live-*.svg"' not in workflow
            or '"assets/card-*.svg"' not in workflow
            or '"assets/sec-work-*.svg"' not in workflow
        ):
            fail(f"{filename} must ignore generated live, card and section-header SVG commits.")
        if filename.endswith("gitskins-widgets.yml"):
            api_read_token_lines = re.findall(
                r"^\s+GITHUB_TOKEN:\s+\$\{\{ secrets\.CONTRIBUTIONS_TOKEN \}\}\s*$",
                workflow,
                flags=re.MULTILINE,
            )
            if len(api_read_token_lines) != 2:
                fail("Both GitHub API read steps must use CONTRIBUTIONS_TOKEN.")
            if "CONTRIBUTIONS_TOKEN: ${{ secrets.CONTRIBUTIONS_TOKEN }}" not in workflow:
                fail("The live widget generator must receive CONTRIBUTIONS_TOKEN directly.")
            if "PROFILE_GITHUB_TOKEN: ${{ secrets.CONTRIBUTIONS_TOKEN }}" not in workflow:
                fail("gitskins-widgets.yml must map CONTRIBUTIONS_TOKEN to PROFILE_GITHUB_TOKEN.")
            if "CONTRIBUTIONS_TOKEN: ${{ secrets.CONTRIBUTIONS_TOKEN }}" not in workflow:
                fail("gitskins-widgets.yml must pass CONTRIBUTIONS_TOKEN to contribution-calendar requests.")
            card_step = workflow.split("- name: Generate featured repository cards", 1)[1].split(
                "- name: Commit refreshed panels", 1
            )[0]
            if "CONTRIBUTIONS_TOKEN: ${{ secrets.CONTRIBUTIONS_TOKEN }}" not in card_step:
                fail("The featured-card generator must receive the private-repository read token.")
            if "git add assets/live-*.svg assets/card-*.svg assets/sec-work-*.svg" not in workflow:
                fail("The refresh workflow must stage generated section-header SVGs.")
        if filename.endswith("snake.yml") and "github_token: ${{ secrets.CONTRIBUTIONS_TOKEN }}" not in workflow:
            fail("snake.yml must pass CONTRIBUTIONS_TOKEN to the contribution-grid action.")

    print(
        f"[profile-check] Validated {len(svg_files)} SVG assets, {len(refs)} README references, "
        f"{len(img_tags)} image alt texts, and both pinned workflows."
    )

if __name__ == "__main__":
    main()
