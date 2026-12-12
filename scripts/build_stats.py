"""Builds assets/stats.svg and assets/heatmap.svg from the GitHub API.

Runs in GitHub Actions with GITHUB_TOKEN; no third-party services involved.
"""
import json
import os
import urllib.request
from collections import Counter
from datetime import date

USER = os.environ.get("GH_USER", "smertgenc")
TOKEN = os.environ["GITHUB_TOKEN"]
OUT = os.path.join(os.path.dirname(__file__), "..", "assets")

CY, VI, PK, GR = "#22D3EE", "#A78BFA", "#F472B6", "#4ADE80"
TX, MU, BG = "#E2E8F0", "#94A3B8", "#0B1020"
MONO = "font-family=\"'JetBrains Mono','Fira Code',Consolas,monospace\""
LANG_COLORS = [CY, VI, PK, GR, "#FBBF24", "#60A5FA"]


def gql(query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(data["errors"])
    return data["data"]


QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { contributionCount date } }
      }
    }
  }
}
"""


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build():
    u = gql(QUERY, {"login": USER})["user"]
    repos = u["repositories"]
    stars = sum(n["stargazerCount"] for n in repos["nodes"])
    langs = Counter()
    for n in repos["nodes"]:
        for e in n["languages"]["edges"]:
            langs[e["node"]["name"]] += e["size"]
    total = sum(langs.values()) or 1
    top = langs.most_common(6)
    cc = u["contributionsCollection"]
    cal = cc["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]

    # current streak (today may still be empty)
    streak = 0
    for d in reversed(days):
        if d["contributionCount"] > 0:
            streak += 1
        elif streak or d["date"] != date.today().isoformat():
            break
    longest = cur = 0
    for d in days:
        cur = cur + 1 if d["contributionCount"] > 0 else 0
        longest = max(longest, cur)

    # ---- stats.svg : metrics panel + language split ----
    W, H = 1000, 230
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
         "<style>.c{animation:up .9s ease-out both}@keyframes up{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}"
         ".seg{transform-box:fill-box;transform-origin:left;transform:scaleX(0);animation:g 1.2s ease-out forwards}@keyframes g{to{transform:scaleX(1)}}</style>",
         f'<rect width="{W}" height="{H}" rx="16" fill="{BG}"/>',
         f'<text x="30" y="34" {MONO} font-size="13" fill="{MU}">github.describe()  <tspan fill="#475569"># last 12 months, updated daily</tspan></text>']
    metrics = [
        ("contributions", cal["totalContributions"], CY),
        ("commits", cc["totalCommitContributions"], VI),
        ("public repos", repos["totalCount"], PK),
        ("current streak", f"{streak}d", GR),
        ("longest streak", f"{longest}d", "#FBBF24"),
    ]
    for i, (label, val, col) in enumerate(metrics):
        x = 30 + i * 190
        s.append(f'<g class="c" style="animation-delay:{i*0.1:.1f}s">'
                 f'<rect x="{x}" y="52" width="174" height="78" rx="12" fill="#111A33" stroke="{col}" stroke-opacity=".6"/>'
                 f'<text x="{x+16}" y="96" {MONO} font-size="26" font-weight="700" fill="{col}">{val}</text>'
                 f'<text x="{x+16}" y="118" {MONO} font-size="12" fill="{MU}">{label}</text></g>')
    s.append(f'<text x="30" y="160" {MONO} font-size="13" fill="{MU}">languages by code size</text>')
    x0, L = 30, 940
    x = x0
    for i, (name, size) in enumerate(top):
        w = L * size / total
        s.append(f'<rect class="seg" style="animation-delay:{i*0.1:.1f}s" x="{x:.1f}" y="170" width="{max(w,2):.1f}" height="12" fill="{LANG_COLORS[i]}"/>')
        x += w
    lx = x0
    for i, (name, size) in enumerate(top):
        label = f"{esc(name)} {100*size/total:.1f}%"
        s.append(f'<circle cx="{lx+5}" cy="205" r="5" fill="{LANG_COLORS[i]}"/>'
                 f'<text x="{lx+15}" y="209" {MONO} font-size="12" fill="{TX}">{label}</text>')
        lx += len(label) * 7.6 + 34
    s.append("</svg>")
    open(os.path.join(OUT, "stats.svg"), "w", encoding="utf-8").write("\n".join(s))

    # ---- heatmap.svg : contribution calendar as a "training log" ----
    weeks = cal["weeks"]
    cell, gap = 14, 3
    W = 60 + len(weeks) * (cell + gap) + 20
    H = 60 + 7 * (cell + gap) + 30
    mx = max((d["contributionCount"] for d in days), default=0) or 1
    shades = ["#1E293B", "#164E63", "#0E7490", "#06B6D4", CY]
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
         "<style>.d{animation:f .5s ease-out both}@keyframes f{from{opacity:0}to{opacity:1}}</style>",
         f'<rect width="{W}" height="{H}" rx="16" fill="{BG}"/>',
         f'<text x="30" y="34" {MONO} font-size="13" fill="{MU}">training_log.plot()  <tspan fill="#475569"># one cell = one day of commits</tspan></text>']
    for wi, w in enumerate(weeks):
        for d in w["contributionDays"]:
            wd = date.fromisoformat(d["date"]).isoweekday() % 7
            c = d["contributionCount"]
            lvl = 0 if c == 0 else min(4, 1 + int(3 * c / mx))
            x = 60 + wi * (cell + gap)
            y = 50 + wd * (cell + gap)
            s.append(f'<rect class="d" style="animation-delay:{wi*0.015:.2f}s" x="{x}" y="{y}" width="{cell}" height="{cell}" rx="3" fill="{shades[lvl]}"><title>{d["date"]}: {c}</title></rect>')
    for i, lab in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        s.append(f'<text x="22" y="{50 + i*(cell+gap) + 11}" {MONO} font-size="10" fill="{MU}">{lab}</text>')
    s.append(f'<text x="60" y="{H-14}" {MONO} font-size="11" fill="{MU}">less</text>')
    for i, sh in enumerate(shades):
        s.append(f'<rect x="{96 + i*18}" y="{H-25}" width="14" height="14" rx="3" fill="{sh}"/>')
    s.append(f'<text x="{96 + 5*18 + 4}" y="{H-14}" {MONO} font-size="11" fill="{MU}">more</text>')
    s.append("</svg>")
    open(os.path.join(OUT, "heatmap.svg"), "w", encoding="utf-8").write("\n".join(s))


if __name__ == "__main__":
    build()
