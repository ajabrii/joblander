"""Scan on a timer, message the good offers, react to your buttons."""

import fcntl
import subprocess
import sys
import threading
import time

from . import DATA, HEADLESS, ROOT, auto, cv, match
from .sources import describe, fetch_all
from .store import Store


def log(message):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), message, flush=True)


def scan(store, profile, config, ask, fetch=fetch_all):
    """Fetch, filter, score. Returns how many offers were scored."""
    DATA.mkdir(exist_ok=True)
    with open(DATA / "scan.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log("a scan is already running")
            return 0
        return _scan(store, profile, config, ask, fetch)


def _scan(store, profile, config, ask, fetch):
    added = store.add(fetch(config["sources"], log=log, options=config))
    log(f"{added} new offers")
    waiting = []
    for job in store.with_status("new"):
        if match.prefilter(job, config):
            waiting.append(job)
        else:
            store.set(job["id"], status="filtered")
    places = [p.lower() for p in config.get("prefer_location", [])]
    waiting.sort(key=lambda j: (any(p in j["location"].lower() for p in places), j["posted"]), reverse=True)
    waiting = waiting[: config.get("score_per_scan", 40)]
    for job in waiting:
        if not job["description"]:
            try:
                job["description"] = describe(job)
                store.set(job["id"], description=job["description"])
            except Exception as error:  # score on the title alone
                log(f"no description for {job['id']}: {type(error).__name__}")
    scored = 0
    try:
        for job, value, reason in match.score(waiting, profile, config, ask):
            status = "match" if value >= config.get("min_score", 65) else "low"
            store.set(job["id"], score=value, reason=reason, status=status)
            scored += 1
    except RuntimeError as error:  # not signed in, or out of credit: the rest wait for the next scan
        log(f"scoring stopped: {error}")
    log(f"{scored} offers scored")
    return scored


def card(job):
    return (
        f"{job['score']}/100  {job['title']}\n"
        f"{job['company']}  |  {job['location'] or 'location not stated'}\n\n"
        f"{job['reason']}\n\n{job['url']}\n(via {job['source']})"
    )


def notify(store, telegram, config):
    for job in store.with_status("match", config.get("max_messages_per_scan", 8)):
        ref = store.ref(job["id"])
        telegram.send(card(job), [("Make CV", f"cv:{ref}"), ("Skip", f"skip:{ref}")])
        store.set(job["id"], status="sent")


class Bot:
    def __init__(self, store, telegram, profile, config, ask, spawn=subprocess.Popen):
        self.store, self.telegram, self.profile = store, telegram, profile
        self.config, self.ask, self.spawn = config, ask, spawn
        self.scan_now = threading.Event()

    def handle(self, update):
        """Only your own chat is obeyed; anyone can find a bot and write to it."""
        query = update.get("callback_query")
        message = query.get("message", {}) if query else update.get("message", {})
        sender = (query or message).get("from", {}).get("id")
        chat = message.get("chat", {}).get("id")
        if str(chat) != self.telegram.chat_id or str(sender) != self.telegram.chat_id:
            return
        if query:
            self.telegram.call("answerCallbackQuery", callback_query_id=query["id"])
            self.button(str(query.get("data", "")))
        else:
            self.command(str(message.get("text", "")).strip().lower())

    def command(self, text):
        if text.startswith("/scan"):
            self.scan_now.set()
            self.telegram.send("Scanning now. Good offers arrive in a few minutes.")
        elif text.startswith("/status"):
            counts = self.store.counts()
            self.telegram.send("\n".join(f"{k}: {v}" for k, v in sorted(counts.items())) or "No offers yet.")
        else:
            self.telegram.send("/scan looks for offers now\n/status shows the counts")

    def button(self, data):
        action, _, ref = data.partition(":")
        job = self.store.by_ref(int(ref)) if ref.isdigit() else None
        if not job:
            return
        if action == "skip":
            self.store.set(job["id"], status="skipped")
        elif action == "done":
            self.store.set(job["id"], status="applied")
            self.telegram.send(f"Marked as applied: {job['title']} at {job['company']}.")
        elif action == "cv":
            self.make_cv(job, int(ref))
        elif action == "fill" and HEADLESS:
            self.telegram.send(f"This server has no screen. Apply here: {job['url']}",
                               [("I applied", f"done:{ref}")])
        elif action == "fill":
            self.spawn([sys.executable, "-m", "joblander", "fill", ref], cwd=ROOT)
            self.telegram.send(
                "Opening the form on your computer. Check every field, then press Submit yourself.",
                [("I submitted it", f"done:{ref}")],
            )

    def make_cv(self, job, ref):
        self.telegram.send(f"Writing a CV for {job['title']} at {job['company']}.")
        try:
            pdf, cover, warnings = cv.make(job, ref, self.profile, self.config, self.ask)
        except Exception as error:
            log(f"cv failed: {error}")
            self.telegram.send("I could not make that CV. Press the button again in a minute.",
                               [("Make CV", f"cv:{ref}")])
            return
        self.store.set(job["id"], status="prepared")
        self.telegram.send_file(pdf, f"CV for {job['company']}")
        note = f"Check before sending, these numbers are not in your profile: {', '.join(warnings)}\n\n" if warnings else ""
        self.telegram.send(
            f"{note}Cover letter:\n\n{cover}",
            [*([] if HEADLESS else [("Fill application", f"fill:{ref}")]), ("I applied", f"done:{ref}"), ("Skip", f"skip:{ref}")],
        )


def run(bot):
    """Forever. Scanning has its own thread so buttons stay responsive."""

    def scanner():
        while True:
            try:
                store = Store()
                scan(store, bot.profile, bot.config, bot.ask)
                notify(store, bot.telegram, bot.config)
                settings = auto.load()
                if settings["enabled"]:
                    auto.prepare(store, bot.profile, bot.config, bot.ask, settings, log=log)
            except Exception as error:
                log(f"scan failed: {error}")
            bot.scan_now.wait(bot.config.get("scan_every_minutes", 180) * 60)
            bot.scan_now.clear()

    threading.Thread(target=scanner, daemon=True).start()
    log("joblander is running")
    offset = 0
    while True:
        try:
            for update in bot.telegram.updates(offset):
                offset = update["update_id"] + 1
                bot.handle(update)
        except Exception as error:
            log(f"telegram: {error}")
            time.sleep(10)
