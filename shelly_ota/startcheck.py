"""What `ota.py` needs before it can import anything else: a new enough Python and PyYAML.

Only the standard library here, and no syntax newer than Python 3.8, so that an old Python gets the sentence and not a traceback.
"""

import importlib.util
import os
import shutil
import sys

from . import MODULE_DIR

MIN_PYTHON = (3, 10)


def _python_command():
    """How to call this Python again in the hint (the launcher on Windows, where `python` may be another one)."""
    if os.name != "nt":
        return "python3"
    return "py -3" if shutil.which("py") else "python"


def problem(version_info=None, find_spec=importlib.util.find_spec):
    """What keeps the tool from starting, with what to do about it; None if nothing does."""
    version_info = sys.version_info if version_info is None else version_info
    if tuple(version_info[:2]) < MIN_PYTHON:
        return ("Python {}.{} or newer is needed, this is {}.{}.{} ({}).\n"
                "Install a current Python from https://www.python.org/downloads/ and run the command again."
                .format(*MIN_PYTHON, *version_info[:3], sys.executable))
    if find_spec("yaml") is None:
        return ('The package PyYAML is missing in this Python ({}). Install it with:\n\n'
                '  {} -m pip install -r "{}"\n'
                .format(sys.executable, _python_command(), MODULE_DIR / "requirements.txt"))
    return None


def require():
    text = problem()
    if text:
        sys.exit("Error: " + text)
