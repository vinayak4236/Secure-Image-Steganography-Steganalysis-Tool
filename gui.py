"""
gui.py - Simple desktop interface for the steganography project.

Run:  python gui.py
Needs: Python with tkinter (included with the normal python.org installer)
       and Pillow  (pip install pillow)

Tabs:
  Hide     - hide a text message OR any file in an image (optional secret key)
  Reveal   - extract the text, or save the hidden file (secret key if used)
  Analyze  - detect hidden data, and compare with the original image to see
             a difference map of the changed pixels
"""

import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import ImageTk

import stego

IMAGE_TYPES = [("Images", "*.png *.jpg *.jpeg *.bmp"), ("All files", "*.*")]

class App:
    def __init__(self, root):
        self.root = root
        root.title("Steganography Studio")
        root.geometry("1000x760")
        root.minsize(800, 640)
        root.configure(background="#e8f1f7")
        self._configure_style()

        self.cover_path = None
        self.cover_capacity = None
        self.hide_file_path = None
        self.stego_path = None
        self.last_hidden_path = None
        self.analyze_path = None
        self._busy = False

        header = ttk.Frame(root, style="Header.TFrame", padding=(26, 18, 26, 18))
        header.pack(fill="x")
        ttk.Label(header, text="STEGANOGRAPHY STUDIO",
                  style="Eyebrow.TLabel").pack(anchor="w")
        ttk.Label(header, text="Hide data in plain sight",
                  style="Title.TLabel").pack(anchor="w", pady=(3, 2))
        ttk.Label(header, text="Embed a message or file in an image, then reveal or analyze it.",
                  style="Subtitle.TLabel").pack(anchor="w")

        notebook = ttk.Notebook(root, style="Studio.TNotebook")
        self.notebook = notebook
        notebook.pack(fill="both", expand=True, padx=20, pady=(14, 12))

        self.hide_tab = ttk.Frame(notebook)
        self.reveal_tab = ttk.Frame(notebook)
        self.analyze_tab = ttk.Frame(notebook)
        notebook.add(self.hide_tab, text="Hide")
        notebook.add(self.reveal_tab, text="Reveal")
        notebook.add(self.analyze_tab, text="Analyze")

        self.hide_content = self._make_scrollable_page(self.hide_tab)
        self.reveal_content = self._make_scrollable_page(self.reveal_tab)
        self.analyze_content = self._make_scrollable_page(self.analyze_tab)
        self._build_hide_tab(self.hide_content)
        self._build_reveal_tab(self.reveal_content)
        self._build_analyze_tab(self.analyze_content)
        notebook.select(self.hide_tab)

        self.status = tk.StringVar(value="Ready  ·  Choose a tab to get started")
        status_bar = ttk.Label(root, textvariable=self.status, style="Status.TLabel",
                               anchor="w", padding=(20, 8))
        status_bar.pack(fill="x", side="bottom")
        notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        root.bind_all("<MouseWheel>", self._on_page_mousewheel)
        root.bind_all("<Button-4>", self._on_page_mousewheel)
        root.bind_all("<Button-5>", self._on_page_mousewheel)
        root.state("zoomed")

    def _configure_style(self):
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        self.root.configure(background="#e8f1f7")
        style.configure(".", font=("Segoe UI", 10), foreground="#23384a")
        style.configure("TFrame", background="#e8f1f7")
        style.configure("GlassPage.TFrame", background="#f7fbff", borderwidth=1,
                        relief="solid")
        style.configure("Header.TFrame", background="#123d50")
        style.configure("TLabel", background="#f7fbff", foreground="#23384a")
        style.configure("Eyebrow.TLabel", background="#123d50", foreground="#93e4df",
                        font=("Segoe UI", 9, "bold"))
        style.configure("Title.TLabel", background="#123d50", foreground="#f5fbff",
                        font=("Segoe UI", 21, "bold"))
        style.configure("Subtitle.TLabel", background="#123d50", foreground="#c1d4de",
                        font=("Segoe UI", 10))
        style.configure("PageTitle.TLabel", font=("Segoe UI", 16, "bold"),
                        foreground="#173d52")
        style.configure("PageDescription.TLabel", foreground="#637c8d")
        style.configure("Studio.TNotebook", background="#e8f1f7", borderwidth=0,
                        tabmargins=(0, 0, 0, 0))
        style.configure("Studio.TNotebook.Tab", padding=(18, 10),
                        background="#dce9f0", foreground="#526b7b",
                        font=("Segoe UI", 10, "bold"))
        style.map("Studio.TNotebook.Tab",
                  background=[("selected", "#f7fbff"), ("active", "#e5f0f5")],
                  foreground=[("selected", "#087f83")])
        style.configure("TButton", padding=(12, 8), background="#e6eff4",
                        foreground="#294656", borderwidth=1, relief="flat")
        style.map("TButton", background=[("active", "#d5e7ed")])
        style.configure("Primary.TButton", padding=(15, 10), background="#087f83",
                        foreground="#ffffff", font=("Segoe UI", 10, "bold"))
        style.map("Primary.TButton",
                  background=[("active", "#06696e"), ("disabled", "#aabdc5")],
                  foreground=[("disabled", "#f7fbff")])
        style.configure("TRadiobutton", background="#f7fbff", foreground="#294656")
        style.configure("TCheckbutton", background="#f7fbff", foreground="#294656")
        style.configure("TEntry", padding=8, fieldbackground="#ffffff",
                        foreground="#23384a")
        style.configure("TLabelframe", background="#f7fbff")
        style.configure("TLabelframe.Label", background="#f7fbff",
                        foreground="#087f83", font=("Segoe UI", 9, "bold"))
        style.configure("Status.TLabel", background="#dce9f0", foreground="#526b7b",
                        font=("Segoe UI", 9))

    def _add_page_intro(self, tab, title, description):
        ttk.Label(tab, text=title, style="PageTitle.TLabel").pack(anchor="w")
        ttk.Label(tab, text=description, style="PageDescription.TLabel",
                  wraplength=850).pack(anchor="w", pady=(2, 12))

    def _make_scrollable_page(self, parent):
        canvas = tk.Canvas(parent, background="#e8f1f7", highlightthickness=0)
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        content = ttk.Frame(canvas, style="GlassPage.TFrame", padding=16)
        window = canvas.create_window((0, 0), window=content, anchor="nw")
        content.bind(
            "<Configure>",
            lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind(
            "<Configure>",
            lambda event: canvas.itemconfigure(window, width=event.width))
        self._page_canvases = getattr(self, "_page_canvases", [])
        self._page_canvases.append(canvas)
        return content

    def _on_page_mousewheel(self, event):
        if event.num == 4:
            direction = -1
        elif event.num == 5:
            direction = 1
        else:
            direction = -int(event.delta / 120)
        for canvas in self._page_canvases:
            left, top = canvas.winfo_rootx(), canvas.winfo_rooty()
            right, bottom = left + canvas.winfo_width(), top + canvas.winfo_height()
            if left <= event.x_root < right and top <= event.y_root < bottom:
                canvas.yview_scroll(direction, "units")
                return "break"

    def _add_key_entry(self, parent, label):
        ttk.Label(parent, text=label).pack(anchor="w")
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=4)
        entry = ttk.Entry(row, show="*", width=38)
        entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        visible = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            row, text="Show key", variable=visible,
            command=lambda: entry.configure(show="" if visible.get() else "*")
        ).pack(side="left")
        return entry

    def _set_status(self, text):
        self.status.set(text)

    def _run_background(self, action, work, on_success, button, on_error=None):
        if self._busy:
            self._set_status("Please wait for the current task to finish")
            return
        self._busy = True
        button.configure(state="disabled")
        self._set_status(f"{action}  ·  Working...")
        result_queue = queue.Queue()

        def run():
            try:
                result_queue.put((True, work()))
            except Exception as exc:
                result_queue.put((False, exc))

        def check_result():
            try:
                succeeded, result = result_queue.get_nowait()
            except queue.Empty:
                self.root.after(50, check_result)
                return
            self._busy = False
            button.configure(state="normal")
            if succeeded:
                on_success(result)
            elif on_error:
                self._set_status(f"{action} failed")
                on_error(result)
            elif isinstance(result, stego.StegoError):
                self._set_status(f"{action} failed")
                messagebox.showerror("Error", str(result))
            else:
                self._set_status(f"{action} failed")
                messagebox.showerror("Unexpected error", str(result))

        threading.Thread(target=run, daemon=True).start()
        self.root.after(50, check_result)

    def _on_tab_changed(self, event):
        tab_text = event.widget.tab(event.widget.select(), "text")
        self._set_status(f"{tab_text}  ·  Ready")

    # ---------------------------------------------------------------- shared
    def _show_preview(self, label, img, size=(320, 200)):
        thumb = img.copy()
        thumb.thumbnail(size)
        photo = ImageTk.PhotoImage(thumb)
        label.configure(image=photo)
        label.image = photo  # keep a reference so it is not garbage collected

    def _pick_image(self, title):
        """Ask for an image; return (path, rgb_image) or (None, None)."""
        path = filedialog.askopenfilename(title=title, filetypes=IMAGE_TYPES)
        if not path:
            return None, None
        try:
            return path, stego._load_rgb(path)
        except stego.StegoError as exc:
            messagebox.showerror("Error", str(exc))
            return None, None

    @staticmethod
    def _set_text(box, text):
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", text)
        box.configure(state="disabled")

    # ------------------------------------------------------------------ hide
    def _build_hide_tab(self, tab):
        action_bar = ttk.Frame(self.hide_tab, style="GlassPage.TFrame",
                               padding=(16, 10, 16, 12))
        action_bar.pack(side="bottom", fill="x")
        self.hide_button = ttk.Button(
            action_bar, text="Hide and save as PNG",
            style="Primary.TButton", command=self.hide)
        self.hide_button.pack(fill="x", ipady=3)

        self._add_page_intro(tab, "Hide a message or file",
                             "Choose a cover image, add what you want to hide, and save a new PNG.")
        ttk.Button(tab, text="1. Choose cover image...",
                   command=self.choose_cover).pack(anchor="w")

        self.cover_info = ttk.Label(tab, text="No image selected")
        self.cover_info.pack(anchor="w", pady=(4, 4))

        self.cover_preview = ttk.Label(tab)
        self.cover_preview.pack(pady=4)

        ttk.Label(tab, text="2. What do you want to hide?").pack(anchor="w")
        self.mode = tk.StringVar(value="text")
        modes = ttk.Frame(tab)
        modes.pack(anchor="w")
        ttk.Radiobutton(modes, text="A text message", variable=self.mode,
                        value="text", command=self._switch_mode).pack(side="left", padx=(0, 15))
        ttk.Radiobutton(modes, text="A file (PDF, image, zip, document...)",
                        variable=self.mode, value="file",
                        command=self._switch_mode).pack(side="left")

        self.input_area = ttk.Frame(tab)
        self.input_area.pack(fill="x", pady=6)

        self.text_frame = ttk.Frame(self.input_area)
        ttk.Label(self.text_frame, text="Type the secret message:").pack(anchor="w")
        self.message_box = tk.Text(self.text_frame, height=4, wrap="word",
                                   font=("Segoe UI", 10), bg="#ffffff", fg="#243247",
                                   insertbackground="#167d8d", selectbackground="#b9e1e6",
                                   relief="solid", borderwidth=1, highlightthickness=0,
                                   padx=8, pady=8)
        self.message_box.pack(fill="x", pady=4)

        self.file_frame = ttk.Frame(self.input_area)
        ttk.Button(self.file_frame, text="Choose file to hide...",
                   command=self.choose_hide_file).pack(anchor="w")
        self.file_info = ttk.Label(self.file_frame, text="No file selected", wraplength=700)
        self.file_info.pack(anchor="w", pady=4)

        self.text_frame.pack(fill="x")  # text mode is the default

        self.hide_password = self._add_key_entry(
            tab, "3. Secret key (optional - leave empty for none):")

    def _switch_mode(self):
        self.text_frame.pack_forget()
        self.file_frame.pack_forget()
        if self.mode.get() == "file":
            self.file_frame.pack(fill="x")
        else:
            self.text_frame.pack(fill="x")

    def choose_cover(self):
        path, img = self._pick_image("Choose cover image")
        if not path:
            return
        self.cover_path = path
        self.cover_capacity = stego.capacity_bytes(img)
        self._show_preview(self.cover_preview, img, size=(260, 150))
        self.cover_info.configure(
            text=f"{os.path.basename(path)}  -  {img.size[0]} x {img.size[1]} px"
                 f"  -  holds about {self.cover_capacity} bytes")
        self._set_status(f"Cover selected  ·  Capacity about {self.cover_capacity:,} bytes")
        self._update_fit()

    def choose_hide_file(self):
        path = filedialog.askopenfilename(
            title="Choose the file to hide", filetypes=[("All files", "*.*")])
        if not path:
            return
        try:
            os.path.getsize(path)
        except OSError as exc:
            messagebox.showerror("Error", f"Cannot read the file: {exc}")
            return
        self.hide_file_path = path
        self._update_fit()

    def _update_fit(self):
        """Show the chosen file's size and whether it is likely to fit."""
        if not self.hide_file_path:
            return
        size = os.path.getsize(self.hide_file_path)
        text = f"{os.path.basename(self.hide_file_path)}  -  {size} bytes"
        if self.cover_capacity is not None:
            if size <= self.cover_capacity:
                text += "   (fits in the chosen image)"
            else:
                text += ("   (WARNING: bigger than the image's guaranteed room; "
                         "it only fits if it compresses well - try a bigger image)")
        self.file_info.configure(text=text)

    def hide(self):
        if not self.cover_path:
            messagebox.showwarning("Missing image", "Please choose a cover image first.")
            return
        mode = self.mode.get()
        message = ""
        if mode == "text":
            message = self.message_box.get("1.0", "end-1c")
            if message.strip() == "":
                messagebox.showwarning("Missing message", "Please type a message to hide.")
                return
        elif not self.hide_file_path:
            messagebox.showwarning("Missing file", "Please choose the file to hide.")
            return

        password = self.hide_password.get() or None
        out = filedialog.asksaveasfilename(
            title="Save stego image as", defaultextension=".png",
            filetypes=[("PNG image", "*.png")])
        if not out:
            return
        if not out.lower().endswith(".png"):
            out += ".png"
        if os.path.abspath(out) == os.path.abspath(self.cover_path):
            messagebox.showerror("Error", "Save to a different file name so the "
                                          "original image is not overwritten.")
            return
        cover_path = self.cover_path
        hide_file_path = self.hide_file_path

        def hide_data():
            if mode == "file":
                return stego.hide_file(cover_path, out, hide_file_path, password)
            return stego.hide_message(cover_path, out, message, password)

        def hide_finished(result):
            self.last_hidden_path = os.path.normcase(os.path.abspath(out))
            self.stego_path = out
            self.reveal_password.delete(0, "end")
            if password:
                self.reveal_password.insert(0, password)
            self.stego_info.configure(
                text=f"{os.path.basename(out)}  ·  saved image selected automatically")
            self.download_button.configure(state="disabled")
            self._set_text(
                self.output_box,
                "Your newly saved image is selected. Click Reveal hidden data to check it.")
            self.notebook.select(self.reveal_tab)
            if mode == "file":
                name, size = result
                what = f"Hidden the file '{name}' ({size} bytes)."
            else:
                what = f"Hidden {result} bytes of text."
            keyed = "\nProtected with your secret key." if password else ""
            self._set_status(f"Image saved  ·  ready to reveal")
            messagebox.showinfo("Success", f"{what}{keyed}\nSaved to:\n{out}")
            if messagebox.askyesno("Difference map",
                                   "Show a map of the pixels that were changed?"):
                self.show_difference(cover_path, out)

        self._run_background("Hiding data", hide_data, hide_finished, self.hide_button)

    # ---------------------------------------------------------------- reveal
    def _build_reveal_tab(self, tab):
        self._add_page_intro(tab, "Reveal hidden data",
                             "Select a PNG and enter its secret key if one was used.")
        ttk.Button(tab, text="1. Choose stego image (PNG)...",
                   command=self.choose_stego).pack(anchor="w")

        self.stego_info = ttk.Label(tab, text="No image selected")
        self.stego_info.pack(anchor="w", pady=(4, 4))

        self.stego_preview = ttk.Label(tab)
        self.stego_preview.pack(pady=4)

        self.reveal_password = self._add_key_entry(
            tab, "2. Secret key (only if one was used):")

        self.reveal_button = ttk.Button(tab, text="3. Reveal hidden data",
                                        style="Primary.TButton", command=self.reveal)
        self.reveal_button.pack(anchor="w", pady=6)

        self.download_button = ttk.Button(
            tab, text="Download revealed file...", style="Primary.TButton",
            command=self.save_revealed, state="disabled")
        self.download_button.pack(anchor="w", pady=(2, 10), ipadx=12)

        ttk.Label(tab, text="Result (a hidden text is shown here; a hidden file is saved):").pack(anchor="w")
        self.output_box = tk.Text(tab, height=6, wrap="word", state="disabled",
                                  font=("Segoe UI", 10), bg="#ffffff", fg="#243247",
                                  selectbackground="#b9e1e6", relief="solid",
                                  borderwidth=1, highlightthickness=0, padx=8, pady=8)
        self.output_box.pack(fill="x", pady=4)

        # shown only when a hidden FILE was revealed
        self.revealed = None          # {"name": ..., "data": ...}
        self.reveal_file_preview = ttk.Label(tab)

    def choose_stego(self):
        path, img = self._pick_image("Choose stego image")
        if not path:
            return
        if os.path.normcase(os.path.abspath(path)) != self.last_hidden_path:
            self.reveal_password.delete(0, "end")
            self.last_hidden_path = None
        self.stego_path = path
        self._show_preview(self.stego_preview, img)
        self.stego_info.configure(
            text=f"{os.path.basename(path)}  -  {img.size[0]} x {img.size[1]} px")
        self._set_status(f"Stego image selected  ·  {os.path.basename(path)}")

    def reveal(self):
        if not self.stego_path:
            messagebox.showwarning("Missing image", "Please choose a stego image first.")
            return
        stego_path = self.stego_path
        password = self.reveal_password.get() or None
        self.revealed = None
        self.download_button.configure(state="disabled")
        self.reveal_file_preview.pack_forget()
        self._set_text(
            self.output_box,
            "Reading hidden data... Large images may take a little while.")

        def reveal_data():
            result = stego.reveal(stego_path, password)
            preview = None
            if result["kind"] == "file":
                from io import BytesIO
                from PIL import Image
                try:
                    img = Image.open(BytesIO(result["data"]))
                    img.load()
                    preview = img.convert("RGB")
                except Exception:
                    pass
            return result, preview

        def reveal_finished(payload):
            result, preview = payload
            if result["kind"] == "text":
                self._set_text(self.output_box, result["text"])
                self._set_status("Hidden text revealed")
                return

            name = stego.safe_filename(result["name"])
            size = len(result["data"])
            self.revealed = {"name": name, "data": result["data"]}
            self.download_button.configure(state="normal")
            self._set_text(self.output_box,
                           f"A hidden file was found: '{name}' ({size:,} bytes).\n"
                           "Use the Download revealed file button above to save it.")
            self.reveal_file_preview.pack(pady=4)
            self.reveal_file_preview.configure(image="")
            self._set_status(f"Hidden file found  ·  {name} ({size:,} bytes)")
            if preview is not None:
                self._show_preview(self.reveal_file_preview, preview, size=(320, 200))

        def reveal_failed(exc):
            self.revealed = None
            self.download_button.configure(state="disabled")
            if "No hidden data found" in str(exc):
                guidance = (
                    f"{exc}\n\n"
                    "If you just hid this data in the app, the key should be "
                    "filled in automatically. Otherwise, enter the exact same "
                    "key used when hiding it. Make sure you selected the "
                    "original PNG and did not edit or convert it."
                )
                self._set_text(self.output_box, guidance)
                self._set_status("Check the selected image and secret key")
            else:
                self._set_text(self.output_box, str(exc))
            messagebox.showerror("Error", str(exc))

        self._run_background("Revealing data", reveal_data, reveal_finished,
                             self.reveal_button, reveal_failed)

    def save_revealed(self):
        if not self.revealed:
            return
        name = self.revealed["name"]
        ext = os.path.splitext(name)[1]
        options = {"title": "Save the hidden file as", "initialfile": name}
        if ext:
            options["defaultextension"] = ext
            options["filetypes"] = [
                (ext.lstrip(".").upper() + " file", "*" + ext), ("All files", "*.*")]
        save_path = filedialog.asksaveasfilename(**options)
        if not save_path:
            return
        if ext and not os.path.splitext(save_path)[1]:
            save_path += ext
        try:
            with open(save_path, "wb") as fh:
                fh.write(self.revealed["data"])
        except OSError as exc:
            messagebox.showerror("Error", f"Cannot save the file: {exc}")
            return
        self._set_text(self.output_box, f"Saved to:\n{save_path}")
        self._set_status(f"File downloaded  ·  {os.path.basename(save_path)}")
        messagebox.showinfo("Download complete", f"File saved to:\n{save_path}")

    # --------------------------------------------------------------- analyze
    def _build_analyze_tab(self, tab):
        self._add_page_intro(tab, "Analyze an image",
                             "Check for hidden data or compare a stego image with its original.")
        ttk.Button(tab, text="1. Choose image to analyze...",
                   command=self.choose_analyze).pack(anchor="w")

        self.analyze_info = ttk.Label(tab, text="No image selected")
        self.analyze_info.pack(anchor="w", pady=(4, 4))

        self.analyze_preview = ttk.Label(tab)
        self.analyze_preview.pack(pady=4)

        buttons = ttk.Frame(tab)
        buttons.pack(anchor="w", pady=6)
        self.detect_button = ttk.Button(buttons, text="2a. Detect hidden data",
                                        command=self.detect)
        self.detect_button.pack(side="left", padx=(0, 10))
        self.compare_button = ttk.Button(buttons, text="2b. Compare with original...",
                                         command=self.compare)
        self.compare_button.pack(side="left")

        ttk.Label(tab, text="Report:").pack(anchor="w")
        self.report_box = tk.Text(tab, height=10, wrap="word", state="disabled",
                                  font=("Segoe UI", 10), bg="#ffffff", fg="#243247",
                                  selectbackground="#b9e1e6", relief="solid",
                                  borderwidth=1, highlightthickness=0, padx=8, pady=8)
        self.report_box.pack(fill="x", pady=4)

    def choose_analyze(self):
        path, img = self._pick_image("Choose image to analyze")
        if not path:
            return
        self.analyze_path = path
        self._show_preview(self.analyze_preview, img)
        self.analyze_info.configure(
            text=f"{os.path.basename(path)}  -  {img.size[0]} x {img.size[1]} px")

    def detect(self):
        if not self.analyze_path:
            messagebox.showwarning("Missing image", "Please choose an image first.")
            return
        analyze_path = self.analyze_path

        def detect_data():
            return stego.format_detection(stego.detect_hidden(analyze_path))

        def detection_ready(report):
            self._set_text(self.report_box, report)
            self._set_status("Detection report ready")

        self._run_background("Analyzing image", detect_data, detection_ready,
                             self.detect_button)

    def compare(self):
        if not self.analyze_path:
            messagebox.showwarning("Missing image", "Please choose the stego image first.")
            return
        original, _ = self._pick_image("Choose the ORIGINAL image")
        if not original:
            return
        analyze_path = self.analyze_path

        def compare_data():
            report = stego.format_comparison(stego.compare_images(original, analyze_path))
            difference = stego.difference_image(original, analyze_path)
            return report, difference

        def comparison_ready(result):
            report, difference = result
            self._set_text(self.report_box, report)
            self._set_status("Comparison complete  ·  Difference map opened")
            self._display_difference(difference)

        self._run_background("Comparing images", compare_data, comparison_ready,
                             self.compare_button)

    def show_difference(self, original_path, stego_path):
        """Open a window with the difference map (changed pixels in red)."""
        def create_difference():
            return stego.difference_image(original_path, stego_path)

        self._run_background("Creating difference map", create_difference,
                             self._display_difference, self.hide_button)

    def _display_difference(self, diff):
        window = tk.Toplevel(self.root)
        window.title("Difference map - changed pixels shown in red")
        label = ttk.Label(window)
        label.pack(padx=10, pady=10)
        self._show_preview(label, diff, size=(760, 560))
        ttk.Label(window, text="Red dots = pixels whose colour changed by 1 "
                               "(invisible in the real image).").pack(pady=(0, 10))


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
