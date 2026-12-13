"""Find Shellys in the local network: one mDNS question for `_shelly._tcp.local`, standard library only.

Gen2 and later announce that service while they run Shelly's firmware. The question comes from a port of its own, not
5353, and asks for a unicast answer, so no multicast group is joined and another mDNS program on the PC is not in the
way. Only the sender address of an answer is used: an address written inside a packet is never followed.
"""

from __future__ import annotations

import ipaddress
import select
import socket
import struct
import time

GROUP = ("224.0.0.251", 5353)
SERVICE = "_shelly._tcp.local"
MAX_FOUND = 64
PTR = 12


def query() -> bytes:
    name = b"".join(bytes([len(part)]) + part.encode("ascii") for part in SERVICE.split(".")) + b"\0"
    # id 0, no flags, one question; class IN with the "unicast response" bit
    return struct.pack(">6H", 0, 0, 1, 0, 0, 0) + name + struct.pack(">2H", PTR, 0x8001)


def _name(data: bytes, pos: int) -> tuple[str, int]:
    """A name at pos and the position after it. Follows compression pointers, only backwards, so it always ends."""
    labels: list[str] = []
    after, lowest = None, pos
    while True:
        length = data[pos]
        if length & 0xC0 == 0xC0:
            target = (length & 0x3F) << 8 | data[pos + 1]
            if target >= lowest:
                raise ValueError("Bad name pointer.")
            after = pos + 2 if after is None else after
            pos = lowest = target
        elif length & 0xC0:
            raise ValueError("Bad label.")
        elif length == 0:
            return ".".join(labels).lower(), pos + 1 if after is None else after
        else:
            labels.append(data[pos + 1:pos + 1 + length].decode("utf-8", errors="replace"))
            pos += 1 + length


def is_answer(data: bytes) -> bool:
    """Whether a packet is an mDNS response that announces a Shelly service. Anything broken is just not one."""
    try:
        _, flags, questions, answers, authority, additional = struct.unpack_from(">6H", data)
        if not flags & 0x8000:
            return False
        pos = 12
        for _ in range(questions):
            pos = _name(data, pos)[1] + 4
        for _ in range(answers + authority + additional):
            name, pos = _name(data, pos)
            kind, _, _, length = struct.unpack_from(">2HIH", data, pos)
            pos += 10 + length
            if kind == PTR and name == SERVICE and pos <= len(data):      # not a record that was cut off
                return True
    except (ValueError, IndexError, struct.error):
        pass
    return False


def interfaces() -> list[str]:
    """The IPv4 addresses of this PC. A PC on a cable and on Wi-Fi has to ask on both."""
    found = set()
    try:
        found.update(info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
    except OSError:
        pass
    try:                                     # the one with the route; the host name alone misses it on some Linux
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(GROUP)                 # sends nothing, only picks the source address
            found.add(s.getsockname()[0])
    except OSError:
        pass
    return sorted(a for a in found if not a.startswith("127.") and a != "0.0.0.0")


def _local(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return ip.is_private or ip.is_link_local


def search(timeout: float = 3.0, group: tuple = GROUP, addresses: list[str] | None = None) -> list[str]:
    """Ask on every interface and collect who answers within the timeout. Returns their IP addresses, sorted."""
    sockets: list[socket.socket] = []
    problem: OSError | None = None
    try:
        for address in interfaces() if addresses is None else addresses:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.bind((address, 0))
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(address))
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
                s.sendto(query(), group)
            except OSError as e:             # e.g. a VPN interface without multicast: the others still ask
                problem = e
                s.close()
                continue
            sockets.append(s)
        if not sockets:
            raise OSError(f"Cannot search the network: {problem or 'no network connection'}")
        found: set[str] = set()
        start = time.monotonic()
        again = start + 1.0                  # ask twice: a UDP packet can get lost
        while (now := time.monotonic()) < start + timeout and len(found) < MAX_FOUND:
            if again and now >= again:
                again = 0
                for s in sockets:
                    try:
                        s.sendto(query(), group)
                    except OSError:
                        pass
            for s in select.select(sockets, [], [], min(0.2, start + timeout - now))[0]:
                try:
                    data, sender = s.recvfrom(9000)
                except OSError:              # Windows reports an earlier ICMP error here
                    continue
                if is_answer(data) and _local(sender[0]):
                    found.add(sender[0])
        return sorted(found, key=ipaddress.ip_address)
    finally:
        for s in sockets:
            s.close()
