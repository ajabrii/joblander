import json
import os

from . import HOME, ROOT


def load_env(path=HOME / ".env"):
    """KEY=VALUE lines into a dict. Real environment variables win."""
    env = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip().strip("\"'")
    env.update({k: v for k, v in os.environ.items() if k.startswith(("TELEGRAM_", "JOBLANDER_"))})
    return env


def load_json(name):
    path = HOME / name
    return json.loads((path if path.exists() else ROOT / name).read_text())


def load_config(path=HOME / "config.json"):
    """Your settings, or the examples' until the setup wizard has saved yours."""
    source = path if path.exists() else ROOT / "config.example.json"
    return json.loads(source.read_text())
