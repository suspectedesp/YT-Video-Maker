import os
import re
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox


# ============================================================
# SETTINGS
# ============================================================

NORMAL_WIDTH = 1920
NORMAL_HEIGHT = 1080

SHORT_WIDTH = 1080
SHORT_HEIGHT = 1920

VIDEO_CODEC = "libx264"
AUDIO_CODEC = "aac"

CRF = 18
AUDIO_BITRATE = "320k"


# ============================================================
# SHORT VIDEO CROP
# ============================================================
#
# Controls the horizontal position of the 9:16 crop.
#
#  0.0  = center
# -1.0  = furthest left
# +1.0  = furthest right
#
# Start with 0.0.
#
# Example:
#
# SHORT_CROP_POSITION = 0.2
#
# moves the visible area toward the right.
#
# ============================================================

SHORT_CROP_POSITION = 0.0


# ============================================================
# FIND FFMPEG
# ============================================================

def find_ffmpeg():

    script_folder = os.path.dirname(
        os.path.abspath(__file__)
    )

    local_ffmpeg = os.path.join(
        script_folder,
        "ffmpeg.exe"
    )

    local_ffprobe = os.path.join(
        script_folder,
        "ffprobe.exe"
    )

    if (
        os.path.isfile(local_ffmpeg)
        and
        os.path.isfile(local_ffprobe)
    ):

        return local_ffmpeg, local_ffprobe

    try:

        ffmpeg = subprocess.run(
            ["where", "ffmpeg"],
            capture_output=True,
            text=True
        )

        ffprobe = subprocess.run(
            ["where", "ffprobe"],
            capture_output=True,
            text=True
        )

        if (
            ffmpeg.returncode == 0
            and
            ffprobe.returncode == 0
        ):

            ffmpeg_path = (
                ffmpeg.stdout
                .strip()
                .splitlines()[0]
            )

            ffprobe_path = (
                ffprobe.stdout
                .strip()
                .splitlines()[0]
            )

            return ffmpeg_path, ffprobe_path

    except Exception:
        pass

    return None, None


# ============================================================
# RUN COMMAND
# ============================================================

def run_command(command):

    print("\nRunning FFmpeg...")

    result = subprocess.run(command)

    if result.returncode != 0:

        raise RuntimeError(
            "FFmpeg returned an error."
        )


# ============================================================
# TIME PARSING
# ============================================================

def parse_time(time_string):

    time_string = time_string.strip()

    parts = time_string.split(":")

    if len(parts) == 2:

        minutes = float(parts[0])
        seconds = float(parts[1])

        if seconds >= 60:

            raise ValueError(
                "Seconds must be below 60."
            )

        return minutes * 60 + seconds

    elif len(parts) == 1:

        return float(parts[0])

    else:

        raise ValueError(
            "Use min:second format, for example 0:42"
        )


def format_time(seconds):

    minutes = int(
        seconds // 60
    )

    remaining = seconds % 60

    return f"{minutes}:{remaining:05.2f}"


# ============================================================
# GET MEDIA DURATION
# ============================================================

def get_media_duration(
    ffprobe,
    media_file
):

    command = [

        ffprobe,

        "-v",
        "error",

        "-show_entries",
        "format=duration",

        "-of",
        "default=noprint_wrappers=1:nokey=1",

        media_file
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True
    )

    if result.returncode != 0:

        raise RuntimeError(
            f"Could not read the duration of:\n\n"
            f"{media_file}"
        )

    try:

        return float(
            result.stdout.strip()
        )

    except ValueError:

        raise RuntimeError(
            f"Could not determine the duration of:\n\n"
            f"{media_file}"
        )


# ============================================================
# GET VIDEO RESOLUTION
# ============================================================

def get_video_resolution(
    ffprobe,
    video_file
):

    command = [

        ffprobe,

        "-v",
        "error",

        "-select_streams",
        "v:0",

        "-show_entries",
        "stream=width,height",

        "-of",
        "csv=s=x:p=0",

        video_file
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True
    )

    if result.returncode != 0:

        raise RuntimeError(
            "Could not read video resolution."
        )

    try:

        width, height = (
            result.stdout
            .strip()
            .split("x")
        )

        return int(width), int(height)

    except Exception:

        raise RuntimeError(
            "Could not determine video resolution."
        )


# ============================================================
# GET BEAT NAME
# ============================================================

def get_beat_name(audio_file):

    filename = os.path.splitext(
        os.path.basename(audio_file)
    )[0]

    parts = filename.split()

    if len(parts) < 3:

        raise ValueError(
            "The beat filename needs to contain "
            "the beat name, BPM and key.\n\n"

            "Examples:\n"
            "MyBeat 140 Fmin\n"
            "MyBeat Fmin 140\n"
            "MyBeat 140bpm Fmin"
        )

    # --------------------------------------------------------
    # beatname 140bpm Fmin
    # --------------------------------------------------------

    if re.fullmatch(
        r"\d+bpm",
        parts[-2],
        re.IGNORECASE
    ):

        beat_name_parts = parts[:-2]

    # --------------------------------------------------------
    # beatname 140 Fmin
    # --------------------------------------------------------

    elif parts[-2].isdigit():

        beat_name_parts = parts[:-2]

    # --------------------------------------------------------
    # beatname Fmin 140
    # --------------------------------------------------------

    elif parts[-1].isdigit():

        beat_name_parts = parts[:-2]

    else:

        raise ValueError(
            "Could not detect the BPM.\n\n"

            "Use one of these formats:\n"
            "beatname BPM KEY\n"
            "beatname KEY BPM\n"
            "beatname 140bpm KEY"
        )

    if not beat_name_parts:

        raise ValueError(
            "Could not determine the beat name."
        )

    return " ".join(
        beat_name_parts
    )


# ============================================================
# CREATE YOUTUBE TEXT FILE
# ============================================================

def create_youtube_file(
    script_folder,
    output_folder,
    beat_name
):

    shorts_file = os.path.join(
        script_folder,
        "shorts.txt"
    )

    if not os.path.isfile(
        shorts_file
    ):

        raise FileNotFoundError(
            f"Could not find shorts.txt here:\n\n"
            f"{script_folder}"
        )

    with open(
        shorts_file,
        "r",
        encoding="utf-8"
    ) as file:

        text = file.read()

    text = text.replace(
        "BEATNAME",
        beat_name
    )

    youtube_file = os.path.join(
        output_folder,
        "YOUTUBE.txt"
    )

    with open(
        youtube_file,
        "w",
        encoding="utf-8"
    ) as file:

        file.write(text)

    return youtube_file


# ============================================================
# CREATE NORMAL VIDEO
# ============================================================

def create_normal_video(
    ffmpeg,
    image_file,
    audio_file,
    output_file
):

    print(
        "\nCreating 1920x1080 video..."
    )

    video_filter = (

        f"scale={NORMAL_WIDTH}:{NORMAL_HEIGHT}:"
        "force_original_aspect_ratio=decrease,"

        f"pad={NORMAL_WIDTH}:{NORMAL_HEIGHT}:"
        "(ow-iw)/2:(oh-ih)/2"
    )

    command = [

        ffmpeg,

        "-y",

        "-loop",
        "1",

        "-i",
        image_file,

        "-i",
        audio_file,

        "-vf",
        video_filter,

        "-c:v",
        VIDEO_CODEC,

        "-preset",
        "medium",

        "-crf",
        str(CRF),

        "-c:a",
        AUDIO_CODEC,

        "-b:a",
        AUDIO_BITRATE,

        "-pix_fmt",
        "yuv420p",

        "-shortest",

        "-movflags",
        "+faststart",

        output_file
    ]

    run_command(command)


# ============================================================
# CREATE SHORT MP3
# ============================================================

def create_short_mp3(
    ffmpeg,
    audio_file,
    output_file,
    start_time,
    end_time
):

    duration = (
        end_time
        -
        start_time
    )

    print(
        "\nCreating Short MP3..."
    )

    print(
        f"Audio: "
        f"{format_time(start_time)}"
        f" -> "
        f"{format_time(end_time)}"
    )

    print(
        f"Duration: "
        f"{format_time(duration)}"
    )

    command = [

        ffmpeg,

        "-y",

        "-ss",
        str(start_time),

        "-t",
        str(duration),

        "-i",
        audio_file,

        "-vn",

        "-c:a",
        "libmp3lame",

        "-b:a",
        AUDIO_BITRATE,

        output_file
    ]

    run_command(command)


# ============================================================
# CREATE SHORT VIDEO FROM MKV
# ============================================================

def create_short_from_mkv(
    ffmpeg,
    ffprobe,
    mkv_file,
    output_file
):

    # --------------------------------------------------------
    # Get MKV duration (whole file is used, no trimming)
    # --------------------------------------------------------

    mkv_duration = get_media_duration(
        ffprobe,
        mkv_file
    )

    print(
        "\nCreating 1080x1920 Short video..."
    )

    print(
        f"Using full MKV: "
        f"0:00 -> {format_time(mkv_duration)}"
    )

    print(
        f"Duration: "
        f"{format_time(mkv_duration)}"
    )

    # --------------------------------------------------------
    # Get source resolution
    # --------------------------------------------------------

    source_width, source_height = (
        get_video_resolution(
            ffprobe,
            mkv_file
        )
    )

    print(
        f"Source resolution: "
        f"{source_width}x{source_height}"
    )

    # --------------------------------------------------------
    # Calculate 9:16 crop
    # --------------------------------------------------------

    scale_factor = (
        SHORT_HEIGHT
        /
        source_height
    )

    scaled_width = (
        source_width
        *
        scale_factor
    )

    extra_width = (
        scaled_width
        -
        SHORT_WIDTH
    )

    # --------------------------------------------------------
    # Source is wide enough for horizontal crop
    # --------------------------------------------------------

    if extra_width >= 0:

        center_crop_x = (
            extra_width
            /
            2
        )

        crop_x = (

            center_crop_x

            +

            (
                SHORT_CROP_POSITION
                *
                center_crop_x
            )
        )

        crop_x = max(
            0,
            min(
                crop_x,
                extra_width
            )
        )

        video_filter = (

            f"scale=-2:{SHORT_HEIGHT},"

            f"crop={SHORT_WIDTH}:{SHORT_HEIGHT}:"
            f"{int(crop_x)}:0"
        )

    # --------------------------------------------------------
    # Source is too narrow
    # --------------------------------------------------------

    else:

        scale_factor = (
            SHORT_WIDTH
            /
            source_width
        )

        scaled_height = (
            source_height
            *
            scale_factor
        )

        extra_height = (
            scaled_height
            -
            SHORT_HEIGHT
        )

        crop_y = (
            extra_height
            /
            2
        )

        video_filter = (

            f"scale={SHORT_WIDTH}:-2,"

            f"crop={SHORT_WIDTH}:{SHORT_HEIGHT}:"
            f"0:{int(crop_y)}"
        )

    print(
        f"Crop position: "
        f"{SHORT_CROP_POSITION}"
    )

    print(
        f"Video filter: "
        f"{video_filter}"
    )

    # --------------------------------------------------------
    # VIDEO ONLY
    #
    # No MKV audio is included.
    #
    # You add the Short MP3 yourself in DaVinci.
    # --------------------------------------------------------

    command = [

        ffmpeg,

        "-y",

        "-i",
        mkv_file,

        "-vf",
        video_filter,

        "-an",

        "-c:v",
        VIDEO_CODEC,

        "-preset",
        "medium",

        "-crf",
        str(CRF),

        "-pix_fmt",
        "yuv420p",

        "-movflags",
        "+faststart",

        output_file
    ]

    run_command(command)


# ============================================================
# MAIN
# ============================================================

def main():

    print(
        "=" * 60
    )

    print(
        "TYPE BEAT VIDEO MAKER"
    )

    print(
        "=" * 60
    )

    # --------------------------------------------------------
    # Find FFmpeg
    # --------------------------------------------------------

    ffmpeg, ffprobe = find_ffmpeg()

    if ffmpeg is None:

        messagebox.showerror(

            "FFmpeg not found",

            "FFmpeg was not found.\n\n"

            "Put ffmpeg.exe and ffprobe.exe "
            "in the same folder as this Python script."
        )

        return

    print(
        "\nFFmpeg:"
    )

    print(ffmpeg)

    print(
        "\nFFprobe:"
    )

    print(ffprobe)

    # --------------------------------------------------------
    # Script folder
    # --------------------------------------------------------

    script_folder = os.path.dirname(
        os.path.abspath(__file__)
    )

    # --------------------------------------------------------
    # File picker
    # --------------------------------------------------------

    root = tk.Tk()

    root.withdraw()

    # --------------------------------------------------------
    # SELECT BEAT
    # --------------------------------------------------------

    print(
        "\nSelect your beat..."
    )

    audio_file = filedialog.askopenfilename(

        title="Select your type beat",

        filetypes=[

            (
                "Audio files",
                "*.mp3 *.wav *.m4a *.flac"
            ),

            (
                "MP3 files",
                "*.mp3"
            ),

            (
                "All files",
                "*.*"
            )
        ]
    )

    if not audio_file:

        return

    # --------------------------------------------------------
    # SELECT ARTWORK
    # --------------------------------------------------------

    print(
        "\nSelect your artwork..."
    )

    image_file = filedialog.askopenfilename(

        title="Select your artwork",

        filetypes=[

            (
                "Image files",
                "*.jpg *.jpeg *.png *.webp"
            ),

            (
                "JPG files",
                "*.jpg *.jpeg"
            ),

            (
                "PNG files",
                "*.png"
            ),

            (
                "All files",
                "*.*"
            )
        ]
    )

    if not image_file:

        return

    # --------------------------------------------------------
    # GET BEAT NAME
    # --------------------------------------------------------

    try:

        beat_name = get_beat_name(
            audio_file
        )

    except ValueError as error:

        messagebox.showerror(
            "Filename Error",
            str(error)
        )

        return

    print(
        "\nBeat name:"
    )

    print(beat_name)

    # --------------------------------------------------------
    # GET AUDIO DURATION
    # --------------------------------------------------------

    try:

        audio_duration = get_media_duration(

            ffprobe,

            audio_file
        )

    except Exception as error:

        messagebox.showerror(
            "Audio Error",
            str(error)
        )

        return

    print(
        f"\nBeat length: "
        f"{format_time(audio_duration)}"
    )

    # ========================================================
    # SHORT MP3 START
    # ========================================================

    while True:

        start_input = input(
            "\nShort MP3 start (min:second): "
        )

        try:

            start_time = parse_time(
                start_input
            )

            if start_time < 0:

                raise ValueError(
                    "Start time cannot be negative."
                )

            if start_time >= audio_duration:

                raise ValueError(
                    "Start time must be before "
                    "the end of the beat."
                )

            break

        except ValueError as error:

            print(
                f"Invalid time: {error}"
            )

    # ========================================================
    # SHORT MP3 END
    # ========================================================

    while True:

        end_input = input(
            "Short MP3 end (min:second): "
        )

        try:

            end_time = parse_time(
                end_input
            )

            if end_time <= start_time:

                raise ValueError(
                    "End time must be after "
                    "the start time."
                )

            if end_time > audio_duration:

                raise ValueError(
                    "End time cannot be after "
                    "the end of the beat."
                )

            break

        except ValueError as error:

            print(
                f"Invalid time: {error}"
            )

    # --------------------------------------------------------
    # MP3 duration
    # --------------------------------------------------------

    mp3_duration = (
        end_time
        -
        start_time
    )

    print(
        f"\nShort MP3 duration: "
        f"{format_time(mp3_duration)}"
    )

    # --------------------------------------------------------
    # CREATE OUTPUT FOLDER
    # --------------------------------------------------------

    mp3_folder = os.path.dirname(
        audio_file
    )

    output_folder = os.path.join(
        mp3_folder,
        beat_name
    )

    os.makedirs(
        output_folder,
        exist_ok=True
    )

    print(
        "\nOutput folder:"
    )

    print(output_folder)

    # --------------------------------------------------------
    # OUTPUT FILENAMES
    # --------------------------------------------------------

    normal_output = os.path.join(

        output_folder,

        f"{beat_name}_TYPE_BEAT.mp4"
    )

    short_mp3_output = os.path.join(

        output_folder,

        f"{beat_name}_SHORT.mp3"
    )

    short_video_output = os.path.join(

        output_folder,

        f"{beat_name}_SHORT_VIDEO.mp4"
    )

    # ========================================================
    # CREATE YOUTUBE.TXT
    # ========================================================

    try:

        youtube_file = create_youtube_file(

            script_folder,

            output_folder,

            beat_name
        )

    except Exception as error:

        messagebox.showerror(

            "YOUTUBE.txt Error",

            str(error)
        )

        return

    # ========================================================
    # CREATE NORMAL VIDEO
    # ========================================================

    try:

        create_normal_video(

            ffmpeg,

            image_file,

            audio_file,

            normal_output
        )

    except Exception as error:

        messagebox.showerror(

            "Normal Video Error",

            str(error)
        )

        return

    # ========================================================
    # CREATE SHORT MP3
    # ========================================================

    try:

        create_short_mp3(

            ffmpeg,

            audio_file,

            short_mp3_output,

            start_time,

            end_time
        )

    except Exception as error:

        messagebox.showerror(

            "Short MP3 Error",

            str(error)
        )

        return

    # ========================================================
    # SELECT MKV
    # ========================================================

    print(
        "\nSelect your MKV..."
    )

    mkv_file = filedialog.askopenfilename(

        title="Select MKV for Short",

        filetypes=[

            (
                "MKV video",
                "*.mkv"
            ),

            (
                "Video files",
                "*.mkv *.mp4 *.mov *.webm"
            ),

            (
                "All files",
                "*.*"
            )
        ]
    )

    # ========================================================
    # MKV SELECTED
    # ========================================================

    if mkv_file:

        # ====================================================
        # CREATE MKV SHORT (uses the full MKV, no start/end)
        # ====================================================

        try:

            create_short_from_mkv(

                ffmpeg,

                ffprobe,

                mkv_file,

                short_video_output
            )

        except Exception as error:

            messagebox.showerror(

                "Short Video Error",

                str(error)
            )

            return

    else:

        print(
            "\nNo MKV selected."
        )

        print(
            "Only the Short MP3 will be created."
        )

    # ========================================================
    # FINISHED
    # ========================================================

    print(
        "\n" + "=" * 60
    )

    print(
        "DONE"
    )

    print(
        "=" * 60
    )

    print(
        "\nFolder:"
    )

    print(output_folder)

    print(
        "\nNormal video:"
    )

    print(normal_output)

    print(
        "\nShort MP3:"
    )

    print(short_mp3_output)

    if os.path.isfile(
        short_video_output
    ):

        print(
            "\nShort video:"
        )

        print(short_video_output)

    print(
        "\nYouTube text:"
    )

    print(youtube_file)

    # ========================================================
    # FINISHED MESSAGE
    # ========================================================

    finished_text = (

        "Everything has been created.\n\n"

        f"Folder:\n"
        f"{output_folder}\n\n"

        f"Normal video:\n"
        f"{os.path.basename(normal_output)}\n\n"

        f"Short MP3:\n"
        f"{os.path.basename(short_mp3_output)}"
    )

    if os.path.isfile(
        short_video_output
    ):

        finished_text += (

            "\n\nShort video:\n"
            f"{os.path.basename(short_video_output)}\n\n"

            "The Short video contains NO audio.\n\n"

            "Add the Short MP3 separately "
            "in DaVinci Resolve."
        )

    messagebox.showinfo(
        "Finished",
        finished_text
    )


# ============================================================
# START
# ============================================================

if __name__ == "__main__":

    main()
