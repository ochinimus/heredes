#!/usr/bin/env python3
"""heredes: is a project you use archived or quiet, and which living one can you switch to?"""
import argparse, json, os, re, sys, time, tomllib, urllib.request
from pathlib import Path

__version__ = "0.1.0"
URL = "https://raw.githubusercontent.com/ochinimus/heredes/main/heredes.json"
WEEK = 7 * 86400
SKIP = {"node_modules", ".git", "vendor", "dist", "build", ".venv", "venv", "target", "__pycache__", ".next", "site-packages"}


def cache_file():
    base = os.environ.get("XDG_CACHE_HOME") or (os.environ.get("LOCALAPPDATA") if os.name == "nt" else None) or Path.home() / ".cache"
    return Path(base) / "heredes" / "heredes.json"


def load(path=None, fetch=None):
    """The list: a file you name, the one next to this script, or the one from GitHub, kept for a week."""
    if path:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    beside = Path(__file__).resolve().with_name("heredes.json")
    if beside.exists():
        return json.loads(beside.read_text(encoding="utf-8"))
    kept = cache_file()
    try:
        json.loads(kept.read_text(encoding="utf-8"))["projects"]
        fresh = time.time() - kept.stat().st_mtime < WEEK
    except (OSError, ValueError, KeyError, TypeError):
        kept.unlink(missing_ok=True)
        fresh = False
    if not fresh:
        try:
            raw = (fetch or (lambda: urllib.request.urlopen(URL, timeout=20).read()))()
            json.loads(raw)["projects"]
            kept.parent.mkdir(parents=True, exist_ok=True)
            tmp = kept.with_suffix(".new")
            tmp.write_bytes(raw)
            os.replace(tmp, kept)
        except (OSError, ValueError, KeyError, TypeError) as e:
            if not kept.exists():
                sys.exit(f"heredes: cannot download the list ({type(e).__name__}). Check the connection and try again.")
            print("heredes: no fresh list, using the one from " + time.strftime("%Y-%m-%d", time.localtime(kept.stat().st_mtime)), file=sys.stderr)
    return json.loads(kept.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- what a folder uses

def norm(eco, name):
    name = name.strip().lower()
    return f"{eco}:{re.sub(r'[-_.]+', '-', name) if eco == 'pypi' else name}"


def image(ref):
    """docker.io/library/redis:7@sha256:... -> redis. Images of other registries keep their address."""
    ref = ref.strip().strip("\"'").split("@")[0]
    head, _, last = ref.rpartition("/")
    ref = (head + "/" if head else "") + last.split(":")[0]
    return re.sub(r"^(docker\.io/|index\.docker\.io/)?(library/)?", "", ref)


def repo_of(url):
    m = re.search(r"github\.com[/:]([\w.-]+)/([\w.-]+?)(?:\.git)?(?:[/#?@].*)?$", url or "")
    return f"repo:{m[1]}/{m[2]}".lower() if m else None


def requirement(line):
    line = re.split(r"\s#|^#", line.strip())[0].strip()
    if not line or line.startswith("-"):
        return repo_of(line)
    if "://" in line:
        return repo_of(line)
    m = re.match(r"[A-Za-z0-9][\w.-]*", line)
    return norm("pypi", m[0]) if m else None


def read_package_json(text):
    d = json.loads(text)
    for k in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        part = d.get(k)
        for name, version in (part.items() if isinstance(part, dict) else ()):
            alias = re.match(r"npm:(@?[^@]+)", version) if isinstance(version, str) else None
            yield norm("npm", alias[1] if alias else name)
            if isinstance(version, str) and (repo_of(version) or re.fullmatch(r"(github:)?[\w.-]+/[\w.-]+(#.*)?", version)):
                yield repo_of(version) or "repo:" + version.removeprefix("github:").split("#")[0].lower()


def read_requirements(text):
    for line in text.replace("\\\n", " ").splitlines():
        yield requirement(line)


def read_pyproject(text):
    d = tomllib.loads(text)
    p = d.get("project", {})
    lists = [p.get("dependencies", []), *p.get("optional-dependencies", {}).values(), *d.get("dependency-groups", {}).values(), d.get("build-system", {}).get("requires", [])]
    for l in lists:
        for x in l:
            if isinstance(x, str):
                yield requirement(x)
    poetry = d.get("tool", {}).get("poetry", {})
    for part in [poetry.get("dependencies", {}), poetry.get("dev-dependencies", {}), *[g.get("dependencies", {}) for g in poetry.get("group", {}).values()]]:
        for name in part:
            if name.lower() != "python":
                yield norm("pypi", name)


def read_cargo(text):
    d = tomllib.loads(text)
    parts = [d, d.get("workspace", {}), *d.get("target", {}).values()]
    for part in parts:
        for k in ("dependencies", "dev-dependencies", "build-dependencies"):
            for name, v in part.get(k, {}).items():
                yield norm("crates", v.get("package", name) if isinstance(v, dict) else name)
                if isinstance(v, dict) and v.get("git"):
                    yield repo_of(v["git"])


def read_go_mod(text):
    for m in re.finditer(r"^\s*(?:require\s+)?(github\.com/[\w.-]+/[\w.-]+)\S*\s+v", text, re.M):
        yield "repo:" + m[1][len("github.com/"):].lower()
    for m in re.finditer(r"^\s*(?:require\s+)?gopkg\.in/(?:([\w-]+)/)?([\w-]+)\.v\d+\S*\s+v", text, re.M):
        yield f"repo:{m[1] or 'go-' + m[2]}/{m[2]}".lower()          # gopkg.in/yaml.v3 is github.com/go-yaml/yaml


def read_compose(text):
    for m in re.finditer(r"^\s*(?:-\s*)?image:\s*([^\s#]+)", text, re.M):
        yield "docker:" + image(m[1]).lower()


def read_dockerfile(text):
    for m in re.finditer(r"^\s*FROM\s+(?:--\S+\s+)*(\S+)", text, re.M | re.I):
        yield "docker:" + image(m[1]).lower()


def read_workflow(text):
    for m in re.finditer(r"^\s*(?:-\s*)?uses:\s*[\"']?([\w.-]+/[\w.-]+)", text, re.M):
        yield "repo:" + m[1].lower()


READERS = [
    (lambda p: p.name == "package.json", read_package_json),
    (lambda p: re.fullmatch(r".*requirements.*\.(txt|in)", p.name) or (p.parent.name == "requirements" and p.suffix == ".txt"), read_requirements),
    (lambda p: p.name == "pyproject.toml", read_pyproject),
    (lambda p: p.name == "Cargo.toml", read_cargo),
    (lambda p: p.name == "go.mod", read_go_mod),
    (lambda p: re.fullmatch(r"(docker-)?compose.*\.ya?ml", p.name), read_compose),
    (lambda p: p.name == "Dockerfile" or p.name.startswith("Dockerfile.") or p.suffix == ".dockerfile", read_dockerfile),
    (lambda p: p.suffix in (".yml", ".yaml") and p.parent.name == "workflows", read_workflow),
]


def scan(folder):
    """{"npm:x": ["web/package.json", ...]} for every file that names what the folder uses."""
    used, files = {}, 0
    root = Path(folder)
    for here, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and (not d.startswith(".") or d == ".github"))
        for n in sorted(names):
            p = Path(here) / n
            reader = next((r for test, r in READERS if test(p)), None)
            if not reader or not p.is_file():
                continue
            try:
                keys = list(reader(p.read_text(encoding="utf-8", errors="replace")))
            except (OSError, ValueError, TypeError, AttributeError, RecursionError):      # broken or not what its name says
                print(f"heredes: cannot read {p.relative_to(root)}, left out", file=sys.stderr)
                continue
            files += 1
            for key in keys:
                if key:
                    where = used.setdefault(key, [])
                    if str(p.relative_to(root)) not in where:
                        where.append(str(p.relative_to(root)))
    return used, files


# ---------------------------------------------------------------- the answers

def index(data):
    out = {}
    for p in data["projects"]:
        for key in ["repo:" + p["name"].lower(), *[k.lower() for k in p.get("packages", [])]]:
            out.setdefault(key, p)
    return out


def find(data, word):
    """By owner/name, by link, by package name, or by the name alone."""
    w = word.strip().lower()
    w = (repo_of(w) or "repo:" + w)[5:]
    exact = [p for p in data["projects"] if p["name"].lower() == w or w in {k.lower() for k in p.get("packages", [])}]
    if exact:
        return exact
    same = [p for p in data["projects"] if p["name"].lower().split("/")[1] == w or w in {k.lower().split(":", 1)[1] for k in p.get("packages", [])}]
    return same or [p for p in data["projects"] if len(w) > 2 and w in p["name"].lower()]


def show(p, where=None):
    state = "archived" if p["state"] == "archived" else "quiet"
    lines = [f"{p['name']}  {state}, last change {p['changed']}, {p['stars']:,} stars", f"  {p['what']}"]
    if where:
        lines.insert(1, "  used in " + ", ".join(where[:4]) + (f" and {len(where) - 4} more" if len(where) > 4 else ""))
    if p.get("note"):
        lines.append("  -> " + re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", p["note"]))
    for h in p["heirs"]:
        lines.append(f"  -> {h['name']}  {h['kind']}, last change {h['changed']}, {h['stars']:,} stars\n     {h['why']}\n     https://github.com/{h['name']}")
    if not p["heirs"] and not p.get("note"):
        lines.append("  -> no heir found yet")
    return "\n".join(lines)


def main(argv=None):
    a = argparse.ArgumentParser(prog="heredes", description="Is a project you use archived or quiet, and which living one can you switch to?")
    a.add_argument("name", nargs="*", help="a project, package or link, like watchtower or npm:cross-env")
    a.add_argument("--here", nargs="?", const=".", metavar="FOLDER", help="check everything a folder uses (exit code 1 if something is on the list)")
    a.add_argument("--json", action="store_true", help="for scripts")
    a.add_argument("--list", metavar="FILE", help="use this copy of the list")
    a.add_argument("--version", action="version", version=__version__)
    o = a.parse_args(argv)
    if not o.name and o.here is None:
        a.print_help()
        return 2
    data = load(o.list)
    if o.here is not None:
        if not Path(o.here).is_dir():
            print(f"heredes: {o.here} is not a folder", file=sys.stderr)
            return 2
        used, files = scan(o.here)
        known, hits = index(data), {}
        for key, where in used.items():
            if key in known:
                p = known[key]
                hits.setdefault(p["name"], (p, []))[1].extend(w for w in where if w not in hits[p["name"]][1])
        if o.json:
            print(json.dumps([{**p, "used_in": w} for p, w in hits.values()], indent=2, ensure_ascii=False))
        else:
            print(f"{files} files read, {len(used)} things used, {len(hits)} on the list" + ("" if files else ". Nothing here that heredes can read."))
            for p, w in sorted(hits.values(), key=lambda x: x[0]["name"].lower()):
                print("\n" + show(p, w))
        return 1 if hits else 0
    code, found = 0, []
    for word in o.name:
        r = find(data, word)
        found += [p for p in r if p not in found]
        if not r:
            code = 1
            print(f"{word} is not on the list.", file=sys.stderr)
    if o.json:
        print(json.dumps(found, indent=2, ensure_ascii=False))
    elif found:
        print("\n\n".join(show(p) for p in found))
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        sys.exit(0)
    except KeyboardInterrupt:
        sys.exit(130)
