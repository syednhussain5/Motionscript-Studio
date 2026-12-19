"""Language and file-format limits shared by the compiler phases."""

INT16 = (-32768, 32767)          # coordinates and rotation
UINT16 = (1, 65535)              # radius, sizes and durations in milliseconds
TEXT_SIZE = (1, 500)             # font size
SCALE_PERCENT = (1, 10000)
CANVAS_SIZE = (1, 4096)

MAX_OBJECTS = 255                # object IDs are u8 and start at 1
MAX_PALETTE = 256                # palette IDs are u8 and start at 0
MAX_TEXT_BYTES = 255
MAX_PATH_POINTS = 64
MAX_LOOP_COUNT = 10_000
MAX_INSTRUCTIONS = 10_000        # instructions in the compiled program
MAX_STEPS = 200_000              # instructions executed, counting loop iterations
MAX_PLAYBACK_MS = 600_000        # ten minutes
MAX_SOURCE_CHARS = 200_000

# Supported color names. Names with the same RGB value share one palette entry.
COLORS = {
    "BLACK": (0, 0, 0), "WHITE": (255, 255, 255), "RED": (255, 0, 0),
    "GREEN": (0, 128, 0), "BLUE": (0, 0, 255), "YELLOW": (255, 215, 0),
    "ORANGE": (255, 140, 0), "PURPLE": (128, 0, 128), "PINK": (255, 105, 180),
    "BROWN": (139, 69, 19), "GRAY": (128, 128, 128), "GREY": (128, 128, 128),
    "CYAN": (0, 188, 212), "MAGENTA": (255, 0, 255), "LIME": (50, 205, 50),
    "TEAL": (0, 128, 128), "NAVY": (0, 0, 128), "MAROON": (128, 0, 0),
    "OLIVE": (128, 128, 0), "GOLD": (218, 165, 32), "SILVER": (192, 192, 192),
    "VIOLET": (148, 87, 235), "INDIGO": (75, 0, 130), "CORAL": (255, 127, 80),
    "SKYBLUE": (135, 206, 235),
}
