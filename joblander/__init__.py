"""joblander: finds job offers, tells you on Telegram, tailors your CV."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# your profile, settings and offers; a server keeps them on a volume
HOME = Path(os.environ.get("JOBLANDER_HOME") or ROOT)
DATA = HOME / "data"
# no screen here: a server or a container
HEADLESS = bool(os.environ.get("JOBLANDER_HEADLESS"))
