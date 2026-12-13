"""python -m joblander [setup | run | preview | auto | dashboard | serve | cv N | fill N]"""

import getpass
import os
import sys
import time

from . import HOME, apply, auto, bot, cv, llm, web
from .config import load_config, load_env, load_json
from .store import Store
from .telegram import Telegram


def setup():
    print("In Telegram, message @BotFather, send /newbot and copy the token it gives you.")
    token = getpass.getpass("Bot token (hidden): ").strip()
    telegram = Telegram(token, 0)
    name = telegram.call("getMe")["username"]
    print(f"Now open https://t.me/{name} and press Start. Waiting...")
    offset = 0
    while True:
        for update in telegram.updates(offset):
            offset = update["update_id"] + 1
            chat = update.get("message", {}).get("chat", {})
            if chat.get("type") != "private":
                continue
            who = chat.get("username") or chat.get("first_name") or "?"
            if input(f"Message from {who}. Is that you? [y/N] ").lower() != "y":
                continue
            fd = os.open(HOME / ".env", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(f"TELEGRAM_BOT_TOKEN={token}\nTELEGRAM_CHAT_ID={chat['id']}\n")
            os.chmod(HOME / ".env", 0o600)
            Telegram(token, chat["id"]).send("joblander is connected.")
            print("Saved to .env. Start it with: python3 -m joblander run")
            return


def main(argv):
    command = argv[0] if argv else "run"
    if command == "setup":
        return setup()
    if command in ("dashboard", "serve"):  # serve: the always-on agent
        return web.serve(int(argv[1]) if len(argv) > 1 else 8765, always=command == "serve")
    if not (HOME / "profile.json").exists():
        sys.exit("No profile yet. Run ./start.sh and finish the setup in your browser.")
    profile, config, store = load_json("profile.json"), load_config(), Store()
    if command == "preview":  # everything except Telegram
        bot.scan(store, profile, config, llm.ask)
        for job in store.with_status("match", 15):
            print(f"\n[{store.ref(job['id'])}] {bot.card(job)}")
        return
    if command == "auto":  # one round of auto mode
        settings = auto.load()
        auto.save({**settings, "last_run": int(time.time())})
        bot.scan(store, profile, config, llm.ask)
        env = load_env()
        if env.get("TELEGRAM_BOT_TOKEN") and env.get("TELEGRAM_CHAT_ID"):
            bot.notify(store, Telegram(env["TELEGRAM_BOT_TOKEN"], env["TELEGRAM_CHAT_ID"]), config)
        if settings["enabled"]:
            print(f"{auto.prepare(store, profile, config, llm.ask, settings)} CVs written")
        return
    if command in ("cv", "fill"):
        ref = int(argv[1])
        job = store.by_ref(ref)
        if not job:
            sys.exit(f"no offer number {ref}")
        if command == "cv":
            pdf, cover, warnings = cv.make(job, ref, profile, config, llm.ask)
            print(pdf, cover, f"check these numbers: {warnings}" if warnings else "", sep="\n\n")
            return
        out = cv.folder(ref)
        pdf = next(out.glob("*.pdf"), None)
        if not pdf:
            sys.exit("make the CV first")
        return apply.open_and_fill(job, profile, pdf, (out / "cover.txt").read_text())
    if command == "run":
        env = load_env()
        if not env.get("TELEGRAM_BOT_TOKEN") or not env.get("TELEGRAM_CHAT_ID"):
            sys.exit("Telegram is not set up. Run: python3 -m joblander setup")
        telegram = Telegram(env["TELEGRAM_BOT_TOKEN"], env["TELEGRAM_CHAT_ID"])
        return bot.run(bot.Bot(store, telegram, profile, config, llm.ask))
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
