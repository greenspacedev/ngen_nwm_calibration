#!/usr/bin/env python3
"""Build hub/data.json from docs/layers/L*.md and docs/roadmap.md.

The layer docs are the source of truth; the hub page (hub/index.html) only renders this JSON.
Run after editing any layer table:  python3 scripts/hub/build_hub.py
Standard library only.
"""
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAYERS = ROOT / "docs" / "layers"
ROADMAP = ROOT / "docs" / "roadmap.md"
OUT = ROOT / "hub" / "data.json"
REPO = "https://github.com/greenspacedev/ngen_nwm_calibration"

SECTIONS = {"Threads": "threads", "Findings": "findings", "Experiments": "experiments", "Decisions": "decisions"}
ID_RE = re.compile(r"\b([QFXDG]\d+\.\d+|G\d)\b")


def git(*args):
    try:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""


def split_row(line):
    # split a markdown table row on unescaped pipes outside backticks
    cells, cur, tick = [], "", False
    s = line.strip()[1:-1] if line.strip().endswith("|") else line.strip()[1:]
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "`":
            tick = not tick
        if ch == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            cur += "|"
            i += 2
            continue
        if ch == "|" and not tick:
            cells.append(cur.strip())
            cur = ""
        else:
            cur += ch
        i += 1
    cells.append(cur.strip())
    return cells


def tables(text):
    """Yield (heading, [dict rows]) for every table directly under a '## ' or '### ' heading."""
    heading, lines = None, text.splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("## ") or ln.startswith("### "):
            heading = ln.lstrip("#").strip()
        if ln.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip()):
            head = split_row(ln)
            rows = []
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                cells = split_row(lines[i])
                cells += [""] * (len(head) - len(cells))
                rows.append(dict(zip(head, cells)))
                i += 1
            yield heading, rows
            continue
        i += 1


def front_matter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    meta = {}
    if m:
        for ln in m.group(1).splitlines():
            if ":" in ln:
                k, v = ln.split(":", 1)
                meta[k.strip()] = v.strip()
    return meta


def lower_keys(row):
    return {k.lower().replace(" ", "_"): v for k, v in row.items()}


def main():
    # links point at main: layer docs reach main through short PRs from a working branch
    branch = "main"
    commit = git("rev-parse", "--short", "HEAD")
    dirty = bool(git("status", "--porcelain", "--", "docs"))
    layers, items = [], {}
    for path in sorted(LAYERS.glob("L*.md")):
        text = path.read_text()
        meta = front_matter(text)
        lay = {
            "layer": int(meta.get("layer", path.stem[1])),
            "name": meta.get("name", path.stem),
            "question": meta.get("question", ""),
            "done_when": meta.get("done_when", ""),
            "doc": f"{REPO}/blob/{branch}/docs/layers/{path.name}",
        }
        for kind in SECTIONS.values():
            lay[kind] = []
        for heading, rows in tables(text):
            kind = SECTIONS.get(heading)
            if not kind:
                continue
            for r in rows:
                r = lower_keys(r)
                if not r.get("id"):
                    continue
                r["layer"] = lay["layer"]
                r["kind"] = kind
                lay[kind].append(r)
                if r["id"] in items:
                    print(f"WARNING: duplicate id {r['id']} in {path.name}", file=sys.stderr)
                items[r["id"]] = r
        layers.append(lay)

    # links: explicit (thread Links column) plus any ID mentioned in another row's text
    back = {}
    for iid, r in items.items():
        text = " ".join(v for k, v in r.items() if isinstance(v, str) and k != "id")
        refs = sorted(set(ID_RE.findall(text)) - {iid})
        r["refs"] = refs
        for ref in refs:
            back.setdefault(ref, set()).add(iid)
    for iid, r in items.items():
        r["backrefs"] = sorted(back.get(iid, set()))
        missing = [x for x in r["refs"] if x not in items and not re.match(r"^G\d$", x)]
        if missing:
            print(f"WARNING: {iid} refers to unknown {missing}", file=sys.stderr)

    roadmap = {"gates": [], "week": [], "merge_order": ""}
    if ROADMAP.exists():
        rt = ROADMAP.read_text()
        for heading, rows in tables(rt):
            if heading == "Gates":
                roadmap["gates"] = [lower_keys(r) for r in rows]
            elif heading and heading.startswith("This week"):
                roadmap["week_title"] = heading
                roadmap["week"] = [lower_keys(r) for r in rows]
        m = re.search(r"## Merge order[^\n]*\n\n(.*?)(\n## |\Z)", rt, re.S)
        if m:
            roadmap["merge_order"] = " ".join(m.group(1).split())

    data = {
        "built": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "branch": branch,
        "commit": commit + (" + uncommitted docs" if dirty else ""),
        "repo": REPO,
        "methodology": f"{REPO}/blob/{branch}/docs/methodology.md",
        "roadmap_doc": f"{REPO}/blob/{branch}/docs/roadmap.md",
        "layers": layers,
        "roadmap": roadmap,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    n = {k: sum(len(l[k]) for l in layers) for k in SECTIONS.values()}
    print(f"wrote {OUT.relative_to(ROOT)}: {len(layers)} layers, " + ", ".join(f"{v} {k}" for k, v in n.items()))


if __name__ == "__main__":
    main()
