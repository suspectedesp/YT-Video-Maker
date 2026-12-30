"""Picture area with a preview, and the 9:16 crop selection for the Short."""

import tkinter as tk
from typing import Callable, Optional, Tuple

import customtkinter as ctk

from . import theme
from .config import SHORT_CROP_POSITION, SHORT_HEIGHT, SHORT_WIDTH
from .media_creator import get_short_crop

# 16:9. The whole main page has to fit into the window without scrolling.
PICTURE_WIDTH = 288
PICTURE_HEIGHT = 162

NARROW_HINT = (
    "This video is narrower than 9:16, so it is cropped at the top/bottom "
    "(centered). The position is not used."
)


# ============================================================
# Calculations (no window needed)
# ============================================================

def crop_box(source_size: Tuple[int, int], position: float,
             preview_width: float,
             preview_height: float) -> Tuple[float, float, float, float]:
    """Corners (x0, y0, x1, y1) of the 9:16 crop inside the preview."""
    crop = get_short_crop(*source_size, position)
    factor = preview_width / crop.scaled_width

    x0 = crop.x * factor
    y0 = crop.y * factor

    return (
        x0,
        y0,
        min(x0 + SHORT_WIDTH * factor, preview_width),
        min(y0 + SHORT_HEIGHT * factor, preview_height),
    )


def position_from_x(source_size: Tuple[int, int], x: float,
                    preview_width: float) -> float:
    """Crop position (-1 to 1) that centers the crop on x in the preview.

    0 if the crop cannot be moved.
    """
    right = get_short_crop(*source_size, 1)

    if not right.horizontal or right.x <= 0:
        return 0.0

    left_edge = x * right.scaled_width / preview_width - SHORT_WIDTH / 2
    position = 2 * left_edge / right.x - 1

    return max(-1.0, min(position, 1.0))


# ============================================================
# Widgets
# ============================================================

class PictureView(tk.Canvas):
    """Shows a centered picture or a text."""

    def __init__(self, parent):
        super().__init__(
            parent, bg=theme.FIELD, highlightthickness=0, width=1, height=1,
        )

        self.photo = None
        self.text = ""
        self.text_color = theme.MUTED

        self.bind("<Configure>", lambda event: self.redraw())
        self.update_height()

    def scaling(self) -> float:
        return ctk.ScalingTracker.get_widget_scaling(self)

    def update_height(self) -> None:
        """A tk.Canvas does not follow the Windows scaling by itself."""
        height = round(PICTURE_HEIGHT * self.scaling())

        if int(self.cget("height")) != height:
            self.configure(height=height)

    def preview_size(self) -> Tuple[int, int]:
        """Largest picture that fits, in real pixels."""
        width = round(PICTURE_WIDTH * self.scaling())

        if self.winfo_width() > 1:  # 1 = not visible yet
            width = min(width, self.winfo_width())

        return width, round(PICTURE_HEIGHT * self.scaling())

    def show_text(self, text: str, color: str = theme.MUTED) -> None:
        self.photo = None
        self.text = text
        self.text_color = color
        self.redraw()

    def show_photo(self, photo: tk.PhotoImage) -> None:
        self.photo = photo
        self.redraw()

    def photo_origin(self) -> Tuple[float, float]:
        """Top-left corner of the picture."""
        return (
            (self.winfo_width() - self.photo.width()) / 2,
            (self.winfo_height() - self.photo.height()) / 2,
        )

    def redraw(self) -> None:
        self.update_height()
        self.delete("all")

        if self.photo is not None:
            x, y = self.photo_origin()
            self.create_image(x, y, anchor="nw", image=self.photo)
            return

        margin = round(theme.SPACE_XL * self.scaling())

        self.create_text(
            self.winfo_width() / 2, self.winfo_height() / 2,
            text=self.text, fill=self.text_color, justify="center",
            width=max(1, self.winfo_width() - 2 * margin),
            # Negative = pixels, like the scaled fonts of customtkinter
            font=(theme.font().actual("family"),
                  -round(theme.SIZE_HINT * self.scaling())),
        )


class CropView(ctk.CTkFrame):
    """Preview frame with a movable 9:16 frame and a slider.

    position is the current crop position (-1 = left, 1 = right).
    """

    def __init__(self, parent, on_change: Callable[[], None] = lambda: None):
        super().__init__(parent, fg_color="transparent")

        self.on_change = on_change
        self.source_size: Optional[Tuple[int, int]] = None
        self.position = SHORT_CROP_POSITION
        self.enabled = False

        self.columnconfigure(1, weight=1)

        self.picture = PictureView(self)
        self.picture.grid(row=0, column=0, columnspan=3, sticky="ew")
        self.picture.bind("<Configure>", lambda event: self.draw_crop(), add="+")
        self.picture.bind("<Button-1>", self.drag)
        self.picture.bind("<B1-Motion>", self.drag)

        pady = (theme.SPACE_S, 0)

        ctk.CTkLabel(
            self, text="Crop", font=theme.font(theme.SIZE_HINT),
            text_color=theme.MUTED,
        ).grid(row=1, column=0, padx=(0, theme.SPACE_S), pady=pady)

        self.slider = ctk.CTkSlider(
            self, from_=-1, to=1, number_of_steps=200,
            command=self.set_position,
            scroll_step=0,  # the wheel scrolls the page, not the crop
            fg_color=theme.FIELD, progress_color=theme.FIELD,
        )
        self.slider.grid(row=1, column=1, sticky="ew", pady=pady)

        self.value_label = ctk.CTkLabel(
            self, text="", width=44, anchor="e",
            font=theme.font(theme.SIZE_HINT), text_color=theme.MUTED,
        )
        self.value_label.grid(row=1, column=2, pady=pady)

        self.set_position(self.position)
        self.set_enabled(False)

    # --- Used by the recording card ---------------------------

    def preview_size(self) -> Tuple[int, int]:
        return self.picture.preview_size()

    def show_text(self, text: str, color: str = theme.MUTED) -> None:
        """Without a preview. The slider is off until set_source."""
        self.picture.show_text(text, color)
        self.source_size = None
        self.set_enabled(False)

    def show_photo(self, photo: tk.PhotoImage) -> None:
        self.picture.show_photo(photo)
        self.draw_crop()

    def set_source(self, source_size: Optional[Tuple[int, int]]) -> str:
        """Call this after show_text/show_photo. Returns a hint or "".

        source_size is None if it could not be read. The slider still works
        then, only the frame is missing.
        """
        self.source_size = source_size

        movable = (
            source_size is None or get_short_crop(*source_size).horizontal
        )

        self.set_enabled(movable)
        self.draw_crop()

        return "" if movable else NARROW_HINT

    def reset(self) -> None:
        self.set_position(SHORT_CROP_POSITION)

    # --- Selection --------------------------------------------

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        color = theme.ACCENT if enabled else theme.BORDER

        self.slider.configure(
            state="normal" if enabled else "disabled",
            button_color=color,
            button_hover_color=theme.ACCENT_HOVER if enabled else color,
        )
        self.picture.configure(cursor="sb_h_double_arrow" if enabled else "")

    def set_position(self, position: float) -> None:
        self.position = round(float(position), 2)
        self.slider.set(self.position)
        self.value_label.configure(text=f"{self.position:.2f}")
        self.draw_crop()
        self.on_change()

    def drag(self, event) -> None:
        photo = self.picture.photo

        if not self.enabled or photo is None or self.source_size is None:
            return

        x = event.x - self.picture.photo_origin()[0]
        self.set_position(position_from_x(self.source_size, x, photo.width()))

    def draw_crop(self) -> None:
        picture = self.picture
        picture.delete("crop")

        if picture.photo is None or self.source_size is None:
            return

        width = picture.photo.width()
        height = picture.photo.height()
        left, top = picture.photo_origin()

        x0, y0, x1, y1 = crop_box(self.source_size, self.position, width, height)

        # Darken the areas outside the crop
        for box in (
            (0, 0, x0, height),
            (x1, 0, width, height),
            (x0, 0, x1, y0),
            (x0, y1, x1, height),
        ):
            if box[2] - box[0] > 0.5 and box[3] - box[1] > 0.5:
                picture.create_rectangle(
                    left + box[0], top + box[1], left + box[2], top + box[3],
                    fill="black", stipple="gray50", outline="", tags="crop",
                )

        picture.create_rectangle(
            left + x0, top + y0, left + x1 - 1, top + y1 - 1,
            outline=theme.ACCENT, width=max(2, round(2 * picture.scaling())),
            tags="crop",
        )
