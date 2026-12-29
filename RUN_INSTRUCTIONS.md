# Run the Steganography Project on Windows

Follow these steps to open the desktop app.

## 1. Install Python

Install Python 3.8 or newer from [python.org](https://www.python.org/downloads/).
During installation, select **Add Python to PATH**. Make sure **Tcl/Tk and IDLE**
is included so the desktop window can open.

## 2. Open PowerShell in the project folder

Open PowerShell, then copy and run:

```powershell
cd "C:\Users\vinay\Downloads\stego_project\stego_project\stego_project"
```

If you put the project in a different folder, use that folder's path instead.

## 3. Install the project dependency

Run:

```powershell
python -m pip install -r requirements.txt
```

If PowerShell says it cannot find `python`, use:

```powershell
py -m pip install -r requirements.txt
```

## 4. Start the app

Run this in the same PowerShell window:

```powershell
python gui.py
```

Or, if you used `py` above:

```powershell
py gui.py
```

The **Steganography Studio** window opens. Keep PowerShell open while using the
app. To close the app, close its window.

## Use the app

### Hide a message or file

1. Open the **Hide** tab and click **Choose cover image**.
2. Choose **A text message** and type your message, or choose **A file** and
   select a file.
3. Optionally enter a secret key. Remember it; you will need the same key to
   reveal the data.
4. Click **Hide and save as PNG** at the bottom of the tab.
5. Choose a name and location for the new PNG image.

### Reveal hidden data

1. Open the **Reveal** tab and click **Choose stego image (PNG)**.
2. Select the PNG containing the hidden data. If you just hid data in this app,
   the saved image and key are selected automatically.
3. Otherwise, enter the same secret key that was used to hide the data.
4. Click **Reveal hidden data**. Hidden text appears in the result box.
5. For a hidden file, click **Download revealed file** and choose where to save it.

### Analyze an image

1. Open **Analyze** and choose an image.
2. Click **Detect hidden data** for a detection report, or click
   **Compare with original** and choose the original cover image to see a
   difference map.

## Optional commands

### Create the sample images

From the project folder, run:

```powershell
python make_sample.py
```

This creates the sample files described in [README.md](./README.md). Running it
again overwrites the sample outputs it creates.

### Run the tests

```powershell
python test_stego.py
```

### Use the command-line tool

Run these examples from the project folder:

```powershell
python stego.py capacity -i cover.png
python stego.py hide -i cover.png -o mine.png -m "A secret message" -p mykey
python stego.py reveal -i mine.png -p mykey
python stego.py hide -i cover.png -o document.png -f confidential_report.txt -p mykey
python stego.py reveal -i document.png -p mykey -d restored_files
python stego.py detect -i mine.png
```

`-p` supplies the optional secret key. For command-line file extraction,
`-d` chooses the folder where the recovered file is saved.

## Troubleshooting

- **`python` is not recognized:** try `py` instead.
- **`No module named PIL`:** install the dependency using
  `python -m pip install -r requirements.txt`.
- **`No hidden data found`:** select the correct PNG and enter the exact same
  key that was used to hide the data.
- **The image was edited or converted to JPEG:** use the original PNG created by
  the app. Editing or converting can destroy hidden data.
- **The app window does not open:** reinstall Python with **Tcl/Tk and IDLE**
  selected. You can still use the command-line tool without the desktop window.
