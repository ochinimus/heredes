#!/usr/bin/env python3
"""Runs every Monday (.github/workflows/weekly.yml). Asks GitHub how every project and every heir is doing, takes out heirs that stopped, and writes README.md anew.

python3 refresh.py            ask GitHub, needs GITHUB_TOKEN
python3 refresh.py --page     only write the page from heredes.json"""
import datetime as dt, json, os, re, sys, time, urllib.error, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUIET, HEIR = 365, 365          # days without a change: a project counts as quiet, an heir is taken out


def ask(names, post):
    """{name: state or None if gone}, 40 names per question."""
    out = {}
    for i in range(0, len(names), 40):
        part = names[i:i + 40]
        q = "query{" + "".join(f'r{k}:repository(owner:{json.dumps(n.split("/")[0])},name:{json.dumps(n.split("/")[1])}){{nameWithOwner isArchived archivedAt pushedAt stargazerCount licenseInfo{{spdxId}}}}' for k, n in enumerate(part)) + "}"
        d = post(q)
        gone = {e["path"][0] for e in d.get("errors", []) if e.get("type") == "NOT_FOUND" and e.get("path")}
        for k, n in enumerate(part):
            r = (d.get("data") or {}).get(f"r{k}")
            if r is None and f"r{k}" not in gone:
                raise RuntimeError(f"no answer for {n}: {json.dumps(d.get('errors'))[:300]}")
            out[n] = r and {"name": r["nameWithOwner"], "archived": r["isArchived"], "archived_on": (r["archivedAt"] or "")[:10], "changed": r["pushedAt"][:10], "stars": r["stargazerCount"]}
    return out


def github(q):
    for wait in (5, 20, 60, 0):
        try:
            r = urllib.request.Request("https://api.github.com/graphql", json.dumps({"query": q}).encode(), {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Content-Type": "application/json", "User-Agent": "heredes"})
            return json.loads(urllib.request.urlopen(r, timeout=60).read())
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            if not wait:
                raise
            print("trying again:", e, file=sys.stderr)
            time.sleep(wait)


def age(day, today):
    return (today - dt.date.fromisoformat(day)).days


def update(data, state, today):
    """Changes data, returns the news as lines. A project that disappears stays on the list: people still search for it."""
    news = []
    for p in data["projects"]:
        s = state.get(p["name"])
        if s:
            if s["name"].lower() != p["name"].lower():
                news.append(f"{p['name']} is called {s['name']} now")
                data["start"] = [s["name"] if n == p["name"] else n for n in data.get("start", [])]
                p["packages"] = sorted({*p.get("packages", []), "repo:" + p["name"].lower()})
            was = p["state"]
            p.update(name=s["name"], changed=s["changed"], stars=s["stars"])
            if s["archived_on"]:
                p["archived_on"] = s["archived_on"]
            p["state"] = "archived" if s["archived"] else "quiet" if age(s["changed"], today) >= QUIET else "awake"
            if p["state"] != "archived":
                p.pop("archived_on", None)
            if p["state"] != was:
                news.append(f"{p['name']}: {was} -> {p['state']}")
        elif p["state"] != "gone":
            news.append(f"{p['name']}: gone from GitHub")
            p["state"] = "gone"
        keep = []
        for x in p["heirs"]:
            s = state.get(x["name"])
            why = "gone from GitHub" if not s else "archived" if s["archived"] else f"no change since {s['changed']}" if age(s["changed"], today) >= HEIR else ""
            if why:
                news.append(f"{p['name']}: heir {x['name']} taken out, {why}")
            else:
                keep.append({**x, "name": s["name"], "changed": s["changed"], "stars": s["stars"]})
        if p["heirs"] and not keep:
            news.append(f"{p['name']} HAS NO HEIR ANY MORE")
        p["heirs"] = keep
    data["checked"] = today.isoformat()
    return news


def cell(s):
    return re.sub(r"\s+", " ", s or "").replace("|", "\\|").replace("<", "&lt;").strip()


def month(day):
    return dt.date.fromisoformat(day).strftime("%b %Y")


def link(name, among=()):
    """The short name, with its owner where another project in the same row is called the same."""
    short = name.split("/")[1]
    twin = sum(n.split("/")[1].lower() == short.lower() for n in among) > 1
    return f"[{name if twin else short}](https://github.com/{name})"


def page(data, template):
    shown = [p for p in data["projects"] if p["state"] != "awake"]
    cats = {}
    for p in sorted(shown, key=lambda p: -p["stars"]):
        cats.setdefault(p["category"], []).append(p)
    order = sorted(cats, key=lambda c: (c == "Other", c))
    anchor = lambda c: re.sub(r"[^a-z0-9 -]", "", c.lower()).replace(" ", "-")
    out = []
    by = {p["name"]: p for p in shown}
    row = lambda p: [p["name"], *(h["name"] for h in p["heirs"])]
    start = ["| Stopped | Switch to |", "| --- | --- |"] + [f"| **{link(n)}** | {', '.join(link(h['name'], row(by[n])) + (' (fork)' if h['kind'] == 'fork' else '') for h in by[n]['heirs']) or 'nothing yet'} |" for n in data.get("start", []) if n in by]
    for c in order:
        out += [f"## {c}", "", "| Stopped | What it is | Switch to |", "| --- | --- | --- |"]
        for p in cats[c]:
            end = (f"archived {month(p['archived_on'])}" if p.get("archived_on") else f"archived, last change {month(p['changed'])}") if p["state"] == "archived" else "gone from GitHub" if p["state"] == "gone" else f"quiet since {month(p['changed'])}"
            heirs = "<br>".join([cell(p.get("note"))] * bool(p.get("note")) + [f"**{link(h['name'], row(p))}** {cell(h['why'])}" for h in p["heirs"]]) or "nothing yet, [tell us](https://github.com/ochinimus/heredes/issues)"
            out.append(f"| **{link(p['name'])}**<br>{end} | {cell(p['what'])} | {heirs} |")
        out.append("")
    t = template
    for k, v in {"COUNT": f"{len(shown):,}", "HEIRS": f"{len({h['name'] for p in shown for h in p['heirs']}):,}", "CHECKED": dt.date.fromisoformat(data["checked"]).strftime("%-d %B %Y") if os.name != "nt" else data["checked"], "START": "\n".join(start), "CONTENTS": " · ".join(f"[{c}](#{anchor(c)})" for c in order), "TABLES": "\n".join(out).strip()}.items():
        t = t.replace("{{" + k + "}}", v)
    return t


def main(argv):
    f = HERE / "heredes.json"
    data = json.loads(f.read_text(encoding="utf-8"))
    if "--page" not in argv:
        names = sorted({p["name"] for p in data["projects"]} | {h["name"] for p in data["projects"] for h in p["heirs"]})
        news = update(data, ask(names, github), dt.datetime.now(dt.timezone.utc).date())
        text = "\n".join(news) or "nothing changed but numbers"
        print(text)
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text("\n".join("- " + n for n in news) or text, encoding="utf-8")
        f.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (HERE / "README.md").write_text(page(data, (HERE / "page.md").read_text(encoding="utf-8")), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
