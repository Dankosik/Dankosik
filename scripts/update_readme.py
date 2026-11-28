#!/usr/bin/env python3
"""Generate static Dark/Light SVG project cards and update README.md."""

from __future__ import annotations

import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

GRAPHQL_URL = "https://api.github.com/graphql"
DEFAULT_OWNER = "Dankosik"
DEFAULT_RELEASES_LIMIT = 4

CARDS_START = "<!-- cards:start -->"
CARDS_END = "<!-- cards:end -->"
RELEASES_START = "<!-- releases:start -->"
RELEASES_END = "<!-- releases:end -->"

# Edit this list to change the featured 2-column SVG showcase on the profile.
FEATURED_CARDS: list[dict[str, str]] = [
    {
        "repo": "agent-ready",
        "description": "CLI tools & routing instructions for AI coding agents.",
        "tag": "macOS · Linux · WSL2",
        "icon": "terminal",
    },
    {
        "repo": "agent-fast",
        "description": "Fast SessionStart snapshots & batched MCP search/edits.",
        "tag": "MCP · Zero deps",
        "icon": "terminal",
    },
    {
        "repo": "super-review",
        "description": "Multi-lens PR review plugin for Go, TS, Rust & Java.",
        "tag": "Code Review",
        "icon": "terminal",
    },
    {
        "repo": "cargo-modernize",
        "description": "Rust 1.64–1.100 modernization catalog, skill & scanner.",
        "tag": "crates.io · CLI",
        "icon": "terminal",
    },
    {
        "repo": "agentwarden",
        "description": "Reclaims RAM from idle coding-agent helpers on macOS.",
        "tag": "macOS · RAM",
        "icon": "terminal",
    },
    {
        "repo": "targetwarden",
        "description": "Safe Cargo target/ disk reclaimer for parallel agents.",
        "tag": "macOS · Disk",
        "icon": "terminal",
    },
    {
        "repo": "higgsfield-video-harness",
        "description": "Agentic AI video & commercial production studio.",
        "tag": "AI Video · FFmpeg",
        "icon": "terminal",
    },
    {
        "repo": "brandfile",
        "description": "Interviews you & writes brand guidelines for agents.",
        "tag": "Skill · Brand",
        "icon": "book-open",
    },
    {
        "repo": "go-service-template-rest",
        "description": "AI-native Go REST API with OpenAPI, sqlc, Postgres & CI.",
        "tag": "Template",
        "icon": "blocks",
    },
    {
        "repo": "rust-service-template-rest",
        "description": "Tokio & axum REST API with OpenAPI, observability & CI.",
        "tag": "Template",
        "icon": "blocks",
    },
]

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#161b22",
        "border": "#30363d",
        "title": "#e6edf3",
        "muted": "#8b949e",
        "accent": "#6e9ed6",
        "pill_bg": "#0d1117",
        "pill_border": "#30363d",
        "pill_text": "#8b949e",
    },
    "light": {
        "bg": "#f6f8fa",
        "border": "#d0d7de",
        "title": "#1f2328",
        "muted": "#59636e",
        "accent": "#0969da",
        "pill_bg": "#ffffff",
        "pill_border": "#d0d7de",
        "pill_text": "#59636e",
    },
}

LANG_COLORS: dict[str, str] = {
    "Go": "#00ADD8",
    "Rust": "#DEA584",
    "TypeScript": "#3178C6",
    "Shell": "#89e051",
    "Python": "#3572A5",
    "JavaScript": "#f1e05a",
    "Java": "#b07219",
    "Kotlin": "#A97BFF",
}

ICON_PATHS: dict[str, str] = {
    "terminal": '<path d="M12 19h8"/><path d="m4 17 6-6-6-6"/>',
    "blocks": (
        '<path d="M10 22V7a1 1 0 0 0-1-1H4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12'
        'a2 2 0 0 0 2-2v-5a1 1 0 0 0-1-1H2"/>'
        '<rect x="14" y="2" width="8" height="8" rx="1"/>'
    ),
    "book-open": (
        '<path d="M12 5v16"/>'
        '<path d="M20.001 19A2 2 0 0022 17V5a2 2 0 00-1.999-2L16 3.002A5 5 0 0012 5'
        'a5 5 0 00-4-2H4a2 2 0 00-2 2v12a2 2 0 001.999 2H8a5 5 0 014 2 5 5 0 014-2z"/>'
    ),
}

FONT_SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
FONT_MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,monospace"

QUERY = """
query($owner: String!) {
  user(login: $owner) {
    repositories(
      first: 100
      ownerAffiliations: OWNER
      privacy: PUBLIC
      isFork: false
      orderBy: {field: PUSHED_AT, direction: DESC}
    ) {
      nodes {
        name
        url
        description
        isArchived
        stargazerCount
        primaryLanguage {
          name
          color
        }
        releases(first: 5, orderBy: {field: CREATED_AT, direction: DESC}) {
          nodes {
            tagName
            publishedAt
            url
            isDraft
            isPrerelease
          }
        }
      }
    }
  }
}
"""


def fetch_repositories(owner: str, token: str) -> list[dict[str, Any]]:
    payload = json.dumps({"query": QUERY, "variables": {"owner": owner}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{owner}-profile-updater",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = json.loads(resp.read().decode("utf-8"))

    if body.get("errors"):
        raise RuntimeError(f"GitHub GraphQL error: {body['errors']}")

    user = (body.get("data") or {}).get("user")
    if not user:
        raise RuntimeError(f"GitHub user {owner!r} not found")

    return list(user["repositories"]["nodes"])


def latest_stable_release(repo: dict[str, Any]) -> dict[str, str] | None:
    for rel in (repo.get("releases") or {}).get("nodes") or []:
        if rel.get("isDraft") or rel.get("isPrerelease") or not rel.get("publishedAt"):
            continue
        return {
            "name": repo["name"],
            "tag": rel["tagName"],
            "url": rel["url"],
            "published_at": rel["publishedAt"],
        }
    return None


def collect_latest_releases(owner: str, repos: list[dict[str, Any]], limit: int) -> list[dict[str, str]]:
    latest: list[dict[str, str]] = []
    for repo in repos:
        if repo.get("isArchived") or repo["name"].lower() == owner.lower():
            continue
        rel = latest_stable_release(repo)
        if rel:
            latest.append(rel)

    latest.sort(key=lambda item: item["name"].lower())
    latest.sort(key=lambda item: item["published_at"], reverse=True)
    return latest[:limit]


def render_card_svg(
    *,
    name: str,
    description: str,
    tag: str,
    icon: str,
    language: str,
    lang_color: str,
    stars: int,
    release_tag: str | None,
    theme_name: str,
) -> str:
    t = THEMES[theme_name]
    icon_markup = ICON_PATHS.get(icon, ICON_PATHS["terminal"])

    title_escaped = html.escape(name)
    desc_escaped = html.escape(description)
    tag_escaped = html.escape(tag)
    lang_escaped = html.escape(language)

    pill_svg = ""
    if release_tag:
        rel_escaped = html.escape(release_tag)
        pill_w = max(48, int(len(release_tag) * 7.2 + 16))
        pill_x = 422 - pill_w
        pill_cx = pill_x + pill_w / 2
        pill_svg = (
            f'  <rect x="{pill_x}" y="12" width="{pill_w}" height="21" rx="10.5" '
            f'fill="{t["pill_bg"]}" stroke="{t["pill_border"]}" stroke-width="1"/>\n'
            f'  <text x="{pill_cx:.1f}" y="26" text-anchor="middle" fill="{t["pill_text"]}" '
            f'font-size="11" font-family="{FONT_MONO}">{rel_escaped}</text>\n'
        )

    meta_parts: list[str] = []
    cursor_x = 18
    if language:
        meta_parts.append(f'  <circle cx="{cursor_x + 4}" cy="76" r="4.5" fill="{lang_color}"/>')
        meta_parts.append(
            f'  <text x="{cursor_x + 15}" y="80" fill="{t["muted"]}" font-size="12" '
            f'font-family="{FONT_SANS}">{lang_escaped}</text>'
        )
        cursor_x += int(15 + len(language) * 6.8 + 18)

    if stars > 0:
        star_label = f"★ {stars}"
        meta_parts.append(
            f'  <text x="{cursor_x}" y="80" fill="{t["muted"]}" font-size="12" '
            f'font-family="{FONT_SANS}">{html.escape(star_label)}</text>'
        )

    meta_svg = "\n".join(meta_parts) + ("\n" if meta_parts else "")

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="438" height="96" viewBox="0 0 438 96" '
        f'role="img" aria-label="{title_escaped}: {desc_escaped}">\n'
        f'  <rect x="0.5" y="0.5" width="437" height="95" rx="10" '
        f'fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1"/>\n'
        f'  <g transform="translate(16 14) scale(0.72)" fill="none" stroke="{t["accent"]}" '
        f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{icon_markup}</g>\n'
        f'  <text x="40" y="28" fill="{t["title"]}" font-size="16" font-weight="600" '
        f'font-family="{FONT_SANS}">{title_escaped}</text>\n'
        f"{pill_svg}"
        f'  <text x="18" y="53" fill="{t["muted"]}" font-size="13" '
        f'font-family="{FONT_SANS}">{desc_escaped}</text>\n'
        f"{meta_svg}"
        f'  <text x="420" y="80" text-anchor="end" fill="{t["accent"]}" font-size="11.5" '
        f'font-family="{FONT_MONO}">{tag_escaped}</text>\n'
        f"</svg>\n"
    )


def generate_cards(owner: str, repos: list[dict[str, Any]], cards_dir: Path) -> tuple[str, int]:
    cards_dir.mkdir(parents=True, exist_ok=True)
    repo_map = {repo["name"]: repo for repo in repos}
    expected_files: set[str] = set()
    written = 0

    card_links: list[str] = []
    for spec in FEATURED_CARDS:
        name = spec["repo"]
        repo = repo_map.get(name, {})
        primary_lang = repo.get("primaryLanguage") or {}
        language = primary_lang.get("name") or ""
        lang_color = primary_lang.get("color") or LANG_COLORS.get(language, "#8b949e")
        stars = int(repo.get("stargazerCount") or 0)
        rel = latest_stable_release(repo) if repo else None
        release_tag = rel["tag"] if rel else None
        repo_url = html.escape(repo.get("url") or f"https://github.com/{owner}/{name}", quote=True)

        for theme_name in ("dark", "light"):
            filename = f"{name}-{theme_name}.svg"
            expected_files.add(filename)
            svg = render_card_svg(
                name=name,
                description=spec["description"],
                tag=spec["tag"],
                icon=spec["icon"],
                language=language,
                lang_color=lang_color,
                stars=stars,
                release_tag=release_tag,
                theme_name=theme_name,
            )
            out_path = cards_dir / filename
            if not out_path.exists() or out_path.read_text(encoding="utf-8") != svg:
                out_path.write_text(svg, encoding="utf-8")
                written += 1

        alt = html.escape(f"{name} — {spec['description']}", quote=True)
        card_links.append(
            f'<a href="{repo_url}"><picture>'
            f'<source media="(prefers-color-scheme: dark)" srcset="assets/cards/{name}-dark.svg" />'
            f'<img src="assets/cards/{name}-light.svg" width="49%" alt="{alt}" />'
            f"</picture></a>"
        )

    for stale in cards_dir.glob("*.svg"):
        if stale.name not in expected_files:
            stale.unlink()
            written += 1

    rows: list[str] = []
    for idx in range(0, len(card_links), 2):
        pair = card_links[idx : idx + 2]
        rows.append("<p>\n  " + "&nbsp;&nbsp;".join(pair) + "\n</p>")
    return "\n".join(rows), written


def render_releases(releases: list[dict[str, str]]) -> str:
    if not releases:
        return ""
    items = []
    for rel in releases:
        name = html.escape(rel["name"])
        tag = html.escape(rel["tag"])
        url = html.escape(rel["url"], quote=True)
        items.append(f'<a href="{url}">{name}</a>&nbsp;<code>{tag}</code>')
    joined = " · ".join(items)
    return (
        "<p>\n"
        '  <img src="assets/icons/folder-git-2.svg" width="16" height="16" align="absmiddle" alt="" /> '
        f"<b>Latest releases:</b> {joined}\n"
        "</p>"
    )


def replace_section(content: str, start: str, end: str, rendered_block: str, readme_path: Path) -> str:
    pattern = re.compile(rf"{re.escape(start)}.*?{re.escape(end)}", re.DOTALL)
    if not pattern.search(content):
        raise RuntimeError(f"Markers {start!r} .. {end!r} not found in {readme_path}")
    replacement = f"{start}\n{rendered_block}\n{end}" if rendered_block else f"{start}\n{end}"
    return pattern.sub(lambda _: replacement, content, count=1)


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("GITHUB_TOKEN environment variable is required", file=sys.stderr)
        return 1

    owner = os.environ.get("GITHUB_OWNER", DEFAULT_OWNER).strip() or DEFAULT_OWNER
    releases_limit = int(os.environ.get("RELEASES_LIMIT", str(DEFAULT_RELEASES_LIMIT)))
    readme_path = Path(os.environ.get("README_PATH", "README.md"))
    cards_dir = Path(os.environ.get("CARDS_DIR", "assets/cards"))

    try:
        repos = fetch_repositories(owner, token)
    except (urllib.error.URLError, RuntimeError) as exc:
        print(f"Failed to fetch repositories: {exc}", file=sys.stderr)
        return 1

    cards_html, cards_written = generate_cards(owner, repos, cards_dir)
    releases = collect_latest_releases(owner, repos, releases_limit)
    releases_html = render_releases(releases)

    original = readme_path.read_text(encoding="utf-8")
    updated = replace_section(original, CARDS_START, CARDS_END, cards_html, readme_path)
    updated = replace_section(updated, RELEASES_START, RELEASES_END, releases_html, readme_path)

    readme_changed = updated != original
    if readme_changed:
        readme_path.write_text(updated, encoding="utf-8")

    print(
        f"Done: README={'changed' if readme_changed else 'no changes'}, "
        f"cards_written={cards_written}, releases={len(releases)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
