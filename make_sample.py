"""
make_sample.py - creates all demo files in one go.   Run:  python make_sample.py

  cover.png                original colourful picture (nothing hidden)
  secret.png               same picture + hidden TEXT, no secret key
  secret_keyed.png         same picture + hidden TEXT, secret key = stego123
  confidential_report.txt  a sample document to hide
  secret_file.png          same picture + the document hidden inside (key = stego123)
  filled.png               picture filled to capacity (key = stego123);
                           the 'detect' command flags this one as suspicious
"""

import os
import random
import tempfile

from PIL import Image, ImageDraw

import stego

WIDTH, HEIGHT = 800, 600
MESSAGE = "Meet at the library at 5 PM. Bring the notes."
KEY = "stego123"

DOCUMENT = """CONFIDENTIAL - PROJECT STATUS REPORT

Project : Secure Message Hiding in Images Using LSB Steganography
Course  : Information and Network Security

Summary
-------
This document was hidden inside a normal-looking picture. If you can read
it, the file was extracted successfully from the image, with its original
name restored.

Key points
----------
1. The image looks identical to the original (each colour value changes by 1).
2. The file is compressed and protected by a CRC32 integrity check.
3. The secret key decides which pixels carry the hidden bits.
"""


def make_cover():
    img = Image.new("RGB", (WIDTH, HEIGHT))
    px = img.load()
    # smooth diagonal gradient background
    for y in range(HEIGHT):
        for x in range(WIDTH):
            r = int(40 + 180 * x / WIDTH)
            g = int(60 + 120 * y / HEIGHT)
            b = int(200 - 120 * (x + y) / (WIDTH + HEIGHT))
            px[x, y] = (r, g, b)

    draw = ImageDraw.Draw(img)
    # a few shapes so it looks like a real picture
    draw.ellipse((520, 60, 700, 240), fill=(255, 214, 90))          # sun
    draw.polygon([(0, 600), (220, 330), (430, 600)], fill=(40, 90, 70))
    draw.polygon([(250, 600), (500, 280), (800, 600)], fill=(30, 70, 60))
    draw.rectangle((0, 520, WIDTH, HEIGHT), fill=(25, 55, 45))

    img.save("cover.png", format="PNG")
    print("Created cover.png (800 x 600)")


def main():
    make_cover()

    stego.hide_message("cover.png", "secret.png", MESSAGE)
    print("Created secret.png          (text hidden, no key)")

    stego.hide_message("cover.png", "secret_keyed.png", MESSAGE, KEY)
    print(f"Created secret_keyed.png    (text hidden, key = {KEY})")

    with open("confidential_report.txt", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(DOCUMENT)
    stego.hide_file("cover.png", "secret_file.png", "confidential_report.txt", KEY)
    print(f"Created secret_file.png     (confidential_report.txt hidden, key = {KEY})")

    # filled.png: random (incompressible) data that uses up the whole image
    capacity = stego.capacity_bytes(stego._load_rgb("cover.png"))
    rng = random.Random(2026)
    handle, tmp_path = tempfile.mkstemp(suffix=".bin")
    os.close(handle)
    try:
        room = capacity - len(os.path.basename(tmp_path).encode("utf-8"))
        with open(tmp_path, "wb") as fh:
            fh.write(bytes(rng.randrange(256) for _ in range(room)))
        stego.hide_file("cover.png", "filled.png", tmp_path, KEY)
    finally:
        os.remove(tmp_path)
    print("Created filled.png          (filled to capacity, for the detect demo)")


if __name__ == "__main__":
    main()
