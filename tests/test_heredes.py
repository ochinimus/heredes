import contextlib, io, json, os, sys, tempfile, time, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import heredes as h

DATA = {"projects": [
    {"name": "old/watch", "what": "Updates containers.", "category": "Servers", "state": "archived", "changed": "2025-12-17", "stars": 24535, "lic": "MIT", "packages": ["docker:old/watch"], "heirs": [{"name": "new/watch", "kind": "fork", "why": "Same flags, still updated.", "stars": 900, "changed": "2026-12-20"}]},
    {"name": "Kent/cross-env", "what": "Sets variables.", "category": "Dev", "state": "archived", "changed": "2025-11-01", "stars": 6500, "lic": "MIT", "packages": ["npm:cross-env"], "heirs": []},
    {"name": "go-yaml/yaml", "what": "YAML for Go.", "category": "Dev", "state": "archived", "changed": "2025-04-01", "stars": 7000, "lic": "MIT", "packages": [], "heirs": []},
    {"name": "x/Flask_Old.Mail", "what": "Mail.", "category": "Dev", "state": "quiet", "changed": "2025-04-01", "stars": 700, "lic": "MIT", "packages": ["pypi:flask-old-mail"], "heirs": [], "note": "Moved to [Codeberg](https://codeberg.org/x/y)."},
    {"name": "act/setup-thing", "what": "Action.", "category": "Dev", "state": "archived", "changed": "2025-04-01", "stars": 700, "lic": "MIT", "packages": ["crates:old-crate"], "heirs": []}]}


class Folder:
    def __init__(self, files):
        self.files = files

    def __enter__(self):
        self.t = tempfile.TemporaryDirectory()
        for name, text in self.files.items():
            p = Path(self.t.name, name)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(text if isinstance(text, bytes) else text.encode())
        return self.t.name

    def __exit__(self, *a):
        self.t.cleanup()


def run(*args):
    with Folder({"list.json": json.dumps(DATA)}) as d:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = h.main(["--list", d + "/list.json", *args])
        return code, out.getvalue(), err.getvalue()


def used(files):
    with Folder(files) as d:
        return h.scan(d)[0]


class Find(unittest.TestCase):
    def names(self, w):
        return [p["name"] for p in h.find(DATA, w)]

    def test_every_way_to_name_it(self):
        for w in ("old/watch", "OLD/Watch", "https://github.com/old/watch", "https://github.com/old/watch/issues/5", "git@github.com:old/watch.git", "docker:old/watch", " watch "):
            self.assertEqual(self.names(w), ["old/watch"], w)
        self.assertEqual(self.names("cross-env"), ["Kent/cross-env"])
        self.assertEqual(self.names("npm:cross-env"), ["Kent/cross-env"])

    def test_nothing_is_guessed(self):
        self.assertEqual(self.names("wa"), [])
        self.assertEqual(self.names("redis"), [])
        self.assertEqual(self.names(""), [])

    def test_answers_and_exit_codes(self):
        code, out, _ = run("watch")
        self.assertEqual(code, 0)
        self.assertIn("-> new/watch  fork, last change 2026-12-20", out)
        code, out, err = run("redis")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("redis is not on the list", err)
        self.assertIn("  -> Moved to Codeberg (https://codeberg.org/x/y).", run("flask_old.mail")[1])
        self.assertIn("no heir found yet", run("yaml")[1])
        self.assertEqual(json.loads(run("--json", "watch", "old/watch")[1])[0]["name"], "old/watch")
        self.assertEqual(len(json.loads(run("--json", "watch", "old/watch")[1])), 1)


class Files(unittest.TestCase):
    def test_package_json(self):
        u = used({"package.json": json.dumps({"dependencies": {"cross-env": "^7", "a": "npm:@scope/real@1", "b": "github:Own/Repo#v1", "c": "git+https://github.com/Own/Two.git"}, "devDependencies": {"@x/y": "1"}, "peerDependencies": None})})
        for k in ("npm:cross-env", "npm:@scope/real", "repo:own/repo", "repo:own/two", "npm:@x/y"):
            self.assertIn(k, u)

    def test_python_files(self):
        u = used({"requirements-dev.txt": "Flask_Old.Mail>=1 # c\n# requests\n-r other.txt\n-e git+https://github.com/A/B.git#egg=b\nnumpy[all]==2; python_version<'4'\n\npkg @ https://github.com/C/D/archive/x.zip\n",
                  "pyproject.toml": '[build-system]\nrequires=["setuptools>=77"]\n[project]\ndependencies=["httpx>1"]\n[project.optional-dependencies]\nx=["rich"]\n[dependency-groups]\ndev=["pytest",{include-group="x"}]\n[tool.poetry.dependencies]\npython="^3"\nPendulum="*"\n[tool.poetry.group.t.dependencies]\nblack="*"\n'})
        for k in ("pypi:flask-old-mail", "repo:a/b", "pypi:numpy", "repo:c/d", "pypi:setuptools", "pypi:httpx", "pypi:rich", "pypi:pytest", "pypi:pendulum", "pypi:black"):
            self.assertIn(k, u)
        self.assertNotIn("pypi:python", u)
        self.assertNotIn("pypi:requests", u)

    def test_other_files(self):
        u = used({"Cargo.toml": '[dependencies]\nserde="1"\nmine={package="old-crate",version="1"}\n[target."cfg(unix)".dev-dependencies]\nnix="1"\ng={git="https://github.com/G/H"}\n',
                  "go.mod": "module github.com/me/app\n\ngo 1.24\nrequire github.com/go-yaml/yaml v2.1.0+incompatible\nrequire (\n\tgithub.com/Foo/bar/v3 v3.0.1 // indirect\n\tgopkg.in/yaml.v3 v3.0.1\n)\n",
                  "docker-compose.prod.yml": "services:\n  w:\n    image: \"docker.io/old/watch:1.7@sha256:ab\"\n  r:\n    image: redis:7 # cache\n  p:\n    image: localhost:5000/team/app:1\n#   image: no/no\n",
                  "Dockerfile": "FROM --platform=linux/amd64 library/Node:22 AS b\nRUN x\nfrom old/watch\n",
                  ".github/workflows/ci.yml": "jobs:\n  a:\n    steps:\n      - uses: act/Setup-Thing@v1\n      - uses: ./local\n      - name: x\n        uses: 'a/b/sub@v2'\n"})
        for k in ("crates:serde", "crates:old-crate", "crates:nix", "repo:g/h", "repo:go-yaml/yaml", "repo:foo/bar", "docker:old/watch", "docker:redis", "docker:localhost:5000/team/app", "docker:node", "repo:act/setup-thing", "repo:a/b"):
            self.assertIn(k, u, sorted(u))
        self.assertEqual(used({"go.mod": "require gopkg.in/yaml.v3 v3.0.1 // indirect\nrequire (\n\tgopkg.in/DataDog/dd-trace-go.v1 v1.2.3\n)\nreplace gopkg.in/x.v1 => ./x\n"}), {"repo:go-yaml/yaml": ["go.mod"], "repo:datadog/dd-trace-go": ["go.mod"]})
        self.assertNotIn("repo:me/app", u)
        self.assertNotIn("docker:no/no", u)

    def test_skipped_folders(self):
        self.assertEqual(used({"node_modules/x/package.json": '{"dependencies":{"cross-env":"1"}}', ".cache/requirements.txt": "x"}), {})

    def test_broken_files_do_not_stop_it(self):
        bad = {"package.json": "{", "a/package.json": "[]", "f/package.json": "[" * 100000, "pyproject.toml": "[[[", "g/pyproject.toml": "[project]\noptional-dependencies = []\n", "h/pyproject.toml": "[tool.poetry]\ngroup = []\n", "i/pyproject.toml": "project = 5\n", "Cargo.toml": b"\xff\xfe\x00", "j/Cargo.toml": "dependencies = []\n"}
        fine = {"b/package.json": '{"dependencies":["x"]}', "c/package.json": '{"dependencies":{"x":5}}', "requirements.txt": b"\xff\n===\n", "go.mod": "", "Dockerfile": "FROM\n", "d/package.json": '{"dependencies":{"cross-env":"1"}}'}
        with Folder({**bad, **fine}) as d, contextlib.redirect_stderr(io.StringIO()) as e:
            if hasattr(os, "mkfifo"):
                os.mkfifo(d + "/compose.yaml")          # nobody writes into it: reading would wait for ever
            u, files = h.scan(d)
        self.assertEqual(e.getvalue().count("left out"), len(bad), e.getvalue())
        self.assertEqual(files, len(fine))
        self.assertIn("npm:cross-env", u)
        self.assertIn("npm:x", u)


class Here(unittest.TestCase):
    def test_a_folder(self):
        with Folder({"web/package.json": '{"dependencies":{"cross-env":"7"}}', "api/package.json": '{"devDependencies":{"cross-env":"7"}}', "compose.yaml": "    image: old/watch\n"}) as d:
            code, out, _ = run("--here", d)
            self.assertEqual(code, 1)
            self.assertIn("3 files read, 2 things used, 2 on the list", out)
            self.assertIn("used in " + os.path.join("api", "package.json") + ", " + os.path.join("web", "package.json"), out)
            self.assertEqual({p["name"]: len(p["used_in"]) for p in json.loads(run("--here", d, "--json")[1])}, {"Kent/cross-env": 2, "old/watch": 1})

    def test_clean_empty_and_missing(self):
        with Folder({"package.json": '{"dependencies":{"react":"19"}}'}) as d:
            self.assertEqual(run("--here", d)[0], 0)
        with Folder({}) as d:
            code, out, _ = run("--here", d)
            self.assertEqual(code, 0)
            self.assertIn("Nothing here that heredes can read", out)
        self.assertEqual(run("--here", "/no/such/folder")[0], 2)


class Load(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.old = os.environ.get("XDG_CACHE_HOME"), h.__file__
        os.environ["XDG_CACHE_HOME"] = self.t.name
        h.__file__ = self.t.name + "/heredes.py"

    def tearDown(self):
        h.__file__ = self.old[1]
        os.environ.pop("XDG_CACHE_HOME") if self.old[0] is None else os.environ.__setitem__("XDG_CACHE_HOME", self.old[0])
        self.t.cleanup()

    def test_download_keep_and_fall_back(self):
        calls = []
        good = lambda: calls.append(1) or json.dumps(DATA).encode()
        self.assertEqual(len(h.load(fetch=good)["projects"]), 5)
        h.load(fetch=good)
        self.assertEqual(len(calls), 1)
        os.utime(h.cache_file(), (time.time() - 8 * 86400,) * 2)

        def down():
            raise OSError("no net")
        for bad in (down, lambda: b"<html>", lambda: b'{"x":1}', lambda: b"[]"):
            with contextlib.redirect_stderr(io.StringIO()) as e:
                self.assertEqual(len(h.load(fetch=bad)["projects"]), 5)
            self.assertIn("no fresh list", e.getvalue())
        h.load(fetch=good)
        self.assertEqual(len(calls), 2)
        for broken in ("", "{", "[]", '{"x": 1}'):                 # a kept list that is broken is fetched again
            h.cache_file().write_text(broken)
            self.assertEqual(len(h.load(fetch=good)["projects"]), 5)
        self.assertEqual(len(calls), 6)

    def test_no_list_at_all(self):
        def down():
            raise OSError
        with self.assertRaises(SystemExit) as e:
            h.load(fetch=down)
        self.assertIn("cannot download the list", str(e.exception))


if __name__ == "__main__":
    unittest.main()
