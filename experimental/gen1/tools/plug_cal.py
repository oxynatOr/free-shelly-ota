#!/usr/bin/env python3
"""Helper for the calibration of the Plug S meter (plugs-cali.yaml with the web interface of example-plugs-meter.yaml).

  plug_cal.py read --host H [--seconds 90]      read voltage, current and power for a while; print the distinct values and their mean
  plug_cal.py calibrate voltage|current|power VALUE --host H   set the reference value and press the calibrate button
  plug_cal.py scales --host H                   print the scales and the thresholds
  plug_cal.py set-scales --host H [--voltage F] [--current F] [--power F]   set the scales directly (for example the values worked out from a measurement series)
  plug_cal.py reset --host H                    put all scales back to 1.0 and the thresholds to 0
  plug_cal.py session --host H [--ref-model M] [--load "Name:wait_s" ...] [--report FILE]
                                                guided measurement series: for each load it waits, reads 90 s, asks for the reference
                                                values, and writes a Markdown report (table + raw output) with suggested scales

The guided `session` follows the measurement script that sipe (issue #47) wrote for his own tests (load steps, settling time,
90 s reading, report table for the issue); this is a Python rewrite of that idea.

The plug answers on port 80 with user "admin" and the gen1_ota password (environment variable G1OT_PASSWORD or --password-file).
The addresses use the names of the entities with their capital letters ("/sensor/Power", "/number/Cal Target Power").
Standard library only.
"""
import argparse
import base64
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SENSORS = ("Voltage", "Current", "Power")
QUANTITIES = {"voltage": ("Cal Target Voltage", "Calibrate Voltage", "Cal Scale Voltage", "V"),
              "current": ("Cal Target Current", "Calibrate Current", "Cal Scale Current", "A"),
              "power": ("Cal Target Power", "Calibrate Power", "Cal Scale Power", "W")}
SETTINGS = ("Cal Scale Voltage", "Cal Scale Current", "Cal Scale Power", "Cal Idle Power", "Cal Idle Current", "Cal Max Deviation")


def _request(base: str, method: str, path: str, user: str, password: str, timeout: float = 10.0):
    req = urllib.request.Request(base + urllib.parse.quote(path, safe="/?=&"), method=method, data=b"" if method == "POST" else None)
    token = base64.b64encode(("%s:%s" % (user, password)).encode()).decode()
    req.add_header("Authorization", "Basic " + token)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode()
    return json.loads(body) if body.strip().startswith("{") else body


def get_value(base, kind, name, user, password):
    """The plug sends sensor values as numbers and the value of a number entity as text ("1.0000"); both come back as float."""
    v = _request(base, "GET", "/%s/%s" % (kind, name), user, password)["value"]
    if isinstance(v, str):
        try:
            return float(v)
        except ValueError:
            return float("nan")
    return v


def read_values(base, user, password, seconds, step=4.0, out=print):
    """Poll the three sensors; consecutive equal values count once (the meter refreshes each value only every ~24 s)."""
    seen = {s: [] for s in SENSORS}
    end = time.time() + seconds
    while True:
        for s in SENSORS:
            v = get_value(base, "sensor", s, user, password)
            if v is not None and (not seen[s] or seen[s][-1] != v):
                seen[s].append(v)
        if time.time() >= end:
            break
        time.sleep(step)
    unit = {"Voltage": "V", "Current": "A", "Power": "W"}
    for s in SENSORS:
        vals = seen[s]
        if vals:
            out("%-8s %d values, mean %.3f %s (min %.3f, max %.3f)" % (s, len(vals), statistics.mean(vals), unit[s], min(vals), max(vals)))
        else:
            out("%-8s no value" % s)
    return seen


def calibrate(base, quantity, value, user, password, out=print):
    target, button, scale, unit = QUANTITIES[quantity]
    before = get_value(base, "number", scale, user, password)
    _request(base, "POST", "/number/%s/set?value=%s" % (target, value), user, password)
    _request(base, "POST", "/button/%s/press" % button, user, password)
    time.sleep(1.0)
    after = get_value(base, "number", scale, user, password)
    out("%s scale: %.4f -> %.4f (reference %s %s)" % (quantity, before, after, value, unit))
    if after == before:
        out("The scale did not change: no valid reading yet (put a load on the plug and wait about 30 s), or the deviation is above the limit. See the plug's log.")
    return before, after


def set_scales(base, values, user, password, out=print):
    """values: {"voltage": 0.9186, ...}; sets the 'Cal Scale ...' numbers and prints them as the plug has them afterwards."""
    for quantity, value in values.items():
        name = QUANTITIES[quantity][2]
        _request(base, "POST", "/number/%s/set?value=%s" % (name, value), user, password)
    time.sleep(0.5)
    for quantity in values:
        name = QUANTITIES[quantity][2]
        out("%-20s %.4f" % (name, get_value(base, "number", name, user, password)))

DEFAULT_LOADS = (("No load (relay ON)", 120), ("41 W lamp", 60), ("PC in BIOS", 60),
                 ("Hairdryer (setting 1)", 60), ("Hairdryer (setting 2)", 60))
UNITS = {"Voltage": "V", "Current": "A", "Power": "W"}


def _number(text):
    """A typed reference value ('241,6' or '241.6'); None for an empty or unusable answer."""
    try:
        return float(text.strip().replace(",", "."))
    except ValueError:
        return None


def _fmt(v, digits):
    return "-" if v is None else "%.*f" % (digits, v)


def suggest_scales(rows, current):
    """rows: [{"plug": {"Voltage": mean, ...}, "ref": {"Voltage": value or None, ...}}]; current: {"voltage": scale, ...}.
    The new scale is the old one times (sum of the reference values / sum of the plug values) over all loads that have both.
    Summing weights the big loads, where the reference's resolution matters least. Returns {quantity: new scale}."""
    out = {}
    for quantity, key in (("voltage", "Voltage"), ("current", "Current"), ("power", "Power")):
        plug_sum = ref_sum = 0.0
        for row in rows:
            p, r = row["plug"].get(key), row["ref"].get(key)
            if p is None or r is None or p <= 0 or r <= 0:
                continue
            plug_sum += p
            ref_sum += r
        if plug_sum > 0:
            out[quantity] = round(current.get(quantity, 1.0) * ref_sum / plug_sum, 4)
    return out


def build_report(ref_model, rows, raw_logs, suggestion, current):
    lines = ["### Calibration Test Results",
             "**Setup:** Wall socket -> %s (reference) -> Shelly Plug S Gen1 (ESPHome) -> Load" % ref_model, "",
             "Scales on the plug while measuring: voltage %.4f, current %.4f, power %.4f" % (
                 current.get("voltage", 1.0), current.get("current", 1.0), current.get("power", 1.0)), "",
             "| Load | ESPHome V | ESPHome A | ESPHome W | Ref V (%s) | Ref A | Ref W |" % ref_model,
             "|---|---:|---:|---:|---:|---:|---:|"]
    for row in rows:
        lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            row["label"], _fmt(row["plug"].get("Voltage"), 3), _fmt(row["plug"].get("Current"), 3), _fmt(row["plug"].get("Power"), 3),
            _fmt(row["ref"].get("Voltage"), 1), _fmt(row["ref"].get("Current"), 2), _fmt(row["ref"].get("Power"), 1)))
    lines.append("")
    if suggestion:
        lines.append("Suggested scales (old scale x sum of reference / sum of plug values): " +
                     ", ".join("%s %.4f" % (q, v) for q, v in suggestion.items()))
        lines.append("")
    lines += ["<details>", "<summary>Raw plug_cal.py read outputs</summary>", ""]
    for label, text in raw_logs:
        lines += ["### " + label, "```text", text.strip(), "```", ""]
    lines.append("</details>")
    return "\n".join(lines) + "\n"


def run_session(base, user, password, loads, ref_model, report_path, seconds=90.0, ask=input, sleep=time.sleep, out=print, step=4.0):
    """Guided series. ask(prompt) -> str, sleep(seconds): both injectable for tests. Returns (rows, suggestion)."""
    current = {}
    for quantity, (_t, _b, scale, _u) in QUANTITIES.items():
        try:
            current[quantity] = get_value(base, "number", scale, user, password)
        except (urllib.error.URLError, OSError, KeyError, ValueError):
            current[quantity] = 1.0
    rows, raw_logs = [], []
    for name, wait in loads:
        out("")
        out("=" * 50)
        out("NEXT LOAD: %s" % name)
        if ask("Put the load on the plug, relay ON. Press Enter when ready, 's' to skip: ").strip().lower() == "s":
            continue
        typed = ask("Label (Enter for '%s'): " % name).strip()
        label = typed or name
        remaining = int(wait)
        while remaining > 0:
            out("Waiting for the meter to settle: %d s" % remaining)
            chunk = min(remaining, 10)
            sleep(chunk)
            remaining -= chunk
        out("Reading the plug for %d s. Watch the reference now." % seconds)
        lines = []
        seen = read_values(base, user, password, seconds, step=step, out=lines.append)
        text = "\n".join(lines)
        out(text)
        raw_logs.append((label, text))
        plug = {s: (statistics.mean(seen[s]) if seen[s] else None) for s in SENSORS}
        ref = {}
        out("Reference values at the same time (Enter = no value):")
        for s in SENSORS:
            ref[s] = _number(ask("  Reference %s (%s): " % (s.lower(), UNITS[s])))
        rows.append({"label": label, "plug": plug, "ref": ref})
    suggestion = suggest_scales(rows, current)
    report = build_report(ref_model, rows, raw_logs, suggestion, current)
    with open(report_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(report)
    out("")
    out(report)
    out("Saved to %s. Paste it into the issue." % report_path)
    if suggestion:
        out("To try the suggested scales: python tools/plug_cal.py set-scales --host HOST " +
            " ".join("--%s %.4f" % (q, v) for q, v in suggestion.items()))
    return rows, suggestion


def _parse_load(text):
    name, sep, wait = text.rpartition(":")
    if sep and wait.strip().isdigit():
        return name.strip(), int(wait)
    return text.strip(), 60


def _password(args) -> str:
    if args.password_file:
        return open(args.password_file, encoding="utf-8").read().strip()
    pw = os.environ.get("G1OT_PASSWORD")
    if not pw:
        sys.exit("password missing: set G1OT_PASSWORD or use --password-file")
    return pw


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("read", "calibrate", "scales", "set-scales", "reset", "session"):
        p = sub.add_parser(name)
        p.add_argument("--host", required=True)
        p.add_argument("--port", type=int, default=80)
        p.add_argument("--user", default="admin")
        p.add_argument("--password-file")
        if name == "read":
            p.add_argument("--seconds", type=float, default=90.0)
        if name == "session":
            p.add_argument("--seconds", type=float, default=90.0)
            p.add_argument("--ref-model", default="Shelly Plus Plug S V2")
            p.add_argument("--load", action="append", metavar="NAME[:WAIT_S]",
                           help="a load step, repeatable; the default is no load, lamp, PC, hairdryer 1 and 2 (waits 120/60 s)")
            p.add_argument("--report", default="calibration_report.md")
        if name == "set-scales":
            for q in sorted(QUANTITIES):
                p.add_argument("--" + q, type=float)
        if name == "calibrate":
            p.add_argument("quantity", choices=sorted(QUANTITIES))
            p.add_argument("value", type=float)
    args = ap.parse_args(argv)
    base = "http://%s:%d" % (args.host, args.port)
    pw = _password(args)
    try:
        if args.cmd == "read":
            read_values(base, args.user, pw, args.seconds)
        elif args.cmd == "session":
            loads = [_parse_load(t) for t in args.load] if args.load else list(DEFAULT_LOADS)
            run_session(base, args.user, pw, loads, args.ref_model, args.report, seconds=args.seconds)
        elif args.cmd == "calibrate":
            calibrate(base, args.quantity, args.value, args.user, pw)
        elif args.cmd == "set-scales":
            values = {q: getattr(args, q) for q in sorted(QUANTITIES) if getattr(args, q) is not None}
            if not values:
                sys.exit("give at least one of --voltage, --current, --power")
            set_scales(base, values, args.user, pw)
        elif args.cmd == "scales":
            for n in SETTINGS:
                print("%-20s %s" % (n, get_value(base, "number", n, args.user, pw)))
        else:
            _request(base, "POST", "/button/Reset Calibration/press", args.user, pw)
            print("calibration reset")
    except (urllib.error.URLError, OSError) as err:
        print("no answer from %s (%s). Is the plug up and is your PC in its network?" % (base, err))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
