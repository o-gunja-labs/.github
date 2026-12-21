#!/usr/bin/env python3
"""
Auto-syncs o'gunja labs GitHub organization profile:
1. Fetches public repositories of o-gunja-labs from GitHub API.
2. Regenerates animated dark/light SVG telemetry cards (profile/assets/lab-card-*.svg).
3. Updates the project showcase grid in profile/README.md between
   <!-- PROJECTS:START --> and <!-- PROJECTS:END --> markers.

Uses Python standard library only.
"""

from __future__ import annotations

import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ORG = os.environ.get("GITHUB_ORG", "o-gunja-labs")
ROOT = Path(__file__).resolve().parent.parent
README_PATH = ROOT / "profile" / "README.md"
ASSETS_DIR = ROOT / "profile" / "assets"

# Optional curated polish for known repos (icon + concise tag);
# any new repo added to the org automatically works without editing this map.
REPO_META: dict[str, dict[str, str]] = {
    "meet-transcriber": {
        "icon": "🎙️",
        "kind": "флагман · десктоп",
    },
    "claude-sounds": {
        "icon": "🔔",
        "kind": "хуки · звук",
    },
    "claude-custom-output-style": {
        "icon": "✍️",
        "kind": "промпт · стиль",
    },
    "obsidian-kanban": {
        "icon": "🗂️",
        "kind": "плагин · заметки",
    },
    "ParsedCiscoSyslog": {
        "icon": "📡",
        "kind": "парсер · логи",
    },
}

LANG_COLORS: dict[str, str] = {
    "Python": "#3572A5",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "Shell": "#89e051",
    "Rust": "#dea584",
    "Go": "#00ADD8",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Markdown": "#f5a623",
    "Other": "#8be9fd",
}


def github_get(url: str) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "o-gunja-labs-profile-sync",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token.strip()}"

    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_repos(org: str) -> list[dict[str, Any]]:
    url = f"https://api.github.com/orgs/{org}/repos?type=public&per_page=100&sort=updated"
    repos = github_get(url)
    filtered = [
        r for r in repos
        if not r.get("private") and r.get("name") != ".github"
    ]
    # Sort: stars desc, original repos before forks, pushed_at desc
    filtered.sort(
        key=lambda r: (
            int(r.get("stargazers_count", 0)),
            0 if r.get("fork") else 1,
            r.get("pushed_at") or r.get("updated_at") or "",
        ),
        reverse=True,
    )
    return filtered


def compute_languages(repos: list[dict[str, Any]]) -> list[tuple[str, int, float]]:
    counts: dict[str, int] = {}
    for repo in repos:
        lang = repo.get("language") or "Markdown"
        counts[lang] = counts.get(lang, 0) + 1
    total = sum(counts.values()) or 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return [(lang, cnt, round(cnt * 100.0 / total, 1)) for lang, cnt in ranked]


def badge_escape(text: str) -> str:
    escaped = text.replace("-", "--").replace("_", "__")
    return urllib.parse.quote(escaped, safe="")


def render_project_cell(repo: dict[str, Any]) -> str:
    name = repo["name"]
    url = repo["html_url"]
    desc = (repo.get("description") or "Внутренний инструмент мастерской — загляните внутрь.").strip()
    lang = repo.get("language") or "Markdown"
    stars = int(repo.get("stargazers_count", 0))
    is_fork = bool(repo.get("fork"))
    topics = repo.get("topics") or []

    meta = REPO_META.get(name, {})
    icon = meta.get("icon", "🛠️")
    kind = meta.get("kind", "форк · доработка" if is_fork else "тулинг")

    lang_color = LANG_COLORS.get(lang, "#6e7681").lstrip("#")
    lang_badge = (
        f'<img alt="{html.escape(lang)}" '
        f'src="https://img.shields.io/badge/{badge_escape(lang)}-{lang_color}'
        f'?style=flat-square&labelColor=161b22" />'
    )

    badges = [lang_badge]
    if stars > 0:
        badges.append(
            f'<img alt="stars" '
            f'src="https://img.shields.io/badge/%E2%98%85%20{stars}-f5a623'
            f'?style=flat-square&labelColor=161b22" />'
        )
    if is_fork:
        badges.append(
            '<img alt="fork" '
            'src="https://img.shields.io/badge/fork-444c56?style=flat-square&labelColor=161b22" />'
        )

    topic_line = ""
    if topics:
        shown = " ".join(f"<code>#{html.escape(t)}</code>" for t in topics[:4])
        topic_line = f"<br/><sub>{shown}</sub>"

    return (
        f'<td width="50%" valign="top">\n'
        f'  <strong>{icon} <a href="{html.escape(url)}">{html.escape(name)}</a></strong>'
        f' <sub>· {html.escape(kind)}</sub><br/>\n'
        f'  <sub>{html.escape(desc)}</sub><br/><br/>\n'
        f'  {" ".join(badges)}{topic_line}\n'
        f'</td>'
    )


def render_projects_grid(repos: list[dict[str, Any]]) -> str:
    if not repos:
        return "_Пока здесь пусто — скоро выложим новые инструменты._"

    rows: list[str] = []
    for i in range(0, len(repos), 2):
        left = render_project_cell(repos[i])
        if i + 1 < len(repos):
            right = render_project_cell(repos[i + 1])
        else:
            right = (
                '<td width="50%" valign="top">\n'
                '  <strong>✨ Следующий эксперимент</strong> <sub>· в работе</sub><br/>\n'
                '  <sub>Когда в повседневных задачах появляется новая рутина, '
                'здесь вырастает очередная утилита. Этот блок обновляется сам через GitHub Actions.</sub><br/><br/>\n'
                '  <img alt="status" src="https://img.shields.io/badge/status-brewing-50fa7b?style=flat-square&labelColor=161b22" />\n'
                '</td>'
            )
        rows.append(f"<tr>\n{left}\n{right}\n</tr>")

    return "<table>\n" + "\n".join(rows) + "\n</table>"


def render_telemetry_svg(repos: list[dict[str, Any]], theme: str) -> str:
    is_dark = theme == "dark"
    bg_start = "#11161f" if is_dark else "#fdfbf7"
    bg_end = "#181e2c" if is_dark else "#f5efe3"
    card_bg = "#0d1117" if is_dark else "#ffffff"
    border = "#2b3344" if is_dark else "#dfd6c5"
    inner_border = "#212838" if is_dark else "#e7dfd0"
    title_col = "#e6edf3" if is_dark else "#2b251e"
    muted_col = "#8b949e" if is_dark else "#6e6558"
    accent_amber = "#f5a623" if is_dark else "#c2610c"
    accent_mint = "#50fa7b" if is_dark else "#15803d"
    accent_cyan = "#8be9fd" if is_dark else "#0369a1"
    accent_pink = "#ff79c6" if is_dark else "#be185d"
    bar_track = "#21262d" if is_dark else "#e9e2d3"
    term_bg = "#0a0e14" if is_dark else "#f1eadc"

    repo_count = len(repos)
    total_stars = sum(int(r.get("stargazers_count", 0)) for r in repos)
    langs = compute_languages(repos)
    lang_count = len(langs)
    today = datetime.now(timezone.utc).strftime("%d.%m.%Y")

    latest_repo = max(
        repos,
        key=lambda r: r.get("pushed_at") or r.get("updated_at") or "",
    )["name"] if repos else "workshop"

    # Build stacked language bar (width = 368px)
    bar_x = 442.0
    bar_w = 368.0
    segments: list[str] = []
    cur_x = bar_x
    for idx, (lang, _cnt, pct) in enumerate(langs):
        seg_w = round(bar_w * pct / 100.0, 2)
        if idx == len(langs) - 1:
            seg_w = max(0.0, round(bar_x + bar_w - cur_x, 2))
        col = LANG_COLORS.get(lang, LANG_COLORS["Other"])
        segments.append(
            f'<rect x="{cur_x:.2f}" y="58" width="{seg_w:.2f}" height="10" fill="{col}"/>'
        )
        cur_x += seg_w

    # Build language legend (up to 4 items in 2x2 grid)
    legend_items: list[str] = []
    for idx, (lang, cnt, pct) in enumerate(langs[:4]):
        lx = 442 + (idx % 2) * 188
        ly = 88 + (idx // 2) * 20
        col = LANG_COLORS.get(lang, LANG_COLORS["Other"])
        label = f"{html.escape(lang)} · {int(round(pct))}% ({cnt})"
        legend_items.append(
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="4" fill="{col}"/>'
            f'<text x="{lx + 15}" y="{ly}" class="mono" font-size="11" fill="{muted_col}">{label}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 198" width="100%" role="img" aria-label="o'gunja labs workshop telemetry">
  <defs>
    <linearGradient id="card-bg-{theme}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{bg_start}"/>
      <stop offset="100%" stop-color="{bg_end}"/>
    </linearGradient>
    <clipPath id="bar-clip-{theme}">
      <rect x="442" y="58" width="368" height="10" rx="5"/>
    </clipPath>
    <style>
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; }}
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
      .blink {{ animation: blink 1.15s steps(1, end) infinite; }}
      .beat {{ animation: beat 2.6s ease-in-out infinite; }}
      @keyframes blink {{ 0%, 49% {{ opacity: 1; }} 50%, 100% {{ opacity: 0; }} }}
      @keyframes beat {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.35; }} }}
    </style>
  </defs>

  <!-- Outer container -->
  <rect x="2" y="2" width="836" height="194" rx="14" fill="url(#card-bg-{theme})" stroke="{border}" stroke-width="1.5"/>

  <!-- Left section header -->
  <circle cx="28" cy="28" r="4" fill="{accent_mint}" class="beat"/>
  <text x="40" y="32" class="mono" font-size="12" font-weight="700" fill="{title_col}" letter-spacing="0.8">ПУЛЬС МАСТЕРСКОЙ</text>
  <text x="396" y="32" text-anchor="end" class="mono" font-size="10.5" fill="{muted_col}">auto-sync · {today}</text>

  <!-- 2x2 metric tiles on left -->
  <!-- Tile 1: Projects -->
  <rect x="24" y="48" width="180" height="60" rx="10" fill="{card_bg}" stroke="{inner_border}" stroke-width="1.2"/>
  <text x="40" y="70" class="mono" font-size="10.5" fill="{muted_col}">ИНСТРУМЕНТЫ</text>
  <text x="40" y="96" class="mono" font-size="22" font-weight="700" fill="{accent_amber}">{repo_count}</text>
  <text x="72" y="95" class="sans" font-size="11.5" fill="{muted_col}">публичных реп</text>

  <!-- Tile 2: Stars -->
  <rect x="216" y="48" width="180" height="60" rx="10" fill="{card_bg}" stroke="{inner_border}" stroke-width="1.2"/>
  <text x="232" y="70" class="mono" font-size="10.5" fill="{muted_col}">ЗВЁЗДЫ</text>
  <text x="232" y="96" class="mono" font-size="22" font-weight="700" fill="{accent_mint}">{total_stars}</text>
  <text x="264" y="95" class="sans" font-size="11.5" fill="{muted_col}">по всем репам</text>

  <!-- Tile 3: Languages -->
  <rect x="24" y="118" width="180" height="60" rx="10" fill="{card_bg}" stroke="{inner_border}" stroke-width="1.2"/>
  <text x="40" y="140" class="mono" font-size="10.5" fill="{muted_col}">ЯЗЫКИ</text>
  <text x="40" y="166" class="mono" font-size="22" font-weight="700" fill="{accent_cyan}">{lang_count}</text>
  <text x="72" y="165" class="sans" font-size="11.5" fill="{muted_col}">в активном деле</text>

  <!-- Tile 4: Agents -->
  <rect x="216" y="118" width="180" height="60" rx="10" fill="{card_bg}" stroke="{inner_border}" stroke-width="1.2"/>
  <text x="232" y="137" class="mono" font-size="10.5" fill="{muted_col}">КОПИЛОТЫ</text>
  <text x="232" y="156" class="mono" font-size="14.5" font-weight="700" fill="{accent_pink}">Claude · AGY</text>
  <text x="232" y="170" class="mono" font-size="9.5" fill="{muted_col}">+ Codex &amp; кофейник</text>

  <!-- Vertical divider -->
  <line x1="418" y1="22" x2="418" y2="176" stroke="{inner_border}" stroke-width="1.2" stroke-dasharray="3 4"/>

  <!-- Right section header -->
  <text x="442" y="32" class="mono" font-size="12" font-weight="700" fill="{title_col}" letter-spacing="0.8">СТЕК ПО РЕПОЗИТОРИЯМ</text>
  <text x="810" y="32" text-anchor="end" class="mono" font-size="10.5" fill="{muted_col}">o'gunja labs</text>

  <!-- Language bar -->
  <rect x="442" y="58" width="368" height="10" rx="5" fill="{bar_track}"/>
  <g clip-path="url(#bar-clip-{theme})">
    {"".join(segments)}
  </g>

  <!-- Legend -->
  {"".join(legend_items)}

  <!-- Mini live terminal feed -->
  <rect x="442" y="122" width="368" height="56" rx="10" fill="{term_bg}" stroke="{inner_border}" stroke-width="1.2"/>
  <text x="456" y="143" class="mono" font-size="11" fill="{accent_mint}">$</text>
  <text x="468" y="143" class="mono" font-size="11" fill="{muted_col}">last_active:</text>
  <text x="550" y="143" class="mono" font-size="11" font-weight="700" fill="{accent_amber}">{html.escape(latest_repo)}</text>
  <text x="456" y="164" class="mono" font-size="11" fill="{accent_cyan}">&gt;</text>
  <text x="468" y="164" class="mono" font-size="11" fill="{title_col}">mode: cozy shipping, zero overengineering</text>
  <rect x="728" y="154" width="7" height="12" rx="1" fill="{accent_amber}" class="blink"/>
</svg>
'''


def update_readme_projects(readme_path: Path, grid_html: str) -> None:
    content = readme_path.read_text(encoding="utf-8")
    pattern = re.compile(
        r"(<!-- PROJECTS:START -->).*?(<!-- PROJECTS:END -->)",
        flags=re.DOTALL,
    )
    replacement = f"\\1\n{grid_html}\n\\2"
    new_content, count = pattern.subn(replacement, content, count=1)
    if count != 1:
        raise RuntimeError(
            "Could not find <!-- PROJECTS:START --> ... <!-- PROJECTS:END --> markers in profile/README.md"
        )
    readme_path.write_text(new_content, encoding="utf-8")


def main() -> int:
    try:
        repos = fetch_repos(ORG)
    except urllib.error.URLError as exc:
        print(f"Error fetching repos for {ORG}: {exc}", file=sys.stderr)
        return 1

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for theme in ("dark", "light"):
        svg = render_telemetry_svg(repos, theme)
        (ASSETS_DIR / f"lab-card-{theme}.svg").write_text(svg, encoding="utf-8")

    if README_PATH.exists():
        grid_html = render_projects_grid(repos)
        update_readme_projects(README_PATH, grid_html)

    print(f"Synced {len(repos)} repos for {ORG}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
