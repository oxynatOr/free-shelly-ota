"""Take what belongs to the user out of a log before it is posted somewhere.

Two nets: values the tool knows (password, what the YAML and secrets.yaml hold, the device ID) are replaced exactly;
patterns (addresses, folders, file names) catch the rest. It cannot be complete, so the page says to read the result.
"""

from __future__ import annotations

import re

# never private: every Shelly has this address in its own Wi-Fi, and these point at no network
PUBLIC_IPS = {"192.168.33.1", "127.0.0.1", "0.0.0.0", "255.255.255.255"}
MIN_KNOWN = 2           # a single character would hide every letter of the log
WHOLE_WORD = 4          # a shorter value is only replaced where it stands alone ("ab" inside "table" stays)

_PATTERNS = (
    ("token", re.compile(r"(?<=token=)[\w-]+")),
    ("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    # a whole folder, spaces and all: the name of a person or a room can be anywhere in it
    ("folder", re.compile(r"\b[A-Za-z]:[\\/](?:[^\\/:*?\"<>|\r\n']+[\\/])+")),
    ("folder", re.compile(r"(?<![\w:/.])/(?:home|Users|mnt|media|srv|root|work|tmp)/(?:[^/\s'\"]+/)*")),
    ("device ID", re.compile(r"(?P<keep>\bshelly(?:[a-z0-9]*-)?)[0-9a-f]{12}\b", re.I)),
    ("MAC address", re.compile(r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", re.I)),
    ("IP address", re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.]*\d)")),
    ("host name", re.compile(r"\b[\w-]+(?=\.(?:local|lan|home|fritz\.box)\b)")),
    ("Wi-Fi name", re.compile(r"(?<=ssid[=:] )[^\s,;]+|(?<=ssid[=:])[^\s,;'\"]+|(?<=ssid \")[^\"]+|(?<=ssid ')[^']+|(?<=Wi-Fi ')[^']+", re.I)),
)
# a file name of the user's own; names made of a profile ("PlugMG3.zip") say nothing and help a report
_FILE = re.compile(r"(?<![\w.-])([\w.()-]+?)\.(zip|yaml|yml|bin|log)\b")


def _replace(m: re.Match, kind: str, hide) -> str:
    """The match as a placeholder; a part named "keep" says what it is and stays."""
    keep = m.groupdict().get("keep") or ""
    value = m[0][len(keep):]
    return m[0] if value in PUBLIC_IPS else keep + hide(kind, value)


def redact(lines: list[str], known: list[tuple[str, str]] = (), plain_names: set[str] = frozenset()) -> tuple[list[str], dict]:
    """The lines with placeholders like <ip>, and how many different values of each kind were replaced.

    `known` are (kind, value) pairs the tool is sure of; `plain_names` are file stems that stay (profile names).
    """
    found: dict[str, set] = {}
    plain = {n.lower() for n in plain_names} | {"manifest", "secrets", "app", "boot", "bootloader", "firmware", "package"}
    # longest first, so that a value inside another one does not leave a rest behind
    exact = sorted(((k, v) for k, v in known if len(v) >= MIN_KNOWN), key=lambda kv: -len(kv[1]))
    kinds = {}
    for kind, value in exact:
        kinds.setdefault(value, kind)
    # one pass over all values, so that a value cannot match inside a placeholder written for another one
    parts = [(re.escape(v) if len(v) >= WHOLE_WORD else r"(?<![\w])" + re.escape(v) + r"(?![\w])") for v in kinds]
    known_re = re.compile("|".join(parts)) if parts else None

    def hide(kind: str, value: str) -> str:
        found.setdefault(kind, set()).add(value.lower())
        return "<" + kind + ">"

    out = []
    for line in lines:
        if known_re:
            line = known_re.sub(lambda m: hide(kinds[m[0]], m[0]), line)
        for kind, pattern in _PATTERNS:
            line = pattern.sub(lambda m: _replace(m, kind, hide), line)   # noqa: B023  (used before the loop moves on)
        line = _FILE.sub(lambda m: m[0] if m[1].lower() in plain else hide("file name", m[1]) + "." + m[2], line)
        out.append(line)
    return out, {kind: len(values) for kind, values in found.items()}
