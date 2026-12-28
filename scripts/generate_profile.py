"""Render the neofetch-style profile card (dark.svg / light.svg).

Standard library only. Needs GITHUB_TOKEN; only public data is counted.
Edit INFO below to change the text on the card.
"""
import json
import os
import urllib.request
from datetime import datetime, timezone
from html import escape
from pathlib import Path

USER = "lxlgarnett"
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

# (key, value) rows; None is a blank line; a plain string starts a new section.
INFO = [
    ("OS", "macOS, Linux"),
    ("Kernel", "Software Engineer"),
    ("Location", "Yokohama, Japan"),
    ("Uptime", "{uptime} on GitHub"),
    ("IDE", "VS Code"),
    None,
    ("Languages.Programming", "Java, Python, JavaScript"),
    ("Languages.Scripting", "Shell, Dockerfile"),
    ("Languages.Real", "Chinese (Native), Japanese, English"),
    ("Learning", "Rust"),
    None,
    ("Projects.CLI", "hcal, image-similarity-checker"),
    ("Projects.Web", "github-profile-status"),
    ("Projects.Android", "color-picker-android"),
    None,
    ("Hobbies", "Photography, Reading"),
    ("Hobbies.Camera", "Nikon D780"),
    None,
    "Contact",
    ("Website", "lxlgarnett.com"),
    ("Twitter", "@kid_xiaolei"),
    None,
    "GitHub Stats",
]

THEMES = {
    "dark": dict(bg="#161b22", text="#c9d1d9", key="#ffa657", value="#a5d6ff",
                 dots="#616e7f", add="#3fb950", rem="#f85149"),
    "light": dict(bg="#f6f8fa", text="#24292f", key="#953800", value="#0a3069",
                  dots="#afb8c1", add="#1a7f37", rem="#cf222e"),
}

WIDTH = 985
INFO_COLS = 60  # characters per info line
INFO_X, INFO_W = 430, 530
INFO_SIZE, INFO_STEP = 14.7, 20
ART_X, ART_W = 20, 385
FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"

PROFILE_QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    id
    createdAt
    followers { totalCount }
    repositories(first: 100, after: $cursor, privacy: PUBLIC, ownerAffiliations: OWNER) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { name isFork stargazerCount }
    }
  }
}"""

HISTORY_QUERY = """
query($login: String!, $repo: String!, $author: ID!, $cursor: String) {
  repository(owner: $login, name: $repo) {
    defaultBranchRef { target { ... on Commit {
      history(first: 100, after: $cursor, author: {id: $author}) {
        pageInfo { hasNextPage endCursor }
        nodes { additions deletions }
      }
    } } }
  }
}"""


def graphql(query, **variables):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        body = json.load(response)
    if body.get("errors"):
        raise RuntimeError(body["errors"])
    return body["data"]


def fetch_commits(repo, author):
    """Yield the author's commits on the default branch of one repository."""
    cursor = None
    while True:
        data = graphql(HISTORY_QUERY, login=USER, repo=repo, author=author, cursor=cursor)
        branch = data["repository"]["defaultBranchRef"]
        if not branch:  # empty repository
            return
        history = branch["target"]["history"]
        yield from history["nodes"]
        if not history["pageInfo"]["hasNextPage"]:
            return
        cursor = history["pageInfo"]["endCursor"]


def fetch_stats():
    repos, cursor = [], None
    while True:
        user = graphql(PROFILE_QUERY, login=USER, cursor=cursor)["user"]
        page = user["repositories"]
        repos += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
    commits = [commit for repo in repos if not repo["isFork"]
               for commit in fetch_commits(repo["name"], user["id"])]
    return dict(
        created=datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00")).date(),
        followers=user["followers"]["totalCount"],
        repos=page["totalCount"],
        stars=sum(repo["stargazerCount"] for repo in repos),
        commits=len(commits),
        added=sum(commit["additions"] for commit in commits),
        removed=sum(commit["deletions"] for commit in commits),
    )


def uptime(start, today):
    # Years and months only, so the card does not change every single day.
    months = (today.year - start.year) * 12 + today.month - start.month
    months -= today.day < start.day
    parts = [(months // 12, "year"), (months % 12, "month")]
    return ", ".join(f"{n} {unit}{'s' * (n != 1)}" for n, unit in parts if n)


def pair(key, value, cols):
    """'Key: ..... value' as (css class, text) spans, exactly cols wide."""
    dots = cols - len(key) - len(value) - 3
    if dots < 1:
        raise ValueError(f"line too long: {key}: {value}")
    return [("key", key), ("text", ":"), ("dots", " " + "." * dots + " "), ("value", value)]


def double(left, right):
    """Two key/value pairs sharing one line."""
    half = (INFO_COLS - 3) // 2
    return (pair(left[0], f"{left[1]:,}", half) + [("text", " | ")]
            + pair(right[0], f"{right[1]:,}", INFO_COLS - 3 - half))


def heading(title):
    return [("text", f"{title} " + "─" * (INFO_COLS - len(title) - 1))]


def info_lines(stats):
    age = uptime(stats["created"], datetime.now(timezone.utc).date())
    lines = [heading(f"{USER}@github")]
    for row in INFO:
        if row is None:
            lines.append([])
        elif isinstance(row, str):
            lines.append(heading(f"─ {row}"))
        else:
            lines.append(pair(row[0], row[1].format(uptime=age), INFO_COLS))
    lines.append(double(("Repos", stats["repos"]), ("Commits", stats["commits"])))
    # Hidden until there is something to show.
    if stats["stars"] or stats["followers"]:
        lines.append(double(("Stars", stats["stars"]), ("Followers", stats["followers"])))
    tail = [("text", " ( "), ("add", f"{stats['added']:,}++"), ("text", ", "),
            ("rem", f"{stats['removed']:,}--"), ("text", " )")]
    tail_cols = sum(len(text) for _, text in tail)
    net = f"{stats['added'] - stats['removed']:,}"
    lines.append(pair("Lines of Code", net, INFO_COLS - tail_cols) + tail)
    return lines


def render(theme, stats):
    colors = THEMES[theme]
    art = (ASSETS / f"ascii_{theme}.txt").read_text().splitlines()
    lines = info_lines(stats)
    height = INFO_STEP * len(lines) + 40
    # Fit the portrait to the card, keeping glyph cells about twice as tall as wide.
    cell = ART_W / max(map(len, art))
    step = min((height - 40) / len(art), cell * 1.9)
    art_top = (height - step * len(art)) / 2 + step * 0.8

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" role="img" aria-label="{USER} profile card">',
        "<style>",
        f"text{{font-family:{FONT};white-space:pre;fill:{colors['text']}}}",
        f".art{{font-size:{cell / 0.6:.2f}px}}.info{{font-size:{INFO_SIZE}px}}",
        *(f".{name}{{fill:{colors[name]}}}" for name in ("key", "value", "dots", "add", "rem")),
        "</style>",
        f'<rect width="{WIDTH}" height="{height}" rx="12" fill="{colors["bg"]}"/>',
    ]
    # textLength pins every line to the grid whatever monospace font is available.
    for i, line in enumerate(art):
        body = line.lstrip()
        if body:
            x = ART_X + (len(line) - len(body)) * cell
            out.append(f'<text class="art" x="{x:.2f}" y="{art_top + i * step:.2f}" '
                       f'textLength="{len(body) * cell:.2f}">{escape(body)}</text>')
    for i, spans in enumerate(lines):
        if spans:
            body = "".join(f'<tspan class="{cls}">{escape(text)}</tspan>' for cls, text in spans)
            out.append(f'<text class="info" x="{INFO_X}" y="{34 + i * INFO_STEP}" '
                       f'textLength="{INFO_W}">{body}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    stats = fetch_stats()
    print(stats)
    for theme in THEMES:
        (ASSETS / f"{theme}.svg").write_text(render(theme, stats), encoding="utf-8")
