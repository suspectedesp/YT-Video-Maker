"""Find artwork / video next to the beat and let the user confirm them.

After the beat has been chosen, its folder is searched for image and video
files. A window with a preview asks "is this the right one?". If there are
several candidates, the user picks one from a list. "Choose manually" opens
the normal file selection instead (starting in the beat folder).
"""

import os
import shutil
import tempfile
import tkinter as tk
from tkinter import filedialog
from typing import List, Optional, Sequence, Tuple

from .config import AUTO_FIND_FILES
from .ffmpeg_tools import (
    extract_frame,
    get_media_duration,
    get_video_resolution,
)
from .time_utils import format_time
from .ui_utils import center_window

PREVIEW_WIDTH = 480
PREVIEW_HEIGHT = 300

# Rows shown in the list before it gets a scrollbar
LIST_ROWS = 6


# ============================================================
# Helpers
# ============================================================

def dialog_filetypes(label: str, extensions: Sequence[str]) -> List[Tuple[str, str]]:
    """Filetypes for a file dialog, e.g. ("Audio files", "*.mp3 *.wav ...")."""
    patterns = " ".join(f"*{ext} *{ext.upper()}" for ext in extensions)

    return [(label, patterns), ("All files", "*.*")]


def format_size(num_bytes: int) -> str:
    size = float(num_bytes)

    for unit in ("B", "KB", "MB"):
        if size < 1024:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"

        size /= 1024

    return f"{size:.1f} GB"


def find_candidates(folder: str, extensions: Sequence[str],
                    beat_name: str) -> List[str]:
    """Files with one of the extensions directly inside `folder`.

    Order: file names that contain the beat name first, then the newest
    files first. Subfolders (like the output folder) are not searched.
    """
    try:
        names = os.listdir(folder)
    except OSError:
        return []

    wanted = tuple(ext.lower() for ext in extensions)
    beat = beat_name.lower()
    found = []

    for name in names:
        if name.startswith((".", "~")):
            continue

        if not name.lower().endswith(wanted):
            continue

        path = os.path.join(folder, name)

        try:
            if not os.path.isfile(path) or os.path.getsize(path) == 0:
                continue

            modified = os.path.getmtime(path)
        except OSError:
            continue

        has_beat_name = beat in name.lower()

        found.append((not has_beat_name, -modified, name.lower(), path))

    found.sort()

    return [item[3] for item in found]


def describe_file(ffprobe: str, kind: str, path: str) -> Tuple[str, float]:
    """Info line for an image or video, and the time of its preview frame.

    kind is "image" or "video". Whatever cannot be read is left out.
    """
    info = [os.path.basename(path)]
    seconds = 0

    try:
        width, height = get_video_resolution(ffprobe, path)
        info.append(f"{width}x{height}")
    except Exception:
        pass

    if kind == "video":
        try:
            duration = get_media_duration(ffprobe, path)
            info.append(format_time(duration))
            seconds = duration / 2
        except Exception:
            pass

    try:
        info.append(format_size(os.path.getsize(path)))
    except OSError:
        pass

    return "   |   ".join(info), seconds


# ============================================================
# Confirmation window
# ============================================================

class ConfirmDialog:

    def __init__(self, root, ffmpeg, ffprobe, kind, candidates, folder,
                 allow_skip):
        self.ffmpeg = ffmpeg
        self.ffprobe = ffprobe
        self.kind = kind
        self.candidates = candidates

        # Closing the window / Escape = choose manually
        self.result = ("manual", None)

        self.previews = {}
        self.infos = {}
        self.errors = {}
        self.temp_dir = tempfile.mkdtemp(prefix="beatmaker_")
        self.listbox = None

        noun = "artwork" if kind == "image" else "video"

        window = tk.Toplevel(root)
        self.window = window
        window.title(f"Type Beat Video Maker - {noun}")
        window.resizable(False, False)
        window.protocol("WM_DELETE_WINDOW", self.manual)
        window.bind("<Escape>", lambda event: self.manual())
        window.bind("<Return>", lambda event: self.use())

        pad = {"padx": 12, "pady": 6}

        self.build_question(window, noun, folder, pad)

        if len(candidates) > 1:
            self.build_list(window, pad)

        self.build_preview(window)
        self.build_buttons(window, allow_skip)

        self.show(window)
        self.show_selected()

    # --------------------------------------------------------
    # Layout
    # --------------------------------------------------------

    def build_question(self, window, noun, folder, pad):
        count = len(self.candidates)

        if count == 1:
            header = (
                f"Found this {noun} in the beat folder.\n"
                "Is this the right one?"
            )
        else:
            header = (
                f"Found {count} {noun} files in the beat folder.\n"
                "Which one do you want to use?"
            )

        tk.Label(
            window, text=header, justify="left", font=("Segoe UI", 10, "bold")
        ).pack(anchor="w", **pad)

        tk.Label(
            window, text=folder, fg="gray40", justify="left",
            wraplength=PREVIEW_WIDTH,
        ).pack(anchor="w", padx=12)

    def build_list(self, window, pad):
        count = len(self.candidates)

        list_frame = tk.Frame(window)
        list_frame.pack(fill="x", **pad)

        self.listbox = tk.Listbox(
            list_frame,
            height=min(count, LIST_ROWS),
            width=60,
            exportselection=False,
            activestyle="none",
        )

        for path in self.candidates:
            self.listbox.insert("end", os.path.basename(path))

        self.listbox.pack(side="left", fill="x", expand=True)

        if count > LIST_ROWS:
            scrollbar = tk.Scrollbar(list_frame, command=self.listbox.yview)
            scrollbar.pack(side="right", fill="y")
            self.listbox.config(yscrollcommand=scrollbar.set)

        self.listbox.selection_set(0)
        self.listbox.bind(
            "<<ListboxSelect>>", lambda event: self.show_selected()
        )
        self.listbox.bind("<Double-Button-1>", lambda event: self.use())

    def build_preview(self, window):
        self.canvas = tk.Canvas(
            window, width=PREVIEW_WIDTH, height=PREVIEW_HEIGHT,
            bg="black", highlightthickness=0,
        )
        self.canvas.pack(padx=12, pady=(6, 4))

        self.info_label = tk.Label(
            window, text="", justify="left", fg="gray40",
            wraplength=PREVIEW_WIDTH,
        )
        self.info_label.pack(anchor="w", padx=12, pady=(0, 6))

    def build_buttons(self, window, allow_skip):
        buttons = tk.Frame(window)
        buttons.pack(fill="x", padx=12, pady=(6, 12))

        tk.Button(
            buttons,
            text="Yes, use this one" if len(self.candidates) == 1 else "Use selected",
            width=16, command=self.use,
        ).pack(side="right")

        tk.Button(
            buttons, text="Choose manually...", width=16, command=self.manual
        ).pack(side="right", padx=(0, 8))

        if allow_skip:
            tk.Button(
                buttons, text="No video", width=12, command=self.skip
            ).pack(side="right", padx=(0, 8))

    # --------------------------------------------------------
    # Window
    # --------------------------------------------------------

    def show(self, window):
        center_window(window)

        window.lift()
        window.focus_force()

        if self.listbox is not None:
            self.listbox.focus_set()

    # --------------------------------------------------------
    # Preview
    # --------------------------------------------------------

    def selected_path(self):
        if self.listbox is None:
            return self.candidates[0]

        selection = self.listbox.curselection()
        index = selection[0] if selection else 0

        return self.candidates[index]

    def load_preview(self, path):
        """Create the preview image and the info line for one file."""
        info, seconds = describe_file(self.ffprobe, self.kind, path)
        image = None

        try:
            frame_file = os.path.join(
                self.temp_dir, f"preview_{len(self.previews)}.png"
            )

            extract_frame(
                self.ffmpeg, path, seconds, frame_file,
                PREVIEW_WIDTH, PREVIEW_HEIGHT,
            )

            # PhotoImage reads the file immediately
            image = tk.PhotoImage(master=self.window, file=frame_file)

            self.errors[path] = None

        except Exception as error:
            self.errors[path] = str(error)
            print(f"No preview for {os.path.basename(path)}: {error}")

        self.previews[path] = image
        self.infos[path] = info

    def show_selected(self):
        path = self.selected_path()

        if path not in self.previews:
            self.load_preview(path)

        image = self.previews[path]

        self.canvas.delete("all")

        if image is not None:
            self.canvas.create_image(
                PREVIEW_WIDTH // 2, PREVIEW_HEIGHT // 2, image=image
            )
        else:
            reason = self.errors.get(path)
            text = "No preview available"

            if reason:
                text += f"\n\n{reason}"

            self.canvas.create_text(
                PREVIEW_WIDTH // 2, PREVIEW_HEIGHT // 2,
                text=text, fill="gray70", width=PREVIEW_WIDTH - 40,
                justify="center",
            )

        self.info_label.config(text=self.infos[path])

    # --------------------------------------------------------
    # Buttons
    # --------------------------------------------------------

    def use(self):
        self.result = ("use", self.selected_path())
        self.window.destroy()

    def manual(self):
        self.result = ("manual", None)
        self.window.destroy()

    def skip(self):
        self.result = ("skip", None)
        self.window.destroy()


def confirm_candidate(root: tk.Tk, ffmpeg: str, ffprobe: str, kind: str,
                      candidates: List[str], folder: str,
                      allow_skip: bool = False) -> Tuple[str, Optional[str]]:
    """Show the window. Returns ("use", path), ("manual", None) or ("skip", None)."""
    dialog = ConfirmDialog(
        root, ffmpeg, ffprobe, kind, candidates, folder, allow_skip
    )

    try:
        root.wait_window(dialog.window)
    finally:
        shutil.rmtree(dialog.temp_dir, ignore_errors=True)

    return dialog.result


# ============================================================
# Entry point for main.py
# ============================================================

def select_file(root: tk.Tk, ffmpeg: str, ffprobe: str, kind: str, folder: str,
                beat_name: str, extensions: Sequence[str], manual_title: str,
                manual_label: str, allow_skip: bool = False) -> str:
    """Find a file of the given kind next to the beat, or ask for it.

    kind:        "image" or "video" (decides the preview)
    folder:      the beat's folder
    allow_skip:  adds a "No video" button (for optional files)

    Returns the file path, or "" if nothing was chosen.
    """
    noun = "artwork" if kind == "image" else "video"

    if AUTO_FIND_FILES:
        candidates = find_candidates(folder, extensions, beat_name)

        if candidates:
            print(f"\nFound {len(candidates)} {noun} file(s) in the beat folder.")

            action, path = confirm_candidate(
                root, ffmpeg, ffprobe, kind, candidates, folder, allow_skip
            )

            if action == "use":
                return path

            if action == "skip":
                return ""

            print(f"Select your {noun} manually...")
        else:
            print(f"\nNo {noun} file found in the beat folder.")

    return filedialog.askopenfilename(
        title=manual_title,
        initialdir=folder,
        filetypes=dialog_filetypes(manual_label, extensions),
    )