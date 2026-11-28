#!/usr/bin/env python3
"""Update the auto-generated Latest releases section in README.md."""

from __future__ import annotations

import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

GRAPHQL_URL = "https://api.github.com/graphql"
START_MARKER = "<!-- releases:start -->"
END_MARKER = "<!-- releases:end -->"
DEFAULT_OWNER = "Dankosik"
DEFAULT_LIMIT = 6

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
        isArchived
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


def fetch_latest_releases(owner: str, token: str, limit: int) -> list[dict[str, str]]:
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

    latest: list[dict[str, str]] = []
    for repo in user["repositories"]["nodes"]:
        if repo.get("isArchived") or repo["name"].lower() == owner.lower():
            continue
        for rel in repo["releases"]["nodes"]:
            if rel.get("isDraft") or rel.get("isPrerelease") or not rel.get("publishedAt"):
                continue
            latest.append(
                {
                    "name": repo["name"],
                    "tag": rel["tagName"],
                    "url": rel["url"],
                    "published_at": rel["publishedAt"],
                }
            )
            break

    latest.sort(key=lambda item: item["name"].lower())
    latest.sort(key=lambda item: item["published_at"], reverse=True)
    return latest[:limit]


def render_releases(releases: list[dict[str, str]]) -> str:
    if not releases:
        return ""
    items = []
    for rel in releases:
        name = html.escape(rel["name"])
        tag = html.escape(rel["tag"])
        url = html.escape(rel["url"], quote=True)
        items.append(f'<a href="{url}"><b>{name}</b></a>&nbsp;<code>{tag}</code>')
    joined = " · ".join(items)
    return (
        "<p>\n"
        '  <img src="assets/icons/folder-git-2.svg" width="16" height="16" align="absmiddle" alt="" /> '
        f"<b>Latest releases:</b> {joined}\n"
        "</p>"
    )


def update_readme(readme_path: Path, rendered_block: str) -> bool:
    original = readme_path.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}",
        re.DOTALL,
    )
    if not pattern.search(original):
        raise RuntimeError(f"Markers {START_MARKER!r} .. {END_MARKER!r} not found in {readme_path}")

    replacement = f"{START_MARKER}\n{rendered_block}\n{END_MARKER}" if rendered_block else f"{START_MARKER}\n{END_MARKER}"
    updated = pattern.sub(lambda _: replacement, original, count=1)
    if updated == original:
        return False

    readme_path.write_text(updated, encoding="utf-8")
    return True


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("GITHUB_TOKEN environment variable is required", file=sys.stderr)
        return 1

    owner = os.environ.get("GITHUB_OWNER", DEFAULT_OWNER).strip() or DEFAULT_OWNER
    limit = int(os.environ.get("RELEASES_LIMIT", str(DEFAULT_LIMIT)))
    readme_path = Path(os.environ.get("README_PATH", "README.md"))

    try:
        releases = fetch_latest_releases(owner, token, limit)
    except (urllib.error.URLError, RuntimeError) as exc:
        print(f"Failed to fetch releases: {exc}", file=sys.stderr)
        return 1

    changed = update_readme(readme_path, render_releases(releases))
    print(f"Updated {readme_path}: {'changed' if changed else 'no changes'} ({len(releases)} releases)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
