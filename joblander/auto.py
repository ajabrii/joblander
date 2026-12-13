"""Auto mode: scan on a timer and write a CV for every strong match.

It stops there on purpose: it never opens or submits an application."""

import datetime
import json
import os
import time

from . import DATA, cv

SETTINGS = DATA / "auto.json"
DEFAULTS = {"enabled": False, "min_score": 75, "cvs_per_day": 5, "last_run": 0}


def load(path=SETTINGS):
    try:
        saved = json.loads(path.read_text())
    except (OSError, ValueError):
        saved = {}
    return {k: saved.get(k, v) for k, v in DEFAULTS.items()}


def save(settings, path=SETTINGS):
    path.parent.mkdir(exist_ok=True)
    partial = path.with_suffix(".tmp")
    partial.write_text(json.dumps(settings))
    os.replace(partial, path)


def due(settings, config, now=None):
    interval = config.get("scan_every_minutes", 180) * 60
    return bool(settings["enabled"]) and (now or time.time()) - settings["last_run"] >= interval


def made_today(folder):
    today = datetime.date.today()
    return sum(1 for pdf in folder.glob("*/*.pdf")
               if datetime.date.fromtimestamp(pdf.stat().st_mtime) == today)


def prepare(store, profile, config, ask, settings, folder=DATA / "applications", make=cv.make, log=print):
    """CVs for the best matches that have none yet, within today's limit."""
    jobs = [j for status in ("match", "sent") for j in store.with_status(status)
            if j["score"] >= settings["min_score"]]
    written = 0
    for job in sorted(jobs, key=lambda j: j["score"], reverse=True):
        ref = store.ref(job["id"])
        if any((folder / str(ref)).glob("*.pdf")):
            continue
        if made_today(folder) >= settings["cvs_per_day"]:
            break
        try:
            make(job, ref, profile, config, ask)
            written += 1
        except Exception as error:  # one bad offer must not stop the others
            log(f"auto: CV for offer {ref} failed: {error}")
    return written
