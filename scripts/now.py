"""Regenerate assets/now.svg from the GitHub API. Standard library only.

Run daily by .github/workflows/now.yml. On any API failure it exits non-zero
without touching the file, so the last good panel stays up.
"""
import html
import json
import os
import re
import sys
import urllib.request

OUT = os.path.join(os.path.dirname(__file__), "..", "assets", "now.svg")
API = "https://api.github.com"
MAX = 48


def clip(text, n=MAX):
    return text if len(text) <= n else text[:n] + "…"


def esc(text, n=MAX):
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)  # illegal in XML
    return html.escape(clip(text, n), quote=True)


def get(path, token):
    req = urllib.request.Request(API + path, headers={"Accept": "application/vnd.github+json", "User-Agent": "profile-now"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def fetch(user, token):
    repos = get(f"/users/{user}/repos?sort=pushed&per_page=4&type=owner", token)
    repos = [{"name": r["name"], "pushed_at": r["pushed_at"]} for r in repos if r["name"] != user][:3]
    last_commit, stamps = None, [r["pushed_at"] for r in repos]
    for ev in get(f"/users/{user}/events/public?per_page=50", token):
        if ev["type"] != "PushEvent":
            continue
        repo, payload = ev["repo"]["name"], ev["payload"]
        if repo.lower() == f"{user}/{user}".lower():  # profile README edits aren't news
            continue
        try:
            if payload.get("commits"):
                msg = payload["commits"][-1]["message"]
            else:  # newer event payloads omit the commit list; look up the head commit
                msg = get(f"/repos/{repo}/commits/{payload['head']}", token)["commit"]["message"]
        except Exception:  # repo deleted, made private, or force-pushed: try the next event
            continue
        last_commit = {"repo": repo.split("/", 1)[1], "message": msg.splitlines()[0]}
        stamps.append(ev["created_at"])
        break
    active = max(stamps)[:10] if stamps else "unknown"
    return {"repos": repos, "last_commit": last_commit, "active": active}


def render(data):
    rows = "\n".join(
        f'    <g transform="translate(470 {64 + i * 28})"><g style="animation-delay:{0.3 + i * 0.15:.2f}s" class="in">'
        f'<circle cx="0" cy="-4" r="3" fill="#00E5FF"/>'
        f'<text x="14" y="0" class="mono" font-size="14" fill="#fff" fill-opacity=".85">{esc(r["name"], 26)}</text>'
        f'<text x="330" y="0" class="mono" font-size="12" fill="#fff" fill-opacity=".45" text-anchor="end">{esc(r["pushed_at"][:10])}</text>'
        f'</g></g>'
        for i, r in enumerate(data["repos"]))
    c = data["last_commit"]
    commit = (f'<text x="40" y="112" class="mono" font-size="13" fill="#00E5FF">{esc(c["repo"])}</text>'
              f'<text x="40" y="132" class="sans" font-size="15" fill="#fff" fill-opacity=".85">“{esc(c["message"], 40)}”</text>'
              if c else '<text x="40" y="122" class="sans" font-size="15" fill="#fff" fill-opacity=".5">No recent public commits.</text>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="160" viewBox="0 0 840 160" role="img" aria-label="Now: last active {esc(data["active"])}">
  <style>
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    .sans {{ font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; }}
    .live {{ animation: live 1.6s ease-in-out infinite; }}
    @keyframes live {{ 50% {{ opacity: .25; }} }}
    .ring {{ transform-box: fill-box; transform-origin: center; animation: ring 1.6s ease-out infinite; }}
    @keyframes ring {{ from {{ transform: scale(1); opacity: .6; }} to {{ transform: scale(3); opacity: 0; }} }}
    .in {{ animation: in .6s ease-out both; }}
    @keyframes in {{ from {{ opacity: 0; transform: translateX(-8px); }} to {{ opacity: 1; transform: none; }} }}
    @media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; }} }}
  </style>
  <rect width="840" height="160" rx="14" fill="#111111"/>
  <rect x=".5" y=".5" width="839" height="159" rx="14" fill="none" stroke="#00E5FF" stroke-opacity=".18"/>
  <circle class="ring" cx="46" cy="40" r="5" fill="#00E5FF"/>
  <circle class="live" cx="46" cy="40" r="5" fill="#00E5FF"/>
  <text x="62" y="45" class="mono" font-size="13" fill="#00E5FF" letter-spacing="2">NOW · REFRESHED DAILY</text>
  <text x="40" y="80" class="sans" font-size="22" font-weight="700" fill="#fff">Last active {esc(data["active"])}</text>
  {commit}
  <line x1="440" y1="28" x2="440" y2="132" stroke="#fff" stroke-opacity=".08"/>
  <text x="470" y="40" class="mono" font-size="11" fill="#fff" fill-opacity=".45" letter-spacing="2">RECENTLY PUSHED</text>
{rows}
</svg>
'''


def main():
    try:
        data = fetch(os.environ.get("GH_USER", "Zureor"), os.environ.get("GITHUB_TOKEN"))
    except Exception as e:  # keep the last good panel
        print(f"now.py: GitHub API failed: {e}", file=sys.stderr)
        sys.exit(1)
    svg = render(data)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(svg)


if __name__ == "__main__":
    main()
