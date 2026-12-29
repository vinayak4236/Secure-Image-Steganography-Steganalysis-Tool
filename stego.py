"""
stego.py - Image Steganography using LSB (Least Significant Bit) substitution.

Hides a text message OR ANY FILE (PDF, image, zip, document ...) inside an
image by replacing the last bit of each colour value (R, G, B) of the pixels
with one bit of the hidden data. Changing the last bit alters a colour value
by at most 1 (out of 255), which the human eye cannot notice.

Features
  1. Hide / reveal text (UTF-8) or any file (original name is restored)
  2. Compression (zlib) so larger files fit, and a CRC32 integrity check so
     corrupted data or a wrong key is always detected
  3. Optional SECRET KEY: bits are scattered over pseudo-random positions
     chosen from the key, and scrambled with a keystream
  4. Difference map: shows exactly which pixels were changed
  5. Detection: finds un-keyed hidden data and runs a statistical
     (chi-square) test that can flag heavily embedded images

Hidden data layout (bit by bit, scrambled with the keystream):

  "STG2" | flags(1) | name length(2) | stored length(4) | name | data | CRC32(4)

  flags: 1 = it is a file (not text), 2 = data is zlib-compressed

Usage (command line):
    python stego.py hide    -i cover.png -o out.png -m "Meet at 5 PM" [-p KEY]
    python stego.py hide    -i cover.png -o out.png -f report.pdf    [-p KEY]
    python stego.py reveal  -i out.png [-p KEY] [-d FOLDER]
    python stego.py capacity -i cover.png
    python stego.py compare -a cover.png -b out.png [-d diff.png]
    python stego.py detect  -i out.png

Requires: Python 3.8+ and Pillow  (pip install pillow)
"""

import argparse
import hashlib
import math
import os
import re
import struct
import sys
import zlib
from collections import Counter

from PIL import Image, ImageFilter

MAGIC = b"STG2"
_FIXED_STRUCT = ">BHI"                      # flags, name length, stored length
FIXED_HEADER = len(MAGIC) + struct.calcsize(_FIXED_STRUCT)   # 11 bytes
CRC_BYTES = 4
OVERHEAD = FIXED_HEADER + CRC_BYTES          # 15 bytes (plus the file name)
BITS_PER_BYTE = 8

FLAG_FILE = 1
FLAG_COMPRESSED = 2
KNOWN_FLAGS = FLAG_FILE | FLAG_COMPRESSED

MAX_NAME_BYTES = 255
MAX_FILE_BYTES = 64 * 1024 * 1024            # refuse to read bigger files
MAX_OUTPUT_BYTES = 64 * 1024 * 1024          # refuse to inflate bigger data

# Chi-square p value: about 0 for a normal image; an image whose LSBs were
# filled with random-looking data gives a clearly larger value.
SUSPICIOUS_P = 0.05


class StegoError(Exception):
    """Raised for any expected problem (bad image, data too big, ...)."""


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _load_rgb(path):
    """Open an image and return it as an RGB image (alpha/palette removed)."""
    try:
        with Image.open(path) as img:
            img.load()
            return img.convert("RGB")
    except FileNotFoundError:
        raise StegoError(f"File not found: {path}")
    except Exception as exc:  # unreadable / not an image
        raise StegoError(f"Cannot open '{path}' as an image: {exc}")


def capacity_bytes(img):
    """
    Guaranteed room (bytes) for hidden data in this image, not counting
    compression and the file name. Compressible data can be larger.
    """
    width, height = img.size
    total_bits = width * height * 3  # one bit per colour channel
    return max(0, total_bits // BITS_PER_BYTE - OVERHEAD)


def safe_filename(name):
    """Make a file name safe to save: no folders, no illegal characters."""
    name = str(name).replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return name or "extracted_file"


def unique_path(folder, name):
    """Return a path in `folder` that does not exist yet (adds ' (1)', ' (2)')."""
    base, ext = os.path.splitext(name)
    candidate = os.path.join(folder, name)
    n = 1
    while os.path.exists(candidate):
        candidate = os.path.join(folder, f"{base} ({n}){ext}")
        n += 1
    return candidate


def save_extracted_file(name, data, folder="."):
    """Save revealed file data into `folder` without overwriting anything."""
    try:
        os.makedirs(folder, exist_ok=True)
        path = unique_path(folder, safe_filename(name))
        with open(path, "wb") as fh:
            fh.write(data)
    except OSError as exc:
        raise StegoError(f"Cannot save the file: {exc}")
    return path


def _keyed_positions(total, password):
    """
    Yield the numbers 0..total-1 in a pseudo-random order that depends only on
    `password` (a Fisher-Yates shuffle driven by SHA-256, so the order is the
    same on every computer and every Python version). Every position is
    produced exactly once, so no bit is ever written twice.
    Only as many positions as are consumed get computed (fast for short data).
    """
    key = hashlib.sha256(password.encode("utf-8")).digest()
    swapped = {}  # sparse record of the positions that were swapped so far
    counter = 0
    block = b""
    idx = 0
    for i in range(total):
        if idx + 4 > len(block):
            block = hashlib.sha256(key + counter.to_bytes(8, "big")).digest()
            counter += 1
            idx = 0
        r = int.from_bytes(block[idx:idx + 4], "big")
        idx += 4
        j = i + r % (total - i)
        vi = swapped.pop(i, i)
        if j == i:
            yield vi
        else:
            vj = swapped.get(j, j)
            swapped[j] = vi
            yield vj


def _keystream(password):
    """
    Endless stream of pseudo-random bytes derived from the password (or from a
    fixed default if there is none). The payload is XOR-ed with it before
    hiding, so the hidden bits look like random noise instead of text.
    """
    key = hashlib.sha256(("stego-whitening:" + (password or "")).encode("utf-8")).digest()
    counter = 0
    while True:
        block = hashlib.sha256(key + counter.to_bytes(8, "big")).digest()
        counter += 1
        for b in block:
            yield b


def _xor_stream(data, ks):
    """XOR `data` with the next len(data) bytes of the keystream `ks`."""
    return bytes(b ^ next(ks) for b in data)


def _positions(total, password=None):
    """Iterator of channel-value positions: in order, or key-scrambled."""
    if password:
        return _keyed_positions(total, password)
    return iter(range(total))


def _write_bytes(raw, data, positions):
    """Write `data` into the LSBs of `raw` (a bytearray) at the given positions."""
    for byte in data:
        for shift in range(7, -1, -1):  # most significant bit first
            pos = next(positions)
            raw[pos] = (raw[pos] & 0xFE) | ((byte >> shift) & 1)


def _read_bytes(raw, count, positions):
    """Read `count` bytes out of the LSBs of `raw` at the given positions."""
    out = bytearray()
    for _ in range(count):
        value = 0
        for _ in range(8):
            value = (value << 1) | (raw[next(positions)] & 1)
        out.append(value)
    return bytes(out)


def _clean_password(password):
    """Empty / None password means 'no key'."""
    if password is None:
        return None
    if not isinstance(password, str):
        raise StegoError("The secret key must be text.")
    return password if password != "" else None


# --------------------------------------------------------------------------
# Payload building / parsing
# --------------------------------------------------------------------------
def _build_payload(data, name, is_file):
    """Pack data (+ name, flags, CRC) into the bytes that get hidden."""
    flags = FLAG_FILE if is_file else 0
    body = data
    packed = zlib.compress(data, 9)
    if len(packed) < len(data):  # only keep compression if it really helps
        body = packed
        flags |= FLAG_COMPRESSED
    name_bytes = name.encode("utf-8")
    if len(name_bytes) > MAX_NAME_BYTES:
        raise StegoError("The file name is too long (limit 255 bytes).")
    core = struct.pack(_FIXED_STRUCT, flags, len(name_bytes), len(body)) + name_bytes + body
    crc = struct.pack(">I", zlib.crc32(core) & 0xFFFFFFFF)
    return MAGIC + core + crc


def _extract_from_raw(raw, password):
    """
    Read the hidden payload out of raw image bytes.
    Returns {"kind": "text"|"file", "name": str, "data": bytes}.
    """
    available = len(raw) // BITS_PER_BYTE
    if available < OVERHEAD:
        raise StegoError("Image is too small to contain hidden data.")

    positions = _positions(len(raw), password)
    ks = _keystream(password)
    fixed = _xor_stream(_read_bytes(raw, FIXED_HEADER, positions), ks)
    if fixed[: len(MAGIC)] != MAGIC:
        if password:
            raise StegoError(
                "No hidden data found. The secret key is wrong, or the "
                "image has nothing hidden / was edited or saved as JPEG."
            )
        raise StegoError(
            "No hidden data found. If a secret key was used, enter it. "
            "Otherwise the image has nothing hidden or was edited / saved as JPEG."
        )

    flags, name_len, stored_len = struct.unpack(_FIXED_STRUCT, fixed[len(MAGIC):])
    if flags & ~KNOWN_FLAGS or FIXED_HEADER + name_len + stored_len + CRC_BYTES > available:
        raise StegoError("Hidden data is corrupted (header is invalid).")

    rest = _xor_stream(_read_bytes(raw, name_len + stored_len + CRC_BYTES, positions), ks)
    core = fixed[len(MAGIC):] + rest[:-CRC_BYTES]
    (crc,) = struct.unpack(">I", rest[-CRC_BYTES:])
    if zlib.crc32(core) & 0xFFFFFFFF != crc:
        raise StegoError("Hidden data is corrupted (integrity check failed).")

    try:
        name = rest[:name_len].decode("utf-8")
    except UnicodeDecodeError:
        raise StegoError("Hidden data is corrupted (bad file name).")
    data = rest[name_len:name_len + stored_len]

    if flags & FLAG_COMPRESSED:
        try:
            inflater = zlib.decompressobj()
            data = inflater.decompress(data, MAX_OUTPUT_BYTES)
            if inflater.unconsumed_tail:
                raise StegoError("Hidden data is too large to extract safely.")
        except zlib.error:
            raise StegoError("Hidden data is corrupted (cannot decompress).")

    return {"kind": "file" if flags & FLAG_FILE else "text", "name": name, "data": data}


# --------------------------------------------------------------------------
# Core functions
# --------------------------------------------------------------------------
def _hide_bytes(cover_path, output_path, data, name, is_file, password):
    password = _clean_password(password)
    if not str(output_path).lower().endswith(".png"):
        raise StegoError(
            "The output file name must end with .png (PNG is lossless, "
            "so the hidden data survives)."
        )
    if os.path.abspath(str(output_path)) == os.path.abspath(str(cover_path)):
        raise StegoError("Save to a different file name so the original "
                         "image is not overwritten.")

    img = _load_rgb(cover_path)
    payload = _build_payload(data, name, is_file)
    raw = bytearray(img.tobytes())  # R,G,B,R,G,B,... one byte per channel
    available = len(raw) // BITS_PER_BYTE
    if len(payload) > available:
        raise StegoError(
            f"Too big: the data needs {len(payload)} bytes (after compression) "
            f"but this image can only hold {available} bytes. Use a bigger "
            f"image or smaller data."
        )

    payload = _xor_stream(payload, _keystream(password))  # make bits look random
    _write_bytes(raw, payload, _positions(len(raw), password))

    stego = Image.frombytes("RGB", img.size, bytes(raw))
    # PNG is lossless, so the hidden bits survive. (JPEG would destroy them.)
    stego.save(output_path, format="PNG")


def hide_message(cover_path, output_path, message, password=None):
    """
    Hide a text `message` inside the cover image and save the result as PNG.
    Returns the number of message bytes hidden.
    """
    if not isinstance(message, str) or message == "":
        raise StegoError("The message is empty - nothing to hide.")
    data = message.encode("utf-8")
    _hide_bytes(cover_path, output_path, data, "", False, password)
    return len(data)


def hide_file(cover_path, output_path, file_path, password=None):
    """
    Hide ANY file inside the cover image and save the result as PNG.
    The file name is stored too, so it can be restored on reveal.
    Returns (stored_file_name, file_size_in_bytes).
    """
    try:
        size = os.path.getsize(file_path)
        if size == 0:
            raise StegoError("The file is empty - nothing to hide.")
        if size > MAX_FILE_BYTES:
            raise StegoError("The file is too large (limit 64 MB).")
        with open(file_path, "rb") as fh:
            data = fh.read()
    except FileNotFoundError:
        raise StegoError(f"File not found: {file_path}")
    except OSError as exc:
        raise StegoError(f"Cannot read '{file_path}': {exc}")
    name = safe_filename(os.path.basename(str(file_path)))
    _hide_bytes(cover_path, output_path, data, name, True, password)
    return name, len(data)


def reveal(stego_path, password=None):
    """
    Extract whatever is hidden in the image.
    Returns {"kind": "text"|"file", "name": str, "data": bytes} and, for
    text, also "text": str.
    """
    password = _clean_password(password)
    result = _extract_from_raw(_load_rgb(stego_path).tobytes(), password)
    if result["kind"] == "text":
        try:
            result["text"] = result["data"].decode("utf-8")
        except UnicodeDecodeError:
            raise StegoError("Hidden data is corrupted (not valid text).")
    return result


def reveal_message(stego_path, password=None):
    """Extract and return the hidden TEXT message (str) from a stego image."""
    result = reveal(stego_path, password)
    if result["kind"] != "text":
        raise StegoError(
            f"This image hides a FILE ('{result['name']}'), not a text message. "
            f"Use the file reveal option to save it."
        )
    return result["text"]


# --------------------------------------------------------------------------
# Comparison / difference map
# --------------------------------------------------------------------------
def compare_images(path_a, path_b):
    """
    Compare two images of the same size.
    Returns a dict: changed_values, total_values, changed_pixels,
    total_pixels, max_difference, psnr.
    """
    a = _load_rgb(path_a)
    b = _load_rgb(path_b)
    if a.size != b.size:
        raise StegoError(
            f"Images have different sizes: {a.size} vs {b.size}."
        )
    ra, rb = a.tobytes(), b.tobytes()
    changed = 0
    max_diff = 0
    sq_sum = 0
    flags = bytearray(len(ra) // 3)  # one flag per pixel
    for i, (x, y) in enumerate(zip(ra, rb)):
        if x != y:
            d = abs(x - y)
            changed += 1
            sq_sum += d * d
            flags[i // 3] = 1
            if d > max_diff:
                max_diff = d
    total = len(ra)
    mse = sq_sum / total
    psnr = float("inf") if mse == 0 else 10 * math.log10((255 ** 2) / mse)
    return {
        "changed_values": changed,
        "total_values": total,
        "changed_pixels": sum(flags),
        "total_pixels": len(flags),
        "max_difference": max_diff,
        "psnr": psnr,
    }


def difference_image(path_a, path_b):
    """
    Build a picture that shows WHERE the images differ: the original picture
    is darkened and every changed pixel is drawn in bright red (enlarged a
    little so single pixels are visible). Returns a PIL image.
    """
    a = _load_rgb(path_a)
    b = _load_rgb(path_b)
    if a.size != b.size:
        raise StegoError(
            f"Images have different sizes: {a.size} vs {b.size}."
        )
    ra, rb = a.tobytes(), b.tobytes()
    flags = bytearray(len(ra) // 3)
    for i, (x, y) in enumerate(zip(ra, rb)):
        if x != y:
            flags[i // 3] = 255

    mask = Image.frombytes("L", a.size, bytes(flags))
    grow = 2 * max(1, max(a.size) // 300) + 1  # odd filter size, 3 for small images
    mask = mask.filter(ImageFilter.MaxFilter(grow))

    dark = a.convert("L").point(lambda v: v // 3).convert("RGB")
    red = Image.new("RGB", a.size, (255, 40, 40))
    return Image.composite(red, dark, mask)


def save_difference_image(path_a, path_b, out_path):
    """Save the difference map as a PNG file."""
    difference_image(path_a, path_b).save(out_path, format="PNG")


# --------------------------------------------------------------------------
# Detection (steganalysis)
# --------------------------------------------------------------------------
def _chi_square_p(raw):
    """
    Westfeld-Pfitzmann chi-square test on pairs of values (2k, 2k+1).
    Writing random bits into the LSBs makes the two counts of every pair
    almost equal. Returns the p value in [0, 1] (about 0 = normal image,
    larger = looks embedded), or None if there is too little data.
    """
    hist = Counter(raw)
    chi = 0.0
    pairs = 0
    for k in range(128):
        n0 = hist.get(2 * k, 0)
        n1 = hist.get(2 * k + 1, 0)
        s = n0 + n1
        if s < 10:  # expected count below 5: skip this pair
            continue
        e = s / 2.0
        chi += ((n0 - e) ** 2 + (n1 - e) ** 2) / e
        pairs += 1
    dof = pairs - 1
    if dof < 10:
        return None
    # Wilson-Hilferty approximation of the chi-square survival function
    z = ((chi / dof) ** (1.0 / 3.0) - (1.0 - 2.0 / (9.0 * dof))) / math.sqrt(2.0 / (9.0 * dof))
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def detect_hidden(path):
    """
    Look for hidden data. Returns a dict:
      marker_found : True if un-keyed hidden data from this program was found
      kind, name, length : what was found ("text"/"file", file name, bytes)
      chi_p        : chi-square p value (or None)
      suspicious   : True if marker found or chi_p >= SUSPICIOUS_P
      verdict      : human readable summary
    """
    img = _load_rgb(path)
    raw = img.tobytes()

    marker_found = False
    kind = name = length = None
    try:
        found = _extract_from_raw(raw, None)
        marker_found = True
        kind, name, length = found["kind"], found["name"], len(found["data"])
    except StegoError:
        pass

    chi_p = _chi_square_p(raw)
    suspicious = marker_found or (chi_p is not None and chi_p >= SUSPICIOUS_P)

    if marker_found and kind == "file":
        verdict = (f"HIDDEN FILE FOUND: '{name}' ({length} bytes, no secret key). "
                   "Use 'reveal' to save it.")
    elif marker_found:
        verdict = (f"HIDDEN TEXT MESSAGE FOUND ({length} bytes, no secret key). "
                   "Use 'reveal' to read it.")
    elif chi_p is not None and chi_p >= SUSPICIOUS_P:
        verdict = ("SUSPICIOUS: the pixel statistics look like a large amount of "
                   "data was embedded (possibly protected by a secret key).")
    else:
        verdict = ("No evidence of hidden data found. (Short messages, or "
                   "keyed data that fills only part of the image, cannot be "
                   "detected this way.)")
    return {
        "marker_found": marker_found,
        "kind": kind,
        "name": name,
        "length": length,
        "chi_p": chi_p,
        "suspicious": suspicious,
        "verdict": verdict,
    }


def format_detection(result):
    """Text report for a detect_hidden() result."""
    if result["chi_p"] is None:
        chi_line = "Chi-square test    : not enough data in this image"
    else:
        chi_line = f"Chi-square test    : p = {result['chi_p']:.3f}  (about 0 = normal image, higher = more suspicious)"
    marker_line = ("Marker check       : hidden data FOUND (no key needed)"
                   if result["marker_found"] else
                   "Marker check       : no un-keyed hidden data")
    return f"{marker_line}\n{chi_line}\nVerdict            : {result['verdict']}"


def format_comparison(r):
    """Text report for a compare_images() result."""
    lines = [
        f"Pixels changed      : {r['changed_pixels']} of {r['total_pixels']}",
        f"Colour values changed: {r['changed_values']} of {r['total_values']}",
        f"Largest change      : {r['max_difference']} (out of 255)",
    ]
    if r["psnr"] == float("inf"):
        lines.append("PSNR                : infinite (images are identical)")
    else:
        lines.append(f"PSNR                : {r['psnr']:.2f} dB (above 40 dB = visually identical)")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Command line interface
# --------------------------------------------------------------------------
def _build_parser():
    parser = argparse.ArgumentParser(
        description="Hide and reveal text or files inside images (LSB steganography)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_hide = sub.add_parser("hide", help="hide a text message or a file inside an image")
    p_hide.add_argument("-i", "--input", required=True, help="cover image (png/jpg/bmp)")
    p_hide.add_argument("-o", "--output", required=True, help="output image (must end with .png)")
    p_hide.add_argument("-p", "--password", help="optional secret key")
    group = p_hide.add_mutually_exclusive_group(required=True)
    group.add_argument("-m", "--message", help="text message to hide")
    group.add_argument("-f", "--file", help="any file to hide (pdf, image, zip, txt ...)")

    p_rev = sub.add_parser("reveal", help="extract the hidden text or file")
    p_rev.add_argument("-i", "--input", required=True, help="stego image (PNG)")
    p_rev.add_argument("-p", "--password", help="secret key (if one was used)")
    p_rev.add_argument("-d", "--outdir", default=".",
                       help="folder to save a revealed file into (default: current folder)")

    p_cap = sub.add_parser("capacity", help="show how much an image can hold")
    p_cap.add_argument("-i", "--input", required=True)

    p_cmp = sub.add_parser("compare", help="compare original and stego image")
    p_cmp.add_argument("-a", "--original", required=True)
    p_cmp.add_argument("-b", "--stego", required=True)
    p_cmp.add_argument("-d", "--diff", help="also save a difference map here (.png)")

    p_det = sub.add_parser("detect", help="check an image for hidden data")
    p_det.add_argument("-i", "--input", required=True)

    return parser


def main(argv=None):
    args = _build_parser().parse_args(argv)
    try:
        if args.command == "hide":
            keyed = " (protected with a secret key)" if args.password else ""
            if args.file:
                name, size = hide_file(args.input, args.output, args.file, args.password)
                print(f"Done. Hid the file '{name}' ({size} bytes) inside "
                      f"'{args.output}'{keyed}.")
            else:
                n = hide_message(args.input, args.output, args.message, args.password)
                print(f"Done. Hid {n} bytes of text inside '{args.output}'{keyed}.")

        elif args.command == "reveal":
            result = reveal(args.input, args.password)
            if result["kind"] == "text":
                print("Hidden message:")
                print(result["text"])
            else:
                path = save_extracted_file(result["name"], result["data"], args.outdir)
                print(f"Hidden file '{result['name']}' ({len(result['data'])} bytes) "
                      f"saved to: {path}")

        elif args.command == "capacity":
            img = _load_rgb(args.input)
            cap = capacity_bytes(img)
            print(f"Image size : {img.size[0]} x {img.size[1]} pixels")
            print(f"Capacity   : {cap} bytes guaranteed (more if the data compresses)")

        elif args.command == "compare":
            print(format_comparison(compare_images(args.original, args.stego)))
            if args.diff:
                if not args.diff.lower().endswith(".png"):
                    raise StegoError("The difference map file name must end with .png")
                save_difference_image(args.original, args.stego, args.diff)
                print(f"Difference map saved: {args.diff}")

        elif args.command == "detect":
            print(format_detection(detect_hidden(args.input)))

    except StegoError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
