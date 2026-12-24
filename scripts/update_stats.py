"""Draw the profile stats cards in assets/ from the GitHub API."""

import json
import os
import urllib.request
from collections import Counter
from html import escape
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"
LOGIN = os.environ["GITHUB_REPOSITORY_OWNER"]
MAX_LANGUAGES = 6

QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        languages(first: 20) { edges { size node { name color } } }
      }
    }
  }
}
"""


def fetch(after=None):
    body = json.dumps({"query": QUERY, "variables": {"login": LOGIN, "after": after}})
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body.encode(),
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors"):
        raise RuntimeError(result["errors"])
    return result["data"]["user"]


def streaks(counts):
    """Return (current, longest). A day still in progress doesn't end a streak."""
    longest = run = 0
    for count in counts:
        run = run + 1 if count else 0
        longest = max(longest, run)
    if counts and counts[-1] == 0:
        counts = counts[:-1]
    current = 0
    for count in reversed(counts):
        if not count:
            break
        current += 1
    return current, longest


def card(title, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 440 220" role="img" aria-label="{escape(title)}">
<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#050816"/><stop offset="1" stop-color="#0b2530"/></linearGradient></defs>
<style>
text {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif; fill: #c9d6de; font-size: 14px }}
.title {{ fill: #fff; font-size: 17px; font-weight: 600 }}
.number {{ fill: #39aea9; font-size: 32px; font-weight: 700 }}
</style>
<rect x=".5" y=".5" width="439" height="219" rx="14" fill="url(#bg)" stroke="#24344a"/>
<text class="title" x="24" y="38">{escape(title)}</text>
{body}
</svg>
"""


def stats_card(total, current, longest, stars):
    def days(n):
        return f"{n} day" if n == 1 else f"{n} days"

    cells = [
        (24, 88, f"{total:,}", "Contributions, past year"),
        (230, 88, f"{stars:,}", "Stars earned"),
        (24, 166, days(current), "Current streak"),
        (230, 166, days(longest), "Longest streak, past year"),
    ]
    return card(
        "My GitHub activity",
        "\n".join(
            f'<text class="number" x="{x}" y="{y}">{value}</text><text x="{x}" y="{y + 23}">{label}</text>'
            for x, y, value, label in cells
        ),
    )


def languages_card(sizes, colors):
    total = sum(sizes.values())
    top = sizes.most_common(MAX_LANGUAGES)
    bar, legend, x = [], [], 24.0
    for i, (name, size) in enumerate(top):
        color = escape(colors[name] or "#8b949e")
        width = 392 * size / sum(s for _, s in top)
        bar.append(f'<rect x="{x:.1f}" y="60" width="{width:.1f}" height="12" fill="{color}"/>')
        x += width
        cx, cy = 30 + 206 * (i % 2), 108 + 36 * (i // 2)
        legend.append(
            f'<circle cx="{cx}" cy="{cy}" r="6" fill="{color}"/>'
            f'<text x="{cx + 14}" y="{cy + 5}">{escape(name)} {100 * size / total:.1f}%</text>'
        )
    return card(
        "Top languages in my public repos",
        '<clipPath id="bar"><rect x="24" y="60" width="392" height="12" rx="6"/></clipPath>\n'
        f'<g clip-path="url(#bar)">{"".join(bar)}</g>\n' + "\n".join(legend),
    )


def main():
    user = fetch()
    calendar = user["contributionsCollection"]["contributionCalendar"]
    repos = user["repositories"]["nodes"]
    page = user["repositories"]["pageInfo"]
    while page["hasNextPage"]:
        more = fetch(page["endCursor"])["repositories"]
        repos += more["nodes"]
        page = more["pageInfo"]

    days = [day for week in calendar["weeks"] for day in week["contributionDays"]]
    days.sort(key=lambda day: day["date"])
    current, longest = streaks([day["contributionCount"] for day in days])

    sizes, colors = Counter(), {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            sizes[edge["node"]["name"]] += edge["size"]
            colors[edge["node"]["name"]] = edge["node"]["color"]

    stars = sum(repo["stargazerCount"] for repo in repos)
    stats = stats_card(calendar["totalContributions"], current, longest, stars)
    languages = languages_card(sizes, colors)
    (ASSETS / "stats.svg").write_text(stats)
    (ASSETS / "languages.svg").write_text(languages)


if __name__ == "__main__":
    main()
