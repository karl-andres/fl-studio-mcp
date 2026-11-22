"""Read an FL Studio project file and print its patterns, notes, and playlist clips as JSON.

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


def playlist_tracks(raw: bytes, channels: dict) -> list:
    """Clips on each playlist track of the current arrangement, read from the raw file.

    PyFLP cannot parse the playlist of FL Studio 2024+ files (88-byte clip records), so this
    walks the event stream itself. Track numbers are stored counting down from 500. A clip
    with item index above 20480 is a pattern (index - 20480); otherwise it is a channel clip.
    """
    pos = raw.index(b"FLdt") + 8
    arrangement, current, blocks = -1, 0, {}
    while pos < len(raw):
        event = raw[pos]
        pos += 1
        if event < 64:
            pos += 1
        elif event < 128:
            if event == 99:
                arrangement += 1
            elif event == 100:
                current = int.from_bytes(raw[pos:pos + 2], "little")
            pos += 2
        elif event < 192:
            pos += 3 if event == 172 else 4
        else:
            size = shift = 0
            while True:
                byte = raw[pos]
                pos += 1
                size |= (byte & 0x7F) << shift
                shift += 7
                if byte < 128:
                    break
            if event == 233:
                blocks[arrangement] = raw[pos:pos + size]
            pos += size
    tracks: dict = {}
    block = blocks.get(current, b"")
    for i in range(0, len(block) - 87, 88):
        item = int.from_bytes(block[i + 6:i + 8], "little")
        track = tracks.setdefault(500 - int.from_bytes(block[i + 12:i + 14], "little"), set())
        track.add(item - 20480 if item > 20480 else channels.get(item, item))
    return [
        {
            "track": number,
            "patterns": sorted(i for i in items if isinstance(i, int)),
            "channels": sorted(i for i in items if isinstance(i, str)),
        }
        for number, items in sorted(tracks.items())
    ]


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
playlist = playlist_tracks(path.read_bytes(), channels)
result = {"file": str(path), "tempo": project.tempo, "patterns": patterns, "playlist": playlist}
print(json.dumps(result))
