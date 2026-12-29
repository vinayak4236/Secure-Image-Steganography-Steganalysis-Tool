# Secure Image Steganography and Steganalysis

A Python application for hiding text or files inside images using least
significant bit (LSB) steganography. It includes a desktop interface, a
command-line tool, image comparison, and basic hidden-data analysis.

> **Security note:** The optional key controls where data is embedded and
> provides scrambling; it is not encryption. Encrypt sensitive content
> separately before hiding it.

## Features

- Hide UTF-8 text or files inside RGB images.
- Optionally distribute embedded data across the image using a secret key.
- Compress data when compression reduces its size.
- Verify extracted payloads with a CRC32 integrity check.
- Save extracted files with sanitized names without overwriting existing files.
- Compare an original image with a stego image and create a difference map.
- Inspect images for unkeyed payload markers and statistical indicators.
- Use the application through a Tkinter desktop GUI or the command line.

## Requirements

- Python 3.8 or newer
- Pillow
- Tkinter for the desktop application (included with most standard Windows
  Python installers)

## Installation

Clone the repository and enter its directory:

```powershell
git clone https://github.com/vinayak4236/Secure-Image-Steganography-Steganalysis-Tool.git
cd Secure-Image-Steganography-Steganalysis-Tool
```

Install the dependency:

```powershell
python -m pip install -r requirements.txt
```

On Windows, if `python` is not recognized, use `py` instead.

For more detailed Windows instructions, see
[RUN_INSTRUCTIONS.md](RUN_INSTRUCTIONS.md).

## Run the desktop application

```powershell
python gui.py
```

The application has three tabs:

- **Hide** — select a cover image, enter a message or choose a file, optionally
  enter a key, then save the stego image as PNG.
- **Reveal** — select a stego PNG and enter the same key if one was used. Text
  is displayed in the app; recovered files can be downloaded.
- **Analyze** — run hidden-data checks or compare a stego image with its
  original.

Keep the output in PNG format. JPEG compression, resizing, or editing can
destroy the embedded data.

## Command-line usage

Check the capacity of an image:

```powershell
python stego.py capacity -i cover.png
```

Hide and reveal a text message:

```powershell
python stego.py hide -i cover.png -o message.png -m "A secret message" -p mykey
python stego.py reveal -i message.png -p mykey
```

Hide a file and extract it:

```powershell
python stego.py hide -i cover.png -o document.png -f report.pdf -p mykey
python stego.py reveal -i document.png -p mykey -d restored_files
```

Compare images or inspect an image:

```powershell
python stego.py compare -a cover.png -b message.png -d difference.png
python stego.py detect -i message.png
```

The `-p` option is optional. Use the same key when revealing data that was
hidden with a key. The `-d` option selects the output directory for an
extracted file.

## Create sample files

Generate the project's demonstration images and sample document:

```powershell
python make_sample.py
```

The script recreates its sample outputs in the project directory.

## Run the tests

```powershell
python test_stego.py
```

The test suite covers text and file round trips, keyed embedding, capacity,
compression, corruption handling, safe filenames, image comparison, detection,
and command-line behavior.

## How it works

Each RGB color channel is an 8-bit value. LSB embedding stores one payload bit
in the least significant bit of a channel, changing that channel by at most one.
The payload contains a format marker, metadata, the data, and a CRC32 check.
Data is compressed only when that makes it smaller. With a key, the embedding
positions are selected in a deterministic, key-dependent order.

The guaranteed payload capacity is approximately:

```text
floor(width × height × 3 / 8) − payload overhead − filename bytes
```

Compression may allow larger input files to fit. PNG preserves the pixel values
required for extraction; lossy formats such as JPEG do not.

## Limitations and security considerations

- LSB steganography is fragile: image editing, resizing, and lossy
  recompression may destroy the hidden data.
- CRC32 detects accidental corruption but is not a cryptographic authenticity
  mechanism.
- The key-based scrambling and XOR whitening are not strong encryption. Encrypt
  confidential content with a vetted encryption tool before embedding it.
- Detection is heuristic. Marker checks cover unkeyed payloads; statistical
  tests can flag some heavily modified images but cannot reliably detect every
  hidden message.
- Capacity depends on image dimensions and payload size.

## Project structure

| File | Purpose |
| --- | --- |
| `gui.py` | Tkinter desktop application |
| `stego.py` | Steganography logic and command-line interface |
| `make_sample.py` | Generates demonstration files |
| `test_stego.py` | Automated test suite |
| `RUN_INSTRUCTIONS.md` | Detailed Windows setup and usage guide |
