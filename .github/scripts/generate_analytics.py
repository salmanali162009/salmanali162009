#!/usr/bin/env python3
"""
Generate dark-mode SaaS SVG analytics cards for salmanali162009 from live GitHub data.
Uses only the Python standard library and works with GITHUB_TOKEN in GitHub Actions
or unauthenticated public endpoints for low-volume local runs.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "salmanali162009")
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
OUT_DIR = Path(__file__).resolve().parents[2] / "assets" / "generated"

LANG_COLORS = {
    "JavaScript": "#F1E05A",
    "TypeScript": "#3178C6",
    "HTML": "#E34C26",
    "CSS": "#563D7C",
    "Python": "#3572A5",
    "Shell": "#89E051",
    "Other": "#8B949E",
}


def http_get(url: str, accept: str = "application/vnd.github+json") -> str:
    headers = {
        "User-Agent": "salmanali162009-profile-analytics",
        "Accept": accept,
    }
    if TOKEN and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=25) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_github_user() -> dict:
    return json.loads(http_get(f"https://api.github.com/users/{USERNAME}"))


def fetch_all_repos() -> list[dict]:
    repos: list[dict] = []
    page = 1
    while page <= 5:
        batch = json.loads(
            http_get(
                f"https://api.github.com/users/{USERNAME}/repos?per_page=100&page={page}&sort=pushed"
            )
        )
        if not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return repos


def fetch_contributions() -> dict:
    page_html = http_get(
        f"https://github.com/users/{USERNAME}/contributions",
        accept="text/html",
    )
    heading_match = re.search(r"<h2[^>]*>(.*?)</h2>", page_html, re.S)
    heading_count = None
    if heading_match:
        clean_heading = re.sub(r"<[^>]+>", " ", heading_match.group(1))
        m = re.search(r"([\d,]+)\s+contribution", clean_heading)
        if m:
            heading_count = int(m.group(1).replace(",", ""))

    day_map: dict[str, dict] = {}
    for m in re.finditer(r'<td[^>]*class="ContributionCalendar-day"[^>]*>', page_html):
        tag = m.group(0)
        did = re.search(r'id="([^"]+)"', tag)
        ddate = re.search(r'data-date="([^"]+)"', tag)
        dlevel = re.search(r'data-level="(\d+)"', tag)
        if did and ddate and dlevel:
            day_map[did.group(1)] = {
                "date": ddate.group(1),
                "level": int(dlevel.group(1)),
                "count": 0,
            }

    for m in re.finditer(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]+)</tool-tip>', page_html):
        cid, text = m.group(1), m.group(2).strip()
        if cid in day_map:
            cm = re.match(r"(\d+)\s+contribution", text)
            day_map[cid]["count"] = int(cm.group(1)) if cm else 0

    days = sorted(day_map.values(), key=lambda d: d["date"])
    total_parsed = sum(d["count"] for d in days)
    total = heading_count if heading_count is not None else total_parsed

    # Streaks computed directly from chronological daily records
    longest_streak = 0
    running = 0
    for d in days:
        if d["count"] > 0:
            running += 1
            longest_streak = max(longest_streak, running)
        else:
            running = 0

    current_streak = 0
    if days:
        idx = len(days) - 1
        # Allow today with 0 commits if yesterday is active (standard GitHub streak rule)
        if days[idx]["count"] == 0 and idx > 0:
            idx -= 1
        while idx >= 0 and days[idx]["count"] > 0:
            current_streak += 1
            idx -= 1

    monthly: Counter[str] = Counter()
    weekday: Counter[int] = Counter()
    level_counts: Counter[int] = Counter()
    peak_day = {"date": "", "count": 0}
    active_days = 0

    for d in days:
        c = d["count"]
        if c > 0:
            active_days += 1
            level_counts[d["level"]] += 1
        if c > peak_day["count"]:
            peak_day = {"date": d["date"], "count": c}
        monthly[d["date"][:7]] += c
        parsed_date = dt.date.fromisoformat(d["date"])
        weekday[parsed_date.weekday()] += c

    return {
        "days": days,
        "total": total,
        "active_days": active_days,
        "total_days": len(days) or 365,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "monthly": sorted(monthly.items()),
        "weekday": weekday,
        "level_counts": level_counts,
        "peak_day": peak_day,
    }


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def render_overview_svg(user: dict, repos: list[dict], contrib: dict, updated_str: str) -> str:
    original_repos = [r for r in repos if not r.get("fork")]
    fork_repos = len(repos) - len(original_repos)
    deployed_count = sum(
        1 for r in original_repos if (r.get("homepage") or "").strip().startswith("http")
    )
    created_dt = dt.datetime.fromisoformat(user["created_at"].replace("Z", "+00:00"))
    member_since = created_dt.strftime("%b %d, %Y")
    location = re.sub(r"\s*,\s*", ", ", (user.get("location") or "Full Stack Developer").strip())

    cards = [
        {
            "accent": "#58A6FF",
            "label": "GITHUB PROFILE",
            "value": f"@{user['login']}",
            "sub": location,
        },
        {
            "accent": "#3FB950",
            "label": "PUBLIC REPOSITORIES",
            "value": str(user.get("public_repos", len(repos))),
            "sub": f"{len(original_repos)} original · {fork_repos} fork",
        },
        {
            "accent": "#BC8CFF",
            "label": "ROLLING 365D ACTIVITY",
            "value": str(contrib["total"]),
            "sub": f"{contrib['active_days']} active days",
        },
        {
            "accent": "#58A6FF",
            "label": "DEPLOYED REPOS",
            "value": str(deployed_count),
            "sub": "With homepage URLs",
        },
        {
            "accent": "#3FB950",
            "label": "COMMUNITY & JOINED",
            "value": f"{user.get('followers', 0)} Followers",
            "sub": f"Since {member_since}",
        },
    ]

    card_svgs = []
    card_w = 216
    gap = 15
    start_x = 30
    for idx, card in enumerate(cards):
        x = start_x + idx * (card_w + gap)
        val_size = 18 if len(card["value"]) >= 13 else 24
        card_svgs.append(
            f"""
    <g transform="translate({x}, 58)">
      <rect x="0" y="0" width="{card_w}" height="114" rx="10" fill="#161B22" stroke="#30363D" stroke-width="1"/>
      <rect x="0" y="0" width="{card_w}" height="3" rx="1.5" fill="{card['accent']}"/>
      <text x="16" y="28" font-family="'SFMono-Regular', Consolas, monospace" font-size="10.5" font-weight="700" letter-spacing="0.8" fill="#8B949E">{esc(card['label'])}</text>
      <text x="16" y="66" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="{val_size}" font-weight="800" fill="#F0F6FC">{esc(card['value'])}</text>
      <text x="16" y="94" font-family="'SFMono-Regular', Consolas, monospace" font-size="11.5" fill="{card['accent']}">{esc(card['sub'])}</text>
    </g>"""
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="202" viewBox="0 0 1200 202" role="img" aria-label="Developer Overview Dashboard for {esc(USERNAME)}">
  <rect x="1" y="1" width="1198" height="200" rx="14" fill="#0D1117" stroke="#30363D" stroke-width="1.2"/>
  <text x="30" y="34" font-family="'SFMono-Regular', Consolas, monospace" font-size="12" font-weight="700" letter-spacing="1" fill="#58A6FF">OVERVIEW // VERIFIED ACCOUNT TELEMETRY</text>
  <text x="1170" y="34" text-anchor="end" font-family="'SFMono-Regular', Consolas, monospace" font-size="11" fill="#8B949E">Synced {esc(updated_str)} UTC</text>
  {''.join(card_svgs)}
</svg>
"""


def render_activity_svg(contrib: dict, updated_str: str) -> str:
    monthly = contrib["monthly"][-13:]  # up to last 13 monthly buckets
    if not monthly:
        monthly = [("2026-01", 0)]

    max_m = max(v for _, v in monthly) or 1
    chart_x, chart_y, chart_w, chart_h = 68, 86, 680, 178

    points = []
    n = len(monthly)
    step_x = chart_w / max(n - 1, 1)
    peak_idx = max(range(n), key=lambda i: monthly[i][1])

    grid_lines = []
    for ratio in (0.0, 0.33, 0.67, 1.0):
        gy = chart_y + chart_h - (ratio * chart_h)
        gval = int(round(ratio * max_m))
        grid_lines.append(
            f'<line x1="{chart_x}" y1="{gy:.1f}" x2="{chart_x + chart_w}" y2="{gy:.1f}" stroke="#30363D" stroke-dasharray="3 4" stroke-width="1"/>'
            f'<text x="{chart_x - 10}" y="{gy + 4:.1f}" text-anchor="end" font-family="\'SFMono-Regular\', Consolas, monospace" font-size="10.5" fill="#8B949E">{gval}</text>'
        )

    dots = []
    x_labels = []
    for i, (ym, val) in enumerate(monthly):
        px = chart_x + i * step_x
        py = chart_y + chart_h - (val / max_m) * chart_h
        points.append((px, py, ym, val))
        m_label = dt.datetime.strptime(ym, "%Y-%m").strftime("%b")
        x_labels.append(
            f'<text x="{px:.1f}" y="{chart_y + chart_h + 22}" text-anchor="middle" font-family="\'SFMono-Regular\', Consolas, monospace" font-size="10.5" fill="#8B949E">{m_label}</text>'
        )
        r = "5.5" if i == peak_idx else "3.5"
        fill = "#3FB950" if i == peak_idx else "#58A6FF"
        dots.append(
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{r}" fill="{fill}" stroke="#0D1117" stroke-width="2"/>'
        )
        if i == peak_idx or val > 0:
            dots.append(
                f'<text x="{px:.1f}" y="{py - 10:.1f}" text-anchor="middle" font-family="\'SFMono-Regular\', Consolas, monospace" font-size="10.5" font-weight="700" fill="{fill}">{val}</text>'
            )

    poly_pts = " ".join(f"{px:.1f},{py:.1f}" for px, py, _, _ in points)
    area_pts = (
        f"{points[0][0]:.1f},{chart_y + chart_h} "
        + poly_pts
        + f" {points[-1][0]:.1f},{chart_y + chart_h}"
    )

    # Weekday breakdown (Mon=0 .. Sun=6)
    day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    wk_vals = [contrib["weekday"].get(i, 0) for i in range(7)]
    max_wk = max(wk_vals) or 1
    wk_bars = []
    for i, dname in enumerate(day_names):
        y = 92 + i * 27
        val = wk_vals[i]
        bw = max(6, int((val / max_wk) * 195))
        color = "#3FB950" if val == max_wk and val > 0 else "#58A6FF"
        wk_bars.append(
            f"""
    <text x="816" y="{y + 12}" font-family="'SFMono-Regular', Consolas, monospace" font-size="11.5" fill="#8B949E">{dname}</text>
    <rect x="858" y="{y + 2}" width="195" height="12" rx="6" fill="#0D1117" stroke="#30363D" stroke-width="0.8"/>
    <rect x="858" y="{y + 2}" width="{bw}" height="12" rx="6" fill="{color}"/>
    <text x="1066" y="{y + 12}" font-family="'SFMono-Regular', Consolas, monospace" font-size="11.5" font-weight="700" fill="#F0F6FC">{val}</text>"""
        )

    peak_ym, peak_val = monthly[peak_idx]
    peak_label = dt.datetime.strptime(peak_ym, "%Y-%m").strftime("%b %Y")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="340" viewBox="0 0 1200 340" role="img" aria-label="Contribution Activity Graph and Weekly Cadence for {esc(USERNAME)}">
  <defs>
    <linearGradient id="areaFill" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#58A6FF" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="#3FB950" stop-opacity="0.02"/>
    </linearGradient>
    <linearGradient id="lineGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#58A6FF"/>
      <stop offset="65%" stop-color="#3FB950"/>
      <stop offset="100%" stop-color="#BC8CFF"/>
    </linearGradient>
  </defs>

  <rect x="1" y="1" width="1198" height="338" rx="14" fill="#0D1117" stroke="#30363D" stroke-width="1.2"/>

  <!-- Left Panel: Monthly Contribution Curve -->
  <rect x="24" y="22" width="746" height="296" rx="12" fill="#161B22" stroke="#30363D" stroke-width="1"/>
  <text x="44" y="50" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="15.5" font-weight="700" fill="#F0F6FC">Monthly Contribution Trend</text>
  <rect x="572" y="32" width="178" height="24" rx="12" fill="#0D1117" stroke="#3FB950" stroke-opacity="0.5"/>
  <text x="661" y="48" text-anchor="middle" font-family="'SFMono-Regular', Consolas, monospace" font-size="11" font-weight="700" fill="#3FB950">Peak: {esc(peak_label)} ({peak_val})</text>

  {''.join(grid_lines)}
  <polygon points="{area_pts}" fill="url(#areaFill)"/>
  <polyline points="{poly_pts}" fill="none" stroke="url(#lineGrad)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
  {''.join(x_labels)}
  {''.join(dots)}

  <!-- Right Panel: Weekday Distribution -->
  <rect x="790" y="22" width="386" height="296" rx="12" fill="#161B22" stroke="#30363D" stroke-width="1"/>
  <text x="814" y="50" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="15.5" font-weight="700" fill="#F0F6FC">Weekly Coding Cadence</text>
  <text x="1154" y="50" text-anchor="end" font-family="'SFMono-Regular', Consolas, monospace" font-size="11" fill="#8B949E">365d</text>
  {''.join(wk_bars)}

  <line x1="814" y1="286" x2="1154" y2="286" stroke="#30363D" stroke-width="1"/>
  <text x="814" y="305" font-family="'SFMono-Regular', Consolas, monospace" font-size="11" fill="#8B949E">Total: <tspan fill="#F0F6FC" font-weight="700">{contrib['total']}</tspan> · Streak: <tspan fill="#3FB950" font-weight="700">{contrib['current_streak']}d</tspan> · Max: <tspan fill="#BC8CFF" font-weight="700">{contrib['longest_streak']}d</tspan></text>
</svg>
"""


def render_repo_analytics_svg(repos: list[dict], updated_str: str) -> str:
    original = [r for r in repos if not r.get("fork") and r.get("name") != USERNAME]
    # Sort recently pushed repositories
    recent = sorted(original, key=lambda r: r.get("pushed_at") or "", reverse=True)[:6]

    rows_svg = []
    for i, r in enumerate(recent):
        y = 76 + i * 38
        lang = r.get("language") or "Other"
        lcolor = LANG_COLORS.get(lang, LANG_COLORS["Other"])
        pushed = (r.get("pushed_at") or "")[:10]
        is_live = bool((r.get("homepage") or "").strip().startswith("http"))
        name = r["name"][:32]
        stars = r.get("stargazers_count", 0)
        forks = r.get("forks_count", 0)
        live_badge = (
            '<rect x="444" y="-12" width="48" height="19" rx="9.5" fill="#3FB950" fill-opacity="0.18" stroke="#3FB950" stroke-opacity="0.5"/>'
            '<text x="468" y="1" text-anchor="middle" font-family="\'SFMono-Regular\', Consolas, monospace" font-size="9.5" font-weight="700" fill="#3FB950">LIVE</text>'
            if is_live
            else '<rect x="444" y="-12" width="48" height="19" rx="9.5" fill="#30363D" fill-opacity="0.35"/>'
            '<text x="468" y="1" text-anchor="middle" font-family="\'SFMono-Regular\', Consolas, monospace" font-size="9.5" fill="#8B949E">REPO</text>'
        )
        rows_svg.append(
            f"""
    <g transform="translate(44, {y})">
      <rect x="0" y="-18" width="676" height="32" rx="7" fill="#0D1117" stroke="#30363D" stroke-width="0.8"/>
      <circle cx="16" cy="-2" r="4.5" fill="{lcolor}"/>
      <text x="30" y="2" font-family="'SFMono-Regular', Consolas, monospace" font-size="12.5" font-weight="700" fill="#F0F6FC">{esc(name)}</text>
      <text x="328" y="2" font-family="'SFMono-Regular', Consolas, monospace" font-size="11" fill="#8B949E">{esc(lang)}</text>
      {live_badge}
      <text x="536" y="2" font-family="'SFMono-Regular', Consolas, monospace" font-size="11" fill="#8B949E">★ {stars}  ⑂ {forks}</text>
      <text x="662" y="2" text-anchor="end" font-family="'SFMono-Regular', Consolas, monospace" font-size="11" fill="#58A6FF">{esc(pushed)}</text>
    </g>"""
        )

    # Language breakdown across original repos
    lang_counts: Counter[str] = Counter()
    for r in original:
        lang_counts[r.get("language") or "Other"] += 1
    total_orig = max(len(original), 1)
    top_langs = lang_counts.most_common(5)

    bar_x = 774
    bar_w = 378
    cur_x = bar_x
    seg_rects = []
    legend_items = []
    for idx, (lang, cnt) in enumerate(top_langs):
        w = max(8, round((cnt / total_orig) * bar_w))
        if idx == len(top_langs) - 1:
            w = max(4, bar_x + bar_w - cur_x)
        color = LANG_COLORS.get(lang, LANG_COLORS["Other"])
        seg_rects.append(
            f'<rect x="{cur_x}" y="94" width="{w}" height="14" fill="{color}"/>'
        )
        cur_x += w
        ly = 136 + idx * 27
        pct = (cnt / total_orig) * 100
        legend_items.append(
            f"""
    <circle cx="782" cy="{ly - 4}" r="5" fill="{color}"/>
    <text x="796" y="{ly}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="13" font-weight="600" fill="#F0F6FC">{esc(lang)}</text>
    <text x="1150" y="{ly}" text-anchor="end" font-family="'SFMono-Regular', Consolas, monospace" font-size="12" fill="#8B949E">{cnt} repos ({pct:.1f}%)</text>"""
        )

    total_stars = sum(r.get("stargazers_count", 0) for r in repos)
    total_forks = sum(r.get("forks_count", 0) for r in repos)
    live_apps = sum(
        1 for r in original if (r.get("homepage") or "").strip().startswith("http")
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="324" viewBox="0 0 1200 324" role="img" aria-label="Repository Analytics for {esc(USERNAME)}">
  <defs>
    <clipPath id="langBarClip">
      <rect x="774" y="94" width="378" height="14" rx="7"/>
    </clipPath>
  </defs>
  <rect x="1" y="1" width="1198" height="322" rx="14" fill="#0D1117" stroke="#30363D" stroke-width="1.2"/>

  <!-- Left Panel: Recently Active Repositories -->
  <rect x="24" y="22" width="714" height="280" rx="12" fill="#161B22" stroke="#30363D" stroke-width="1"/>
  <text x="44" y="48" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="15.5" font-weight="700" fill="#F0F6FC">Recently Active Repositories</text>
  <text x="718" y="48" text-anchor="end" font-family="'SFMono-Regular', Consolas, monospace" font-size="11" fill="#8B949E">Sorted by latest push</text>
  {''.join(rows_svg)}

  <!-- Right Panel: Portfolio Language Mix -->
  <rect x="752" y="22" width="424" height="280" rx="12" fill="#161B22" stroke="#30363D" stroke-width="1"/>
  <text x="774" y="48" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="15.5" font-weight="700" fill="#F0F6FC">Repositories by Primary Language</text>
  <text x="774" y="76" font-family="'SFMono-Regular', Consolas, monospace" font-size="11.5" fill="#8B949E">{len(original)} original code repositories</text>

  <rect x="774" y="94" width="378" height="14" rx="7" fill="#0D1117"/>
  <g clip-path="url(#langBarClip)">
    {''.join(seg_rects)}
  </g>
  {''.join(legend_items)}

  <line x1="774" y1="264" x2="1152" y2="264" stroke="#30363D" stroke-width="1"/>
  <text x="774" y="285" font-family="'SFMono-Regular', Consolas, monospace" font-size="11.5" fill="#8B949E">Stars: <tspan fill="#F0F6FC" font-weight="700">{total_stars}</tspan>  ·  Forks: <tspan fill="#F0F6FC" font-weight="700">{total_forks}</tspan>  ·  Live Apps: <tspan fill="#3FB950" font-weight="700">{live_apps}</tspan></text>
</svg>
"""


def render_coding_metrics_svg(repos: list[dict], contrib: dict, updated_str: str) -> str:
    active_ratio = (contrib["active_days"] / max(contrib["total_days"], 1)) * 100
    avg_active = contrib["total"] / max(contrib["active_days"], 1)
    peak_d = contrib["peak_day"]
    peak_str = f"{peak_d['count']} on {peak_d['date']}" if peak_d["date"] else "0"

    lvl1 = contrib["level_counts"].get(1, 0)
    lvl2 = contrib["level_counts"].get(2, 0)
    lvl3 = contrib["level_counts"].get(3, 0)
    lvl4 = contrib["level_counts"].get(4, 0)

    tiles = [
        ("ACTIVE DAY RATIO", f"{active_ratio:.1f}%", f"{contrib['active_days']} of {contrib['total_days']} days", "#3FB950"),
        ("AVG / ACTIVE DAY", f"{avg_active:.2f}", "Contributions per coding day", "#58A6FF"),
        ("PEAK SINGLE DAY", str(peak_d["count"]), peak_d["date"] or "N/A", "#BC8CFF"),
        ("INTENSITY SPREAD", f"L1:{lvl1} L2:{lvl2}", f"High days L3:{lvl3} · L4:{lvl4}", "#3FB950"),
    ]

    tile_svgs = []
    for i, (label, val, sub, color) in enumerate(tiles):
        x = 28 + i * 288
        tile_svgs.append(
            f"""
    <g transform="translate({x}, 58)">
      <rect x="0" y="0" width="272" height="110" rx="10" fill="#161B22" stroke="#30363D" stroke-width="1"/>
      <text x="18" y="28" font-family="'SFMono-Regular', Consolas, monospace" font-size="10.5" font-weight="700" letter-spacing="0.8" fill="#8B949E">{esc(label)}</text>
      <text x="18" y="64" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="23" font-weight="800" fill="#F0F6FC">{esc(val)}</text>
      <text x="18" y="92" font-family="'SFMono-Regular', Consolas, monospace" font-size="11.5" fill="{color}">{esc(sub)}</text>
    </g>"""
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="214" viewBox="0 0 1200 214" role="img" aria-label="Verified GitHub Coding Metrics for {esc(USERNAME)}">
  <rect x="1" y="1" width="1198" height="212" rx="14" fill="#0D1117" stroke="#30363D" stroke-width="1.2"/>
  <text x="28" y="34" font-family="'SFMono-Regular', Consolas, monospace" font-size="12" font-weight="700" letter-spacing="1" fill="#BC8CFF">CODING METRICS // VERIFIED CONTRIBUTION CADENCE</text>
  <text x="1172" y="34" text-anchor="end" font-family="'SFMono-Regular', Consolas, monospace" font-size="11" fill="#8B949E">Peak: {esc(peak_str)}</text>
  {''.join(tile_svgs)}
  <text x="28" y="194" font-family="'SFMono-Regular', Consolas, monospace" font-size="11" fill="#8B949E">Verified from GitHub contribution data · Updated {esc(updated_str)} UTC · Time-tracking hours omitted (no WakaTime API connected)</text>
</svg>
"""


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    updated_str = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M")

    try:
        user = fetch_github_user()
        repos = fetch_all_repos()
    except urllib.error.HTTPError as exc:
        print(f"GitHub API HTTP error {exc.code}: {exc.reason}", file=sys.stderr)
        return 1

    contrib = fetch_contributions()

    outputs = {
        "overview-dashboard.svg": render_overview_svg(user, repos, contrib, updated_str),
        "contribution-activity.svg": render_activity_svg(contrib, updated_str),
        "repo-analytics.svg": render_repo_analytics_svg(repos, updated_str),
        "coding-metrics.svg": render_coding_metrics_svg(repos, contrib, updated_str),
    }

    for filename, content in outputs.items():
        path = OUT_DIR / filename
        path.write_text(content, encoding="utf-8")
        print(f"Wrote {path} ({len(content)} bytes)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
