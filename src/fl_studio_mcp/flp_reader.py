"""Read an FL Studio project file and print its patterns and notes as JSON.

Runs in its own Python 3.11 environment with pyflp (see tools/project.py).
"""

import json
import sys
import warnings
from pathlib import Path

import pyflp

warnings.simplefilter("ignore")
NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def pitch(key: str) -> int:
    name = key.rstrip("-0123456789")
    return int(key[len(name):]) * 12 + NOTES.index(name)


path = Path(sys.argv[1])
if path.is_dir():
    path = max(path.rglob("*.flp"), key=lambda p: p.stat().st_mtime)
project = pyflp.parse(path)
channels = {c.iid: c.name or f"Channel {c.iid}" for c in project.channels}
patterns = []
for pat in project.patterns:
    keys: dict = {}
    for note in pat.notes:
        keys.setdefault(note.rack_channel, []).append(note.key)
    if keys:
        patterns.append({
            "index": pat.iid,
            "name": pat.name or f"Pattern {pat.iid}",
            "channels": {
                channels.get(ch, ch): {
                    "notes": len(k),
                    "lowest": min(k, key=pitch),
                    "highest": max(k, key=pitch),
                }
                for ch, k in keys.items()
            },
        })
print(json.dumps({"file": str(path), "tempo": project.tempo, "patterns": patterns}))
