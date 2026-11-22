"""Read an FL Studio project file and print its patterns, notes, and playlist clips as JSON.

Runs in its own Python 3.11 environment with pyflp (see tools/project.py).
"""

import json
import struct
import sys
import warnings
from collections import defaultdict
from pathlib import Path

import pyflp

warnings.simplefilter("ignore")

NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# Event ids in the project file's event stream.
NEW_ARRANGEMENT, CURRENT_ARRANGEMENT, PLAYLIST = 99, 100, 233
# FL Studio 2024+ writes this dword-range event with a 3-byte payload.
SHORT_DWORD = 172
# Playlist clips are 88-byte records. A clip's item index above PATTERN_BASE is a pattern
# (index - PATTERN_BASE); otherwise it is a channel clip. Tracks are numbered down from 500.
CLIP_SIZE, PATTERN_BASE, TRACK_BASE = 88, 20480, 500


def pitch(key: str) -> int:
    name = key.rstrip("-0123456789")
    return int(key[len(name):]) * 12 + NOTES.index(name)


def events(raw: bytes):
    """Yield (event id, payload) for each event in a project file."""
    pos = raw.index(b"FLdt") + 8
    while pos < len(raw):
        event, pos = raw[pos], pos + 1
        if event < 64:
            size = 1
        elif event < 128:
            size = 2
        elif event < 192:
            size = 3 if event == SHORT_DWORD else 4
        else:
            size = shift = 0
            while True:
                byte, pos = raw[pos], pos + 1
                size |= (byte & 0x7F) << shift
                shift += 7
                if byte < 128:
                    break
        yield event, raw[pos:pos + size]
        pos += size


def playlist_tracks(raw: bytes, channels: dict) -> list:
    """Patterns and channel clips on each playlist track of the current arrangement.

    PyFLP cannot parse the playlist of FL Studio 2024+ files, so this reads it from the raw file.
    """
    arrangement, current, blocks = -1, 0, {}
    for event, payload in events(raw):
        if event == NEW_ARRANGEMENT:
            arrangement += 1
        elif event == CURRENT_ARRANGEMENT:
            current = int.from_bytes(payload, "little")
        elif event == PLAYLIST:
            blocks[arrangement] = payload
    tracks = defaultdict(lambda: {"patterns": set(), "channels": set()})
    block = blocks.get(current, b"")
    for start in range(0, len(block), CLIP_SIZE):
        item, track = struct.unpack_from("<6xH4xH", block, start)
        clips = tracks[TRACK_BASE - track]
        if item > PATTERN_BASE:
            clips["patterns"].add(item - PATTERN_BASE)
        else:
            clips["channels"].add(channels.get(item, f"Channel {item}"))
    return [
        {"track": number, **{kind: sorted(ids) for kind, ids in clips.items()}}
        for number, clips in sorted(tracks.items())
    ]


def pattern_notes(project: pyflp.Project, channels: dict) -> list:
    """Each pattern that has notes, with note count and range per channel."""
    result = []
    for pattern in project.patterns:
        keys = defaultdict(list)
        for note in pattern.notes:
            keys[channels.get(note.rack_channel, note.rack_channel)].append(note.key)
        if keys:
            result.append({
                "index": pattern.iid,
                "name": pattern.name or f"Pattern {pattern.iid}",
                "channels": {
                    channel: {
                        "notes": len(k),
                        "lowest": min(k, key=pitch),
                        "highest": max(k, key=pitch),
                    }
                    for channel, k in keys.items()
                },
            })
    return result


def main(path: Path) -> None:
    if path.is_dir():
        path = max(path.rglob("*.flp"), key=lambda p: p.stat().st_mtime)
    project = pyflp.parse(path)
    channels = {c.iid: c.name or f"Channel {c.iid}" for c in project.channels}
    print(json.dumps({
        "file": str(path),
        "tempo": project.tempo,
        "patterns": pattern_notes(project, channels),
        "playlist": playlist_tracks(path.read_bytes(), channels),
    }))


main(Path(sys.argv[1]))
