# Secure Message Hiding in Images Using LSB Steganography

**Course:** Information and Network Security
**Idea:** Hide a secret text message **or any file** (PDF, document, image, zip) inside an
ordinary-looking picture. The picture looks identical to the original, but the hidden
data can be extracted later, with its original file name restored.

For step-by-step Windows setup and usage, see [RUN_INSTRUCTIONS.md](./RUN_INSTRUCTIONS.md).

**Features**
1. Hide and reveal **text** (any language, emoji) or **any file**
2. **Secret key:** the bits are scattered over random pixels chosen from the key
3. **Compression** (zlib) so bigger files fit, and a **CRC32 integrity check** so corrupted data or a wrong key is always caught
4. **Safe saving:** extracted files never overwrite existing files, and dangerous names like `../../x` are neutralised
5. **Difference map:** shows exactly which pixels were changed
6. **Detection:** finds un-keyed hidden data and runs a statistical (chi-square) test
7. Desktop GUI, command-line tool, and 32 automatic tests

---

## 1. Setup (one time)

```
pip install pillow
```

Python 3.8 or newer. The GUI also needs `tkinter` (included in the normal python.org installer).

## 2. Create the demo files (one time)

```
python make_sample.py
```

| File | What it is |
|---|---|
| `cover.png` | Original picture, nothing hidden |
| `secret.png` | Text hidden, **no key** |
| `secret_keyed.png` | Text hidden, **key = stego123** |
| `confidential_report.txt` | A sample document |
| `secret_file.png` | The document hidden inside the picture, **key = stego123** |
| `filled.png` | Filled to capacity (key = stego123), for the detection demo |

## 3. Run it

**Desktop GUI**

```
python gui.py
```

- **Hide:** choose the cover image, choose "A text message" or "A file", optional secret key, save as PNG. For files it tells you whether the file fits. Afterwards it offers the difference map.
- **Reveal:** choose the PNG and enter the key if one was used. Text is shown; when a hidden file is found, click **Download revealed file** and choose where to save it.
- **Analyze:** "Detect hidden data", or "Compare with original" (shows the difference map).

**Command line**

```
python stego.py capacity -i cover.png
python stego.py hide    -i cover.png -o mine.png -m "Meet at the library at 5 PM"
python stego.py hide    -i cover.png -o mine_file.png -f confidential_report.txt -p mykey
python stego.py reveal  -i mine.png
python stego.py reveal  -i mine_file.png -p mykey -d restored_files
python stego.py compare -a cover.png -b mine_file.png -d diff.png
python stego.py detect  -i secret.png
```

`-p` is the secret key (optional). `-d` on `reveal` is the folder where a hidden file is saved.
If `python` is not recognised, use `py` instead.

**Run the tests**

```
python test_stego.py
```

## 4. Files

| File | Purpose |
|---|---|
| `stego.py` | Core logic and command-line tool |
| `gui.py` | tkinter window with three tabs (Hide, Reveal, Analyze) |
| `make_sample.py` | Creates the demo files |
| `test_stego.py` | 32 automatic tests |
| `RUN_INSTRUCTIONS.md` | Windows setup and run instructions |

## 5. How it works

Every pixel has three colour values (Red, Green, Blue), each from 0 to 255 (8 bits).
The **last bit** (least significant bit) changes the colour by at most 1, which the eye cannot see.

Example: the red value 150 is `10010110`. To hide the bit `1`, it becomes `10010111` = 151.

**Hiding**
1. Read the data (text as UTF-8, or the file's bytes) and the file name.
2. Compress it with zlib, but only if that makes it smaller.
3. Build the payload:

   `"STG2"` | flags | name length | stored length | name | data | CRC32

   The flags say "this is a file" and "this is compressed". The CRC32 is a checksum of everything after the marker.
4. XOR the payload with a keystream (made from SHA-256) so the hidden bits look like random noise.
5. Choose where each bit goes:
   - **No key:** pixels in order, starting at the top-left.
   - **With key:** a random order made from the key (a Fisher-Yates shuffle driven by SHA-256). The same key always gives the same order.
6. Replace the last bit of each chosen colour value with one payload bit.
7. Save as **PNG** (lossless).

**Revealing:** follow the same positions, read the bits, undo the XOR, check the `"STG2"` marker, read the lengths, read the rest, **verify the CRC32**, decompress, and restore the text or the file with its name. A wrong key gives wrong positions, so the marker does not match and the program says nothing was found. It looks exactly like an image with no hidden data.

**Capacity** = (width x height x 3) / 8 bytes, minus 15 bytes of header and the file name. An 800 x 600 image holds 179,985 bytes guaranteed, and more if the data compresses (text compresses well; zip and jpg files do not).

**Detection**
- *Marker check:* un-keyed hidden data is found for certain.
- *Chi-square test:* in a normal image, the counts of colour values 2k and 2k+1 differ. Embedding random-looking bits makes them almost equal. The test gives a p value: about 0 for a normal image, clearly higher for an image filled with hidden data.
- *Limit:* a short message changes too few values to be seen statistically. That is why LSB steganography is hard to detect, and why the key adds protection.

## 6. Real-world uses

- **Private file transfer:** a confidential document travels inside a harmless-looking picture, and only someone with the key can get it out.
- **Digital watermarking:** an owner's ID or copyright note is hidden in an image to prove ownership.
- **Covert communication and data hiding:** the existence of the message is hidden, not just its content.
- **Forensics and security awareness:** the detection tool shows how investigators look for such images.

## 7. Demo plan (4 to 5 minutes)

1. Show `cover.png` and `secret.png` side by side. They look the same.
2. `python stego.py reveal -i secret.png` shows the hidden text.
3. `python stego.py reveal -i secret_keyed.png` fails. Add `-p stego123` and it works.
4. **Hide a file (live):** `python stego.py hide -i cover.png -o demo.png -f confidential_report.txt -p mykey`, then `python stego.py reveal -i demo.png -p mykey -d restored`. Open the `restored` folder to show the file is back with its name.
5. `python stego.py compare -a cover.png -b secret_file.png -d diff.png`, then open `diff.png`: red dots scattered over the whole image, each colour changed by 1.
6. **Detection:** run `detect` on `secret.png` (found) and `filled.png` (suspicious).
7. (Optional) Save a stego image as JPG, then try to reveal. It fails, which shows why PNG is required.

You can do steps 1 to 6 in the GUI with `python gui.py`.

## 8. Presentation outline

1. **Title and problem:** encryption protects the content, but people can still see that a secret exists. Steganography hides the existence itself.
2. **Steganography vs cryptography.**
3. **LSB technique:** the 150 to 151 example.
4. **Architecture:** Cover image + data (+ key) -> Hide module -> Stego image -> Reveal module -> Data.
5. **Payload format:** marker, flags, lengths, name, data, CRC32.
6. **Secret key and scattering:** SHA-256 driven shuffle.
7. **Compression and integrity check.**
8. **Real-world uses.**
9. **Demo.**
10. **Results:** largest change 1/255, PSNR above 40 dB (about 86 dB in the demo), difference map.
11. **Detection (steganalysis):** marker and chi-square test, and why short messages are hard to detect.
12. **Limitations and future work:** JPEG or resizing destroys the data; limited capacity; the XOR scrambling is not strong encryption, so encrypt first for real secrecy; audio and video hiding.
13. **Conclusion.**

## 9. Possible viva questions

- **Why PNG and not JPG?** JPG is lossy and changes pixel values, so the hidden bits are lost. PNG is lossless.
- **Why does the image look the same?** Only the last bit changes, so each colour value moves by at most 1 out of 255.
- **How does it know where the data ends?** The length stored in the header.
- **What is the CRC32 for?** It detects corrupted data (or a wrong key) so the program never hands out garbage.
- **Why compress?** Smaller payload, so bigger files fit and fewer pixels change. It is only used when it really makes the data smaller.
- **How does the secret key work?** The key seeds a SHA-256 based shuffle that decides which colour values hold the bits. Without the key the positions are unknown.
- **What if the key is wrong?** The marker does not match, so you get "No hidden data found". It looks the same as an image with nothing hidden.
- **Is the XOR step encryption?** It makes the hidden bits look random so statistics cannot easily spot them. It is not strong encryption. For real secrecy, encrypt the file first.
- **How do you stop a hidden file from damaging the computer?** File names are cleaned (no folders, no illegal characters), existing files are never overwritten, and the unpacked size is limited.
- **How much can an image hold?** 3 bits per pixel (one per R, G, B), so width x height x 3 / 8 bytes.
- **Can it be detected?** A full image can be flagged by the chi-square test; short keyed data cannot.
