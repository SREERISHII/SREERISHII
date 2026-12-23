"""Generate animated dark/light CodeChef live tracker SVGs from real profile data.

Zero third-party Python dependencies (uses stdlib only).
Fetches https://www.codechef.com/users/<handle> directly, with an optional
fallback to codechef-api.vercel.app for rating/stars/heatmap.
"""

from __future__ import annotations

import html as html_lib
import json
import math
import os
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HANDLE = os.environ.get("CODECHEF_HANDLE", "sreerishi_110").strip()
PROFILE_URL = f"https://www.codechef.com/users/{HANDLE}"
FALLBACK_API = f"https://codechef-api.vercel.app/handle/{HANDLE}"
OUT_DIR = Path(__file__).resolve().parent.parent / "assets"

# Official CC0 Simple Icons path for CodeChef
CODECHEF_ICON_PATH = (
    "M11.257.004c-.37.011-.733.047-1.08.111-1.093.204-2.069.713-2.668 1.547"
    "-.615.855-.811 2.02-.542 3.311.201.964.677 1.883 1.298 2.662l.148.183"
    "-.137.147c-.618.665-1.031 1.462-1.158 2.34-.08.555-.044 1.132.111 1.674"
    ".096.337.234.661.41.962l.099.167-.15.107c-.685.487-1.269 1.134-1.693 1.89"
    "-.439.784-.683 1.682-.694 2.583-.01.797.148 1.592.464 2.323.516 1.196"
    " 1.42 2.203 2.567 2.84 1.147.638 2.473.937 3.794.85 1.321-.087 2.593-.556"
    " 3.633-1.337 1.04-.781 1.812-1.844 2.203-3.042.266-.814.377-1.676.322-2.53"
    "-.054-.854-.274-1.689-.645-2.456-.37-.767-.883-1.454-1.505-2.018l-.141-.128"
    ".092-.166c.296-.534.487-1.124.558-1.732.07-.608.02-1.225-.148-1.814"
    "-.168-.588-.451-1.139-.832-1.617-.206-.258-.439-.493-.694-.7l-.14-.114"
    ".119-.143c.546-.657.934-1.434 1.127-2.267.193-.833.184-1.703-.026-2.532"
    "-.21-.829-.616-1.597-1.179-2.235-.563-.638-1.266-1.129-2.044-1.43C12.712"
    ".128 11.992-.019 11.257.004z"
)


def fetch_url(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
            ),
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def compute_streaks(heatmap_rows: list[dict]) -> tuple[int, int]:
    """Compute (current_streak, highest_streak) in days from submission heatmap."""
    active_dates = set()
    for row in heatmap_rows:
        try:
            if int(row.get("value", 0)) > 0:
                parts = [int(p) for p in str(row["date"]).split("-")]
                active_dates.add(date(parts[0], parts[1], parts[2]))
        except (KeyError, ValueError, TypeError):
            continue

    if not active_dates:
        return 0, 0

    sorted_dates = sorted(active_dates)
    highest = 0
    run = 0
    prev = None
    for dt in sorted_dates:
        if prev and (dt - prev).days == 1:
            run += 1
        else:
            run = 1
        if run > highest:
            highest = run
        prev = dt

    # Evaluate current streak against today (IST), allowing yesterday if no submission yet today
    today_ist = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    check = today_ist if today_ist in active_dates else today_ist - timedelta(days=1)
    current = 0
    while check in active_dates:
        current += 1
        check -= timedelta(days=1)

    return current, highest


def parse_stats() -> dict:
    stats = {
        "handle": HANDLE,
        "solved": 0,
        "rating": 0,
        "highest": 0,
        "stars": "",
        "active_days": 0,
        "current_streak": 0,
        "highest_streak": 0,
        "contests": 0,
        "badge": "",
        "recent_bars": [],
    }

    page_html = ""
    try:
        page_html = fetch_url(PROFILE_URL)
    except Exception as exc:
        print(f"Warning: direct CodeChef fetch failed: {exc}", file=sys.stderr)

    if page_html:
        m = re.search(r"Total Problems Solved:\s*(\d+)", page_html)
        if m:
            stats["solved"] = int(m.group(1))

        m = re.search(r'class="rating-number"[^>]*>\s*(\d+)', page_html)
        if m:
            stats["rating"] = int(m.group(1))

        m = re.search(r"Highest Rating\s*(\d+)", page_html)
        if m:
            stats["highest"] = int(m.group(1))

        m = re.search(r'class="rating-star"[^>]*>(.*?)</div>', page_html, re.S)
        if m:
            star_count = m.group(1).count("&#9733;") + m.group(1).count("★")
            if star_count > 0:
                stats["stars"] = f"{star_count}★"

        m = re.search(r"Contests Participated\D+(\d+)", page_html, re.S)
        if m:
            stats["contests"] = int(m.group(1))

        m = re.search(r'badge__title[^>]*>([^<]+)', page_html)
        if m:
            raw_badge = html_lib.unescape(m.group(1)).strip()
            stats["badge"] = raw_badge.replace(" Badge", "")

        m = re.search(r"var userDailySubmissionsStats\s*=\s*(\[.*?\]);", page_html, re.S)
        if m:
            try:
                hm = json.loads(m.group(1))
                nz = [int(d.get("value", 0)) for d in hm if int(d.get("value", 0)) > 0]
                stats["active_days"] = len(nz)
                stats["recent_bars"] = nz[-12:]
                cur_s, hi_s = compute_streaks(hm)
                stats["current_streak"] = cur_s
                stats["highest_streak"] = hi_s
            except json.JSONDecodeError:
                pass

    # Fallback API for any missing fields (rating, stars, highest, heatmap)
    if not stats["rating"] or not stats["recent_bars"]:
        try:
            api = json.loads(fetch_url(FALLBACK_API, timeout=15))
            if not stats["rating"] and api.get("currentRating"):
                stats["rating"] = int(api["currentRating"])
            if not stats["highest"] and api.get("highestRating"):
                stats["highest"] = int(api["highestRating"])
            if not stats["stars"] and api.get("stars"):
                stats["stars"] = str(api["stars"]).strip()
            if not stats["recent_bars"] and api.get("heatMap"):
                hm = api["heatMap"]
                nz = [int(d.get("value", 0)) for d in hm if int(d.get("value", 0)) > 0]
                stats["active_days"] = len(nz)
                stats["recent_bars"] = nz[-12:]
                cur_s, hi_s = compute_streaks(hm)
                stats["current_streak"] = cur_s
                stats["highest_streak"] = hi_s
            if not stats["contests"] and api.get("ratingData"):
                stats["contests"] = len(api["ratingData"])
        except Exception as exc:
            print(f"Warning: fallback API fetch failed: {exc}", file=sys.stderr)

    if stats["solved"] == 0 and stats["rating"] == 0:
        raise RuntimeError("Could not fetch valid CodeChef stats from either source.")

    return stats


def esc(text: str) -> str:
    return html_lib.escape(str(text), quote=True)


def render_svg(stats: dict, mode: str) -> str:
    dark = mode == "dark"
    bg = "#0D1117" if dark else "#FFFFFF"
    bg2 = "#111622" if dark else "#F8FAFC"
    border = "#30363D" if dark else "#CBD5E1"
    fg = "#F0F6FC" if dark else "#0F172A"
    sub = "#8B949E" if dark else "#475569"
    muted = "#6E7681" if dark else "#64748B"
    track = "#21262D" if dark else "#E2E8F0"
    violet = "#8B5CF6" if dark else "#7C3AED"
    blue = "#3B82F6" if dark else "#2563EB"
    live_dot = "#3FCF8E" if dark else "#10B981"
    divider = "#21262D" if dark else "#E2E8F0"

    # Progress ring toward next 250/500/1000 milestone
    solved = stats["solved"]
    milestone = 1000 if solved < 1000 else ((solved // 500) + 1) * 500
    pct = min(max(solved / milestone, 0.05), 1.0)
    r = 46
    circ = 2 * math.pi * r
    dash_offset = round(circ * (1 - pct), 2)
    circ_r = round(circ, 2)

    rating_display = f"{stats['rating']:,}" if stats["rating"] else "Unrated"
    stars_suffix = f"  ·  {stats['stars']}" if stats["stars"] else ""
    highest_display = f"{stats['highest']:,}" if stats["highest"] else "—"
    active_display = f"{stats['active_days']:,}" if stats["active_days"] else "—"
    cur_streak_val = stats["current_streak"]
    hi_streak_val = stats["highest_streak"]
    cur_streak_display = f"{cur_streak_val} day" if cur_streak_val == 1 else f"{cur_streak_val} days"
    hi_streak_display = f"{hi_streak_val} day" if hi_streak_val == 1 else f"{hi_streak_val} days"
    badge_display = stats["badge"] if stats["badge"] else f"{stats['contests']} Contest(s)"
    if len(badge_display) > 22:
        badge_display = badge_display[:21].rstrip() + "…"

    # Animated bars from last 12 active days
    bars = stats["recent_bars"] or [0] * 12
    bars = bars[-12:]
    max_val = max(bars) if max(bars) > 0 else 1
    bar_w = 12
    bar_gap = 6
    chart_base_y = 158
    chart_max_h = 66
    chart_start_x = 514

    bar_nodes = []
    for idx, val in enumerate(bars):
        bh = max(4, round((val / max_val) * chart_max_h, 1)) if val > 0 else 3
        bx = chart_start_x + idx * (bar_w + bar_gap)
        by = round(chart_base_y - bh, 1)
        delay = round(0.08 * idx, 2)
        bar_color = f"url(#cc-bar-{mode})" if val >= max_val * 0.4 else (blue if idx % 2 == 0 else violet)
        bar_opacity = "0.95" if val > 0 else "0.25"
        bar_nodes.append(
            f'      <rect x="{bx}" y="{chart_base_y}" width="{bar_w}" height="0" rx="3" '
            f'fill="{bar_color}" opacity="{bar_opacity}">'
            f'<animate attributeName="height" from="0" to="{bh}" dur="0.7s" begin="{delay}s" fill="freeze" '
            f'calcMode="spline" keySplines="0.22 1 0.36 1"/>'
            f'<animate attributeName="y" from="{chart_base_y}" to="{by}" dur="0.7s" begin="{delay}s" fill="freeze" '
            f'calcMode="spline" keySplines="0.22 1 0.36 1"/>'
            f'<title>{val} submissions</title>'
            f'</rect>'
        )
    bars_svg = "\n".join(bar_nodes)

    font_sans = "'Segoe UI',-apple-system,BlinkMacSystemFont,'Inter',Helvetica,Arial,sans-serif"
    font_mono = "'JetBrains Mono','Fira Code',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 226" width="760" height="226" role="img" aria-labelledby="cc-title-{mode} cc-desc-{mode}">
  <title id="cc-title-{mode}">CodeChef Live Tracker — {esc(stats['handle'])}</title>
  <desc id="cc-desc-{mode}">{solved} problems solved, current rating {rating_display}{esc(stars_suffix)}, highest rating {highest_display}, current streak {cur_streak_display}, highest streak {hi_streak_display}, {active_display} active days.</desc>
  <defs>
    <linearGradient id="cc-bg-{mode}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{bg}"/>
      <stop offset="100%" stop-color="{bg2}"/>
    </linearGradient>
    <linearGradient id="cc-accent-{mode}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{violet}"/>
      <stop offset="100%" stop-color="{blue}"/>
    </linearGradient>
    <linearGradient id="cc-bar-{mode}" x1="0%" y1="100%" x2="0%" y2="0%">
      <stop offset="0%" stop-color="{blue}"/>
      <stop offset="100%" stop-color="{violet}"/>
    </linearGradient>
    <clipPath id="cc-clip-{mode}">
      <rect x="0.5" y="0.5" width="759" height="225" rx="15"/>
    </clipPath>
  </defs>

  <g clip-path="url(#cc-clip-{mode})">
    <rect width="760" height="226" fill="url(#cc-bg-{mode})"/>
    <rect x="0" y="0" width="760" height="3" fill="url(#cc-accent-{mode})"/>

    <!-- Header Row -->
    <g transform="translate(26, 18)">
      <g transform="translate(0, 1) scale(0.75)">
        <path fill="{violet}" d="{CODECHEF_ICON_PATH}"/>
      </g>
      <text x="26" y="15" font-family="{font_sans}" font-size="14" font-weight="700" fill="{fg}">CodeChef</text>
      <text x="98" y="15" font-family="{font_mono}" font-size="12" fill="{sub}">@{esc(stats['handle'])}</text>
    </g>

    <!-- Pulsing LIVE Badge -->
    <g transform="translate(658, 19)">
      <rect width="76" height="22" rx="11" fill="{bg}" stroke="{border}" stroke-width="1"/>
      <circle cx="15" cy="11" r="3.6" fill="{live_dot}">
        <animate attributeName="opacity" values="1;0.3;1" dur="2s" repeatCount="indefinite"/>
      </circle>
      <circle cx="15" cy="11" r="3.6" fill="none" stroke="{live_dot}" stroke-width="1">
        <animate attributeName="r" values="3.6;8;3.6" dur="2s" repeatCount="indefinite"/>
        <animate attributeName="opacity" values="0.7;0;0.7" dur="2s" repeatCount="indefinite"/>
      </circle>
      <text x="27" y="14.8" font-family="{font_mono}" font-size="10.5" font-weight="700" letter-spacing="0.8" fill="{sub}">LIVE</text>
    </g>

    <line x1="26" y1="50" x2="734" y2="50" stroke="{divider}" stroke-width="1"/>

    <!-- Left: Animated Problems Solved Ring -->
    <g transform="translate(96, 128)">
      <circle cx="0" cy="0" r="{r}" fill="none" stroke="{track}" stroke-width="8"/>
      <circle cx="0" cy="0" r="{r}" fill="none" stroke="url(#cc-accent-{mode})" stroke-width="8" stroke-linecap="round"
              stroke-dasharray="{circ_r}" stroke-dashoffset="{circ_r}" transform="rotate(-90)">
        <animate attributeName="stroke-dashoffset" from="{circ_r}" to="{dash_offset}" dur="1.3s" fill="freeze"
                 calcMode="spline" keySplines="0.22 1 0.36 1"/>
      </circle>
      <text x="0" y="6" text-anchor="middle" font-family="{font_sans}" font-size="25" font-weight="800" fill="{fg}">{solved:,}</text>
      <text x="0" y="23" text-anchor="middle" font-family="{font_mono}" font-size="8.8" font-weight="600" letter-spacing="0.9" fill="{sub}">SOLVED</text>
    </g>

    <text x="96" y="196" text-anchor="middle" font-family="{font_mono}" font-size="9.2" fill="{muted}">GOAL {milestone:,}</text>

    <!-- Middle: Clean 3x2 Stat Grid -->
    <line x1="184" y1="64" x2="184" y2="196" stroke="{divider}" stroke-width="1"/>

    <g transform="translate(206, 68)">
      <text x="0" y="10" font-family="{font_mono}" font-size="9.2" font-weight="600" letter-spacing="0.8" fill="{sub}">RATING</text>
      <text x="0" y="31" font-family="{font_sans}" font-size="20" font-weight="700" fill="{fg}">{esc(rating_display)}<tspan font-size="12.5" font-weight="600" fill="{violet}">{esc(stars_suffix)}</tspan></text>

      <text x="148" y="10" font-family="{font_mono}" font-size="9.2" font-weight="600" letter-spacing="0.8" fill="{sub}">HIGHEST RATING</text>
      <text x="148" y="31" font-family="{font_sans}" font-size="20" font-weight="700" fill="{fg}">{esc(highest_display)}</text>

      <text x="0" y="56" font-family="{font_mono}" font-size="9.2" font-weight="600" letter-spacing="0.8" fill="{sub}">CURRENT STREAK</text>
      <text x="0" y="77" font-family="{font_sans}" font-size="18.5" font-weight="700" fill="{blue}">{esc(cur_streak_display)}</text>

      <text x="148" y="56" font-family="{font_mono}" font-size="9.2" font-weight="600" letter-spacing="0.8" fill="{sub}">HIGHEST STREAK</text>
      <text x="148" y="77" font-family="{font_sans}" font-size="18.5" font-weight="700" fill="{violet}">{esc(hi_streak_display)}</text>

      <text x="0" y="102" font-family="{font_mono}" font-size="9.2" font-weight="600" letter-spacing="0.8" fill="{sub}">ACTIVE DAYS</text>
      <text x="0" y="123" font-family="{font_sans}" font-size="18" font-weight="700" fill="{fg}">{esc(active_display)}</text>

      <text x="148" y="102" font-family="{font_mono}" font-size="9.2" font-weight="600" letter-spacing="0.8" fill="{sub}">BADGE</text>
      <text x="148" y="121" font-family="{font_sans}" font-size="12" font-weight="600" fill="{fg}">{esc(badge_display)}</text>
    </g>

    <!-- Right: Animated Recent Activity Bars -->
    <line x1="490" y1="64" x2="490" y2="196" stroke="{divider}" stroke-width="1"/>
    <text x="514" y="78" font-family="{font_mono}" font-size="9.2" font-weight="600" letter-spacing="0.7" fill="{sub}">LAST {len(bars)} ACTIVE DAYS</text>
    <line x1="514" y1="{chart_base_y}" x2="726" y2="{chart_base_y}" stroke="{border}" stroke-width="1"/>
{bars_svg}
    <text x="620" y="177" text-anchor="middle" font-family="{font_mono}" font-size="8.8" fill="{muted}">submissions per active day</text>

    <!-- Footer Note -->
    <text x="466" y="210" text-anchor="middle" font-family="{font_mono}" font-size="9.2" fill="{muted}">auto-updated daily from codechef.com/users/{esc(stats['handle'])}</text>
  </g>

  <rect x="0.5" y="0.5" width="759" height="225" rx="15" fill="none" stroke="{border}" stroke-width="1.2"/>
</svg>
"""


def main() -> None:
    stats = parse_stats()
    print(f"Fetched CodeChef stats for {stats['handle']}: {stats}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for mode in ("dark", "light"):
        svg = render_svg(stats, mode)
        out = OUT_DIR / f"codechef-{mode}.svg"
        out.write_text(svg, encoding="utf-8")
        print(f"Wrote {out} ({len(svg)} bytes)")


if __name__ == "__main__":
    main()
