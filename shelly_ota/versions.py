"""Comparing Shelly firmware versions: one place for every rule."""

from __future__ import annotations

import re

_PRERELEASE_RE = re.compile(r"-(alpha|beta|rc)", re.IGNORECASE)


def is_prerelease(version: str) -> bool:
    """True for 2.2.0-beta2, alpha and rc builds. Other tags (1.8.99-plugmg3prod0) are not pre-releases."""
    return bool(_PRERELEASE_RE.search(version))


def version_key(version: str) -> tuple:
    """Sort key: 2.1.0 < 2.2.0-beta1 < 2.2.0-beta2 < 2.2.0 < 2.2.0-prod1.

    A pre-release (alpha, beta, rc) sorts before the release it belongs to; its words and numbers are compared one
    by one (beta2 < beta10). Any other tag after the "-" sorts after the plain release (assumption: no real package
    with such a tag has been seen).
    """
    release, _, tag = version.partition("-")
    numbers = [int(p) if p.isdigit() else 0 for p in release.split(".")]
    while len(numbers) > 1 and numbers[-1] == 0:   # 1.7 and 1.7.0 are the same release
        numbers.pop()
    numbers = tuple(numbers)
    words = tuple((0, int(t)) if t.isdigit() else (1, t.lower()) for t in re.findall(r"\d+|[A-Za-z]+", tag))
    return numbers, not is_prerelease(version), words


def release_numbers(version: str) -> tuple:
    """(2, 1, 0) from '2.1.0'; a part that is not a number counts as 0, so for plain releases only."""
    return tuple(int(p) if p.isdigit() else 0 for p in str(version).split("."))


def core_version(version: str) -> tuple[int, int, int] | None:
    """(2, 2, 0) from '2.2.0-beta2' or '1.8.99-plugmg3prod0'; None if the text does not start with x.y.z."""
    m = re.match(r"(\d+)\.(\d+)\.(\d+)", version or "")
    return (int(m[1]), int(m[2]), int(m[3])) if m else None


def has_layout(device_version: str, first: str) -> bool | None:
    """Whether firmware `device_version` is `first` or later, pre-releases in order (beta1 < beta2 < release).
    None: one of them cannot be read."""
    if core_version(device_version) is None or core_version(first) is None:
        return None
    return version_key(device_version) >= version_key(first)
