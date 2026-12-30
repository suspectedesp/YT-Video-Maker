"""The main window: choose a beat, check everything, create the files."""

import os
import shutil
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

import customtkinter as ctk

from . import config, theme, user_settings
from .auto_beat_info import (
    FROM_AUDIO,
    normalize_bpm,
    relative_key,
    resolve_values,
)
from .background import BackgroundRunner
from .bar_range import (
    default_end_bar,
    describe_bars,
    fmt,
    length_warning,
    read_bars,
)
from .beat_loader import BeatData, load_beat
from .config import (
    AUDIO_EXTENSIONS,
    BASE_FOLDER,
    IMAGE_EXTENSIONS,
    VIDEO_EXTENSIONS,
)
from .crop_view import PICTURE_WIDTH, CropView, PictureView
from .ffmpeg_tools import (
    RenderCancelled,
    RunControl,
    extract_frame,
    get_video_resolution,
)
from .file_finder import describe_file, dialog_filetypes
from .progress_view import ProgressView
from .render_job import (
    Inputs,
    RenderError,
    get_output_folder,
    plan_steps,
    render,
)
from .result_view import ResultView
from .settings_dialog import SettingsDialog
from .shorts_dialog import ShortsDialog
from .summary import RenderResult, build_console_text
from .theme import (
    make_entry,
    make_label,
    show_or_hide,
    small_button,
    wrap_labels,
)
from .time_utils import format_bpm, format_time, seconds_to_bar
from .ui_utils import open_path
from .waveform import load_peaks
from .waveform_view import WaveformView
from .window_state import load_size, save_size

WINDOW_WIDTH = 1080
WINDOW_HEIGHT = 780
MIN_WIDTH = 880
MIN_HEIGHT = 560

# Kept free for the title bar and the taskbar
SCREEN_MARGIN = 80

WINDOW_STATE_FILE = os.path.join(BASE_FOLDER, "window_state.json")
USER_SETTINGS_FILE = os.path.join(BASE_FOLDER, "user_settings.json")

# Optional, the program does not come with an icon
ICON_FILE = os.path.join(BASE_FOLDER, "assets", "icon.ico")

# Tabs of the main page
RECORDING_TAB = "1  Recording"
DETAILS_TAB = "2  Beat, artwork and Short"

# Entries of the file menus
CHOOSE_FILE = "Choose file…"
NO_VIDEO = "No video"
NO_ARTWORK = "No artwork selected"

CANCELLED = (
    "Cancelled. Files that were already finished stay in the output folder."
)

SHORTS_MISSING = "shorts.txt is missing, it is the template for the description."


# ============================================================
# Window size
# ============================================================

def fit_window(screen_width: int, screen_height: int, scaling: float,
               width: int = WINDOW_WIDTH,
               height: int = WINDOW_HEIGHT) -> Tuple[int, int]:
    """Limit the window size to the screen, in unscaled units."""
    return (
        int(min(width, screen_width / scaling)),
        int(min(height, screen_height / scaling - SCREEN_MARGIN)),
    )


def get_screen_size(window: tk.Tk) -> Tuple[int, int]:
    """Size of the main screen in real pixels."""
    if sys.platform.startswith("win"):
        import ctypes

        # Tk may have read the size before customtkinter made the program
        # DPI aware. It would then be scaled down already.
        metrics = ctypes.windll.user32.GetSystemMetrics

        return metrics(0), metrics(1)

    return window.winfo_screenwidth(), window.winfo_screenheight()


# ============================================================
# Previews (in a background thread)
# ============================================================

class Preview(NamedTuple):
    info: str
    source_size: Optional[Tuple[int, int]]
    picture_file: str
    error: Optional[str]


def load_preview(ffmpeg: str, ffprobe: str, kind: str, path: str,
                 size: Tuple[int, int], picture_file: str) -> Preview:
    """Create a small PNG for an image or video. Does not use Tk."""
    info, seconds = describe_file(ffprobe, kind, path)
    source_size = None
    problem = None

    try:
        source_size = get_video_resolution(ffprobe, path)
    except Exception:
        pass  # the preview is still tried

    try:
        extract_frame(ffmpeg, path, seconds, picture_file, *size)
    except Exception as error:
        problem = str(error)

    return Preview(info, source_size, picture_file, problem)


# ============================================================
# Cards
# ============================================================

class BeatCard:
    """Name, length, BPM and key."""

    def __init__(self, parent, on_change: Callable[..., None],
                 on_change_beat: Callable[[], None]):
        self.frame = theme.card(parent)
        self.frame.columnconfigure(0, weight=1)

        self.bpm_var = tk.StringVar(self.frame)
        self.key_var = tk.StringVar(self.frame)
        self.duration = 0.0

        padx = theme.SPACE_L

        self.name = make_label(self.frame, size=theme.SIZE_TITLE, bold=True)
        self.name.grid(row=0, column=0, sticky="ew", padx=padx,
                       pady=(theme.SPACE_M, 0))

        self.length = make_label(
            self.frame, size=theme.SIZE_HINT, color=theme.MUTED
        )
        self.length.grid(row=1, column=0, sticky="ew", padx=padx)

        theme.secondary_button(
            self.frame, "Change beat", on_change_beat
        ).grid(row=0, column=1, rowspan=2, padx=padx, pady=(theme.SPACE_M, 0))

        fields = ctk.CTkFrame(self.frame, fg_color="transparent")
        fields.grid(row=2, column=0, columnspan=2, sticky="w", padx=padx,
                    pady=(theme.SPACE_S, theme.SPACE_M))

        self.build_fields(fields)

        self.error = make_label(self.frame, color=theme.ERROR)
        self.source = make_label(
            self.frame, size=theme.SIZE_HINT, color=theme.MUTED
        )
        self.warning = make_label(
            self.frame, size=theme.SIZE_HINT, color=theme.WARNING
        )

        notes = (self.error, self.source, self.warning)

        for row, label in enumerate(notes, start=3):
            label.grid(row=row, column=0, columnspan=2, sticky="ew", padx=padx,
                       pady=(0, theme.SPACE_S))
            label.grid_remove()

        wrap_labels(self.frame, notes)

        self.bpm_var.trace_add("write", on_change)
        self.key_var.trace_add("write", on_change)

    def build_fields(self, fields) -> None:
        gap = (0, theme.SPACE_S)
        section_gap = (theme.SPACE_L, theme.SPACE_S)

        make_label(fields, "BPM").pack(side="left", padx=gap)
        self.bpm_entry = make_entry(fields, self.bpm_var)
        self.bpm_entry.pack(side="left", padx=gap)

        small_button(fields, "/2", lambda: self.scale_bpm(0.5)).pack(
            side="left", padx=(0, theme.SPACE_XS)
        )
        small_button(fields, "x2", lambda: self.scale_bpm(2)).pack(side="left")

        self.bpm_choices = ctk.CTkFrame(fields, fg_color="transparent")
        self.bpm_choices.pack(side="left")

        make_label(fields, "Key").pack(side="left", padx=section_gap)
        make_entry(fields, self.key_var).pack(side="left", padx=gap)

        small_button(
            fields, "Relative", self.switch_to_relative, width=72
        ).pack(side="left")

        self.key_choices = ctk.CTkFrame(fields, fg_color="transparent")
        self.key_choices.pack(side="left")

    def show(self, beat: BeatData) -> None:
        self.name.configure(text=beat.name)
        self.duration = beat.duration

        bpm_choices: List[str] = []
        key_choices: List[str] = []
        source = None
        source_color = theme.MUTED
        warnings = []

        if beat.known is not None:
            bpm, key = beat.known
            bpm_text = format_bpm(bpm)

        elif beat.suggestion is not None:
            result = beat.suggestion
            bpm_text = format_bpm(normalize_bpm(result["bpm"]))
            key = result["key"]

            bpm_choices = [
                format_bpm(normalize_bpm(value))
                for value in result["bpm_candidates"][:3]
            ]
            key_choices = result["key_candidates"][:3]

            source = (
                f"BPM: {result['bpm_source']}. Key: {result['key_source']}. "
                "Please check them."
            )

            # Values from the tags are reliable, estimates are not
            if FROM_AUDIO in (result["bpm_source"], result["key_source"]):
                source_color = theme.WARNING

            if result["bpm_conflict"]:
                warnings.append(result["bpm_conflict"])

            if result["key_uncertain"]:
                warnings.append(
                    "The key estimate is uncertain. Minor and its relative "
                    "major are often mixed up (Fmin and G#maj)."
                )

        else:
            bpm_text = key = ""

            if beat.note:
                warnings.append(beat.note)

        self.show_choices(self.bpm_choices, bpm_choices, self.bpm_var)
        self.show_choices(self.key_choices, key_choices, self.key_var)

        self.source.configure(text_color=source_color)
        show_or_hide(self.source, source)
        show_or_hide(self.warning, "\n".join(warnings))

        self.bpm_var.set(bpm_text)
        self.key_var.set(key)

    def show_choices(self, frame, values: List[str],
                     variable: tk.StringVar) -> None:
        """One small button per candidate, nothing without alternatives."""
        for child in frame.winfo_children():
            child.destroy()

        # The frame would keep its old width without children
        frame.configure(width=1, height=1)

        if len(values) < 2:
            return

        make_label(frame, "or", theme.SIZE_HINT, color=theme.MUTED).pack(
            side="left", padx=(theme.SPACE_S, 0)
        )

        for value in values:
            small_button(
                frame, value, lambda v=value: variable.set(v), width=52
            ).pack(side="left", padx=(theme.SPACE_XS, 0))

    def scale_bpm(self, factor: float) -> None:
        try:
            value = float(self.bpm_var.get().strip().replace(",", ".")) * factor
            self.bpm_var.set(format_bpm(normalize_bpm(value)))
        except (ValueError, OverflowError):
            pass  # not a number, the error is already shown

    def switch_to_relative(self) -> None:
        other = relative_key(self.key_var.get())

        if other:
            self.key_var.set(other)

    def show_state(self, bpm: Optional[float], error: Optional[str]) -> None:
        text = format_time(self.duration)

        if bpm is not None:
            bars = round(seconds_to_bar(self.duration, bpm) - 1, 1)
            text += f"  ·  {fmt(bars)} bars"

        self.length.configure(text=text)
        show_or_hide(self.error, error)


class FileCard:
    """Choose an image or a video, with preview.

    path is the chosen file, or "" for none.
    """

    def __init__(self, parent, window: "AppWindow", title: str, kind: str,
                 extensions: Sequence[str], none_label: str):
        self.window = window
        self.title = title
        self.kind = kind
        self.extensions = extensions
        self.none_label = none_label

        self.path = ""
        self.folder = ""
        self.files: Dict[str, str] = {}   # menu entry -> path
        self.previews = 0

        self.preview_size = (0, 0)
        self.resize_timer: Optional[str] = None

        self.frame = theme.card(parent)

        self.title_label = make_label(
            self.frame, title, theme.SIZE_CARD_TITLE, bold=True
        )
        # A plain tk.Canvas has unscaled margins, the frame around it does not
        holder = ctk.CTkFrame(self.frame, fg_color="transparent")

        self.menu = ctk.CTkOptionMenu(
            self.frame, values=[], command=self.menu_changed,
            dynamic_resizing=False, width=360, height=32,
            corner_radius=theme.FIELD_RADIUS,
            font=theme.font(), dropdown_font=theme.font(),
            fg_color=theme.FIELD, button_color=theme.FIELD,
            button_hover_color=theme.BORDER, text_color=theme.TEXT,
            dropdown_fg_color=theme.FIELD, dropdown_hover_color=theme.BORDER,
            dropdown_text_color=theme.TEXT,
        )
        self.info = make_label(
            self.frame, size=theme.SIZE_HINT, color=theme.MUTED
        )

        if kind == "video":
            self.view = CropView(holder)
            self.view.pack(fill="both", expand=True)
            self.view.picture.bind("<Configure>", self.view_resized, add="+")
            self.build_large_layout(holder)
        else:
            self.view = PictureView(holder)
            self.view.pack()
            self.build_compact_layout(holder)

    def build_large_layout(self, holder) -> None:
        """The picture gets all the space that is left."""
        self.frame.columnconfigure(1, weight=1)
        self.frame.rowconfigure(1, weight=1)

        padx = theme.SPACE_L
        pady = (theme.SPACE_M, theme.SPACE_S)

        self.title_label.grid(row=0, column=0, padx=padx, pady=pady)
        make_label(
            self.frame, "Drag the frame to choose what the Short shows",
            theme.SIZE_HINT, color=theme.MUTED,
        ).grid(row=0, column=1, sticky="ew", pady=pady)
        self.menu.grid(row=0, column=2, padx=padx, pady=pady)

        holder.grid(row=1, column=0, columnspan=3, sticky="nsew", padx=padx)
        self.info.grid(row=2, column=0, columnspan=3, sticky="ew", padx=padx,
                       pady=(theme.SPACE_XS, theme.SPACE_M))

        wrap_labels(self.frame, (self.info,))

    def build_compact_layout(self, holder) -> None:
        """Picture on the left, everything else next to it."""
        self.frame.columnconfigure(1, weight=1)
        self.frame.rowconfigure(2, weight=1)

        padx = (0, theme.SPACE_L)

        holder.grid(row=0, column=0, rowspan=3, padx=theme.SPACE_L,
                    pady=theme.SPACE_M)
        self.title_label.grid(row=0, column=1, sticky="ew", padx=padx,
                              pady=(theme.SPACE_M, theme.SPACE_S))
        self.menu.grid(row=1, column=1, sticky="w", padx=padx)
        self.info.grid(row=2, column=1, sticky="new", padx=padx,
                       pady=(theme.SPACE_S, theme.SPACE_M))

        wrap_labels(
            self.frame, (self.info,), reserved=PICTURE_WIDTH + 3 * theme.SPACE_L
        )

    # --- Choice -----------------------------------------------

    def show(self, files: List[str], folder: str) -> None:
        """Offer the files and choose the first one."""
        self.folder = folder
        self.files = {}

        for path in files:
            self.files[self.unique_label(path)] = path

        self.select(files[0] if files else "")

    def unique_label(self, path: str) -> str:
        name = os.path.basename(path)

        if name not in self.files:
            return name

        return f"{name}  ({os.path.dirname(path)})"

    def add_file(self, path: str) -> None:
        """Offer another file and choose it."""
        known = [os.path.normpath(other) for other in self.files.values()]

        if os.path.normpath(path) in known:
            path = list(self.files.values())[known.index(os.path.normpath(path))]
        else:
            self.files[self.unique_label(path)] = path

        self.select(path)

    def menu_changed(self, label: str) -> None:
        if label != CHOOSE_FILE:
            self.select(self.files.get(label, ""))
            return

        self.update_menu()  # shows the old choice while the dialog is open

        path = filedialog.askopenfilename(
            parent=self.window,
            title=f"Select your {self.title.lower()}",
            initialdir=self.folder,
            filetypes=dialog_filetypes(
                "Image files" if self.kind == "image" else "Video files",
                self.extensions,
            ),
        )

        if path:
            self.add_file(path)

    def update_menu(self) -> None:
        entries = list(self.files)

        if self.kind == "video":
            entries.append(NO_VIDEO)

        self.menu.configure(values=entries + [CHOOSE_FILE])

        self.menu.set(next(
            (label for label, path in self.files.items() if path == self.path),
            self.none_label,
        ))

    def select(self, path: str) -> None:
        self.path = path
        self.update_menu()

        if path:
            self.view.show_text("Loading preview…")
            self.info.configure(text=os.path.basename(path))
            self.start_preview(path)
        elif self.kind == "video":
            self.view.show_text("Without a recording, only the Short audio "
                                "is created.")
            self.info.configure(text="")
        else:
            self.view.show_text("Choose an artwork for the video and the "
                                "thumbnail.", theme.WARNING)
            self.info.configure(text="")

        self.window.refresh()

    # --- Preview ----------------------------------------------

    def start_preview(self, path: str) -> None:
        self.previews += 1

        window = self.window
        size = self.preview_size = self.view.preview_size()
        picture_file = os.path.join(
            window.temp_dir, f"{self.kind}_{self.previews}.png"
        )

        window.runner.run(
            self.kind,
            lambda: load_preview(
                window.ffmpeg, window.ffprobe, self.kind, path, size, picture_file
            ),
            lambda preview: self.show_preview(path, preview),
            lambda error: self.show_preview(
                path, Preview(os.path.basename(path), None, "", str(error))
            ),
        )

    def view_resized(self, event) -> None:
        """Wait until the size stays the same for a moment."""
        if self.resize_timer is not None:
            self.window.after_cancel(self.resize_timer)

        self.resize_timer = self.window.after(250, self.refresh_preview)

    def refresh_preview(self) -> None:
        """Load the preview again if the space for it has changed."""
        self.resize_timer = None

        if (self.path and self.view.has_photo()
                and self.view.preview_size() != self.preview_size):
            self.start_preview(self.path)

    def show_preview(self, path: str, preview: Preview) -> None:
        if path != self.path:
            return  # another file (or none) has been chosen meanwhile

        problem = preview.error

        if not problem:
            try:
                # PhotoImage reads the file immediately
                self.view.show_photo(tk.PhotoImage(
                    master=self.window, file=preview.picture_file
                ))
            except tk.TclError as error:
                problem = str(error)

        if problem:
            self.view.show_text(
                f"No preview available\n\n{problem}", theme.WARNING
            )

        info = preview.info

        if isinstance(self.view, CropView):
            hint = self.view.set_source(preview.source_size)

            if hint:
                info += f"\n{hint}"

        self.info.configure(text=info)

        # The window may have been resized while the preview was loading
        self.refresh_preview()


class ShortCard:
    """Start and end bar of the Short."""

    def __init__(self, parent, on_change: Callable[..., None]):
        self.frame = theme.card(parent)
        self.frame.columnconfigure(0, weight=1)

        self.start_var = tk.StringVar(self.frame)
        self.end_var = tk.StringVar(self.frame)

        # Off while both fields are filled in one after the other
        self.report_changes = True
        self.on_change = on_change

        padx = theme.SPACE_L

        fields = ctk.CTkFrame(self.frame, fg_color="transparent")
        fields.grid(row=0, column=0, sticky="w", padx=padx,
                    pady=(theme.SPACE_M, theme.SPACE_S))

        gap = (0, theme.SPACE_S)

        make_label(fields, "Short", theme.SIZE_CARD_TITLE, bold=True).pack(
            side="left", padx=(0, theme.SPACE_XL)
        )

        self.start_label = make_label(fields)
        self.start_label.pack(side="left", padx=gap)
        make_entry(fields, self.start_var).pack(side="left", padx=gap)

        self.end_label = make_label(fields)
        self.end_label.pack(side="left", padx=(theme.SPACE_S, theme.SPACE_S))
        make_entry(fields, self.end_var).pack(side="left")
        self.update_labels()

        make_label(
            fields, "Drag in the waveform, hold Shift for quarter bars",
            theme.SIZE_HINT, color=theme.MUTED,
        ).pack(side="left", padx=(theme.SPACE_L, 0))

        # The fields decide, the waveform only writes into them
        self.waveform = WaveformView(self.frame, self.set_bars)
        self.waveform.grid(row=1, column=0, sticky="ew", padx=padx)

        self.result = make_label(self.frame)
        self.result.grid(row=2, column=0, sticky="ew", padx=padx,
                         pady=(theme.SPACE_S, theme.SPACE_M))

        # Only visible if the Short is too long
        self.warning = make_label(self.frame, color=theme.WARNING)
        self.warning.grid(row=3, column=0, sticky="ew", padx=padx,
                          pady=(0, theme.SPACE_M))
        self.warning.grid_remove()

        wrap_labels(self.frame, (self.result, self.warning))

        self.start_var.trace_add("write", self.field_changed)
        self.end_var.trace_add("write", self.field_changed)

    def update_labels(self) -> None:
        """With a lead-in or lead-out, the Short is longer than the entered bars."""
        self.start_label.configure(
            text="Chorus bar" if config.LEAD_IN_BARS else "Start bar"
        )
        self.end_label.configure(
            text="Chorus end bar" if config.LEAD_OUT_BARS else "End bar"
        )

    def field_changed(self, *args) -> None:
        if self.report_changes:
            self.on_change()

    def set_bars(self, start: float, end: float) -> None:
        self.report_changes = False
        self.start_var.set(fmt(start))
        self.end_var.set(fmt(end))
        self.report_changes = True

        self.on_change()

    def show_state(self, bars: Optional[Dict[str, float]],
                   error: Optional[str]) -> None:
        self.waveform.set_range(bars)
        show_or_hide(self.warning, length_warning(bars) if bars else None)

        if bars is not None:
            self.result.configure(text=describe_bars(bars), text_color=theme.TEXT)
        elif error:
            self.result.configure(text=error, text_color=theme.ERROR)
        else:
            self.result.configure(
                text="The times appear when BPM and key are valid.",
                text_color=theme.MUTED,
            )


# ============================================================
# Window
# ============================================================

class AppWindow(ctk.CTk):

    def __init__(self, ffmpeg: str, ffprobe: str):
        theme.setup()
        super().__init__(fg_color=theme.BG)

        self.title("Type Beat Video Maker")

        self.ffmpeg = ffmpeg
        self.ffprobe = ffprobe
        self.temp_dir = tempfile.mkdtemp(prefix="beatmaker_")
        self.runner = BackgroundRunner(self)

        self.beat: Optional[BeatData] = None
        self.shorts_file: Optional[str] = None
        self.shorts_dialog: Optional[ShortsDialog] = None

        # Results of refresh()
        self.beat_values: Optional[Tuple[Any, str]] = None
        self.bars: Optional[Dict[str, float]] = None
        self.problem: Optional[str] = None

        # Only set while rendering
        self.control: Optional[RunControl] = None
        self.render_finished = threading.Event()

        self.closing = False
        self.interrupted = False

        self.protocol("WM_DELETE_WINDOW", self.close)
        self.set_window_size()
        self.set_icon()

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.pages = {
            "empty": self.build_empty_page(),
            "loading": self.build_loading_page(),
            "main": self.build_main_page(),
        }
        self.page = ""
        self.show_page("empty")

        modifier = "Command" if sys.platform == "darwin" else "Control"

        for key in ("o", "O"):
            self.bind(f"<{modifier}-{key}>", lambda event: self.choose_beat())

        for key in ("<Return>", "<KP_Enter>"):
            self.bind(key, lambda event: self.next_or_create())

    def set_window_size(self) -> None:
        scaling = ctk.ScalingTracker.get_window_scaling(self)
        screen_width, screen_height = get_screen_size(self)
        width, height = fit_window(screen_width, screen_height, scaling)

        min_width = min(MIN_WIDTH, width)
        min_height = min(MIN_HEIGHT, height)

        saved_size = load_size(WINDOW_STATE_FILE)

        if saved_size:
            width, height = fit_window(
                screen_width, screen_height, scaling, *saved_size
            )
            width = max(min_width, width)
            height = max(min_height, height)

        x = max(0, int(screen_width - width * scaling) // 2)
        y = max(0, int(screen_height - height * scaling) // 3)

        self.minsize(min_width, min_height)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def set_icon(self) -> None:
        if sys.platform.startswith("win") and os.path.isfile(ICON_FILE):
            try:
                self.iconbitmap(ICON_FILE)
            except tk.TclError as error:
                print(f"Could not use {ICON_FILE}: {error}")

    def save_window_size(self) -> None:
        # A maximized window would not leave a useful size
        if self.state() == "normal":
            size = self.geometry().split("+")[0].split("-")[0]
            width, height = size.split("x")
            save_size(WINDOW_STATE_FILE, int(width), int(height))

    def destroy(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

        # Otherwise Tk complains about timers whose window is gone. Not with
        # after_cancel(): other widgets own some of them and clean up themselves.
        for timer in self.tk.splitlist(self.tk.call("after", "info")):
            self.tk.call("after", "cancel", timer)

        super().destroy()

    # --------------------------------------------------------
    # Pages
    # --------------------------------------------------------

    def build_centered_card(self) -> Tuple[ctk.CTkFrame, ctk.CTkFrame]:
        page = ctk.CTkFrame(self, fg_color="transparent")
        page.columnconfigure(0, weight=1)
        page.rowconfigure(0, weight=1)

        card = theme.card(page)
        card.grid(row=0, column=0)

        return page, card

    def build_empty_page(self) -> ctk.CTkFrame:
        page, card = self.build_centered_card()

        make_label(
            card, "Choose a beat to start", theme.SIZE_TITLE, bold=True
        ).pack(padx=2 * theme.SPACE_XL, pady=(theme.SPACE_XL, theme.SPACE_S))

        make_label(
            card, "Artwork, recording and shorts.txt are searched for in its "
            "folder.", color=theme.MUTED,
        ).pack(padx=2 * theme.SPACE_XL)

        theme.primary_button(card, "Choose beat", self.choose_beat).pack(
            pady=(theme.SPACE_L, theme.SPACE_S)
        )

        self.empty_settings_button = theme.secondary_button(
            card, "Settings", self.open_settings
        )
        self.empty_settings_button.pack(pady=(0, theme.SPACE_XL))

        # Only visible after an error, see show_load_error
        self.empty_error = make_label(card, color=theme.ERROR)
        self.empty_error.configure(wraplength=480)
        return page

    def build_loading_page(self) -> ctk.CTkFrame:
        page, card = self.build_centered_card()

        make_label(
            card, "Reading beat…", theme.SIZE_CARD_TITLE, bold=True
        ).pack(padx=2 * theme.SPACE_XL, pady=(theme.SPACE_XL, theme.SPACE_M))

        self.loading_bar = ctk.CTkProgressBar(
            card, width=280, mode="indeterminate",
            fg_color=theme.FIELD, progress_color=theme.ACCENT,
        )
        self.loading_bar.pack(
            padx=2 * theme.SPACE_XL, pady=(0, theme.SPACE_XL)
        )

        return page

    def build_main_page(self) -> ctk.CTkFrame:
        page = ctk.CTkFrame(self, fg_color="transparent")
        page.columnconfigure(0, weight=1)
        page.rowconfigure(1, weight=1)

        self.build_tab_bar(page)

        self.recording_card = FileCard(
            page, self, "Recording", "video", VIDEO_EXTENSIONS, NO_VIDEO
        )

        content = ctk.CTkScrollableFrame(
            page, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=theme.BORDER,
            scrollbar_button_hover_color=theme.MUTED,
        )
        content.columnconfigure(0, weight=1)

        gap = theme.SPACE_M
        side = theme.SPACE_S

        self.beat_card = BeatCard(content, self.refresh, self.choose_beat)
        self.beat_card.frame.grid(
            row=0, column=0, sticky="ew", padx=side, pady=(0, gap),
        )

        self.artwork_card = FileCard(
            content, self, "Artwork", "image", IMAGE_EXTENSIONS, NO_ARTWORK
        )
        self.artwork_card.frame.grid(
            row=1, column=0, sticky="ew", padx=side,
        )

        self.short_card = ShortCard(content, self.refresh)
        self.short_card.frame.grid(
            row=2, column=0, sticky="ew", padx=side, pady=gap,
        )

        self.build_footer(page)

        self.tab_frames = {
            RECORDING_TAB: self.recording_card.frame,
            DETAILS_TAB: content,
        }
        self.recording_card.frame.grid(
            row=1, column=0, sticky="nsew", padx=side, pady=(0, theme.SPACE_S),
        )
        content.grid(row=1, column=0, sticky="nsew")
        self.show_tab(RECORDING_TAB)

        return page

    def build_tab_bar(self, page) -> None:
        bar = ctk.CTkFrame(page, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=theme.SPACE_S,
                 pady=theme.SPACE_S)
        bar.columnconfigure(1, weight=1)

        self.tab_bar = ctk.CTkSegmentedButton(
            bar, values=[RECORDING_TAB, DETAILS_TAB], command=self.show_tab,
            height=theme.BUTTON_HEIGHT, corner_radius=theme.FIELD_RADIUS,
            font=theme.font(bold=True), text_color=theme.TEXT,
            fg_color=theme.SURFACE, unselected_color=theme.SURFACE,
            unselected_hover_color=theme.FIELD, selected_color=theme.BORDER,
            selected_hover_color=theme.BORDER,
        )
        self.tab_bar.grid(row=0, column=0)

        self.beat_label = make_label(bar, color=theme.MUTED)
        self.beat_label.configure(anchor="e")
        self.beat_label.grid(row=0, column=1, sticky="ew", padx=theme.SPACE_S)

        theme.secondary_button(bar, "Settings", self.open_settings).grid(
            row=0, column=2
        )

    def open_settings(self) -> SettingsDialog:
        return SettingsDialog(
            self, user_settings.current(), user_settings.DEFAULTS,
            self.save_settings,
        )

    def save_settings(self, values: Dict[str, Any]) -> None:
        """Raises OSError if the file cannot be written."""
        user_settings.save(USER_SETTINGS_FILE, values)
        user_settings.apply(values)

        self.short_card.update_labels()
        self.refresh()

    def show_tab(self, name: str) -> None:
        self.tab = name
        self.tab_bar.set(name)

        for tab, frame in self.tab_frames.items():
            if tab == name:
                frame.grid()
            else:
                frame.grid_remove()

        # Only one main button at a time
        if name == RECORDING_TAB:
            self.create_button.grid_remove()
            self.next_button.grid()
            self.focus_set()
        else:
            self.next_button.grid_remove()
            self.create_button.grid()
            self.beat_card.bpm_entry.focus_set()

    def build_footer(self, page) -> None:
        """Outside of the scrolling area, so the buttons are always visible."""
        footer = ctk.CTkFrame(page, fg_color=theme.SURFACE, corner_radius=0)
        footer.grid(row=2, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)

        self.status = make_label(footer)
        self.status.grid(row=0, column=0, sticky="ew", padx=theme.SPACE_L,
                         pady=theme.SPACE_M)

        self.create_button = theme.primary_button(footer, "Create", self.create)
        self.create_button.grid(row=0, column=2, padx=theme.SPACE_L,
                                pady=theme.SPACE_M)

        self.next_button = theme.primary_button(
            footer, "Next", lambda: self.show_tab(DETAILS_TAB)
        )
        self.next_button.grid(row=0, column=2, padx=theme.SPACE_L,
                              pady=theme.SPACE_M)

        # Only visible while there is no shorts.txt, see refresh()
        self.shorts_button = theme.secondary_button(
            footer, "Choose shorts.txt", self.choose_shorts_file
        )
        self.shorts_button.configure(text_color=theme.WARNING)
        self.shorts_button.grid(row=0, column=1)
        self.shorts_button.grid_remove()

        wrap_labels(footer, (self.status,), reserved=380)

    def show_page(self, name: str) -> None:
        self.page = name

        for page_name, page in self.pages.items():
            if page_name == name:
                page.grid(row=0, column=0, sticky="nsew")
            else:
                page.grid_forget()

        if name == "loading":
            self.loading_bar.start()
        else:
            self.loading_bar.stop()

    def replace_page(self, name: str, page: ctk.CTkFrame) -> None:
        """Show a new page instead of the older one with this name."""
        old_page = self.pages.get(name)
        self.pages[name] = page
        self.show_page(name)

        if old_page is not None:
            old_page.destroy()

    # --------------------------------------------------------
    # Beat
    # --------------------------------------------------------

    def choose_beat(self) -> None:
        if self.control is not None:
            return  # Ctrl+O while rendering

        audio_file = filedialog.askopenfilename(
            parent=self,
            title="Select your type beat",
            filetypes=dialog_filetypes("Audio files", AUDIO_EXTENSIONS),
        )

        if audio_file:
            self.open_beat(audio_file)

    def open_beat(self, audio_file: str) -> None:
        self.show_page("loading")

        self.runner.run(
            "beat",
            lambda: load_beat(self.ffmpeg, self.ffprobe, audio_file),
            self.show_beat,
            self.show_load_error,
        )

    def show_load_error(self, error: Exception) -> None:
        """Back to the previous beat, or to the empty page."""
        if self.beat is None:
            self.empty_error.configure(text=str(error))
            self.empty_error.pack(
                padx=2 * theme.SPACE_XL, pady=(0, theme.SPACE_XL)
            )
            self.show_page("empty")
        else:
            self.show_page("main")
            self.set_status(" ".join(str(error).split()), theme.ERROR)

    def show_beat(self, beat: BeatData) -> None:
        self.beat = None  # refresh() waits until everything is filled in

        folder = os.path.dirname(beat.audio_file)

        self.show_page("main")
        self.show_tab(RECORDING_TAB)
        self.beat_label.configure(text=beat.name)

        # The preview area needs its real size before the preview starts
        self.update_idletasks()

        self.beat_card.show(beat)
        self.recording_card.view.reset()
        self.artwork_card.show(beat.images, folder)
        self.recording_card.show(beat.videos, folder)
        self.shorts_file = beat.shorts_file

        bpm = None

        if beat.known is not None:
            bpm = beat.known[0]
        elif beat.suggestion is not None:
            bpm = beat.suggestion["bpm"]

        self.short_card.set_bars(
            1, default_end_bar(seconds_to_bar(beat.duration, bpm)) if bpm else 9
        )

        self.beat = beat
        self.load_waveform(beat.audio_file)
        self.refresh()
        self.ask_for_shorts_file(beat.text_files)

    def ask_for_shorts_file(self, text_files: List[str]) -> None:
        """Offer the text files of the beat folder, if there are any."""
        if self.shorts_dialog is not None:
            self.shorts_dialog.destroy()  # question about an older beat
            self.shorts_dialog = None

        if text_files:
            self.shorts_dialog = ShortsDialog(
                self, text_files, self.use_shorts_file, self.choose_shorts_file
            )

    def load_waveform(self, audio_file: str) -> None:
        waveform = self.short_card.waveform
        waveform.set_peaks([], "Loading waveform…")

        def show_error(error: Exception) -> None:
            if isinstance(error, ImportError):
                waveform.set_peaks([], "Install numpy to see the waveform")
            else:
                waveform.set_peaks([], f"No waveform: {error}")

        self.runner.run(
            "waveform", lambda: load_peaks(self.ffmpeg, audio_file),
            waveform.set_peaks, show_error,
        )

    def choose_shorts_file(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title="Select your shorts.txt",
            initialdir=os.path.dirname(self.beat.audio_file),
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )

        if path:
            self.use_shorts_file(path)

    def use_shorts_file(self, path: str) -> None:
        self.shorts_file = path
        self.refresh()

    # --------------------------------------------------------
    # Validation
    # --------------------------------------------------------

    def refresh(self, *args) -> None:
        """Check all inputs and show the result. Runs after every change."""
        if self.beat is None:
            return

        beat_error = bars_error = None
        self.beat_values = self.bars = None

        try:
            self.beat_values = resolve_values(
                self.beat_card.bpm_var.get(), self.beat_card.key_var.get(),
                self.beat.known,
            )
        except ValueError as error:
            beat_error = str(error)
        else:
            try:
                self.bars = read_bars(
                    self.short_card.start_var.get(),
                    self.short_card.end_var.get(),
                    self.beat_values[0], self.beat.duration,
                )
            except ValueError as error:
                bars_error = str(error)

        self.beat_card.show_state(
            self.beat_values[0] if self.beat_values else None, beat_error
        )
        self.short_card.waveform.set_beat(
            self.beat.duration,
            self.beat_values[0] if self.beat_values else None,
        )
        self.short_card.show_state(self.bars, bars_error)

        if self.shorts_file:
            self.shorts_button.grid_remove()
        else:
            self.shorts_button.grid()

        # From top to bottom, the footer shows the first one
        problems = (
            (beat_error, theme.ERROR),
            (None if self.artwork_card.path else "Choose an artwork.",
             theme.WARNING),
            (bars_error, theme.ERROR),
            (None if self.shorts_file else SHORTS_MISSING, theme.WARNING),
        )
        self.problem, color = next(
            (problem for problem in problems if problem[0]),
            (None, theme.SUCCESS),
        )

        self.set_status(self.problem or "Ready.", color)
        self.update_create_button()

    def set_status(self, text: str, color: str) -> None:
        self.status.configure(text=text, text_color=color)

    def update_create_button(self) -> None:
        if self.problem:
            self.create_button.configure(
                state="disabled", fg_color=theme.FIELD,
                text_color_disabled=theme.MUTED,
            )
        else:
            self.create_button.configure(state="normal", fg_color=theme.ACCENT)

    def collect(self) -> Inputs:
        """All inputs for rendering. Raises ValueError if something is missing."""
        if self.beat is None:
            raise ValueError("Choose a beat first.")

        self.refresh()

        if self.problem:
            raise ValueError(self.problem)

        settings: Dict[str, Any] = dict(self.bars)
        settings["crop_position"] = self.recording_card.view.position

        return Inputs(
            self.beat.audio_file, self.beat.name, self.beat_values[0],
            self.artwork_card.path, self.recording_card.path,
            self.shorts_file, settings,
        )

    # --------------------------------------------------------
    # Rendering
    # --------------------------------------------------------

    def next_or_create(self) -> None:
        """Enter key: like the main button of the current tab."""
        if self.page == "main" and self.tab == RECORDING_TAB:
            self.show_tab(DETAILS_TAB)
        else:
            self.create()

    def create(self) -> None:
        """Button "Create"."""
        if self.page == "main" and self.beat is not None and not self.problem:
            self.start_render()

    def start_render(self) -> None:
        inputs = self.collect()
        self.print_inputs(inputs)

        view = ProgressView(
            self, plan_steps(bool(inputs.mkv_file)), self.cancel_render
        )
        self.replace_page("render", view)

        post = self.runner.post
        finished = threading.Event()
        control = RunControl(
            on_progress=lambda fraction: post(view.set_progress, fraction)
        )

        self.control = control
        self.render_finished = finished

        def work():
            try:
                return render(
                    self.ffmpeg, self.ffprobe, inputs,
                    lambda *step: post(view.set_step, *step), control,
                )
            finally:
                finished.set()

        self.runner.run(
            "render", work, self.render_done,
            lambda error: self.render_failed(error, inputs),
        )

    def print_inputs(self, inputs: Inputs) -> None:
        settings = inputs.settings
        start_time = settings["start_time"]
        end_time = settings["end_time"]

        print(f"\nBeat name: {inputs.beat_name}")
        print(f"BPM: {inputs.bpm}")
        print(f"Key: {self.beat_values[1]}")
        print(f"Beat length: {format_time(self.beat.duration)}")
        print(f"Artwork: {inputs.image_file}")

        if inputs.mkv_file:
            print(f"Video: {inputs.mkv_file}")
        else:
            print("No video selected. Only the Short MP3 will be created.")

        print(
            f"\nShort MP3: bar {settings['start_bar']:g} -> "
            f"bar {settings['end_bar']:g}  "
            f"({format_time(start_time)} -> {format_time(end_time)}, "
            f"{format_time(end_time - start_time)})"
        )

        if inputs.mkv_file:
            print(f"Crop position: {settings['crop_position']}")

    def cancel_render(self) -> None:
        if self.control is not None:
            self.control.cancelled.set()
            self.pages["render"].show_cancelling()

    def render_done(self, result: RenderResult) -> None:
        self.control = None

        print("\n" + build_console_text(result))

        if self.closing:
            self.finish_closing()
            return

        self.replace_page("result", ResultView(self, result, self.choose_beat))
        open_path(result.output_folder)

    def render_failed(self, error: Exception, inputs: Inputs) -> None:
        self.control = None

        if self.closing:
            self.finish_closing()
            return

        if isinstance(error, RenderCancelled):
            print("\nCancelled.")
            self.leave_render_page()
            self.set_status(CANCELLED, theme.WARNING)
            return

        if isinstance(error, RenderError):
            title, message = error.title, error.message
        else:
            title, message = "Unexpected Error", str(error) or repr(error)

        print(f"\n{title}: {message}")

        folder = get_output_folder(inputs)

        self.pages["render"].show_failed(
            title, message, self.leave_render_page,
            (lambda: open_path(folder)) if os.path.isdir(folder) else None,
        )

    def leave_render_page(self) -> None:
        """Back to the unchanged inputs."""
        self.show_page("main")
        self.refresh()

    # --------------------------------------------------------
    # Closing
    # --------------------------------------------------------

    def close(self) -> None:
        """Close button of the window. FFmpeg must not keep running."""
        if self.closing:
            return

        if self.control is not None and not messagebox.askokcancel(
            "Type Beat Video Maker", "Cancel rendering and quit?", parent=self
        ):
            return

        # The rendering may have ended while the question was open
        if self.control is None:
            self.finish_closing()
            return

        # render_done or render_failed closes the window
        self.closing = True
        self.cancel_render()

    def finish_closing(self) -> None:
        self.save_window_size()

        # Not directly: the runner may still have callbacks to run
        self.after_idle(self.destroy)

    def stop_render(self, timeout: float) -> bool:
        """Cancel and wait, without the window. False if it takes too long."""
        if self.control is None:
            return True

        self.control.cancelled.set()

        return self.render_finished.wait(timeout)

    def report_callback_exception(self, kind, error, trace) -> None:
        # Tkinter would only print Ctrl+C and carry on
        if issubclass(kind, KeyboardInterrupt):
            self.interrupted = True
            self.quit()
        else:
            super().report_callback_exception(kind, error, trace)


def run(ffmpeg: str, ffprobe: str) -> None:
    """Show the window until it is closed.

    Raises KeyboardInterrupt after Ctrl+C in the console.
    """
    user_settings.apply(user_settings.load(USER_SETTINGS_FILE))
    window = AppWindow(ffmpeg, ffprobe)

    try:
        window.mainloop()

        if window.interrupted:
            raise KeyboardInterrupt
    finally:
        window.stop_render(timeout=10)
