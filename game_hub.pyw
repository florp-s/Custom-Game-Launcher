"""Game Hub: one window to launch all your games (Windows, Python 3.10+)."""
import colorsys
import csv
import json
import os
import string
import subprocess
import threading
import time
import tkinter as tk
import urllib.parse
import urllib.request
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog

CONFIG = Path.home() / ".game_hub.json"
PROFILE = Path.home() / ".game_hub_profile.json"
ICONS = Path.home() / ".game_hub_icons"
# Starting stripe colors; right-click a game to change its color
COLORS = ["#4fd1c5", "#c9a45c", "#f2c14e", "#9f7aea", "#e5566d", "#3d6df2"]
DEFAULT_GAMES = [
    "Wuthering Waves",
    "Silver Palace",
    "Arknights: Endfield",
    "Honkai: Star Rail",
    "Punishing: Gray Raven",
]
# Usual game file names, used by "Auto-find". Others are set with "Set game".
KNOWN_EXES = {
    # Many games use this file name, so find_games also checks the folder
    "client-win64-shipping.exe": "Wuthering Waves",
    "endfield.exe": "Arknights: Endfield",
    "starrail.exe": "Honkai: Star Rail",
    "pgr.exe": "Punishing: Gray Raven",
}
SKIP_DIRS = {"windows", "$recycle.bin", "programdata", "appdata", "node_modules"}
# Program names that mean a game is running, even if Play opens its launcher
PROCESS_NAMES = {
    "Wuthering Waves": "client-win64-shipping.exe",
    "Arknights: Endfield": "endfield.exe",
    "Honkai: Star Rail": "starrail.exe",
    "Punishing: Gray Raven": "pgr.exe",
}
CHECK_SECONDS = 30
BG, CARD, FG, MUTED = "#1c1917", "#292421", "#f5efe6", "#a89d8f"
BUTTON, PLAY = "#3d3530", "#c4623a"
HAND = "Segoe Print"  # handwritten font that comes with Windows


def load_games():
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        # Keep a copy of a damaged file instead of silently overwriting it
        try:
            CONFIG.replace(CONFIG.with_suffix(".bak"))
        except OSError:
            pass
    return [{"name": n, "game": "", "launcher": ""} for n in DEFAULT_GAMES]


def load_profile():
    try:
        return json.loads(PROFILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def last_played(stamp, now=None):
    if not stamp:
        return ""
    then = time.localtime(stamp)
    today = time.localtime(now)
    days = (time.mktime((today.tm_year, today.tm_mon, today.tm_mday, 12, 0, 0, 0, 0, -1))
            - time.mktime((then.tm_year, then.tm_mon, then.tm_mday, 12, 0, 0, 0, 0, -1)))
    days = round(days / 86400)
    if days <= 0:
        return "Played today"
    return "Played yesterday" if days == 1 else f"Played {days} days ago"


def pixel_rows(raw, size):
    """Turn BGRA bytes into the row format Tk's PhotoImage.put expects."""
    rows = []
    for y in range(size):
        line = raw[y * size * 4:(y + 1) * size * 4]
        rows.append("{" + " ".join(f"#{line[i+2]:02x}{line[i+1]:02x}{line[i]:02x}"
                                   for i in range(0, len(line), 4)) + "}")
    return " ".join(rows)


def windows_icon(path, background, size=32):
    """Read the icon Windows shows for a program or shortcut. None if unavailable."""
    if os.name != "nt" or not os.path.isfile(path):
        return None
    import ctypes
    from ctypes import wintypes as w

    class FileInfo(ctypes.Structure):
        _fields_ = [("icon", w.HICON), ("index", ctypes.c_int), ("attributes", w.DWORD),
                    ("name", w.WCHAR * 260), ("type", w.WCHAR * 80)]

    class BitmapHeader(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("width", w.LONG), ("height", w.LONG),
                    ("planes", w.WORD), ("bits", w.WORD), ("compression", w.DWORD),
                    ("image_size", w.DWORD), ("xppm", w.LONG), ("yppm", w.LONG),
                    ("used", w.DWORD), ("important", w.DWORD)]

    shell = ctypes.WinDLL("shell32")
    user = ctypes.WinDLL("user32")
    gdi = ctypes.WinDLL("gdi32")
    shell.SHGetFileInfoW.argtypes = [w.LPCWSTR, w.DWORD, ctypes.c_void_p, w.UINT, w.UINT]
    shell.SHGetFileInfoW.restype = ctypes.c_size_t
    user.DrawIconEx.argtypes = [w.HDC, ctypes.c_int, ctypes.c_int, w.HICON, ctypes.c_int,
                                ctypes.c_int, w.UINT, w.HBRUSH, w.UINT]
    user.DestroyIcon.argtypes = [w.HICON]
    gdi.CreateCompatibleDC.argtypes = [w.HDC]
    gdi.CreateCompatibleDC.restype = w.HDC
    gdi.CreateDIBSection.argtypes = [w.HDC, ctypes.c_void_p, w.UINT,
                                     ctypes.POINTER(ctypes.c_void_p), w.HANDLE, w.DWORD]
    gdi.CreateDIBSection.restype = w.HBITMAP
    gdi.SelectObject.argtypes = [w.HDC, w.HGDIOBJ]
    gdi.SelectObject.restype = w.HGDIOBJ
    gdi.DeleteObject.argtypes = [w.HGDIOBJ]
    gdi.DeleteDC.argtypes = [w.HDC]

    info = FileInfo()
    # 0x100 = return the icon
    if not shell.SHGetFileInfoW(path, 0, ctypes.byref(info), ctypes.sizeof(info), 0x100):
        return None
    dc = bitmap = None
    try:
        header = BitmapHeader(ctypes.sizeof(BitmapHeader), size, -size, 1, 32)
        bits = ctypes.c_void_p()
        dc = gdi.CreateCompatibleDC(None)
        bitmap = gdi.CreateDIBSection(dc, ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
        if not bitmap:
            return None
        old = gdi.SelectObject(dc, bitmap)
        r, g, b = (int(background[i:i + 2], 16) for i in (1, 3, 5))
        ctypes.memmove(bits, bytes((b, g, r, 255)) * size * size, size * size * 4)
        user.DrawIconEx(dc, 0, 0, info.icon, size, size, 0, None, 3)
        gdi.GdiFlush()
        raw = ctypes.string_at(bits, size * size * 4)
        gdi.SelectObject(dc, old)
        return pixel_rows(raw, size)
    finally:
        if bitmap:
            gdi.DeleteObject(bitmap)
        if dc:
            gdi.DeleteDC(dc)
        user.DestroyIcon(info.icon)


def simplify(text):
    return "".join(c for c in text.lower() if c.isalnum())


def match_icon(results, name):
    """Pick the icon of the listing whose title starts with the game's name."""
    wanted = simplify(name)
    for item in results:
        if wanted and simplify(item.get("trackName", "")).startswith(wanted):
            url = item.get("artworkUrl100", "")
            if url:
                # Ask Apple's image server for a small PNG, which Tk can open
                return url.rsplit("/", 1)[0] + "/88x88bb.png"
    return None


def download_icon(name):
    """Save the game's App Store icon and return its path, or None."""
    query = urllib.parse.urlencode(
        {"term": name, "entity": "software", "country": "us", "limit": 10})
    try:
        with urllib.request.urlopen(f"https://itunes.apple.com/search?{query}", timeout=15) as reply:
            url = match_icon(json.load(reply)["results"], name)
        if not url:
            return None
        with urllib.request.urlopen(url, timeout=15) as reply:
            data = reply.read()
        ICONS.mkdir(exist_ok=True)
        path = ICONS / f"{simplify(name)}.png"
        path.write_bytes(data)
        return str(path)
    except (OSError, ValueError, KeyError):
        return None


def running_programs():
    """Names of the programs Windows is running (reads the task list only)."""
    try:
        out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, timeout=20,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {row[0].lower() for row in csv.reader(out.decode(errors="replace").splitlines()) if row}


def process_name(game):
    """The program to watch for this game, or "" if there isn't one."""
    name = game.get("process") or PROCESS_NAMES.get(game["name"])
    if not name and game["game"].lower().endswith(".exe") and game["game"] != game["launcher"]:
        name = os.path.basename(game["game"])
    return (name or "").lower()


def add_playtime(games, running, seconds):
    """Add time to every running game. Returns True if anything changed."""
    changed = False
    for game in games:
        if process_name(game) in running:
            game["seconds"] = game.get("seconds", 0) + seconds
            game["played"] = time.time()
            changed = True
    return changed


def play_time(seconds):
    if seconds < 60:
        return ""
    if seconds < 3600:
        return f"{int(seconds // 60)} min"
    return f"{seconds / 3600:.1f} h"


def main_color(pixels):
    """The most prominent vivid color in a picture, or None if it's all dull."""
    groups = {}
    for r, g, b in pixels:
        hue, sat, val = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if sat < 0.25 or val < 0.25:
            continue  # skip black, white and grey areas
        group = groups.setdefault(int(hue * 12) % 12, [0, 0, 0, 0])
        weight = sat * val
        group[0] += weight
        for i, channel in enumerate((r, g, b), 1):
            group[i] += channel * weight
    if not groups:
        return None
    weight, r, g, b = max(groups.values())
    hue, sat, val = colorsys.rgb_to_hsv(r / weight / 255, g / weight / 255, b / weight / 255)
    # Keep it bright enough to show on the dark background
    return "#" + "".join(f"{round(c * 255):02x}"
                         for c in colorsys.hsv_to_rgb(hue, sat, max(val, 0.7)))


def find_games(roots, max_depth=9):
    """Search folders for known game files. Returns {game name: path}."""
    found = {}
    for root in roots:
        base_depth = str(root).rstrip("\\/").count(os.sep)
        for folder, dirs, files in os.walk(root):
            depth = folder.rstrip("\\/").count(os.sep) - base_depth
            if depth >= max_depth:
                dirs[:] = []
            else:
                dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
            for f in files:
                name = KNOWN_EXES.get(f.lower())
                if f.lower() == "client-win64-shipping.exe":
                    parts = folder.lower().replace("\\", "/").split("/")
                    if "wuthering waves game" not in parts:
                        continue
                if name:
                    found.setdefault(name, os.path.join(folder, f))
    return found


class Hub(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Game Hub")
        self.configure(bg=BG, padx=16, pady=16)
        self.resizable(False, False)
        self.games = load_games()
        self.scan_result = None
        self.last_check = time.monotonic()
        self.after(CHECK_SECONDS * 1000, self.watch)
        self.profile = load_profile()
        self.images = []
        for i, game in enumerate(self.games):
            game.setdefault("color", COLORS[i % len(COLORS)])

        tk.Label(self, text="my games ♡", bg=BG, fg=FG,
                 font=(HAND, 15)).pack(anchor="w")
        self.list_frame = tk.Frame(self, bg=BG)
        self.list_frame.pack(fill="x")
        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", pady=(12, 0))
        self.button(bar, "+ Add game", self.add_game).pack(side="left")
        self.scan_button = self.button(bar, "Auto-find", self.auto_find)
        self.scan_button.pack(side="left", padx=8)
        self.picture_button = self.button(bar, "Get pictures", self.get_pictures)
        self.picture_button.pack(side="left")
        name = self.profile.get("name")
        self.signature = f"homemade by {name}" if name else "homemade, with love"
        self.note = tk.Label(bar, text=self.signature, bg=BG, fg=MUTED, font=(HAND, 9))
        self.note.pack(side="right")
        self.draw()

    def watch(self):
        """Every so often, see which games are running."""
        self.running = None

        def work():
            self.running = running_programs()

        threading.Thread(target=work, daemon=True).start()
        self.after(1000, self.count)

    def count(self):
        if self.running is None:
            self.after(1000, self.count)
            return
        now = time.monotonic()
        # The cap stops a sleeping PC from adding hours
        seconds = min(now - self.last_check, CHECK_SECONDS * 2)
        self.last_check = now
        if add_playtime(self.games, self.running, seconds):
            self.save()
            self.draw()
        self.after(CHECK_SECONDS * 1000, self.watch)

    def button(self, parent, text, command, color=BUTTON):
        return tk.Button(parent, text=text, command=command, bg=color, fg=FG,
                         activebackground="#57493f", activeforeground=FG,
                         relief="flat", bd=0, highlightthickness=0, padx=10, pady=4)

    def save(self):
        CONFIG.write_text(json.dumps(self.games, indent=2), encoding="utf-8")

    def set_color(self, game):
        color = colorchooser.askcolor(game["color"], parent=self)[1]
        if color:
            game["color"] = color
            game["custom_color"] = True
            self.save()
            self.draw()

    def set_picture(self, game):
        path = filedialog.askopenfilename(title=f"Picture for {game['name']}",
                                          filetypes=[("PNG or GIF", "*.png *.gif")])
        if not path:
            return
        try:
            tk.PhotoImage(file=path)
        except tk.TclError:
            messagebox.showerror("Game Hub", "That picture couldn't be opened.")
            return
        game["picture"] = path
        self.save()
        self.draw()

    def set_options(self, game):
        text = simpledialog.askstring(
            "Launch options", f"Added when {game['name']} starts (leave blank for none):",
            initialvalue=game.get("options", ""), parent=self)
        if text is not None:
            game["options"] = text.strip()
            self.save()

    def set_process(self, game):
        text = simpledialog.askstring(
            "Track time with",
            f"Program name shown in Task Manager while {game['name']} runs:",
            initialvalue=process_name(game), parent=self)
        if text is not None:
            game["process"] = text.strip()
            self.save()

    def move_up(self, game):
        i = self.games.index(game)
        if i:
            self.games[i - 1], self.games[i] = self.games[i], self.games[i - 1]
            self.save()
            self.draw()

    def thumbnail(self, path):
        try:
            image = tk.PhotoImage(file=path)
        except tk.TclError:
            return None
        step = max(1, -(-max(image.width(), image.height()) // 44))
        image = image.subsample(step)
        self.images.append(image)  # Tk drops images that aren't referenced
        return image

    def default_icon(self, game):
        for path in (game["launcher"], game["game"]):
            rows = windows_icon(path, CARD)
            if rows:
                image = tk.PhotoImage(width=32, height=32)
                image.put(rows)
                self.images.append(image)
                return image
        return None

    def personalize_menu(self, event, game):
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="Set game", command=lambda: self.pick(game, "game"))
        menu.add_command(label="Set launcher", command=lambda: self.pick(game, "launcher"))
        menu.add_separator()
        menu.add_command(label="Choose color", command=lambda: self.set_color(game))
        menu.add_command(label="Choose picture", command=lambda: self.set_picture(game))
        menu.add_command(label="Launch options", command=lambda: self.set_options(game))
        menu.add_command(label="Track time with", command=lambda: self.set_process(game))
        menu.add_command(label="Move up", command=lambda: self.move_up(game))
        menu.add_separator()
        menu.add_command(label="Remove", command=lambda: self.remove(game))
        menu.tk_popup(event.x_root, event.y_root)

    def draw(self):
        self.images = []
        for child in self.list_frame.winfo_children():
            child.destroy()
        for game in self.games:
            row = tk.Frame(self.list_frame, bg=CARD, padx=12, pady=10)
            row.pack(fill="x", pady=4)
            ready = os.path.isfile(game["game"])
            stripe = tk.Frame(row, bg=game.setdefault("color", COLORS[-1]), width=5)
            stripe.pack(side="left", fill="y", padx=(0, 10))
            picture = self.thumbnail(game["picture"]) if game.get("picture") else None
            picture = picture or self.default_icon(game)
            # Match the picture, unless you've picked a color yourself
            if picture and not game.get("custom_color") and game["color"] in COLORS:
                match = main_color(picture.get(x, y) for x in range(picture.width())
                                   for y in range(picture.height()))
                if match:
                    stripe.config(bg=match)
            if picture:
                tk.Label(row, image=picture, bg=CARD).pack(side="left", padx=(0, 10))
            info = tk.Frame(row, bg=CARD)
            info.pack(side="left")
            tk.Label(info, text=game["name"], bg=CARD, fg=FG, width=24,
                     anchor="w", font=("Segoe UI", 12, "bold")).pack(anchor="w")
            status = "ready when you are" if ready else "not set up yet (try ⋯)"
            played = last_played(game.get("played"))
            hours = play_time(game.get("seconds", 0))
            if ready and hours:
                status = hours
            elif hours:
                status = f"{status} · {hours}"
            tk.Label(info, text=f"{status} · {played}" if played else status, bg=CARD,
                     fg="#6fd08c" if ready else MUTED).pack(anchor="w")

            more = self.button(row, "⋯", None)
            more.pack(side="right")
            more.bind("<Button-1>", lambda e, g=game: self.personalize_menu(e, g))
            self.button(row, "Update", lambda g=game: self.run(g, "launcher")
                        ).pack(side="right", padx=4)
            self.button(row, "▶ Play", lambda g=game: self.run(g, "game"),
                        PLAY).pack(side="right")
            for widget in (row, info, *info.winfo_children()):
                widget.bind("<Button-3>", lambda e, g=game: self.personalize_menu(e, g))

    def pick(self, game, key):
        path = filedialog.askopenfilename(
            title=f"Choose the {key} for {game['name']}",
            filetypes=[("Programs and shortcuts", "*.exe *.lnk *.url"), ("All files", "*.*")])
        if path:
            game[key] = os.path.normpath(path)
            self.save()
            self.draw()

    def run(self, game, key):
        path = game[key]
        if not os.path.isfile(path):
            messagebox.showinfo("Game Hub", f"I don't know where the {key} for {game['name']} is yet. "
                                f"Choose ⋯ then 'Set {key}' to show me.")
            return
        try:
            # startfile behaves like a double-click, so admin prompts still appear
            # Launch options belong to the game, not to its launcher
            options = game.get("options", "") if key == "game" else ""
            os.startfile(path, arguments=options, cwd=os.path.dirname(path))
        except OSError as err:
            messagebox.showerror("Game Hub", f"Sorry, I couldn't start {game['name']}:\n{err}")
            return
        if key == "game":
            game["played"] = time.time()
            self.save()
            self.draw()
            self.note.config(text=f"starting {game['name']}, have fun!")

    def add_game(self):
        name = simpledialog.askstring("Add game", "Ooh, a new one! What's it called?", parent=self)
        if name and name.strip():
            self.games.append({"name": name.strip(), "game": "", "launcher": ""})
            self.save()
            self.draw()

    def remove(self, game):
        if messagebox.askyesno("Remove", f"Say goodbye to {game['name']}? This only removes it from the hub."):
            self.games.remove(game)
            self.save()
            self.draw()

    def get_pictures(self):
        # Games that already have a working picture keep it
        wanted = [g for g in self.games if not os.path.isfile(g.get("picture", ""))]
        self.picture_button.config(text="Downloading...", state="disabled")
        self.downloads = None

        def work():
            self.downloads = [(g, download_icon(g["name"])) for g in wanted]

        threading.Thread(target=work, daemon=True).start()
        self.after(300, self.check_pictures)

    def check_pictures(self):
        if self.downloads is None:
            self.after(300, self.check_pictures)
            return
        missed = []
        for game, path in self.downloads:
            if path:
                game["picture"] = path
            else:
                missed.append(game["name"])
        self.save()
        self.draw()
        self.picture_button.config(text="Get pictures", state="normal")
        if missed:
            messagebox.showinfo("Game Hub", "I couldn't find pictures for: " + ", ".join(missed))

    def auto_find(self):
        drives = [f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
        self.scan_button.config(text="Searching...", state="disabled")
        self.scan_result = None

        def work():
            self.scan_result = find_games(drives)

        threading.Thread(target=work, daemon=True).start()
        self.after(300, self.check_scan)

    def check_scan(self):
        if self.scan_result is None:
            self.after(300, self.check_scan)
            return
        added = 0
        for game in self.games:
            path = self.scan_result.get(game["name"])
            current = game["game"]
            # Also replace the older Wuthering Waves file, which needs the launcher
            old_file = os.path.basename(current).lower() == "wuthering waves.exe"
            if path and (old_file or not os.path.isfile(current)):
                game["game"] = path
                added += 1
            is_wuwa = os.path.basename(game["game"]).lower() == "client-win64-shipping.exe"
            if game["name"] == "Wuthering Waves" and is_wuwa and not game.get("options"):
                game["options"] = "-krqlv=hd"
        self.save()
        self.draw()
        self.scan_button.config(text="Auto-find", state="normal")
        messagebox.showinfo("Game Hub", f"All done looking! I set up {added} game(s). You can point me to the rest from the ⋯ menu.")


if __name__ == "__main__":
    Hub().mainloop()
