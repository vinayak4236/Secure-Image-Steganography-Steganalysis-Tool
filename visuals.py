"""
visuals.py - draws the "Behind the Scenes" pictures on a tkinter Canvas.

Visualizer(canvas, after, after_cancel)
    draw_pipeline(statuses)  - the strip of 11 stages (done / current / ...)
    draw_detail(viz)         - the picture for one step (viz comes from
                               inspector.walkthrough); some are animated
    stop()                   - cancel running animations

Only plain Canvas calls are used, so nothing here needs extra packages
(except Pillow's ImageTk for the small image preview in the "Key" step).
"""

import colorsys

NAMES = ["Input", "Shrink", "Prepare", "Find spots", "Scramble", "Hide",
         "Save PNG", "Send", "Check", "Reveal", "Privacy"]
W, H = 780, 270
PIPE_H = 50

STATUS_COLOR = {
    "done": "#2e7d32", "current": "#1a4fa0", "pending": "#b0bec5",
    "bad": "#c62828", "skipped": "#e0e0e0",
}
FONT = ("Segoe UI", 9)
FONT_B = ("Segoe UI", 10, "bold")
MONO = ("Consolas", 9)
GREEN, RED, BLUE, ORANGE, GREY = "#2e7d32", "#c62828", "#1a4fa0", "#ef6c00", "#607d8b"


def _color(b):
    r, g, bl = colorsys.hsv_to_rgb(b / 255.0, 0.55, 0.92)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(bl * 255))


def _hex(data):
    return " ".join("%02x" % b for b in data)


class Visualizer:
    def __init__(self, canvas, after, after_cancel):
        self.c = canvas
        self._after = after
        self._cancel = after_cancel
        self._jobs = []
        self._imgs = []          # keep PhotoImage references alive

    # ------------------------------------------------------------ helpers
    def stop(self):
        for job in self._jobs:
            try:
                self._cancel(job)
            except Exception:
                pass
        self._jobs = []

    def _later(self, ms, fn):
        self._jobs.append(self._after(ms, fn))

    def _text(self, x, y, text, **kw):
        kw.setdefault("font", FONT)
        kw.setdefault("anchor", "w")
        kw.setdefault("fill", "#263238")
        return self.c.create_text(x, y, text=text, tags="detail", **kw)

    def _rect(self, x0, y0, x1, y1, **kw):
        kw.setdefault("outline", "")
        return self.c.create_rectangle(x0, y0, x1, y1, tags="detail", **kw)

    def _grid(self, x, y, digest, cell):
        for i in range(32):
            r, col = divmod(i, 8)
            fill = _color(digest[i]) if digest else "#cfd8dc"
            self._rect(x + col * cell, y + r * cell,
                       x + (col + 1) * cell - 2, y + (r + 1) * cell - 2, fill=fill)

    # ----------------------------------------------------------- pipeline
    def draw_pipeline(self, statuses):
        c = self.c
        c.delete("pipe")
        bw = (W - 20) / len(NAMES)
        for i, name in enumerate(NAMES):
            st = statuses[i] if i < len(statuses) else "pending"
            x0 = 10 + i * bw
            fill = STATUS_COLOR[st]
            c.create_rectangle(x0 + 2, 8, x0 + bw - 2, 8 + 34, fill=fill,
                               outline="", tags="pipe")
            fg = "#ffffff" if st != "skipped" else "#9e9e9e"
            c.create_text(x0 + bw / 2, 18, text=str(i + 1), fill=fg,
                          font=("Segoe UI", 9, "bold"), tags="pipe")
            c.create_text(x0 + bw / 2, 33, text=name, fill=fg,
                          font=("Segoe UI", 8), tags="pipe")
        c.create_line(10, PIPE_H + 6, W - 10, PIPE_H + 6, fill="#cfd8dc", tags="pipe")

    # ------------------------------------------------------------- detail
    def draw_detail(self, viz):
        self.stop()
        self.c.delete("detail")
        self._imgs = []
        draw = getattr(self, "_draw_" + viz["kind"], None)
        if draw:
            draw(viz)

    def _title(self, text):
        self._text(15, 72, text, font=FONT_B, fill=BLUE)

    # 1 -------------------------------------------------------------- hash
    def _draw_hash(self, v):
        self._title("Make a quick check of the original data")
        self._text(30, 96, "Check for your data", fill=GREY)
        self._grid(30, 108, v["digest"], 30)
        self._text(300, 170, "!=", font=("Segoe UI", 22, "bold"), anchor="center", fill=RED)
        self._text(330, 96, "After changing one tiny bit", fill=GREY)
        self._grid(330, 108, v["digest2"], 30)
        self._text(595, 150, "A tiny change makes a different\ncheck. This helps us notice if\nthe data was changed.", fill="#37474f")

    # 2 ----------------------------------------------------------- compress
    def _draw_compress(self, v):
        self._title("Try to make the data smaller")
        before, after = max(v["before"], 1), max(v["after"], 1)
        scale = 560.0 / before
        self._text(20, 120, "Before", fill=GREY)
        self._rect(120, 108, 120 + 560, 132, fill="#90a4ae")
        self._text(690, 120, f"{before} B")
        self._text(20, 170, "After", fill=GREY)
        width = max(4, after * scale)
        self._rect(120, 158, 120 + width, 182, fill=GREEN if v["used"] else "#bdbdbd")
        self._text(125 + width + 6, 170, f"{after} B")
        if v["used"]:
            self._text(120, 215, f"Saved {100 - after * 100.0 / before:.1f}% - fewer pixels "
                       "need to change.", font=FONT_B, fill=GREEN)
        else:
            self._text(120, 215, "Not smaller, so compression is skipped.",
                       font=FONT_B, fill=ORANGE)

    # 3 -------------------------------------------------------------- layout
    def _draw_layout(self, v):
        self._title("Add a label and a damage check")
        parts = [(n, s) for n, s in v["parts"] if s > 0]
        total = float(sum(s for _, s in parts)) or 1.0
        raw = [60 + 560 * s / total for _, s in parts]
        k = 740.0 / sum(raw)
        colors = ["#5c6bc0", "#26a69a", "#ffa726", "#66bb6a", "#ef5350"]
        palette = {"Marker": colors[0], "Flags+len": colors[1], "Name": colors[2],
                   "Data": colors[3], "CRC32": colors[4]}
        display_names = {"Marker": "Start", "Flags+len": "Info", "Name": "Name",
                         "Data": "Data", "CRC32": "Check"}
        x = 20
        for (name, size), w in zip(parts, raw):
            w *= k
            self._rect(x, 105, x + w - 3, 150, fill=palette[name])
            self._text(x + w / 2, 122, display_names[name], anchor="center",
                       fill="white", font=FONT_B)
            self._text(x + w / 2, 139, f"{size} B", anchor="center", fill="white")
            x += w
        self._text(20, 180, "The label tells the app what is hidden and where it ends.",
                   fill="#37474f")
        self._text(20, 202, "The check helps the app reject damaged data.",
                   fill="#37474f")

    # 4 ------------------------------------------------------------ positions
    def _draw_positions(self, v):
        self._title("Choose places in the picture")
        w, h = v["size"]
        thumb = v["thumb"]
        tw, th = thumb.size
        x0, y0 = 20, 88
        try:
            from PIL import ImageTk
            photo = ImageTk.PhotoImage(thumb)
            self._imgs.append(photo)
            self.c.create_image(x0, y0, image=photo, anchor="nw", tags="detail")
        except Exception:
            self._rect(x0, y0, x0 + tw, y0 + th, fill="#cfd8dc")
        self.c.create_rectangle(x0, y0, x0 + tw, y0 + th, outline="#455a64", tags="detail")
        pts = [(x0 + px * tw / float(w), y0 + py * th / float(h)) for px, py in v["points"]]
        dots = []

        def batch(start):
            for px, py in pts[start:start + 20]:
                self.c.create_oval(px - 1.5, py - 1.5, px + 1.5, py + 1.5,
                                   fill=RED, outline="", tags="detail")
            if start + 20 < len(pts):
                self._later(25, lambda: batch(start + 20))
        batch(0)
        if v["keyed"]:
            msg = ("With a key, bits are spread around\nthe picture.\n\n"
                   "Use the same key to find them again.")
        else:
            msg = ("Without a key, bits start at the\ntop-left corner.\n\n"
                   "The red dots show where the data goes.")
        self._text(290, 150, msg, fill="#37474f")
        self._text(290, 100, "Red dots = first %d bits" % len(pts), fill=RED, font=FONT_B)

    # 5 ----------------------------------------------------------------- xor
    def _draw_xor(self, v):
        self._title("Scramble the data before hiding it")
        rows = [("Data", v["payload"], "#e3f2fd", 100),
                ("Pattern", v["ks"], "#fff3e0", 148),
                ("Hidden version", v["out"], "#e8f5e9", 196)]
        for label, data, fill, y in rows:
            self._text(20, y + 16, label, font=FONT_B)
            for i, b in enumerate(data):
                x = 130 + i * 74
                self._rect(x, y, x + 68, y + 32, fill=fill, outline="#90a4ae")
                self._text(x + 34, y + 16, "%02x" % b, anchor="center", font=("Consolas", 12))
        self._text(95, 140, "mix", font=FONT_B, fill=RED)
        self._text(95, 188, "=", font=FONT_B, fill=RED)
        self._text(130, 250, "The hidden data looks less like ordinary text. This is not encryption.",
                   fill="#37474f")

    # 6 --------------------------------------------------------------- embed
    def _draw_embed(self, v):
        self._title("Hide data with tiny color changes")
        self._text(150, 92, "Before", fill=GREY)
        self._text(340, 92, "After", fill=GREY)
        for i, (ch, x, y, old, new, bit) in enumerate(v["rows"]):
            ry = 104 + i * 20
            self._text(15, ry + 7, f"({x},{y}) {ch}", font=MONO)
            for k in range(8):
                shift = 7 - k
                last = k == 7
                ob, nb = (old >> shift) & 1, (new >> shift) & 1
                self._rect(150 + k * 18, ry, 150 + k * 18 + 16, ry + 15,
                           fill="#ffe0b2" if last else "#eceff1", outline="#b0bec5")
                self._text(158 + k * 18, ry + 7, str(ob), anchor="center", font=MONO)
                changed = last and ob != nb
                self._rect(340 + k * 18, ry, 340 + k * 18 + 16, ry + 15,
                           fill=(ORANGE if changed else "#ffe0b2") if last else "#eceff1",
                           outline="#b0bec5")
                self._text(348 + k * 18, ry + 7, str(nb), anchor="center", font=MONO,
                           fill="white" if changed else "#263238")
            self._text(310, ry + 7, "->", anchor="center", font=FONT_B)
            self._text(495, ry + 7, f"{old} -> {new}   (hide {bit})", font=MONO,
                       fill=ORANGE if old != new else GREY)
        self._text(640, 150, "%d of %d color values\nchanged (%.2f%%),\neach by at most 1 shade." %
                   (v["changed"], v["total"], v["changed"] * 100.0 / v["total"]),
                   fill="#37474f")

    # 7 ------------------------------------------------------------------ png
    def _draw_png(self, v):
        self._title("Save as PNG to keep the hidden data")
        self._rect(40, 95, 150, 215, fill="#e3f2fd", outline=BLUE)
        self._text(95, 140, "PNG", anchor="center", font=("Segoe UI", 18, "bold"), fill=BLUE)
        self._text(95, 175, f"{v['size']} bytes", anchor="center")
        self._text(95, 232, _hex(v["sig"]), anchor="center", font=("Consolas", 8), fill=GREY)
        self._rect(230, 105, 740, 145, fill="#e8f5e9", outline=GREEN)
        self._text(245, 125, "PNG keeps the colors exactly, so the hidden data survives.",
                   fill=GREEN, font=FONT_B)
        self._rect(230, 165, 740, 205, fill="#ffebee", outline=RED)
        self._text(245, 185, "JPEG can change the colors and damage the hidden data.",
                   fill=RED, font=FONT_B)

    # 8 --------------------------------------------------------------- network
    def _draw_network(self, v):
        n, shown = v["segments"], min(v["segments"], 24)
        tamper = v["tamper"]
        self._title("Send the picture between two parts of the app")
        self._rect(20, 100, 110, 200, fill="#e3f2fd", outline=BLUE)
        self._text(65, 150, "This app", anchor="center", font=FONT_B, fill=BLUE)
        self._rect(670, 100, 760, 200, fill="#eceff1", outline=GREY)
        self._text(715, 85, "Other part", anchor="center", font=FONT_B, fill=GREY)
        fill_id = self._rect(671, 200, 759, 200, fill="#a5d6a7")
        self.c.create_line(110, 150, 670, 150, dash=(4, 4), fill="#90a4ae", tags="detail")
        counter = self._text(390, 205, "", anchor="center")
        info = f"{v['size']} bytes -> {n} small pieces"
        if n > shown:
            info += f"   (showing {shown})"
        self._text(390, 228, info, anchor="center", fill="#37474f")
        self._text(390, 248, "The picture is put back together when it arrives",
                   anchor="center", fill=GREY)
        bad = shown // 2 if tamper else -1
        items = {}
        state = {"t": 0}
        travel, gap, x_from, x_to = 30, 3, 118, 645

        def tick():
            t = state["t"]
            arrived = 0
            for i in range(shown):
                p = t - i * gap
                if p < 0:
                    continue
                frac = min(1.0, p / float(travel))
                x = x_from + (x_to - x_from) * frac
                if frac >= 1.0:
                    arrived += 1
                    if i in items:
                        self.c.delete(items.pop(i))
                    continue
                if i not in items:
                    items[i] = self.c.create_rectangle(
                        x, 138, x + 22, 162, fill=RED if i == bad else BLUE,
                        outline="", tags="detail")
                else:
                    self.c.coords(items[i], x, 138, x + 22, 162)
            top = 200 - 98 * arrived / float(shown)
            self.c.coords(fill_id, 671, top, 759, 200)
            self.c.itemconfigure(counter, text=f"arrived {arrived}/{shown}"
                                 + ("   (red = one bit was changed)" if tamper else ""),
                                 fill=RED if tamper else "#263238")
            state["t"] += 1
            if arrived < shown:
                self._later(40, tick)
        tick()

    # 9 ---------------------------------------------------------------- verify
    def _draw_verify(self, v):
        self._title("Check that the picture arrived unchanged")
        self._text(60, 96, "Check before sending", fill=GREY)
        self._grid(60, 110, v["expected"], 22)
        self._text(400, 96, "Check after arrival", fill=GREY)
        self._grid(400, 110, v["received"], 22)
        self._text(300, 160, "=" if v["ok"] else "!=", anchor="center",
                   font=("Segoe UI", 30, "bold"), fill=GREEN if v["ok"] else RED)
        if v["ok"]:
            self._text(60, 235, "MATCH - the picture arrived unchanged.",
                       font=("Segoe UI", 12, "bold"), fill=GREEN)
        else:
            self._text(60, 235, "NO MATCH - the picture changed and is rejected.",
                       font=("Segoe UI", 12, "bold"), fill=RED)

    # 10 --------------------------------------------------------------- extract
    def _draw_extract(self, v):
        self._title("The hidden data is back")
        ok = v["ok"]
        self._text(40, 135, "OK" if ok else "X", anchor="center",
                   font=("Segoe UI", 34, "bold"), fill=GREEN if ok else RED)
        if v["what"] == "file":
            recovered = f"Recovered file: {v['name']}"
        else:
            recovered = "Recovered text message"
        self._text(100, 125, recovered, font=FONT_B)
        self._text(100, 155, "The recovered data matches the original."
                   if ok else "The recovered data does not match.", fill=GREEN if ok else RED)

    # 11 ------------------------------------------------------------------ spy
    def _draw_spy(self, v):
        self._title("What someone else can see")
        self._rect(20, 95, 260, 215, fill="#fafafa", outline="#90a4ae")
        self._text(140, 112, "What someone sees", anchor="center", font=FONT_B)
        self._text(140, 150, "89 50 4e 47 ...", anchor="center", font=("Consolas", 12))
        self._text(140, 175, "just a normal PNG picture", anchor="center", fill=GREY)
        for i, (label, leaked) in enumerate(v["attempts"]):
            y = 98 + i * 52
            self._rect(300, y, 760, y + 42, fill="#ffebee" if leaked else "#e8f5e9",
                       outline=RED if leaked else GREEN)
            self._text(315, y + 21, f"Without key: {label}", font=FONT_B)
            self._text(745, y + 21, "data found" if leaked else "nothing found",
                       anchor="e", font=FONT_B, fill=RED if leaked else GREEN)
        if any(leaked for _, leaked in v["attempts"]):
            self._text(300, 215, "Without a key, someone can read the hidden data.",
                       fill=RED, font=FONT_B)
        else:
            self._text(300, 215, "Without the key, it looks like an ordinary picture.",
                       fill=GREEN, font=FONT_B)
