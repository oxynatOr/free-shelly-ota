"""Run from ShellyOTA/: python -m unittest discover tests

The mDNS search of `ota.py web`: the packets, and the asking and collecting against a responder on loopback.
"""

import socket
import struct
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shelly_ota import discover, webdata  # noqa: E402


def name(text: str) -> bytes:
    return b"".join(bytes([len(p)]) + p.encode() for p in text.split(".")) + b"\0"


def record(owner: bytes, kind: int, data: bytes) -> bytes:
    return owner + struct.pack(">2HIH", kind, 1, 120, len(data)) + data


def answer(service: str = discover.SERVICE, flags: int = 0x8400) -> bytes:
    """A response as a Shelly sends it: the question repeated, then a PTR that points back into it, and its address."""
    question = name(service) + struct.pack(">2H", discover.PTR, 1)
    ptr = record(b"\xc0\x0c", discover.PTR, b"\x0ashellyplug\xc0\x0c")
    address = record(name("shellyplug.local"), 1, bytes([8, 8, 8, 8]))
    return struct.pack(">6H", 0, flags, 1, 1, 0, 1) + question + ptr + address


class PacketTests(unittest.TestCase):
    def test_the_question_asks_for_a_unicast_answer(self):
        data = discover.query()
        self.assertEqual(struct.unpack_from(">6H", data), (0, 0, 1, 0, 0, 0))
        self.assertIn(name("_shelly._tcp.local"), data)
        self.assertEqual(data[-4:], struct.pack(">2H", 12, 0x8001))

    def test_a_shelly_answer(self):
        self.assertTrue(discover.is_answer(answer()))
        self.assertTrue(discover.is_answer(answer("_Shelly._TCP.local")))

    def test_other_packets(self):
        self.assertFalse(discover.is_answer(answer("_http._tcp.local")))
        self.assertFalse(discover.is_answer(answer(flags=0)))          # a question of someone else
        self.assertFalse(discover.is_answer(discover.query()))

    def test_broken_packets_are_no_answer_and_end(self):
        good = answer()
        ptr_end = good.index(name("shellyplug.local"))      # cut anywhere before: there is no PTR record to see
        for length in range(ptr_end):
            self.assertFalse(discover.is_answer(good[:length]), length)
        header = struct.pack(">6H", 0, 0x8400, 0, 1, 0, 0)
        for bad in (b"\xc0\x0c", b"\x01a\xc0\x0c", b"\xc0\xff", b"\x80abc", b"\x3fshort"):
            self.assertFalse(discover.is_answer(header + bad), bad)


class SearchTests(unittest.TestCase):
    def responder(self, *replies: bytes) -> tuple:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("127.0.0.1", 0))
        sock.settimeout(5)
        self.asked = []

        def serve():
            try:
                data, sender = sock.recvfrom(9000)
                self.asked.append(data)
                for reply in replies:
                    sock.sendto(reply, sender)
            except OSError:
                pass

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        self.addCleanup(sock.close)
        self.addCleanup(thread.join, 5)
        return sock.getsockname()

    def test_who_answers_is_found_once(self):
        group = self.responder(b"noise", answer(), answer())
        found = discover.search(0.5, group=group, addresses=["127.0.0.1"])
        self.assertEqual(found, ["127.0.0.1"])      # the sender, not the 8.8.8.8 written inside
        self.assertEqual(self.asked, [discover.query()])

    def test_nothing_answers(self):
        group = self.responder(answer("_http._tcp.local"))
        self.assertEqual(discover.search(0.3, group=group, addresses=["127.0.0.1"]), [])

    def test_no_network(self):
        with self.assertRaisesRegex(OSError, "Cannot search"):
            discover.search(0.1, addresses=[])

    def test_an_address_outside_the_local_network_is_not_taken(self):
        self.assertTrue(discover._local("192.168.33.1"))
        self.assertTrue(discover._local("169.254.1.2"))
        self.assertFalse(discover._local("8.8.8.8"))

    def test_interfaces_have_no_loopback(self):
        self.assertEqual([a for a in discover.interfaces() if a.startswith("127.")], [])


class FindDevicesTests(unittest.TestCase):
    def test_every_answer_is_read(self):
        read = {"192.168.33.2": {"found": True, "app": "PlugMG3"}, "192.168.33.3": {"found": False, "error": "no"}}
        with mock.patch.object(discover, "search", return_value=list(read)), \
                mock.patch.object(webdata, "read_device", side_effect=read.get):
            devices = webdata.find_devices()
        self.assertEqual([(d["ip"], d["found"]) for d in devices], [("192.168.33.2", True), ("192.168.33.3", False)])

    def test_nobody(self):
        with mock.patch.object(discover, "search", return_value=[]):
            self.assertEqual(webdata.find_devices(), [])


if __name__ == "__main__":
    unittest.main()
