#!/usr/bin/env python3
"""Offline integrity checks for the personal profile README and SVG assets."""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
sys.path.insert(0, str(ROOT / "scripts"))
from generate_project_cards import PROJECTS


def fail(message: str) -> None:
    raise SystemExit(f"[profile-check] ERROR: {message}")


def parse_svg(path: Path) -> None:
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        fail(f"invalid SVG XML in {path.relative_to(ROOT)}: {exc}")
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        fail(f"wrong SVG root in {path.relative_to(ROOT)}")
    if not root.attrib.get("viewBox"):
        fail(f"missing viewBox in {path.relative_to(ROOT)}")
    title = root.find("{http://www.w3.org/2000/svg}title")
    if not root.attrib.get("aria-label") and (title is None or not (title.text or "").strip()):
        fail(f"missing accessible title in {path.relative_to(ROOT)}")


def main() -> None:
    readme_path = ROOT / "README.md"
    if not readme_path.is_file() or not ASSETS.is_dir():
        fail("README.md or assets/ is missing.")
    readme = readme_path.read_text(encoding="utf-8")

    image_tags = re.findall(r"<img\b[^>]*>", readme, flags=re.IGNORECASE | re.DOTALL)
    if not image_tags:
        fail("README has no image fallbacks.")
    for index, tag in enumerate(image_tags, start=1):
        alt = re.search(r'\balt="([^"]*)"', tag, flags=re.IGNORECASE)
        if not alt or not alt.group(1).strip():
            fail(f"README image {index} has no alt text.")

    references = set(re.findall(r'(?:srcset|src)="(\./assets/[^"]+)"', readme))
    if not references:
        fail("README has no local SVG references.")

    expected_references = {
        "./assets/bento-top-r1-" + mode + ".svg" for mode in ("dark", "light")
    } | {
        "./assets/hero-" + mode + ".svg" for mode in ("dark", "light")
    } | {
        "./assets/bento-under-hero-r1-" + mode + ".svg" for mode in ("dark", "light")
    } | {
        "./assets/sec-work-" + mode + ".svg" for mode in ("dark", "light")
    } | {
        "./assets/bento-bottom-r4-" + mode + ".svg" for mode in ("dark", "light")
    } | {
        f"./assets/{project['asset']}-{mode}.svg"
        for project in PROJECTS
        for mode in ("dark", "light")
    }

    if references != expected_references:
        missing = sorted(expected_references - references)
        unexpected = sorted(references - expected_references)
        fail(f"README SVG references do not match the profile assets. Missing={missing}; unexpected={unexpected}")

    for project in PROJECTS:
        if f'href="{project["url"]}"' not in readme:
            fail(f"README is missing the project link: {project['repo']}")

    if any(phrase in readme.lower() for phrase in (
        "c programmer", "flagship", "daily driver", "github stats",
        "contribution streak", "followers", "public prs", "repo stars",
    )):
        fail("README contains an unwanted self-promotional label or metric.")

    if "live-" in readme or "github-contribution-grid-snake" in readme:
        fail("README still references removed live-stat or contribution graphics.")

    svg_files = sorted(ASSETS.glob("*.svg"))
    svg_set = set(svg_files)
    referenced_files = {ROOT / ref.removeprefix("./") for ref in references}
    missing = sorted(str(p.relative_to(ROOT)) for p in referenced_files - svg_set)
    orphaned = sorted(str(p.relative_to(ROOT)) for p in svg_set - referenced_files)
    if missing or orphaned:
        fail(f"SVG asset mismatch. Missing={missing}; unreferenced={orphaned}")

    for path in svg_files:
        parse_svg(path)

    if (ROOT / ".github/workflows/snake.yml").exists():
        fail("The unused contribution-snake workflow should be removed.")
    if (ROOT / "scripts/generate_live_widgets.py").exists():
        fail("The unused live-widget generator should be removed.")

    workflow_path = ROOT / ".github/workflows/gitskins-widgets.yml"
    if not workflow_path.is_file():
        fail("The project-card workflow is missing.")
    workflow = workflow_path.read_text(encoding="utf-8")
    if "README.md" not in workflow or "scripts/generate_project_cards.py" not in workflow:
        fail("The workflow must run when README or project-card source changes.")
    if "python scripts/generate_project_cards.py --check" not in workflow:
        fail("The workflow must validate project cards before generating them.")
    if "CONTRIBUTIONS_TOKEN" in workflow or "generate_live_widgets.py" in workflow:
        fail("The workflow still depends on private-repository tokens or live metric generation.")
    action_lines = [line.strip() for line in workflow.splitlines() if re.match(r"\s*uses:", line)]
    for line in action_lines:
        if not re.search(r"uses:\s*[^@\s]+@[0-9a-f]{40}\b", line):
            fail(f"Workflow action is not pinned to a full SHA: {line}")

    print(
        f"[profile-check] Validated {len(svg_files)} SVG files, "
        f"{len(references)} README references, {len(image_tags)} alt texts, "
        "and the profile-card workflow."
    )


if __name__ == "__main__":
    main()
