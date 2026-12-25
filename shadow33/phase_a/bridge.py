"""Single entry to the existing dsh transport and sandbox; no paid inference here."""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "autonomy"))
import shell
import transport


def native():
    return [x for x in transport.patch() if x.get("id") != "repeat-tool-reminder"]


def execute(root, cmd, timeout=10):
    return shell.execute(root, cmd, timeout, readonly=("kit", "source"))
