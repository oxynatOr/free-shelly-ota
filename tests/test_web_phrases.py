"""The page of `ota.py web` still reads some messages of the tool (progress, warnings, questions). A reworded message
would change what the page does without any error: these are the words it looks for, checked against the sources.
Failures are not among them, they travel as OtaError.cause."""

import ast
import contextlib
import io
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import ota  # noqa: E402
from shelly_ota import webjob  # noqa: E402
from shelly_ota.errors import OtaError  # noqa: E402

# words the page or webview.py looks for in the output
PHRASES = ("ZIP: ", "The device runs Shelly", "Update target slot: 0", "update target slot could not be read",
           "does not reveal the update target slot", "could not check whether the device can reach", "downloaded the ZIP",
           "the device confirmed it", "Download ", "Done:", "this wipes NVS", "to flash this device", "Type 'yes'",
           "CREDENTIALS IN THE IMAGE")


def said() -> str:
    """Every string of the Python sources; literals that stand side by side are one string, as when they run."""
    strings = []
    for path in [ROOT / "ota.py", *sorted((ROOT / "shelly_ota").glob("*.py"))]:
        if path.name == "webview.py":      # it looks for the words, it does not say them
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.JoinedStr):
                strings.append("".join(str(v.value) for v in node.values if isinstance(v, ast.Constant)))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                strings.append(node.value)
    return "\n".join(strings)


class PhraseTests(unittest.TestCase):
    def test_the_tool_still_says_what_the_page_looks_for(self):
        text = said()
        self.assertEqual([p for p in PHRASES if p not in text], [])

    def test_the_list_holds_only_words_that_are_looked_for(self):
        page = "".join((ROOT / "shelly_ota" / name).read_text(encoding="utf-8") for name in ("webview.py", "web/index.html"))
        # webview.py reads the percentage with a pattern, the page looks for shorter parts of some phrases
        partial = {"Update target slot: 0": "Update target slot: 0",
                   "update target slot could not be read": "update target slot", "Done:": "Done:", "Download ": "Download"}
        self.assertEqual([p for p in PHRASES if partial.get(p, p) not in page], [])


class CauseTests(unittest.TestCase):
    def test_a_job_reports_the_cause_beside_the_message(self):
        def fail(args):
            raise OtaError("worded any way", cause="slot")

        parser = mock.Mock()
        parser.parse_args.return_value = mock.Mock(func=fail, color="never", quiet=True)
        out = io.StringIO()
        with mock.patch.dict(os.environ, {webjob.MARK_ENV: "m"}), mock.patch.object(ota, "build_parser", return_value=parser), \
                mock.patch.object(webjob, "handle_cancel"), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            ota.main()
        self.assertIn('\x1em {"result": {"failed": "slot"}}', out.getvalue())


if __name__ == "__main__":
    unittest.main()
