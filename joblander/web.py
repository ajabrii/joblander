"""The dashboard: serves the built page and a small JSON API.

It shows your applications, so without a password it listens on this machine
only and answers only requests addressed to it. With JOBLANDER_PASSWORD set it
can be reached from elsewhere. Either way it only takes actions sent as JSON by
its own page (another website cannot do that without permission)."""

import base64
import functools
import hmac
import os
import json
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from . import DATA, HEADLESS, ROOT, auto, bot, builder, llm, onboarding
from .config import load_config, load_env
from .store import Store
from .telegram import Telegram

PAGE = ROOT / "dashboard" / "dist"
MATCHED = ("match", "sent", "prepared")


class Jobs:
    """What the dashboard reads and does, without the HTTP part."""

    def __init__(self, store_factory=Store, spawn=subprocess.Popen, folder=DATA / "applications",
                 profile=builder.PROFILE, settings=auto.SETTINGS, config=onboarding.CONFIG,
                 link=None, ask=llm.ask, always=False, password=""):
        self.store_factory, self.spawn, self.folder = store_factory, spawn, folder
        self.profile_path, self.settings_path, self.config_path = profile, settings, config
        self.link, self.ask = link or onboarding.Link(), ask
        self.running = {}
        self.always, self.password = always, password
        self.guessing = threading.Lock()

    def busy(self, key):
        process = self.running.get(key)
        return process is not None and process.poll() is None

    def start(self, key, *args):
        if not self.busy(key):
            self.running[key] = self.spawn([sys.executable, "-m", "joblander", *args], cwd=ROOT)

    def tick(self):
        """Start a round of auto mode when one is due."""
        settings = auto.load(self.settings_path)
        # the always-on agent scans whether or not auto mode writes CVs
        settings["enabled"] = settings["enabled"] or self.always
        if self.profile_path.exists() and auto.due(settings, load_config(self.config_path)):
            self.start("auto", "auto")

    def profile(self):
        if not self.profile_path.exists():
            return builder.blank()
        return json.loads(self.profile_path.read_text())

    def setup(self):
        return {"checks": onboarding.checks(), "hasProfile": self.profile_path.exists(),
                "config": load_config(self.config_path), "telegram": self.link.connected()}

    def read_cv(self, text):
        draft = onboarding.read_cv(text, self.ask, load_config(self.config_path).get("model", "sonnet"))
        return {**builder.blank(), **draft}

    def telegram_step(self, body):
        step = body.get("step")
        if step == "start":
            return {"bot": self.link.start(body.get("token"))}
        if step == "find":
            return {"who": self.link.find()}
        if step == "confirm":
            self.link.confirm()
            return {}
        raise ValueError("unknown step")

    def auto_state(self):
        settings = auto.load(self.settings_path)
        every = load_config(self.config_path).get("scan_every_minutes", 180)
        running = self.busy("auto")
        last = time.strftime("%H:%M", time.localtime(settings["last_run"])) if settings["last_run"] else "not yet"
        if running:
            summary = "Working now: scanning, scoring and writing CVs."
        elif settings["enabled"]:
            summary = (f"Scans every {every // 60 or 1} h and writes CVs for scores of {settings['min_score']}+, "
                       f"up to {settings['cvs_per_day']} a day. Last run: {last}. You still press Submit.")
        elif self.always:
            summary = f"Scanning every {every // 60 or 1} h. Turn on to also write CVs for the best offers. Last run: {last}."
        else:
            summary = "Off. Turn it on to find offers and write CVs while this dashboard is running."
        return {"enabled": settings["enabled"], "running": running, "summary": summary}

    def read(self, ref, name):
        path = self.folder / str(ref) / name
        return path.read_text()[:3000] if path.exists() else ""

    def pdf(self, ref):
        return next((self.folder / str(ref)).glob("*.pdf"), None)

    def offer(self, row):
        ref = row["ref"]
        cv = "writing" if self.busy(f"cv:{ref}") else "ready" if self.pdf(ref) else "none"
        return {
            "ref": ref, "title": row["title"], "company": row["company"],
            "location": row["location"] or "location not stated", "url": row["url"],
            "score": row["score"], "reason": row["reason"] or "", "source": row["source"],
            "posted": row["posted"] or "", "status": row["status"], "cv": cv,
            "cvUrl": f"/api/cv/{ref}" if cv == "ready" else "",
            "canFill": not HEADLESS,
            "cover": self.read(ref, "cover.txt") if cv == "ready" else "",
            "warning": self.read(ref, "warnings.txt") if cv == "ready" else "",
        }

    def data(self):
        store = self.store_factory()
        rows = [dict(r) for r in store.db.execute(
            "SELECT rowid AS ref, * FROM jobs WHERE score IS NOT NULL ORDER BY score DESC, posted DESC")]
        counts = store.counts()
        total = sum(counts.values())
        boards = store.db.execute("SELECT source, COUNT(*) FROM jobs GROUP BY source ORDER BY 2 DESC").fetchall()
        env = load_env()
        offers = [self.offer(r) for r in rows]
        matches = [o for o in offers if o["status"] in MATCHED]
        applied = [o for o in offers if o["status"] == "applied"]
        bands = [0, 0, 0, 0, 0]
        for offer in offers:
            bands[min(offer["score"] // 20, 4)] += 1
        return {
            "stats": {"seen": total, "matches": len(matches), "applied": len(applied),
                      "cvs": len([o for o in matches if o["cv"] == "ready"])},
            "scores": {"labels": ["0-19", "20-39", "40-59", "60-79", "80-100"], "counts": bands},
            "flow": {
                "sources": [{"name": name, "count": n} for name, n in boards],
                "seen": total, "passed": total - counts.get("filtered", 0), "scored": len(offers),
                "waiting": counts.get("new", 0), "matches": len(matches), "applied": len(applied),
                "cvs": len([o for o in matches if o["cv"] == "ready"]),
                "telegram": bool(env.get("TELEGRAM_BOT_TOKEN") and env.get("TELEGRAM_CHAT_ID")),
            },
            "matches": matches,
            "applied": applied,
            "skipped": [o for o in offers if o["status"] == "skipped"],
            "low": [o for o in offers if o["status"] == "low"][:100],
            "auto": self.auto_state(),
            "setup": not self.profile_path.exists(),
            "activity": "Scanning for offers. This takes a few minutes." if self.busy("scan") else "",
        }

    def act(self, action, ref=None):
        if action in ("auto_on", "scan", "cv", "fill") and not self.profile_path.exists():
            raise ValueError("finish the setup first")
        if action in ("auto_on", "auto_off"):
            on = action == "auto_on"
            settings = auto.load(self.settings_path)
            auto.save({**settings, "enabled": on, **({"last_run": 0} if on else {})}, self.settings_path)
            if on:
                self.tick()
            return "Auto mode is on." if on else "Auto mode is off."
        if action == "scan":
            self.start("scan", "preview")
            return "Scan started."
        store = self.store_factory()
        job = store.by_ref(ref) if type(ref) is int else None
        if not job:
            raise ValueError("unknown offer")
        if action == "cv":
            self.start(f"cv:{ref}", "cv", str(ref))
            return "Writing the CV. About a minute."
        if action == "fill":
            if HEADLESS:
                raise ValueError("this server has no screen; open the offer and apply yourself")
            if not self.pdf(ref):
                raise ValueError("make the CV first")
            self.start(f"fill:{ref}", "fill", str(ref))
            return "Opening the form. Check it, then press Submit yourself."
        status = {"applied": "applied", "skip": "skipped", "restore": "sent"}.get(action)
        if not status:
            raise ValueError("unknown action")
        store.set(job["id"], status=status)
        return "Saved."


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, jobs, **kwargs):
        self.jobs = jobs
        super().__init__(*args, directory=str(PAGE), **kwargs)

    def log_message(self, *args):
        pass

    def trusted(self):
        """Same page only; without a password, this machine only."""
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        if origin is not None and urllib.parse.urlsplit(origin).netloc != host:
            return False
        port = self.server.server_address[1]
        return bool(self.jobs.password) or host in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def signed_in(self):
        if not self.jobs.password:
            return True
        kind, _, value = self.headers.get("Authorization", "").partition(" ")
        if kind == "Basic":
            try:
                given = base64.b64decode(value, validate=True).partition(b":")[2]
            except ValueError:
                given = b""
            if hmac.compare_digest(given, self.jobs.password.encode()):
                return True
            with self.jobs.guessing:  # one wrong guess per second, however many connections
                time.sleep(1)
        return False

    def refuse(self):
        """True when the request was turned away."""
        if not self.trusted():
            self.reply(403, {"error": "forbidden"})
        elif not self.signed_in():
            self.reply(401, {"error": "password needed"}, challenge=True)
        else:
            return False
        return True

    def reply(self, status, body, kind="application/json", challenge=False):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if challenge:
            self.send_header("WWW-Authenticate", 'Basic realm="joblander", charset="UTF-8"')
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        # nothing written by a job board can make the page load anything from outside
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                         "font-src 'self' data:; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def do_GET(self):
        if self.refuse():
            return
        if self.path == "/api/data":
            return self.reply(200, self.jobs.data())
        if self.path == "/api/setup":
            return self.reply(200, self.jobs.setup())
        if self.path == "/api/profile":
            return self.reply(200, self.jobs.profile())
        if self.path == "/api/general.pdf":
            pdf = DATA / "builder" / "CV.pdf"
            if not pdf.exists():
                return self.reply(404, {"error": "export it first"})
            return self.reply(200, pdf.read_bytes(), "application/pdf")
        if self.path.startswith("/api/cv/"):
            ref = self.path.removeprefix("/api/cv/")
            pdf = self.jobs.pdf(int(ref)) if ref.isascii() and ref.isdigit() else None
            if not pdf:
                return self.reply(404, {"error": "no CV yet"})
            return self.reply(200, pdf.read_bytes(), "application/pdf")
        return super().do_GET()

    def do_HEAD(self):
        if not self.refuse():
            super().do_HEAD()

    def do_POST(self):
        if self.refuse():
            return
        if self.headers.get("Content-Type") != "application/json":
            return self.reply(403, {"error": "forbidden"})
        routes = {
            "/api/action": lambda b: {"message": self.jobs.act(b.get("action"), b.get("ref"))},
            "/api/preview": lambda b: {"html": builder.preview(b.get("profile"))},
            "/api/profile": lambda b: builder.save(b.get("profile"), self.jobs.profile_path),
            "/api/export": lambda b: {"pages": builder.export(self.jobs.profile())},
            "/api/setup/config": lambda b: onboarding.save_config(b.get("config"), self.jobs.config_path),
            "/api/setup/import": lambda b: {"profile": self.jobs.read_cv(b.get("text"))},
            "/api/setup/telegram": self.jobs.telegram_step,
        }
        if self.path not in routes:
            return self.reply(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 <= length <= 200_000:
                raise ValueError("too large")
            body = json.loads(self.rfile.read(length))
            result = routes[self.path](body)
        except (ValueError, AttributeError, TypeError) as error:
            return self.reply(400, {"error": str(error)})
        except Exception as error:  # Chrome missing or failing while exporting
            return self.reply(500, {"error": f"that failed: {type(error).__name__}"})
        return self.reply(200, result)


def server(port=8765, jobs=None, bind="127.0.0.1"):
    return ThreadingHTTPServer((bind, port), functools.partial(Handler, jobs=jobs or Jobs()))


def listen_to_telegram(jobs):
    """Answer the buttons in your chat once Telegram and a profile are set up."""
    offset = 0
    while True:
        try:
            env = load_env()
            token, chat = env.get("TELEGRAM_BOT_TOKEN"), env.get("TELEGRAM_CHAT_ID")
            if not (token and chat and jobs.profile_path.exists()):
                time.sleep(15)
                continue
            telegram = Telegram(token, chat)
            agent = bot.Bot(Store(), telegram, jobs.profile(), load_config(jobs.config_path), llm.ask)
            for update in telegram.updates(offset):
                offset = update["update_id"] + 1
                agent.handle(update)
            if agent.scan_now.is_set():
                jobs.start("auto", "auto")
        except Exception as error:
            print(f"telegram: {error}", flush=True)
            time.sleep(10)


def serve(port=8765, always=False):
    if not (PAGE / "index.html").exists():
        sys.exit("Build the page first: cd dashboard && npm install && npm run build")
    bind = os.environ.get("JOBLANDER_BIND", "127.0.0.1")
    password = os.environ.get("JOBLANDER_PASSWORD", "")
    if password and len(password) < 8:
        sys.exit("JOBLANDER_PASSWORD needs at least 8 characters.")
    if bind not in ("127.0.0.1", "localhost") and not password:
        sys.exit("Set JOBLANDER_PASSWORD before opening joblander to other machines.")
    jobs = Jobs(always=always, password=password)

    def engine():
        while True:
            try:
                jobs.tick()
            except Exception as error:
                print(f"auto mode: {error}", flush=True)
            time.sleep(30)

    with server(port, jobs, bind) as httpd:
        threading.Thread(target=engine, daemon=True).start()
        if always:
            threading.Thread(target=listen_to_telegram, args=(jobs,), daemon=True).start()
        print(f"Dashboard: http://{bind}:{port}  (Ctrl+C to stop)", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
