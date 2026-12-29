"""
test_stego.py - automatic tests. Run:  python test_stego.py
"""

import os
import random
import tempfile
import unittest

from PIL import Image, ImageFilter

import stego


def random_bytes(n, seed=5):
    rng = random.Random(seed)
    return bytes(rng.randrange(256) for _ in range(n))


class StegoTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.cover = os.path.join(self.dir, "cover.png")
        self.out = os.path.join(self.dir, "secret.png")
        img = Image.new("RGB", (120, 90))
        px = img.load()
        for y in range(90):
            for x in range(120):
                px[x, y] = ((x * 2) % 256, (y * 3) % 256, (x + y) % 256)
        img.save(self.cover)

    def make_file(self, name, data):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    # ------------------------------------------------------- basic hide/reveal
    def test_roundtrip_ascii(self):
        stego.hide_message(self.cover, self.out, "Meet at 5 PM near the library.")
        self.assertEqual(stego.reveal_message(self.out), "Meet at 5 PM near the library.")

    def test_roundtrip_unicode_and_newlines(self):
        msg = "Hello \u0cb8\u0ca8\u0ccd\u0ca6\u0cc7\u0cb6 \u2713 \U0001F512\nline 2"
        stego.hide_message(self.cover, self.out, msg)
        self.assertEqual(stego.reveal_message(self.out), msg)

    def test_image_changes_by_at_most_one(self):
        stego.hide_message(self.cover, self.out, "invisible change test")
        r = stego.compare_images(self.cover, self.out)
        self.assertLessEqual(r["max_difference"], 1)
        self.assertGreater(r["psnr"], 40)

    def test_plain_image_has_no_message(self):
        with self.assertRaises(stego.StegoError):
            stego.reveal_message(self.cover)

    def test_empty_message_rejected(self):
        with self.assertRaises(stego.StegoError):
            stego.hide_message(self.cover, self.out, "")

    def test_output_must_be_png(self):
        with self.assertRaises(stego.StegoError):
            stego.hide_message(self.cover, os.path.join(self.dir, "x.jpg"), "hi")

    def test_output_must_differ_from_cover(self):
        with self.assertRaises(stego.StegoError):
            stego.hide_message(self.cover, self.cover, "hi")

    def test_missing_file(self):
        with self.assertRaises(stego.StegoError):
            stego.reveal_message(os.path.join(self.dir, "nope.png"))

    def test_jpeg_cover_and_rgba_cover(self):
        jpg = os.path.join(self.dir, "c.jpg")
        Image.open(self.cover).save(jpg, quality=95)
        stego.hide_message(jpg, self.out, "from jpeg")
        self.assertEqual(stego.reveal_message(self.out), "from jpeg")

        rgba = os.path.join(self.dir, "c_rgba.png")
        Image.open(self.cover).convert("RGBA").save(rgba)
        stego.hide_message(rgba, self.out, "from rgba")
        self.assertEqual(stego.reveal_message(self.out), "from rgba")

    def test_jpeg_resave_destroys_message(self):
        stego.hide_message(self.cover, self.out, "fragile message")
        jpg = os.path.join(self.dir, "resaved.jpg")
        Image.open(self.out).save(jpg, quality=95)
        with self.assertRaises(stego.StegoError):
            stego.reveal_message(jpg)

    # ------------------------------------------------------------ hide a file
    def test_file_roundtrip_binary_keeps_name_and_bytes(self):
        data = random_bytes(1500)
        src = self.make_file("report final.pdf", data)
        name, size = stego.hide_file(self.cover, self.out, src)
        self.assertEqual((name, size), ("report final.pdf", 1500))
        res = stego.reveal(self.out)
        self.assertEqual(res["kind"], "file")
        self.assertEqual(res["name"], "report final.pdf")
        self.assertEqual(res["data"], data)

    def test_file_roundtrip_with_key(self):
        data = random_bytes(800, seed=9)
        src = self.make_file("notes.zip", data)
        stego.hide_file(self.cover, self.out, src, "k3y")
        self.assertEqual(stego.reveal(self.out, "k3y")["data"], data)
        with self.assertRaises(stego.StegoError):
            stego.reveal(self.out, "bad")
        with self.assertRaises(stego.StegoError):
            stego.reveal(self.out)

    def test_capacity_exact_for_incompressible_file(self):
        with Image.open(self.cover) as img:
            cap = stego.capacity_bytes(img)
        for pw in (None, "key"):
            ok = self.make_file("x", random_bytes(cap - 1))  # name "x" = 1 byte
            stego.hide_file(self.cover, self.out, ok, pw)
            self.assertEqual(stego.reveal(self.out, pw)["data"], random_bytes(cap - 1))
            too_big = self.make_file("x", random_bytes(cap))
            with self.assertRaises(stego.StegoError):
                stego.hide_file(self.cover, self.out, too_big, pw)

    def test_compression_lets_bigger_data_fit(self):
        with Image.open(self.cover) as img:
            cap = stego.capacity_bytes(img)
        text = "abc " * cap  # 4x the guaranteed capacity but very compressible
        stego.hide_message(self.cover, self.out, text)
        self.assertEqual(stego.reveal_message(self.out), text)

    def test_reveal_message_on_file_image_gives_clear_error(self):
        src = self.make_file("a.bin", random_bytes(50))
        stego.hide_file(self.cover, self.out, src)
        with self.assertRaises(stego.StegoError) as ctx:
            stego.reveal_message(self.out)
        self.assertIn("FILE", str(ctx.exception))

    def test_empty_and_missing_file_rejected(self):
        empty = self.make_file("empty.txt", b"")
        with self.assertRaises(stego.StegoError):
            stego.hide_file(self.cover, self.out, empty)
        with self.assertRaises(stego.StegoError):
            stego.hide_file(self.cover, self.out, os.path.join(self.dir, "ghost.txt"))

    def test_corrupted_data_is_detected(self):
        src = self.make_file("d.bin", random_bytes(300))
        stego.hide_file(self.cover, self.out, src)
        img = stego._load_rgb(self.out)
        raw = bytearray(img.tobytes())
        raw[(stego.FIXED_HEADER + 5 + 100) * 8 + 3] ^= 1  # flip one hidden bit inside the data
        Image.frombytes("RGB", img.size, bytes(raw)).save(self.out)
        with self.assertRaises(stego.StegoError) as ctx:
            stego.reveal(self.out)
        self.assertIn("corrupted", str(ctx.exception))

    def test_safe_filename_and_no_overwrite(self):
        self.assertEqual(stego.safe_filename("../../evil.txt"), "evil.txt")
        self.assertEqual(stego.safe_filename("C:\\Windows\\sys.dll"), "sys.dll")
        self.assertEqual(stego.safe_filename('a:b*c?.txt'), "a_b_c_.txt")
        self.assertEqual(stego.safe_filename("..."), "extracted_file")
        folder = os.path.join(self.dir, "out")
        p1 = stego.save_extracted_file("f.txt", b"one", folder)
        p2 = stego.save_extracted_file("f.txt", b"two", folder)
        p3 = stego.save_extracted_file("../f.txt", b"three", folder)
        self.assertEqual(len({p1, p2, p3}), 3)
        self.assertTrue(all(os.path.dirname(os.path.abspath(p)) == os.path.abspath(folder)
                            for p in (p1, p2, p3)))
        with open(p1, "rb") as fh:
            self.assertEqual(fh.read(), b"one")

    # ------------------------------------------------------------ secret key
    def test_keyed_roundtrip(self):
        stego.hide_message(self.cover, self.out, "top secret \u2713", "my key 123")
        self.assertEqual(stego.reveal_message(self.out, "my key 123"), "top secret \u2713")

    def test_wrong_or_missing_key_fails(self):
        stego.hide_message(self.cover, self.out, "top secret", "right")
        with self.assertRaises(stego.StegoError):
            stego.reveal_message(self.out, "wrong")
        with self.assertRaises(stego.StegoError):
            stego.reveal_message(self.out)

    def test_key_given_but_message_has_none(self):
        stego.hide_message(self.cover, self.out, "no key used")
        with self.assertRaises(stego.StegoError):
            stego.reveal_message(self.out, "some key")

    def test_empty_password_means_no_key(self):
        stego.hide_message(self.cover, self.out, "same", "")
        self.assertEqual(stego.reveal_message(self.out), "same")

    def test_keyed_positions_are_a_permutation_and_repeatable(self):
        for total in (1, 2, 7, 100, 1000):
            order = list(stego._keyed_positions(total, "k"))
            self.assertEqual(sorted(order), list(range(total)))
        self.assertEqual(list(stego._keyed_positions(50, "a")),
                         list(stego._keyed_positions(50, "a")))
        self.assertNotEqual(list(stego._keyed_positions(50, "a")),
                            list(stego._keyed_positions(50, "b")))

    def test_keyed_changes_are_scattered(self):
        stego.hide_message(self.cover, self.out, "x" * 200, "k")
        a = stego._load_rgb(self.cover).tobytes()
        b = stego._load_rgb(self.out).tobytes()
        changed = [i for i, (p, q) in enumerate(zip(a, b)) if p != q]
        self.assertGreater(max(changed), len(a) // 2)

    # ------------------------------------------------- difference map / detect
    def test_difference_image(self):
        stego.hide_message(self.cover, self.out, "map me", "k")
        diff = stego.difference_image(self.cover, self.out)
        self.assertEqual(diff.size, (120, 90))
        data = diff.tobytes()
        red = sum(1 for i in range(0, len(data), 3) if data[i:i + 3] == bytes((255, 40, 40)))
        self.assertGreater(red, 0)
        path = os.path.join(self.dir, "diff.png")
        stego.save_difference_image(self.cover, self.out, path)
        self.assertTrue(os.path.exists(path))

    def test_difference_image_size_mismatch(self):
        small = os.path.join(self.dir, "small.png")
        Image.new("RGB", (10, 10)).save(small)
        with self.assertRaises(stego.StegoError):
            stego.difference_image(self.cover, small)
        with self.assertRaises(stego.StegoError):
            stego.compare_images(self.cover, small)

    def test_detect_finds_unkeyed_text_and_file_only(self):
        self.assertFalse(stego.detect_hidden(self.cover)["marker_found"])

        stego.hide_message(self.cover, self.out, "find me")
        r = stego.detect_hidden(self.out)
        self.assertTrue(r["marker_found"] and r["suspicious"])
        self.assertEqual((r["kind"], r["length"]), ("text", len("find me")))

        src = self.make_file("doc.txt", b"file contents here " * 3)
        stego.hide_file(self.cover, self.out, src)
        r = stego.detect_hidden(self.out)
        self.assertEqual((r["kind"], r["name"]), ("file", "doc.txt"))
        self.assertIn("doc.txt", r["verdict"])

        stego.hide_message(self.cover, self.out, "find me", "key")
        self.assertFalse(stego.detect_hidden(self.out)["marker_found"])

    def test_chi_square_flags_full_image_not_clean_image(self):
        rng = random.Random(7)
        noise = Image.frombytes("RGB", (200, 150),
                                bytes(rng.randrange(256) for _ in range(200 * 150 * 3)))
        clean = os.path.join(self.dir, "smooth.png")
        noise.filter(ImageFilter.GaussianBlur(5)).save(clean)
        self.assertFalse(stego.detect_hidden(clean)["suspicious"])

        with Image.open(clean) as img:
            cap = stego.capacity_bytes(img)
        filled = self.make_file("big.bin", random_bytes(cap - len("big.bin"), seed=11))
        stego.hide_file(clean, self.out, filled, "pw")
        r = stego.detect_hidden(self.out)
        self.assertTrue(r["suspicious"], r)

    def test_format_helpers(self):
        stego.hide_message(self.cover, self.out, "report")
        self.assertIn("FOUND", stego.format_detection(stego.detect_hidden(self.out)))
        self.assertIn("PSNR", stego.format_comparison(
            stego.compare_images(self.cover, self.out)))

    # ------------------------------------------------------------------- CLI
    def test_cli_text(self):
        self.assertEqual(stego.main(["hide", "-i", self.cover, "-o", self.out, "-m", "cli works"]), 0)
        self.assertEqual(stego.main(["reveal", "-i", self.out]), 0)
        self.assertEqual(stego.main(["capacity", "-i", self.cover]), 0)
        diff = os.path.join(self.dir, "diff.png")
        self.assertEqual(stego.main(["compare", "-a", self.cover, "-b", self.out, "-d", diff]), 0)
        self.assertTrue(os.path.exists(diff))
        self.assertEqual(stego.main(["detect", "-i", self.out]), 0)
        self.assertEqual(stego.main(["reveal", "-i", self.cover]), 1)  # nothing hidden -> error code

    def test_cli_with_key(self):
        self.assertEqual(stego.main(
            ["hide", "-i", self.cover, "-o", self.out, "-m", "keyed cli", "-p", "abc"]), 0)
        self.assertEqual(stego.main(["reveal", "-i", self.out, "-p", "abc"]), 0)
        self.assertEqual(stego.main(["reveal", "-i", self.out, "-p", "nope"]), 1)
        self.assertEqual(stego.main(["reveal", "-i", self.out]), 1)

    def test_cli_file(self):
        data = random_bytes(700, seed=3)
        src = self.make_file("secret_plan.docx", data)
        folder = os.path.join(self.dir, "restored")
        self.assertEqual(stego.main(
            ["hide", "-i", self.cover, "-o", self.out, "-f", src, "-p", "kk"]), 0)
        self.assertEqual(stego.main(["reveal", "-i", self.out, "-p", "kk", "-d", folder]), 0)
        with open(os.path.join(folder, "secret_plan.docx"), "rb") as fh:
            self.assertEqual(fh.read(), data)
        # revealing again must not overwrite the first copy
        self.assertEqual(stego.main(["reveal", "-i", self.out, "-p", "kk", "-d", folder]), 0)
        self.assertEqual(sorted(os.listdir(folder)),
                         ["secret_plan (1).docx", "secret_plan.docx"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
