#!/usr/bin/env python3
"""Generate an isometric 3D GitHub contribution calendar SVG."""

import json
import os
import urllib.request
from datetime import datetime
from pathlib import Path

USERNAME = os.environ.get("GITHUB_ACTOR") or os.environ.get("GH_USER") or "GaniRhamadan"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT_PATH = Path(os.environ.get("OUT_PATH", "assets/isometric-calendar.svg"))

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


def fetch_calendar(username: str, token: str) -> dict:
    payload = json.dumps({"query": QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "isometric-calendar-generator",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def fmt_date(iso: str, with_year: bool = False) -> str:
    dt = datetime.strptime(iso, "%Y-%m-%d")
    return dt.strftime("%-d %b %Y" if with_year else "%-d %b")


def compute_stats(weeks: list[dict]) -> dict:
    all_days = [d for w in weeks for d in w["contributionDays"]]
    active_days = sum(1 for d in all_days if d["contributionCount"] > 0)

    # Busiest week
    best_week_sum = -1
    best_week_range = ("", "")
    for w in weeks:
        days = w["contributionDays"]
        if not days:
            continue
        s = sum(d["contributionCount"] for d in days)
        if s > best_week_sum:
            best_week_sum = s
            best_week_range = (days[0]["date"], days[-1]["date"])

    # Longest streak
    longest = 0
    longest_range = ("", "")
    cur = 0
    cur_start = ""
    for d in all_days:
        if d["contributionCount"] > 0:
            if cur == 0:
                cur_start = d["date"]
            cur += 1
            if cur > longest:
                longest = cur
                longest_range = (cur_start, d["date"])
        else:
            cur = 0

    # Current streak (walk backwards, allowing today=0 if yesterday>0)
    current = 0
    current_start = all_days[-1]["date"] if all_days else ""
    idx = len(all_days) - 1
    if idx >= 0 and all_days[idx]["contributionCount"] == 0:
        idx -= 1
    while idx >= 0 and all_days[idx]["contributionCount"] > 0:
        current += 1
        current_start = all_days[idx]["date"]
        idx -= 1

    return {
        "start_date": all_days[0]["date"],
        "end_date": all_days[-1]["date"],
        "active_days": active_days,
        "best_week_sum": best_week_sum,
        "best_week_range": best_week_range,
        "longest": longest,
        "longest_range": longest_range,
        "current": current,
        "current_start": current_start,
        "max_day": max((d["contributionCount"] for d in all_days), default=1) or 1,
    }


def bar_colors(count: int, max_day: int) -> tuple[str, str, str]:
    if count <= 0:
        return ("#161b22", "#12161c", "#0f1318")
    ratio = count / max_day
    if ratio <= 0.25:
        return ("#264f78", "#1d3d5e", "#162e47")
    if ratio <= 0.50:
        return ("#336da6", "#265380", "#1c3e61")
    if ratio <= 0.75:
        return ("#4b90d6", "#386ea6", "#29527d")
    return ("#79b8ff", "#539bf5", "#316dca")


def iso_prism(cx: float, cy: float, dx: float, dy: float, h: float, colors: tuple[str, str, str], is_today: bool = False) -> str:
    top_c, left_c, right_c = colors
    gap = 0.88
    gx = dx * gap
    gy = dy * gap

    # Top face points (shifted up by h)
    t_top = (cx, cy - gy - h)
    t_right = (cx + gx, cy - h)
    t_bot = (cx, cy + gy - h)
    t_left = (cx - gx, cy - h)

    top_pts = f"{t_top[0]:.1f},{t_top[1]:.1f} {t_right[0]:.1f},{t_right[1]:.1f} {t_bot[0]:.1f},{t_bot[1]:.1f} {t_left[0]:.1f},{t_left[1]:.1f}"
    stroke_attr = 'stroke="#3fb950" stroke-width="1.5"' if is_today else 'stroke="#0d1117" stroke-width="0.5"'

    if h <= 0.5:
        return f'<polygon points="{top_pts}" fill="{top_c}" {stroke_attr}/>'

    # Left face
    l_pts = f"{t_left[0]:.1f},{t_left[1]:.1f} {t_bot[0]:.1f},{t_bot[1]:.1f} {t_bot[0]:.1f},{(cy + gy):.1f} {t_left[0]:.1f},{cy:.1f}"
    # Right face
    r_pts = f"{t_bot[0]:.1f},{t_bot[1]:.1f} {t_right[0]:.1f},{t_right[1]:.1f} {t_right[0]:.1f},{cy:.1f} {t_bot[0]:.1f},{(cy + gy):.1f}"

    return (
        f'<g>'
        f'<polygon points="{l_pts}" fill="{left_c}"/>'
        f'<polygon points="{r_pts}" fill="{right_c}"/>'
        f'<polygon points="{top_pts}" fill="{top_c}" {stroke_attr}/>'
        f'</g>'
    )


def build_svg(cal: dict) -> str:
    weeks = cal["weeks"]
    total = cal["totalContributions"]
    stats = compute_stats(weeks)

    dx = 10.6
    dy = 5.3
    origin_x = 128.0
    origin_y = 148.0
    max_h = 68.0

    bars = []
    month_labels = []
    seen_months = set()
    last_date = stats["end_date"]

    for w_idx, w in enumerate(weeks):
        days = w["contributionDays"]
        if days:
            m_key = days[0]["date"][:7]
            if m_key not in seen_months and w_idx < len(weeks) - 1:
                seen_months.add(m_key)
                m_name = datetime.strptime(days[0]["date"], "%Y-%m-%d").strftime("%b")
                mx = origin_x + (w_idx - 7.3) * dx
                my = origin_y + (w_idx + 7.3) * dy + 14
                month_labels.append(f'<text x="{mx:.1f}" y="{my:.1f}" font-size="10.5" fill="#8b949e" class="sans">{m_name}</text>')

        for d_idx, day in enumerate(days):
            cnt = day["contributionCount"]
            h = 0.0 if cnt == 0 else max(5.0, (cnt / stats["max_day"]) * max_h)
            cx = origin_x + (w_idx - d_idx) * dx
            cy = origin_y + (w_idx + d_idx) * dy
            colors = bar_colors(cnt, stats["max_day"])
            is_today = day["date"] == last_date
            bars.append(iso_prism(cx, cy, dx, dy, h, colors, is_today=is_today))

    # Mini legend 3D bars
    legend_bars = []
    legend_levels = [
        (0, ("#161b22", "#12161c", "#0f1318")),
        (6, ("#264f78", "#1d3d5e", "#162e47")),
        (11, ("#336da6", "#265380", "#1c3e61")),
        (16, ("#4b90d6", "#386ea6", "#29527d")),
        (22, ("#79b8ff", "#539bf5", "#316dca")),
    ]
    for i, (lh, lcols) in enumerate(legend_levels):
        legend_bars.append(iso_prism(662 + i * 16, 456, 5.5, 2.8, lh, lcols))

    ls_sub = (
        f'{fmt_date(stats["longest_range"][0])} to {fmt_date(stats["longest_range"][1])}'
        if stats["longest"] > 0
        else "No streak yet"
    )
    cs_sub = f'since {fmt_date(stats["current_start"])}' if stats["current"] > 0 else "0 active today"
    bw_sub = f'{fmt_date(stats["best_week_range"][0])} to {fmt_date(stats["best_week_range"][1])}'

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 490" width="820" height="490" role="img" aria-label="Isometric 3D Contribution Calendar">
  <style>
    .sans {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
    }}
  </style>

  <!-- Outer Card -->
  <rect x="8" y="8" width="804" height="474" rx="12" fill="#0d1117" stroke="#262b33" stroke-width="1.2"/>

  <!-- Top Header -->
  <text x="34" y="42" font-size="17" font-weight="700" fill="#f0f6fc" class="sans">Contribution calendar</text>
  <text x="34" y="64" font-size="12.5" fill="#8b949e" class="sans">Every day from {fmt_date(stats["start_date"], True)} to {fmt_date(stats["end_date"], True)}.</text>

  <!-- Inner Frame -->
  <rect x="26" y="82" width="768" height="384" rx="8" fill="#0b0f14" stroke="#21262d" stroke-width="1"/>

  <!-- Top-Right Stats -->
  <text x="766" y="114" text-anchor="end" font-size="12" fill="#8b949e" class="sans">Last 12 months</text>
  <text x="766" y="148" text-anchor="end" font-size="12.5" fill="#8b949e" class="sans">
    <tspan font-size="30" font-weight="700" fill="#f0f6fc">{total:,}</tspan>
    <tspan dx="6">contributions</tspan>
  </text>
  <text x="766" y="168" text-anchor="end" font-size="12" fill="#8b949e" class="sans">on {stats["active_days"]} active days</text>

  <text x="766" y="200" text-anchor="end" font-size="12" fill="#8b949e" class="sans">Busiest week</text>
  <text x="766" y="232" text-anchor="end" font-size="12.5" fill="#8b949e" class="sans">
    <tspan font-size="26" font-weight="700" fill="#f0f6fc">{stats["best_week_sum"]:,}</tspan>
    <tspan dx="6">contributions</tspan>
  </text>
  <text x="766" y="252" text-anchor="end" font-size="12" fill="#8b949e" class="sans">{bw_sub}</text>

  <!-- 3D Isometric Grid & Month Labels -->
  <g>
    {chr(10) + "    ".join(month_labels)}
    {chr(10) + "    ".join(bars)}
  </g>

  <!-- Bottom-Left Streaks -->
  <text x="48" y="302" font-size="12" fill="#8b949e" class="sans">Longest streak</text>
  <text x="48" y="334" font-size="12.5" fill="#8b949e" class="sans">
    <tspan font-size="26" font-weight="700" fill="#f0f6fc">{stats["longest"]}</tspan>
    <tspan dx="5">days</tspan>
  </text>
  <text x="48" y="354" font-size="12" fill="#8b949e" class="sans">{ls_sub}</text>

  <text x="48" y="384" font-size="12" fill="#8b949e" class="sans">Current streak</text>
  <text x="48" y="416" font-size="12.5" fill="#8b949e" class="sans">
    <tspan font-size="26" font-weight="700" fill="#f0f6fc">{stats["current"]}</tspan>
    <tspan dx="5">{"day" if stats["current"] == 1 else "days"}</tspan>
  </text>
  <text x="48" y="436" font-size="12" fill="#8b949e" class="sans">{cs_sub}</text>

  <!-- Bottom Legend -->
  <rect x="48" y="448" width="10" height="10" rx="2" fill="none" stroke="#3fb950" stroke-width="1.5"/>
  <text x="65" y="457" font-size="11.5" fill="#8b949e" class="sans">Today</text>

  <text x="636" y="457" text-anchor="end" font-size="11.5" fill="#8b949e" class="sans">Less</text>
  {chr(10) + "  ".join(legend_bars)}
  <text x="748" y="457" font-size="11.5" fill="#8b949e" class="sans">More</text>
</svg>
'''


def main() -> None:
    if not TOKEN:
        raise SystemExit("GITHUB_TOKEN is required")
    cal = fetch_calendar(USERNAME, TOKEN)
    svg = build_svg(cal)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(svg, encoding="utf-8")
    print(f"Generated {OUT_PATH} ({len(svg)} bytes)")


if __name__ == "__main__":
    main()
