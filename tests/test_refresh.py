import copy, datetime as dt, json, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import refresh as r

DAY = dt.date(2027, 1, 4)
S = lambda name, changed="2026-12-30", archived=False, on="", stars=5: {"name": name, "changed": changed, "archived": archived, "archived_on": on, "stars": stars}
H = lambda name: {"name": name, "kind": "same job", "why": "a | b <b>", "stars": 1, "changed": "2026-12-01"}
P = lambda name, state="archived", heirs=(): {"name": name, "what": "Does x.", "category": "Tools", "state": state, "changed": "2025-01-01", "stars": 1, "lic": "MIT", "packages": [], "heirs": list(heirs)}


class Update(unittest.TestCase):
    def go(self, p, **state):
        d = {"checked": "2026-12-31", "projects": [p]}
        return r.update(d, {k.replace("__", "/"): v for k, v in state.items()}, DAY), d["projects"][0]

    def test_states(self):
        self.assertEqual(self.go(P("a/b"), a__b=S("a/b", archived=True, on="2025-02-03"))[1]["archived_on"], "2025-02-03")
        self.assertEqual(self.go(P("a/b"), a__b=S("a/b"))[1]["state"], "awake")
        self.assertEqual(self.go(P("a/b"), a__b=S("a/b", "2026-01-04"))[1]["state"], "quiet")
        self.assertEqual(self.go(P("a/b"), a__b=S("a/b", "2026-01-05"))[1]["state"], "awake")
        news, p = self.go(P("a/b"), a__b=None)
        self.assertEqual((news, p["state"]), (["a/b: gone from GitHub"], "gone"))

    def test_renamed_project_is_still_found(self):
        news, p = self.go(P("a/b"), a__b=S("c/d", archived=True))
        self.assertEqual((p["name"], p["packages"]), ("c/d", ["repo:a/b"]))

    def test_heirs_that_stop(self):
        news, p = self.go(P("a/b", heirs=[H("h/1"), H("h/2"), H("h/3"), H("h/4")]), a__b=S("a/b", archived=True), h__1=S("h/1", archived=True), h__2=None, h__3=S("h/3", "2026-01-04"), h__4=S("h/new", stars=77))
        self.assertEqual([(h["name"], h["stars"]) for h in p["heirs"]], [("h/new", 77)])
        self.assertEqual(len(news), 3)
        self.assertIn("a/b HAS NO HEIR ANY MORE", self.go(P("a/b", heirs=[H("h/1")]), a__b=S("a/b", archived=True), h__1=None)[0])


class Ask(unittest.TestCase):
    def test_gone_is_not_an_error_but_silence_is(self):
        full = {"nameWithOwner": "a/b", "isArchived": True, "archivedAt": "2025-01-02T00:00:00Z", "pushedAt": "2025-01-01T00:00:00Z", "stargazerCount": 3, "licenseInfo": None}
        d = r.ask(["a/b", "c/d"], lambda q: {"data": {"r0": full, "r1": None}, "errors": [{"type": "NOT_FOUND", "path": ["r1"]}]})
        self.assertEqual((d["a/b"]["archived_on"], d["c/d"]), ("2025-01-02", None))
        for bad in ({"errors": [{"type": "RATE_LIMITED"}]}, {"data": {"r0": full, "r1": None}, "errors": [{"type": "FORBIDDEN", "path": ["r1"]}]}, {}):
            with self.assertRaises(RuntimeError):
                r.ask(["a/b", "c/d"], lambda q: bad)

    def test_forty_at_a_time(self):
        sizes = []

        def post(q):
            n = q.count(":repository(")
            sizes.append(n)
            return {"data": {f"r{k}": None for k in range(n)}, "errors": [{"type": "NOT_FOUND", "path": [f"r{k}"]} for k in range(n)]}
        self.assertEqual(len(r.ask([f"a/{i}" for i in range(95)], post)), 95)
        self.assertEqual(sizes, [40, 40, 15])


class List(unittest.TestCase):
    """The list itself: a slip of the hand in heredes.json is found here."""

    def test_every_row(self):
        d = json.loads((Path(r.__file__).parent / "heredes.json").read_text(encoding="utf-8"))
        names = [p["name"] for p in d["projects"]]
        self.assertEqual(len({n.lower() for n in names}), len(names))
        self.assertLessEqual(set(d["start"]), set(names))
        for p in d["projects"]:
            with self.subTest(p["name"]):
                self.assertIn(p["state"], ("archived", "quiet", "awake", "gone"))
                self.assertTrue(p["what"].endswith(".") and p["category"])
                self.assertTrue(all(":" in k for k in p["packages"]), p["packages"])
                for n in (p["name"], *(h["name"] for h in p["heirs"])):
                    self.assertRegex(n, r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
                for x in (p, *p["heirs"]):
                    dt.date.fromisoformat(x["changed"])
                self.assertNotIn(p["name"].lower(), [h["name"].lower() for h in p["heirs"]])
                self.assertTrue(all(h["kind"] in ("successor", "fork", "same job") and h["why"].endswith(".") for h in p["heirs"]))
                self.assertEqual([h["kind"] for h in p["heirs"]], sorted((h["kind"] for h in p["heirs"]), key=["successor", "fork", "same job"].index), "successor first, then forks")


class Page(unittest.TestCase):
    def test_page(self):
        d = {"checked": "2027-01-04", "projects": [P("a/b", heirs=[H("h/1")]), P("c/d", "awake"), P("e/f", "gone"), {**P("g/h", "quiet"), "category": "Other", "note": "Built into Python now."}]}
        t = r.page(d, "{{COUNT}} {{HEIRS}} {{CHECKED}}\n{{CONTENTS}}\n{{TABLES}}")
        self.assertTrue(t.startswith("3 1 4 January 2027\n[Tools](#tools) · [Other](#other)\n"))
        self.assertIn("a \\| b &lt;b>", t)
        self.assertNotIn("c/d", t)
        self.assertIn("quiet since Jan 2025", t)
        self.assertIn("Built into Python now.", t)
        for line in t.splitlines():
            if line.startswith("|"):
                self.assertEqual(line.replace("\\|", "").count("|"), 4, line)

    def test_the_real_list(self):
        f = Path(r.HERE, "heredes.json")
        if not f.exists():
            self.skipTest("no list")
        d = json.loads(f.read_text(encoding="utf-8"))
        names = [p["name"].lower() for p in d["projects"]]
        self.assertEqual(len(names), len(set(names)), "a project stands twice")
        for p in d["projects"]:
            self.assertRegex(p["name"], r"^[\w.-]+/[\w.-]+$")
            self.assertIn(p["state"], ("archived", "quiet", "gone", "awake"))
            self.assertTrue(p["what"].endswith(".") and len(p["what"]) < 160, p["name"])
            self.assertLessEqual(len(p["heirs"]), 3)
            for h in p["heirs"]:
                self.assertNotEqual(h["name"].lower(), p["name"].lower())
                self.assertIn(h["kind"], ("successor", "fork", "same job"))
                self.assertTrue(h["why"].endswith(".") and len(h["why"]) < 170, h["name"])
            for k in p.get("packages", []):
                self.assertRegex(k, r"^(npm|pypi|crates|docker|repo):\S+$")
        page = Path(r.HERE, "README.md").read_text(encoding="utf-8")
        self.assertEqual(page, r.page(d, Path(r.HERE, "page.md").read_text(encoding="utf-8")), "run python3 refresh.py --page")


if __name__ == "__main__":
    unittest.main()
