"""Render a GitHub activity panel (key numbers and a weekly contribution chart)
as light and dark SVGs.

Pull request counts use public search so the result is the same whichever
token runs the script.

Usage: GITHUB_TOKEN=... python scripts/activity.py <login> <out_dir>
"""

import datetime as dt
import json
import os
import sys
import urllib.request

QUERY = """
query($login: String!, $prs: String!, $merged: String!) {
  prs: search(query: $prs, type: ISSUE, first: 1) { issueCount }
  merged: search(query: $merged, type: ISSUE, first: 1) { issueCount }
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

THEMES = {
    "dark": {"ink": "#E6EDF3", "muted": "#8B98A9", "rule": "#2A3647", "bar": "#4FB6A8", "now": "#F0B44C"},
    "light": {"ink": "#1B2533", "muted": "#5B6878", "rule": "#D0D7E0", "bar": "#23857A", "now": "#94600A"},
}

WIDTH, HEIGHT = 960, 256
LEFT, RIGHT = 2, 958
TOP, BASE = 118, 226
GAP = 4
SANS = '"Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif'


def fetch_activity(login: str, token: str) -> dict:
    variables = {
        "login": login,
        "prs": f"is:pr is:public author:{login}",
        "merged": f"is:pr is:public is:merged author:{login}",
    }
    body = json.dumps({"query": QUERY, "variables": variables}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    data = payload["data"]
    if data["user"] is None:
        raise RuntimeError(f"user {login!r} not found")
    return {
        "calendar": data["user"]["contributionsCollection"]["contributionCalendar"],
        "prs": data["prs"]["issueCount"],
        "merged": data["merged"]["issueCount"],
    }


def stat(x: int, value: int, label: str, colors: dict) -> str:
    return (
        f'<text x="{x}" y="42" font-size="30" font-weight="700" fill="{colors["ink"]}">{value:,}</text>'
        f'<text x="{x}" y="66" font-size="14" fill="{colors["muted"]}">{label}</text>'
    )


def render(activity: dict, colors: dict) -> str:
    calendar = activity["calendar"]
    weeks = [w["contributionDays"] for w in calendar["weeks"] if w["contributionDays"]]
    totals = [sum(d["contributionCount"] for d in days) for days in weeks]
    peak = max(totals) or 1
    slot = (RIGHT - LEFT) / len(weeks)
    bar_w = slot - GAP

    bars, months = [], []
    last_month = None
    for i, (days, total) in enumerate(zip(weeks, totals)):
        x = LEFT + i * slot
        is_now = i == len(weeks) - 1
        if total:
            h = max(3.0, (BASE - TOP) * total / peak)
            fill = colors["now"] if is_now else colors["bar"]
            bars.append(
                f'<rect x="{x:.1f}" y="{BASE - h:.1f}" width="{bar_w:.1f}" height="{h:.1f}" rx="2" fill="{fill}">'
                f'<title>Week of {days[0]["date"]}: {total}</title></rect>'
            )
        else:
            bars.append(f'<rect x="{x:.1f}" y="{BASE - 2}" width="{bar_w:.1f}" height="2" fill="{colors["rule"]}"/>')

        month = dt.date.fromisoformat(days[0]["date"]).strftime("%b")
        if month != last_month and i < len(weeks) - 2:
            if last_month is not None:
                months.append(f'<text x="{x:.1f}" y="{BASE + 22}" font-size="13" fill="{colors["muted"]}">{month}</text>')
            last_month = month

    total = calendar["totalContributions"]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="title desc">
  <title id="title">GitHub activity</title>
  <desc id="desc">{total:,} contributions in the last 12 months. {activity["prs"]:,} pull requests in public repositories, {activity["merged"]:,} of them merged. Chart of contributions per week.</desc>
  <g font-family='{SANS}'>
    {stat(LEFT, total, "contributions in the last 12 months", colors)}
    {stat(330, activity["prs"], "pull requests in public repos", colors)}
    {stat(620, activity["merged"], "of those merged", colors)}
    <text x="{LEFT}" y="100" font-size="14" fill="{colors["muted"]}">Contributions per week</text>
    {"".join(bars)}
    <line x1="{LEFT}" y1="{BASE + 0.5}" x2="{RIGHT}" y2="{BASE + 0.5}" stroke="{colors["rule"]}"/>
    {"".join(months)}
  </g>
</svg>
"""


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit("usage: activity.py <login> <out_dir>")
    login, out_dir = sys.argv[1], sys.argv[2]
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN is not set")
    activity = fetch_activity(login, token)
    for name, colors in THEMES.items():
        path = os.path.join(out_dir, f"activity-{name}.svg")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(render(activity, colors))
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
