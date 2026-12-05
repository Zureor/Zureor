"""Regenerate the data-driven profile panels in assets/. Standard library only.

Run daily by .github/workflows/now.yml. Each panel is built on its own: if its
source fails, that file is left alone so the last good panel stays up. Exits
non-zero only when every panel failed.
"""
import datetime
import html
import json
import os
import re
import sys
import urllib.request

ASSETS = os.path.join(os.path.dirname(__file__), "..", "assets")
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


def graphql(query, token):
    req = urllib.request.Request(API + "/graphql", data=json.dumps({"query": query}).encode(),
                                 headers={"User-Agent": "profile-now", "Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if "errors" in body:
        raise RuntimeError(body["errors"])
    return body["data"]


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


CYAN = "#00E5FF"
BASE_STYLE = """
    .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
    .sans { font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; }"""
REDUCED = "@media (prefers-reduced-motion: reduce) { * { animation: none !important; } }"


def frame(w, h, label, style, body):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{html.escape(label, quote=True)}">
  <style>{BASE_STYLE}
    {style}
    {REDUCED}
  </style>
  <rect width="{w}" height="{h}" rx="14" fill="#111111"/>
  <rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="14" fill="none" stroke="{CYAN}" stroke-opacity=".18"/>
{body}
</svg>
'''


def kicker(x, y, text):
    return f'  <text x="{x}" y="{y}" class="mono" font-size="12" fill="{CYAN}" letter-spacing="2">{html.escape(text)}</text>'


# ---- 3D contribution calendar ----

def fetch_calendar(user, token):
    q = f'{{user(login:"{user}"){{contributionsCollection{{contributionCalendar{{weeks{{contributionDays{{date contributionCount}}}}}}}}}}}}'
    weeks = graphql(q, token)["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return [{"date": d["date"], "count": d["contributionCount"]} for w in weeks for d in w["contributionDays"]]


def calendar_stats(days):
    longest = run = 0
    for d in days:
        run = run + 1 if d["count"] else 0
        longest = max(longest, run)
    tail = days[:-1] if days and not days[-1]["count"] else days  # today may just not have started
    current = 0
    for d in reversed(tail):
        if not d["count"]:
            break
        current += 1
    best = max(days, key=lambda d: d["count"], default={"date": "", "count": 0})
    return {"total": sum(d["count"] for d in days), "longest": longest, "current": current,
            "best": best["count"], "best_date": best["date"]}


def render_calendar(days):
    st = calendar_stats(days)
    cw, ch, hmax, ox, oy = 8, 3, 34, 96, 72
    offset = (datetime.date.fromisoformat(days[0]["date"]).weekday() + 1) % 7  # Sunday = 0
    peak = max((d["count"] for d in days), default=0) or 1
    cells = []
    for i, d in enumerate(days):
        w, wd = divmod(i + offset, 7)
        cells.append((w + wd, w, wd, d["count"]))
    parts = []
    for _, w, wd, c in sorted(cells):  # back to front
        x, y = ox + (w - wd) * cw, oy + (w + wd) * ch
        if not c:
            parts.append(f'<path d="M{x} {y - ch}l{cw} {ch}l{-cw} {ch}l{-cw} {-ch}z" fill="#fff" fill-opacity=".07"/>')
            continue
        h = round(2 + hmax * (c / peak) ** 0.5, 1)
        a = round(0.35 + 0.65 * (c / peak) ** 0.5, 2)
        top = f'M{x} {y - ch - h}l{cw} {ch}l{-cw} {ch}l{-cw} {-ch}z'
        left = f'M{x - cw} {y - h}l{cw} {ch}v{h}l{-cw} {-ch}z'
        right = f'M{x} {y + ch - h}l{cw} {-ch}v{h}l{-cw} {ch}z'
        parts.append(f'<g class="b" style="animation-delay:{w * 0.025:.2f}s">'
                     f'<path d="{left}" fill="{CYAN}" fill-opacity="{a * .55:.2f}"/>'
                     f'<path d="{right}" fill="{CYAN}" fill-opacity="{a * .35:.2f}"/>'
                     f'<path d="{top}" fill="{CYAN}" fill-opacity="{a:.2f}"/></g>')
    best = datetime.date.fromisoformat(st["best_date"]).strftime("%b %d").replace(" 0", " ") if st["best"] else "-"
    stats = [(f'{st["total"]:,}', "contributions in the last year"), (f'{st["current"]} days', "current streak"),
             (f'{st["longest"]} days', "longest streak"), (f'{st["best"]}', f"busiest day ({best})")]
    rows = "\n".join(
        f'  <g class="in" style="animation-delay:{0.4 + i * 0.15:.2f}s"><text x="580" y="{80 + i * 46}" class="sans" font-size="24" font-weight="700" fill="{CYAN}">{html.escape(v)}</text>'
        f'<text x="580" y="{98 + i * 46}" class="sans" font-size="12" fill="#fff" fill-opacity=".6">{html.escape(t)}</text></g>'
        for i, (v, t) in enumerate(stats))
    style = """.b { transform-box: fill-box; transform-origin: center bottom; animation: rise .7s cubic-bezier(.2,.8,.2,1) both; }
    @keyframes rise { from { transform: scaleY(0); } }
    .in { animation: in .6s ease-out both; }
    @keyframes in { from { opacity: 0; transform: translateX(-8px); } }"""
    body = (kicker(40, 40, "CONTRIBUTIONS · LAST 12 MONTHS") + "\n  <g>" + "".join(parts) + "</g>\n"
            + f'  <line x1="556" y1="56" x2="556" y2="246" stroke="#fff" stroke-opacity=".08"/>\n' + rows)
    return frame(840, 280, f"{st['total']} contributions in the last year, longest streak {st['longest']} days", style, body)


def calendar_panel(user, token):
    return render_calendar(fetch_calendar(user, token))


# ---- languages ----

PALETTE = [CYAN, "#7DF3FF", "#00A3B5", "#C8FAFF", "#00707D", "#4DD8E8", "#3A3A3A"]


def language_share(totals, top=6):
    total = sum(totals.values()) or 1
    ranked = sorted(totals.items(), key=lambda kv: -kv[1])
    share = [(n, 100 * b / total) for n, b in ranked[:top]]
    rest = sum(b for _, b in ranked[top:])
    if rest:
        share.append(("Other", 100 * rest / total))
    return share


def render_languages(share):
    x, segs = 20, []
    for i, (_, p) in enumerate(share):
        w = 375 * p / 100
        segs.append(f'<rect x="{x:.1f}" y="58" width="{w:.1f}" height="10" fill="{PALETTE[i % len(PALETTE)]}"/>')
        x += w
    legend = "\n".join(
        f'  <g class="in" style="animation-delay:{0.5 + i * 0.08:.2f}s" transform="translate({20 + (i % 2) * 195} {100 + (i // 2) * 26})">'
        f'<circle cx="5" cy="-4" r="5" fill="{PALETTE[i % len(PALETTE)]}"/>'
        f'<text x="18" y="0" class="sans" font-size="13" fill="#fff" fill-opacity=".85">{esc(n, 18)}</text>'
        f'<text x="175" y="0" class="mono" font-size="12" fill="#fff" fill-opacity=".5" text-anchor="end">{p:.1f}%</text></g>'
        for i, (n, p) in enumerate(share))
    style = """.grow { transform-box: fill-box; transform-origin: left center; animation: grow 1.2s cubic-bezier(.2,.8,.2,1) both; }
    @keyframes grow { from { transform: scaleX(0); } }
    .in { animation: in .5s ease-out both; }
    @keyframes in { from { opacity: 0; } }"""
    body = (kicker(20, 36, "LANGUAGES · PUBLIC REPOS")
            + '\n  <clipPath id="bar"><rect x="20" y="58" width="375" height="10" rx="5"/></clipPath>'
            + f'\n  <g clip-path="url(#bar)"><g class="grow">{"".join(segs)}</g></g>\n' + legend)
    return frame(415, 200, "Languages: " + ", ".join(f"{n} {p:.0f}%" for n, p in share), style, body)


def languages_panel(user, token):
    totals = {}
    for r in get(f"/users/{user}/repos?type=owner&per_page=100", token):
        if r["fork"] or r["name"].lower() == user.lower():
            continue
        try:
            langs = get(f"/repos/{r['full_name']}/languages", token)
        except Exception:  # disabled or blocked repo: skip it, don't lose the panel
            continue
        for lang, b in langs.items():
            totals[lang] = totals.get(lang, 0) + b
    if not totals:
        raise RuntimeError("no language data")
    return render_languages(language_share(totals))


# ---- Lighthouse ----

# Performance is left out on purpose: GitHub's runners score the WebGL-heavy site
# far below real devices, so a daily red ring would mislead.
CATEGORIES = [("accessibility", "Accessibility"), ("best-practices", "Best Practices"), ("seo", "SEO")]


def lighthouse_scores(report):
    out = []
    for key, label in CATEGORIES:
        score = report.get("categories", {}).get(key, {}).get("score")
        if score is None:
            raise ValueError(f"missing Lighthouse score: {key}")
        out.append((label, round(score * 100)))
    return out


def render_pagespeed(scores, day=None):
    circ = 188.5
    rings = []
    for i, (label, v) in enumerate(scores):
        cx = 85 + i * 122
        color = CYAN if v >= 90 else "#FFB020" if v >= 50 else "#FF3766"
        rings.append(
            f'  <circle cx="{cx}" cy="100" r="30" fill="none" stroke="#fff" stroke-opacity=".08" stroke-width="5"/>\n'
            f'  <circle class="ring" cx="{cx}" cy="100" r="30" fill="none" stroke="{color}" stroke-width="5" stroke-linecap="round" '
            f'stroke-dasharray="{circ}" stroke-dashoffset="{circ * (1 - v / 100):.1f}" transform="rotate(-90 {cx} 100)" style="animation-delay:{0.2 + i * 0.15:.2f}s"/>\n'
            f'  <text x="{cx}" y="107" class="sans" font-size="20" font-weight="700" fill="#fff" text-anchor="middle">{v}</text>\n'
            f'  <text x="{cx}" y="152" class="sans" font-size="11" fill="#fff" fill-opacity=".6" text-anchor="middle">{label}</text>')
    day = day or datetime.date.today().isoformat()
    style = """.ring { animation: ring 1.4s cubic-bezier(.2,.8,.2,1) both; }
    @keyframes ring { from { stroke-dashoffset: 188.5; } }"""
    body = (kicker(20, 36, "LIGHTHOUSE · EV1SHOAIB.COM") + "\n" + "\n".join(rings)
            + f'\n  <text x="20" y="182" class="mono" font-size="10" fill="#fff" fill-opacity=".4">desktop · measured {day}</text>')
    return frame(415, 200, "Lighthouse scores for ev1shoaib.com: " + ", ".join(f"{l} {v}" for l, v in scores), style, body)


def pagespeed_panel(user, token):
    with open(os.environ.get("LIGHTHOUSE_JSON", "lighthouse.json"), encoding="utf-8") as f:
        return render_pagespeed(lighthouse_scores(json.load(f)))


def now_panel(user, token):
    return render(fetch(user, token))


PANELS = {"now.svg": now_panel, "calendar.svg": calendar_panel,
          "languages.svg": languages_panel, "pagespeed.svg": pagespeed_panel}


def main():
    user, token = os.environ.get("GH_USER", "Zureor"), os.environ.get("GITHUB_TOKEN")
    ok = 0
    for name, build in PANELS.items():
        try:
            svg = build(user, token)
        except Exception as e:  # keep the last good panel
            print(f"now.py: {name} skipped: {e}", file=sys.stderr)
            continue
        with open(os.path.join(ASSETS, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(svg)
        ok += 1
    if not ok:
        sys.exit(1)

if __name__ == "__main__":
    main()
