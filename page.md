[![by ochinimus](https://img.shields.io/badge/by-ochinimus-FF5A4F?style=for-the-badge&labelColor=2B0F2E)](https://ochinimus.app)

# heredes

A project you use was archived? Here is who carries on.

{{COUNT}} popular open source projects that stopped, and {{HEIRS}} living ones to switch to. Every Monday a script asks GitHub how all of them are doing and takes out replacements that stopped too. Last check: {{CHECKED}}.

*heredes* is Latin for heirs.

## Some you may know

{{START}}

All {{COUNT}} are [below](#the-list).

## Check your own project

Python 3.11 or newer.

```
pip install git+https://github.com/ochinimus/heredes
heredes --here
```

```
4 files read, 9 things used, 4 on the list

atlassian/react-beautiful-dnd  archived, last change 2025-08-18, 33,845 stars
  used in web/package.json
  Provides accessible drag-and-drop list reordering for React applications.
  -> hello-pangea/dnd  fork, last change 2026-12-31, 4,060 stars
     The same API for current React, replace the import.
     https://github.com/hello-pangea/dnd
...
```

It reads package.json, requirements files, pyproject.toml, Cargo.toml, go.mod, compose files, Dockerfiles and GitHub workflows. Your files stay on your machine, only the list is downloaded, once a week. The exit code is 1 when something is on the list, so it works in CI.

`heredes watchtower` looks up one project, by name, link or package. `--json` is for scripts.

## How to read the list

- **Stopped** means archived by its owner, or no change for a year. Some of them are simply finished and still work.
- **Switch to** means the same job and a change within the last year. The official successor comes first, then a fork, then other tools.
- Something wrong or missing? [Open an issue](https://github.com/ochinimus/heredes/issues).

## The list

{{CONTENTS}}

{{TABLES}}

## Correct it yourself

Change `heredes.json`, then:

```
python3 refresh.py --page
python3 tests/test_heredes.py
python3 tests/test_refresh.py
```

MIT, see [LICENSE](LICENSE).
