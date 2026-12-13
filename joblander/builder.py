"""The CV builder: your general CV, edited in the dashboard and saved to profile.json."""

import json
import os
import re

from . import DATA, HOME, cv

PROFILE = HOME / "profile.json"


def _text(value, limit=200):
    if not isinstance(value, str):
        raise ValueError("text expected")
    return value.strip()[:limit]


def _texts(value, count, limit=200):
    if not isinstance(value, list):
        raise ValueError("list expected")
    return [t for t in (_text(v, limit) for v in value[:count]) if t]


def clean(data):
    """A profile with exactly the fields the rest of joblander reads, or ValueError."""
    if not isinstance(data, dict):
        raise ValueError("profile expected")
    out = {k: _text(data.get(k, "")) for k in ("name", "email", "phone", "location", "website", "languages")}
    if not out["name"] or not out["email"]:
        raise ValueError("name and email are required")
    out["summary"] = _text(data.get("summary", ""), 900)
    out["links"] = _texts(data.get("links", []), 6)
    out["headlines"] = _texts(data.get("headlines", []), 6) or ["Software engineer"]
    out["skills"] = list(dict.fromkeys(_texts(data.get("skills", []), 60, 60)))
    out["experience"] = [
        {k: _text(x.get(k, ""), 400) for k in ("when", "role", "org", "what")}
        for x in data.get("experience", [])[:20] if isinstance(x, dict) and str(x.get("role", "")).strip()
    ]
    projects, used = [], set()
    for p in data.get("projects", [])[:40]:
        if not isinstance(p, dict) or not str(p.get("name", "")).strip():
            continue
        name = _text(p["name"], 80)
        base = re.sub(r"[^a-z0-9]+", "", str(p.get("id") or name).lower()) or "project"
        pid, n = base, 2
        while pid in used:
            pid, n = f"{base}{n}", n + 1
        used.add(pid)
        projects.append({"id": pid, "name": name, "stack": _text(p.get("stack", "")),
                         "bullets": _texts(p.get("bullets", []), 5, 300), "show": bool(p.get("show", True))})
    if not out["skills"]:
        raise ValueError("add at least one skill")
    out["projects"] = projects
    return out


def save(data, path=PROFILE, backup=None):
    profile = clean(data)
    backup = backup or DATA / "profile.backup.json"
    if path.exists():
        backup.parent.mkdir(exist_ok=True)
        backup.write_text(path.read_text())
    partial = path.with_suffix(".tmp")
    partial.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n")
    os.replace(partial, path)
    return profile


def blank():
    empty = {k: "" for k in ("name", "email", "phone", "location", "website", "languages", "summary")}
    return {**empty, **{k: [] for k in ("links", "headlines", "skills", "experience", "projects")}}


def general(profile):
    """Your CV as you arranged it: no AI, the projects you ticked, in your order."""
    return {
        "headline": profile["headlines"][0],
        "summary": profile["summary"],
        "projects": [p for p in profile["projects"] if p.get("show", True)],
        "skills": profile["skills"],
    }


def markup(profile):
    return cv.render(general(profile), profile)


def preview(data):
    """The same page the PDF is printed from, padded to look like A4 on screen."""
    screen = "<style>@media screen { html { background: #fff } body { width: 794px; padding: 38px 53px; box-sizing: border-box } }</style>"
    return markup(clean(data)).replace("</html>", screen + "</html>")


def export(profile, out=None, to_pdf=cv.to_pdf):
    """Write the PDF and return how many pages it has."""
    out = out or DATA / "builder" / "CV.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    to_pdf(markup(profile), out)
    return len(re.findall(rb"/Type\s*/Page\b", out.read_bytes()))
