"""Host-side tests for tools/plug_cal.py against a fake plug."""
import base64
import http.server
import json
import os
import sys
import threading
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import plug_cal  # noqa: E402


class FakePlug(http.server.BaseHTTPRequestHandler):
    log = []
    state = {"sensor/Voltage": 250.0, "sensor/Current": 0.24, "sensor/Power": 48.5, "number/Cal Scale Power": 1.0,
             "number/Cal Scale Voltage": 1.0, "number/Cal Scale Current": 1.0}

    def _auth(self):
        want = "Basic " + base64.b64encode(b"admin:secret").decode()
        if self.headers.get("Authorization") != want:
            self.send_response(401)
            self.end_headers()
            return False
        return True

    def _send(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self._auth():
            return
        path = urllib.parse.unquote(self.path.lstrip("/"))
        if path in self.state:
            v = self.state[path]
            # like the real plug: a number entity sends its value as text, a sensor as a number
            self._send({"id": path, "value": ("%.4f" % v) if path.startswith("number/") else v, "state": str(v)})
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if not self._auth():
            return
        path = urllib.parse.unquote(self.path.lstrip("/"))
        FakePlug.log.append(path)
        if path.startswith("number/") and "/set?value=" in path:
            name, value = path.split("/set?value=")
            self.state[name] = float(value)
        if path == "button/Calibrate Power/press":
            ref = float(FakePlug.log[-2].split("value=")[1])
            self.state["number/Cal Scale Power"] = round(self.state["number/Cal Scale Power"] * ref / self.state["sensor/Power"], 4)
        self._send({})

    def log_message(self, *a):
        pass


def serve():
    srv = http.server.HTTPServer(("127.0.0.1", 0), FakePlug)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_calibrate_sets_target_presses_button_and_reports_scale():
    FakePlug.log.clear()
    srv = serve()
    base = "http://127.0.0.1:%d" % srv.server_address[1]
    lines = []
    before, after = plug_cal.calibrate(base, "power", 41.0, "admin", "secret", out=lines.append)
    srv.shutdown()
    assert FakePlug.log == ["number/Cal Target Power/set?value=41.0", "button/Calibrate Power/press"]
    assert before == 1.0 and abs(after - 41.0 / 48.5) < 1e-3
    assert "power scale" in lines[0]


def test_read_counts_distinct_values_and_wrong_password_fails():
    srv = serve()
    base = "http://127.0.0.1:%d" % srv.server_address[1]
    lines = []
    seen = plug_cal.read_values(base, "admin", "secret", 0.0, step=0.0, out=lines.append)
    assert seen["Power"] == [48.5] and "Power" in "".join(lines)
    try:
        plug_cal.get_value(base, "sensor", "Power", "admin", "wrong")
        raised = False
    except Exception:
        raised = True
    srv.shutdown()
    assert raised


def test_set_scales_sets_the_numbers_and_reports_them():
    FakePlug.log.clear()
    srv = serve()
    base = "http://127.0.0.1:%d" % srv.server_address[1]
    lines = []
    plug_cal.set_scales(base, {"voltage": 0.9186, "power": 0.8649}, "admin", "secret", out=lines.append)
    srv.shutdown()
    assert FakePlug.log == ["number/Cal Scale Voltage/set?value=0.9186", "number/Cal Scale Power/set?value=0.8649"]
    assert "0.9186" in lines[0] and "0.8649" in lines[1]


def test_suggest_scales_uses_sums_and_old_scale():
    rows = [{"plug": {"Voltage": 250.0, "Current": 0.2, "Power": 50.0}, "ref": {"Voltage": 240.0, "Current": 0.2, "Power": 40.0}},
            {"plug": {"Voltage": 250.0, "Current": 2.0, "Power": 500.0}, "ref": {"Voltage": 240.0, "Current": 1.8, "Power": 400.0}},
            {"plug": {"Voltage": 250.0, "Current": 0.0, "Power": 0.0}, "ref": {"Voltage": 240.0, "Current": None, "Power": 0.0}}]
    got = plug_cal.suggest_scales(rows, {"voltage": 1.0, "current": 0.5, "power": 1.0})
    assert got == {"voltage": 0.96, "current": round(0.5 * 2.0 / 2.2, 4), "power": 0.8}


def test_session_reads_asks_and_writes_report(tmp_path):
    FakePlug.state["number/Cal Scale Power"] = 1.0
    srv = serve()
    base = "http://127.0.0.1:%d" % srv.server_address[1]
    answers = iter(["", "", "240,1", "0.19", "40",        # load 1: ready, default label, ref V/A/W
                    "s"])                                  # load 2 skipped
    waits = []
    report = tmp_path / "r.md"
    out = []
    rows, sug = plug_cal.run_session(base, "admin", "secret", [("Lamp", 25), ("Skipped", 10)], "RefPlug", str(report),
                                     seconds=0.0, ask=lambda prompt: next(answers), sleep=waits.append, out=out.append, step=0.0)
    srv.shutdown()
    assert waits == [10, 10, 5]
    assert len(rows) == 1 and rows[0]["label"] == "Lamp" and rows[0]["ref"]["Voltage"] == 240.1
    assert sug["power"] == round(40 / 48.5, 4)
    text = report.read_text(encoding="utf-8")
    assert "| Lamp | 250.000 | 0.240 | 48.500 | 240.1 | 0.19 | 40.0 |" in text
    assert "RefPlug" in text and "<details>" in text and "Skipped" not in text
    assert any("set-scales" in line for line in out)


def test_parse_load():
    assert plug_cal._parse_load("Heater:30") == ("Heater", 30)
    assert plug_cal._parse_load("Heater") == ("Heater", 60)
    assert plug_cal._parse_load("A: b:15") == ("A: b", 15)
