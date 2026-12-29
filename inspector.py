"""
inspector.py - "Behind the Scenes" walkthrough for the steganography project.

It runs the REAL hide / send / receive / reveal pipeline on the user's own
data and records what happens at every stage (real values, not a mock-up):

  1. Hashing          SHA-256 fingerprint of the input
  2. Compression      zlib (DEFLATE)
  3. Packaging        header + CRC32 integrity check
  4. Key derivation   password -> SHA-256 -> pseudo-random pixel order
  5. Whitening        XOR with a SHA-256 keystream (stream-cipher idea)
  6. LSB embedding    bit-by-bit change of colour values
  7. Lossless save    PNG
  8. Network          real TCP transfer on localhost (sockets, segments)
  9. Integrity        receiver recomputes SHA-256 and compares
 10. Extraction       receiver reveals the data with the key
 11. Eavesdropper     what someone sniffing the traffic would get

No GUI code here, so it can be tested without a screen.
"""

import hashlib
import json
import os
import socket
import struct
import tempfile
import threading
import zlib
from itertools import islice

from PIL import Image

import stego

MSS = 1460            # typical TCP payload per segment on Ethernet
CHANNELS = "RGB"


def _hex(data, n=12):
    shown = data[:n].hex(" ")
    return shown + (" ..." if len(data) > n else "")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _short(h):
    return h[:16] + "..." + h[-8:]


# --------------------------------------------------------------------------
# Real TCP transfer on localhost
# --------------------------------------------------------------------------
def _tcp_transfer(png_bytes, tamper):
    """
    Send png_bytes from a 'sender' to a 'receiver' over a real TCP socket.
    Protocol: 8-byte length | 32-byte SHA-256 | body.
    If tamper is True, one byte is flipped 'in transit' after the hash was made.
    Returns (sender_log, receiver_log, received_bytes, hash_ok).
    """
    s_log, r_log = [], []
    state = {}

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    server.settimeout(10)
    port = server.getsockname()[1]
    r_log.append(f"Receiver: listening on 127.0.0.1:{port} (TCP)")

    def receiver():
        try:
            conn, addr = server.accept()
            conn.settimeout(10)
            r_log.append(f"Receiver: connection accepted from port {addr[1]} "
                         f"(TCP 3-way handshake SYN / SYN-ACK / ACK is done by the OS)")

            def read_exact(n):
                buf = bytearray()
                while len(buf) < n:
                    chunk = conn.recv(min(MSS, n - len(buf)))
                    if not chunk:
                        raise ConnectionError("connection closed early")
                    buf.extend(chunk)
                return bytes(buf)

            length = struct.unpack(">Q", read_exact(8))[0]
            digest = read_exact(32)
            r_log.append(f"Receiver: header says {length} bytes, "
                         f"expected SHA-256 {_short(digest.hex())}")
            body = read_exact(length)
            r_log.append(f"Receiver: got all {len(body)} bytes")
            state["body"] = body
            state["digest"] = digest
            conn.close()
        except Exception as exc:  # report, do not crash the GUI
            r_log.append(f"Receiver: error - {exc}")
        finally:
            server.close()

    thread = threading.Thread(target=receiver, daemon=True)
    thread.start()

    digest = hashlib.sha256(png_bytes).digest()
    wire = bytearray(png_bytes)
    if tamper:
        wire[len(wire) // 2] ^= 0x01        # one flipped bit somewhere in transit
    try:
        client = socket.create_connection(("127.0.0.1", port), timeout=10)
        s_log.append(f"Sender:   connected to 127.0.0.1:{port} "
                     f"(from local port {client.getsockname()[1]})")
        client.sendall(struct.pack(">Q", len(png_bytes)) + digest)
        segments = 0
        for i in range(0, len(wire), MSS):
            client.sendall(bytes(wire[i:i + MSS]))
            segments += 1
        client.close()
        s_log.append(f"Sender:   sent {len(wire)} bytes in about {segments} "
                     f"segments of up to {MSS} bytes")
        if tamper:
            s_log.append("Attacker: flipped ONE bit in the middle of the data "
                         "while it was travelling")
    except OSError as exc:
        s_log.append(f"Sender:   error - {exc}")
    thread.join(timeout=15)

    body = state.get("body", b"")
    ok = bool(body) and hashlib.sha256(body).digest() == state.get("digest")
    return s_log, r_log, body, ok


# --------------------------------------------------------------------------
# The walkthrough
# --------------------------------------------------------------------------
def walkthrough(cover_path, data, name, is_file, password=None, tamper=False):
    """
    Return a list of steps: (title, concept, [lines], viz_dict).
    Nothing is written next to the user's files (a temp folder is used).
    """
    password = stego._clean_password(password)
    steps = []

    img = stego._load_rgb(cover_path)
    w, h = img.size
    raw = bytearray(img.tobytes())
    original_raw = bytes(raw)

    # 1 ---------------------------------------------------------------- hash
    fingerprint = _sha(data)
    steps.append((
        "1. Fingerprint the input  (hashing)",
        "A hash function turns any data into a fixed-size fingerprint. It is "
        "one-way and changing even one bit changes the whole hash.",
        [f"Input: {'file ' + repr(name) if is_file else 'text message'}, {len(data)} bytes",
         f"First bytes (hex): {_hex(data)}",
         f"SHA-256: {_short(fingerprint)}",
         "We will compare against this at the very end."],
        {"kind": "hash", "digest": hashlib.sha256(data).digest(),
         "digest2": hashlib.sha256(bytes([data[0] ^ 1]) + data[1:]).digest()},
    ))

    # 2 ---------------------------------------------------------- compression
    packed = zlib.compress(data, 9)
    used = len(packed) < len(data)
    saving = (1 - len(packed) / len(data)) * 100 if data else 0
    steps.append((
        "2. Compress  (zlib / DEFLATE)",
        "Compression removes repetition so less data has to be hidden and "
        "fewer pixels change. It is only kept if it really gets smaller.",
        [f"Before: {len(data)} bytes",
         f"After : {len(packed)} bytes  ({saving:.1f}% smaller)",
         "Decision: " + ("compression USED" if used
                         else "compression SKIPPED (already compact, e.g. zip/jpg)")],
        {"kind": "compress", "before": len(data), "after": len(packed), "used": used},
    ))

    # 3 ------------------------------------------------------------ packaging
    payload = stego._build_payload(data, name, is_file)
    crc = payload[-4:]
    steps.append((
        "3. Package the payload  (header + CRC32 checksum)",
        "A marker and lengths tell the receiver where the data ends. CRC32 is "
        "an error-detecting code: if any bit is damaged, the check fails.",
        [f"Marker      : {payload[:4]!r}  ({_hex(payload[:4])})",
         f"Flags/length: {_hex(payload[4:stego.FIXED_HEADER])}",
         f"File name   : {name!r}" if is_file else "File name   : (none, text message)",
         f"CRC32       : {crc.hex()}",
         f"Total payload to hide: {len(payload)} bytes = {len(payload) * 8} bits"],
        {"kind": "layout", "parts": [
            ("Marker", 4), ("Flags+len", stego.FIXED_HEADER - 4),
            ("Name", len(name.encode("utf-8"))),
            ("Data", len(payload) - stego.OVERHEAD - len(name.encode("utf-8"))),
            ("CRC32", 4)]},
    ))

    # 4 -------------------------------------------------------- key -> order
    total = len(raw)
    thumb = img.copy()
    thumb.thumbnail((230, 150))
    pos_first = list(islice(stego._positions(total, password), 6))
    lines = []
    if password:
        key_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
        lines += [f"Secret key -> SHA-256 : {_short(key_hash)}  (the key itself is never stored)",
                  "The hash seeds a Fisher-Yates shuffle of ALL "
                  f"{total} colour values in the image.",
                  "First 6 places chosen to hold bits:"]
    else:
        lines += ["No key: bits go in order from the top-left corner "
                  "(anyone can find them).",
                  "First 6 places:"]
    for p in pos_first:
        px = p // 3
        lines.append(f"   position {p:>8}  ->  pixel (x={px % w}, y={px // w}), "
                     f"channel {CHANNELS[p % 3]}")
    steps.append((
        "4. Choose WHERE to hide  (key derivation)",
        "A key-derived pseudo-random order means only someone with the same "
        "key knows which pixels carry the data.",
        lines,
        {"kind": "positions", "size": (w, h), "keyed": bool(password),
         "thumb": thumb,
         "points": [((p // 3) % w, (p // 3) // w) for p in
                    islice(stego._positions(total, password),
                           min(len(payload) * 8, 500))]},
    ))

    # 5 ---------------------------------------------------------- whitening
    ks = stego._keystream(password)
    scrambled = stego._xor_stream(payload, ks)
    ks_preview = bytes(a ^ b for a, b in zip(payload[:8], scrambled[:8]))
    steps.append((
        "5. Whiten the bits  (XOR with a keystream)",
        "XOR with a pseudo-random keystream (the idea behind stream "
        "ciphers) makes the hidden bits look like random noise.",
        [f"Payload bytes : {_hex(payload, 8)}",
         f"Keystream     : {_hex(ks_preview, 8)}   (from SHA-256 counter mode)",
         f"After XOR     : {_hex(scrambled, 8)}",
         "Note: this is scrambling, not strong encryption. For real "
         "secrecy, encrypt the file first."],
        {"kind": "xor", "payload": payload[:8], "ks": ks_preview,
         "out": scrambled[:8]},
    ))

    # 6 ---------------------------------------------------------- embedding
    bits = [(scrambled[i // 8] >> (7 - i % 8)) & 1 for i in range(8)]
    lines = ["The last bit (LSB) of a colour value is replaced by one payload bit:"]
    rows = []
    for bit, p in zip(bits, islice(stego._positions(total, password), 8)):
        old = raw[p]
        new = (old & 0xFE) | bit
        px = p // 3
        rows.append((CHANNELS[p % 3], px % w, px // w, old, new, bit))
        lines.append(f"   ({px % w:>4},{px // w:>4}) {CHANNELS[p % 3]}:  "
                     f"{old:08b} ({old:>3})  ->  {new:08b} ({new:>3})   "
                     f"hidden bit = {bit}")
    stego._write_bytes(raw, scrambled, stego._positions(total, password))
    changed = sum(1 for a, b in zip(original_raw, raw) if a != b)
    lines += [f"Whole image: {changed} of {total} colour values changed "
              f"({changed / total * 100:.2f}%), each by exactly 1 out of 255."]
    steps.append((
        "6. Embed the bits  (LSB steganography)",
        "Changing the last bit shifts a colour by at most 1/255, which the "
        "human eye cannot see.",
        lines,
        {"kind": "embed", "rows": rows, "changed": changed, "total": total},
    ))

    # 7 ------------------------------------------------------------ save PNG
    tmp = tempfile.mkdtemp(prefix="stego_walk_")
    sent_path = os.path.join(tmp, "stego.png")
    Image.frombytes("RGB", img.size, bytes(raw)).save(sent_path, format="PNG")
    with open(sent_path, "rb") as fh:
        png_bytes = fh.read()
    steps.append((
        "7. Save losslessly  (PNG)",
        "PNG keeps every pixel exactly. JPEG would round the values and "
        "destroy the hidden bits.",
        [f"File starts with: {_hex(png_bytes, 8)}   (the PNG signature)",
         f"Size on disk: {len(png_bytes)} bytes",
         f"SHA-256 of the stego image: {_short(_sha(png_bytes))}"],
        {"kind": "png", "size": len(png_bytes), "sig": png_bytes[:8]},
    ))

    # 8 ---------------------------------------------------------- network
    s_log, r_log, received, ok = _tcp_transfer(png_bytes, tamper)
    steps.append((
        "8. Send it over the network  (TCP sockets)",
        "TCP splits data into segments, numbers them, and the receiver puts "
        "them back in order. This is a real socket connection on your own "
        "computer (127.0.0.1).",
        r_log[:1] + s_log + r_log[1:],
        {"kind": "network", "segments": -(-len(png_bytes) // MSS),
         "size": len(png_bytes), "tamper": tamper, "mss": MSS},
    ))

    # 9 --------------------------------------------------------- integrity
    got = _sha(received) if received else "(nothing received)"
    lines = [f"Expected SHA-256: {_short(_sha(png_bytes))}",
             f"Received SHA-256: {_short(got) if received else got}"]
    if ok:
        lines.append("MATCH - the image arrived exactly as it was sent.")
    else:
        lines.append("MISMATCH - the data was modified or lost in transit. "
                     "The receiver REJECTS the image.")
        lines.append("One flipped bit gives a completely different hash. "
                     "This is how downloads and TLS detect tampering.")
    steps.append((
        "9. Verify integrity  (hash comparison)",
        "Receiver recomputes the hash and compares. Any change in transit "
        "is detected.",
        lines,
        {"kind": "verify", "ok": ok,
         "expected": hashlib.sha256(png_bytes).digest(),
         "received": hashlib.sha256(received).digest() if received else None},
    ))
    if not ok:
        return steps

    # 10 --------------------------------------------------------- extraction
    recv_path = os.path.join(tmp, "received.png")
    with open(recv_path, "wb") as fh:
        fh.write(received)
    result = stego.reveal(recv_path, password)
    same = result["data"] == data
    steps.append((
        "10. Receiver extracts with the key  (reverse of steps 6-3)",
        "Same key -> same pixel order -> read bits -> undo XOR -> check "
        "marker and CRC32 -> decompress.",
        [f"Recovered: {result['kind']}"
         + (f" {result['name']!r}" if result["kind"] == "file" else ""),
         f"Recovered SHA-256: {_short(_sha(result['data']))}",
         "Round-trip " + ("VERIFIED - identical to the original input."
                          if same else "FAILED - data differs!")],
        {"kind": "extract", "ok": same, "what": result["kind"],
         "name": result["name"], "preview": result["data"][:12]},
    ))

    # 11 ------------------------------------------------------- eavesdropper
    lines = [f"A sniffer on the network sees ordinary PNG bytes: {_hex(png_bytes, 8)}"]
    guesses = [None, "123456"] if password else [None]
    attempts = []
    for g in guesses:
        label = "no key" if g is None else f"wrong key '{g}'"
        try:
            leaked = stego.reveal(recv_path, g)
            attempts.append((label, True))
            lines.append(f"Attacker tries {label}: SUCCESS - leaked "
                         f"{len(leaked['data'])} bytes (this is why a key matters)")
        except stego.StegoError:
            attempts.append((label, False))
            lines.append(f"Attacker tries {label}: 'No hidden data found' "
                         f"- looks like a normal picture")
    steps.append((
        "11. What an eavesdropper gets  (security view)",
        "Without the key the attacker cannot even tell whether a secret "
        "exists. Security through obscurity PLUS a key.",
        lines,
        {"kind": "spy", "attempts": attempts, "sig": png_bytes[:8]},
    ))
    return steps
