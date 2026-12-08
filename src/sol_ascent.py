#!/usr/bin/env python3
"""Sol Ascent, a BBS-door RPG for the M5Stack CardputerZero.

This scaffold draws a title on the Linux framebuffer and leaves cleanly.
The keypad is read as evdev. Short ESC is back. Holding ESC quits.
"""

import json
import os
import struct
import sys
import zlib

import font

SCREEN_W = 320
SCREEN_H = 170
COLS = SCREEN_W // font.CELL_W
ROWS = SCREEN_H // font.CELL_H
MARGIN_X = (SCREEN_W - COLS * font.CELL_W) // 2
MARGIN_Y = (SCREEN_H - ROWS * font.CELL_H) // 2

BG = (0, 0, 0)
INK = (196, 196, 196)
AMBER = (255, 176, 32)
CYAN = (80, 220, 230)
DIM = (120, 120, 140)
RED = (230, 80, 70)

KEY_ESC = 1
KEY_BACKSPACE = 14
KEY_ENTER = 28
KEY_F = 33
KEY_LEFTSHIFT = 42
KEY_Z = 44
KEY_X = 45
KEY_C = 46
KEY_RIGHTSHIFT = 54
KEY_SPACE = 57
KEY_KPENTER = 96
KEY_UP = 103
KEY_PAGEUP = 104
KEY_LEFT = 105
KEY_RIGHT = 106
KEY_DOWN = 108
KEY_PAGEDOWN = 109
KEY_DELETE = 111

SHIFT_KEYS = {KEY_LEFTSHIFT, KEY_RIGHTSHIFT}
PREV_KEYS = {KEY_UP, KEY_F, KEY_LEFT, KEY_Z}
NEXT_KEYS = {KEY_DOWN, KEY_X, KEY_RIGHT, KEY_C}
CONFIRM_KEYS = {KEY_ENTER, KEY_KPENTER}

# Symbol-layer codes the tca8418 driver emits after Sym. These are not US
# punctuation: code 26 is "!" here, and "[" on a USB keyboard.
SYM = {
    26: "!", 27: "@", 39: "#", 40: "$", 41: "%", 43: "^",
    51: "&", 52: "*", 53: "(", 94: ")",
    55: "~", 69: "`",
    70: "_", 71: "-", 72: "+", 73: "=",
    74: "[", 75: "]", 76: "{", 77: "}",
    79: ";", 80: ":", 81: "'", 82: '"',
    83: "<", 85: ">", 86: "\\", 89: "|",
    90: ",", 91: ".", 92: "/", 93: "?",
}
LETTERS = {
    16: "q", 17: "w", 18: "e", 19: "r", 20: "t", 21: "y", 22: "u", 23: "i", 24: "o", 25: "p",
    30: "a", 31: "s", 32: "d", 33: "f", 34: "g", 35: "h", 36: "j", 37: "k", 38: "l",
    44: "z", 45: "x", 46: "c", 47: "v", 48: "b", 49: "n", 50: "m",
}
DIGITS = {2: "1", 3: "2", 4: "3", 5: "4", 6: "5", 7: "6", 8: "7", 9: "8", 10: "9", 11: "0"}
DIGIT_SHIFT = {2: "!", 3: "@", 4: "#", 5: "$", 6: "%", 7: "^", 8: "&", 9: "*", 10: "(", 11: ")"}

ESC_HOLD_SEC = 0.7
HERE = os.path.dirname(os.path.abspath(__file__))

# 5x5 block letters. The title is ASCII art, drawn with the monospace font.
_BLOCK = {
    "A": [" ### ", "#   #", "#####", "#   #", "#   #"],
    "C": [" ### ", "#    ", "#    ", "#    ", " ### "],
    "E": ["#####", "#    ", "#### ", "#    ", "#####"],
    "L": ["#    ", "#    ", "#    ", "#    ", "#####"],
    "N": ["#   #", "##  #", "# # #", "#  ##", "#   #"],
    "O": [" ### ", "#   #", "#   #", "#   #", " ### "],
    "S": [" ### ", "#    ", " ### ", "    #", " ### "],
    "T": ["#####", "  #  ", "  #  ", "  #  ", "  #  "],
}


def block_word(word):
    letters = [_BLOCK[ch] for ch in word]
    return [" ".join(letter[row] for letter in letters) for row in range(5)]


LOGO = block_word("SOL") + [""] + block_word("ASCENT")


class Surface:
    def __init__(self, width, height):
        self.w = width
        self.h = height
        self.buf = bytearray(width * height * 3)

    def fill(self, x, y, w, h, color):
        if w <= 0 or h <= 0:
            return
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        if x0 >= x1 or y0 >= y1:
            return
        row = bytes(color) * (x1 - x0)
        stride = self.w * 3
        for py in range(y0, y1):
            start = py * stride + x0 * 3
            self.buf[start:start + len(row)] = row

    def set_px(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.buf[i:i + 3] = bytes(color)

    def png(self):
        return encode_png(self.w, self.h, self.buf)


def draw_glyph(surf, x, y, ch, color):
    rows = font.GLYPHS.get(ch, font.GLYPHS["?"])
    ink = bytes(color)
    for row, bits in enumerate(rows):
        py = y + row
        if py < 0 or py >= surf.h or not bits:
            continue
        for col in range(font.CELL_W):
            if bits & (1 << (font.CELL_W - 1 - col)):
                px = x + col
                if 0 <= px < surf.w:
                    i = (py * surf.w + px) * 3
                    surf.buf[i:i + 3] = ink


def draw_text(surf, x, y, text, color):
    for ch in text:
        draw_glyph(surf, x, y, ch, color)
        x += font.CELL_W


def center(text):
    if len(text) > COLS:
        return text[:COLS]
    left = (COLS - len(text)) // 2
    return " " * left + text


def wrap_text(text, width=COLS):
    lines = []
    for para in str(text).split("\n"):
        line = ""
        for word in para.split(" "):
            if not word:
                continue
            trial = word if not line else line + " " + word
            if len(trial) <= width:
                line = trial
                continue
            if line:
                lines.append(line)
            while len(word) > width:
                lines.append(word[:width])
                word = word[width:]
            line = word
        lines.append(line)
    return lines or [""]


def new_state():
    return {"screen": "title", "notice": "", "quit": False}


def render(state):
    surf = Surface(SCREEN_W, SCREEN_H)
    surf.fill(0, 0, SCREEN_W, SCREEN_H, BG)
    if state.get("notice"):
        lines = wrap_text(state["notice"])
        for index, line in enumerate(lines[:ROWS]):
            draw_text(surf, MARGIN_X, MARGIN_Y + index * font.CELL_H, line, INK)
        return surf
    row = 1
    for line in LOGO:
        draw_text(surf, MARGIN_X, MARGIN_Y + row * font.CELL_H, center(line), AMBER)
        row += 1
    row += 1
    tag = center("a door on the CardputerZero")
    draw_text(surf, MARGIN_X, MARGIN_Y + row * font.CELL_H, tag, CYAN)
    hint = center("Hold ESC to leave")
    draw_text(surf, MARGIN_X, MARGIN_Y + (ROWS - 2) * font.CELL_H, hint, DIM)
    return surf


def on_key(state, code, shift=False, repeat=False):
    return False


def key_char(code, shift):
    if code in SYM:
        return SYM[code]
    if code in LETTERS:
        ch = LETTERS[code]
        return ch.upper() if shift else ch
    if code in DIGITS:
        return DIGIT_SHIFT[code] if shift else DIGITS[code]
    if code == KEY_SPACE:
        return " "
    return None


def encode_png(width, height, rgb):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw.extend(rgb[y * stride:(y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")


def write_png(path, surf):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(surf.png())


def draw_icon(size=256):
    surf = Surface(size, size)
    bg = (6, 8, 22)
    sun = (255, 176, 32)
    stair = (80, 210, 230)
    surf.fill(0, 0, size, size, bg)
    cx = size // 2
    cy = int(size * 0.38)
    radius = int(size * 0.20)
    for y in range(cy - radius, cy + radius + 1):
        for x in range(cx - radius, cx + radius + 1):
            if (x - cx) ** 2 + (y - cy) ** 2 <= radius * radius:
                surf.set_px(x, y, sun)
    ray = max(4, size // 48)
    reach = radius + size // 12
    for dx, dy in ((1, 0), (-1, 0), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
        for step in range(radius + ray, reach):
            x = cx + dx * step
            y = cy + dy * step
            surf.fill(x - ray // 2, y - ray // 2, ray, ray, sun)
    steps = 5
    step_w = size // 9
    step_h = size // 16
    left = size // 2 - (steps * step_w) // 2
    bottom = int(size * 0.90)
    for i in range(steps):
        surf.fill(left + i * step_w, bottom - (i + 1) * step_h, step_w - 4, (i + 1) * step_h, stair)
    return surf


def pack_pixel(r, g, b, channels, bpp):
    value = 0
    for component, (offset, length) in zip((r, g, b), channels):
        if length <= 0:
            continue
        value |= (component >> (8 - length)) << offset
    return value.to_bytes(bpp // 8, "little")


def blit_rgb(target, rgb, info):
    width = min(SCREEN_W, info["xres"])
    height = min(SCREEN_H, info["yres"])
    x0 = info["xoffset"] + max(0, (info["xres"] - SCREEN_W) // 2)
    y0 = info["yoffset"] + max(0, (info["yres"] - SCREEN_H) // 2)
    channels = info["channels"]
    bpp = info["bpp"]
    pixel_bytes = bpp // 8
    line = info["line_length"]
    limit = info["smem_len"]
    row = bytearray(width * pixel_bytes)
    for y in range(height):
        src = y * SCREEN_W * 3
        pos = 0
        for x in range(width):
            i = src + x * 3
            packed = pack_pixel(rgb[i], rgb[i + 1], rgb[i + 2], channels, bpp)
            row[pos:pos + pixel_bytes] = packed
            pos += pixel_bytes
        dest = (y0 + y) * line + x0 * pixel_bytes
        if dest < 0 or dest + pos > limit:
            raise OSError("framebuffer stride does not fit the screen")
        target.seek(dest)
        target.write(row)


def _ioctl_const(direction, number, size):
    return (direction << 30) | (size << 16) | (ord("E") << 8) | number


EVIOCGNAME = _ioctl_const(2, 0x06, 256)
EVIOCGBIT_KEY = _ioctl_const(2, 0x21, 96)
FBIOGET_VSCREENINFO = 0x4600
FBIOGET_FSCREENINFO = 0x4602


def read_fb_info(fd):
    import fcntl

    var = bytearray(160)
    fcntl.ioctl(fd, FBIOGET_VSCREENINFO, var)
    xres, yres, _xvirt, yvirt, xoffset, yoffset, bpp, _gray = struct.unpack_from("<8I", var)
    red = struct.unpack_from("<3I", var, 32)
    green = struct.unpack_from("<3I", var, 44)
    blue = struct.unpack_from("<3I", var, 56)
    fix = bytearray(80)
    fcntl.ioctl(fd, FBIOGET_FSCREENINFO, fix)
    if struct.calcsize("L") == 8:
        smem_len = struct.unpack_from("<I", fix, 24)[0]
        line_length = struct.unpack_from("<I", fix, 48)[0]
    else:
        smem_len = struct.unpack_from("<I", fix, 20)[0]
        line_length = struct.unpack_from("<I", fix, 44)[0]
    if bpp not in (16, 32) or line_length <= 0:
        raise OSError("unsupported framebuffer {} bpp".format(bpp))
    if smem_len <= 0:
        smem_len = line_length * max(yres, yvirt)
    return {
        "xres": xres,
        "yres": yres,
        "xoffset": xoffset,
        "yoffset": yoffset,
        "bpp": bpp,
        "channels": ((red[0], red[1]), (green[0], green[1]), (blue[0], blue[1])),
        "line_length": line_length,
        "smem_len": smem_len,
    }


class MemoryTarget:
    def __init__(self, size):
        self.buf = bytearray(size)
        self.pos = 0

    def seek(self, pos):
        self.pos = pos

    def write(self, data):
        end = self.pos + len(data)
        self.buf[self.pos:end] = data
        self.pos = end


def open_framebuffer():
    import fcntl
    import mmap

    path = os.environ.get("APPLAUNCH_LINUX_FBDEV_DEVICE", "/dev/fb0")
    fd = os.open(path, os.O_RDWR)
    try:
        info = read_fb_info(fd)
        mm = mmap.mmap(fd, info["smem_len"], mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
    except Exception:
        os.close(fd)
        raise
    info["fd"] = fd
    info["mm"] = mm
    info["path"] = path
    return info


def close_framebuffer(info):
    if not info:
        return
    mm = info.get("mm")
    if mm is not None:
        mm.close()
    fd = info.get("fd")
    if fd is not None:
        os.close(fd)


def blank_framebuffer(info):
    mm = info.get("mm")
    if mm is None:
        return
    mm.seek(0)
    mm.write(b"\x00" * info["smem_len"])


def _device_name(fd):
    import fcntl

    buf = bytearray(256)
    fcntl.ioctl(fd, EVIOCGNAME, buf)
    return buf.split(b"\x00", 1)[0].decode("utf-8", "replace")


def _has_key(fd, code):
    import fcntl

    buf = bytearray(96)
    fcntl.ioctl(fd, EVIOCGBIT_KEY, buf)
    return bool(buf[code // 8] & (1 << (code % 8)))


def _keyboard_score(fd, path):
    try:
        name = _device_name(fd).lower()
    except OSError:
        name = ""
    if not (_has_key(fd, KEY_ESC) and _has_key(fd, KEY_ENTER)):
        return -1, name
    score = 1
    if "cardputer" in name or "tca8418" in name or path.endswith("cardputer-zero-internal"):
        score += 100
    if _has_key(fd, KEY_F) and _has_key(fd, KEY_X):
        score += 5
    return score, name


def open_keyboard():
    forced = os.environ.get("SOL_ASCENT_INPUT")
    if forced:
        paths = [forced]
    else:
        paths = []
        preferred = "/dev/input/cardputer-zero-internal"
        if os.path.exists(preferred):
            paths.append(preferred)
        try:
            names = sorted(os.listdir("/dev/input"))
        except OSError:
            names = []
        for name in names:
            if name.startswith("event"):
                paths.append(os.path.join("/dev/input", name))
    best = None
    for path in paths:
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            continue
        try:
            score, _name = _keyboard_score(fd, path)
        except OSError:
            os.close(fd)
            continue
        if score < 0:
            os.close(fd)
            continue
        if best is None or score > best[0]:
            if best is not None:
                os.close(best[1])
            best = (score, fd, path)
        else:
            os.close(fd)
    if best is None:
        raise OSError("no keyboard with ESC and Enter")
    return {"fd": best[1], "path": best[2]}


def close_keyboard(kb):
    if kb:
        os.close(kb["fd"])


def apply_esc(state, held):
    if held >= ESC_HOLD_SEC:
        state["quit"] = True
        return True
    return on_key(state, KEY_ESC)


def read_key_events(fd, pending):
    try:
        data = os.read(fd, 24 * 32)
    except BlockingIOError:
        return []
    if not data:
        return []
    pending.extend(data)
    events = []
    while len(pending) >= 24:
        sec, usec, ev_type, code, value = struct.unpack_from("<qqHHi", pending)
        del pending[:24]
        if ev_type == 1:
            events.append((code, value, sec + usec / 1_000_000))
    return events


def present(info, surf):
    blit_rgb(info["mm"], surf.buf, info)


def show_message(info, text):
    state = new_state()
    state["notice"] = text
    present(info, render(state))


def run_device(state):
    import select
    import signal
    import time

    def stop(_signum, _frame):
        state["quit"] = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    info = None
    kb = None
    try:
        info = open_framebuffer()
        try:
            kb = open_keyboard()
        except OSError as exc:
            show_message(info, "Keyboard: {}.\nAdd this user to the input group, then log in again.".format(exc))
            time.sleep(5)
            return 1
        present(info, render(state))
        pending = bytearray()
        esc_down = None
        shifts = set()
        while not state["quit"]:
            try:
                ready, _, _ = select.select([kb["fd"]], [], [], 0.25)
            except InterruptedError:
                continue
            changed = False
            if ready:
                for code, value, when in read_key_events(kb["fd"], pending):
                    if state["quit"]:
                        break
                    if code in SHIFT_KEYS:
                        if value == 0:
                            shifts.discard(code)
                        else:
                            shifts.add(code)
                        continue
                    if code == KEY_ESC:
                        if value == 1:
                            esc_down = when
                        elif value == 0 and esc_down is not None:
                            changed = apply_esc(state, when - esc_down) or changed
                            esc_down = None
                        elif value == 2 and esc_down is not None and when - esc_down >= ESC_HOLD_SEC:
                            state["quit"] = True
                        continue
                    if value in (1, 2):
                        changed = on_key(state, code, bool(shifts), value == 2) or changed
            if changed and not state["quit"]:
                present(info, render(state))
        return 0
    finally:
        if info is not None:
            try:
                blank_framebuffer(info)
            except OSError:
                pass
            close_framebuffer(info)
        close_keyboard(kb)


def dump_screenshots(directory):
    os.makedirs(directory, exist_ok=True)
    title = render(new_state())
    write_png(os.path.join(directory, "title.png"), title)
    return title


def png_size(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or data[12:16] != b"IHDR":
        raise AssertionError("not a png")
    return struct.unpack(">II", data[16:24])


def _assert_store():
    root = os.path.dirname(HERE)
    manifest = json.load(open(os.path.join(root, "app-builder.json"), encoding="utf-8"))
    assert manifest["package_name"] == "sol-ascent"
    assert manifest["version"] == "0.1.0-1"
    assert manifest["bin_name"] == "sol-ascent"
    store = manifest["store"]
    assert len(store["summary"].strip()) <= 80
    assert store["license"] == "MIT"
    assert store["categories"] == ["Games"]
    assert store["share_code"] == "SOLA"
    assert store["author"]["display_name"] == "Patrick Danton"
    assert store["author"]["github"] == "Pickcurious"
    assert store.get("source_repo") == "https://github.com/Pickcurious/sol-ascent"
    assert store["icon"] == "assets/sol-ascent.png"
    assert store["screenshots"] == ["screenshots/title.png"]
    perms = store["permissions"]
    assert set(perms) == {
        "camera", "microphone", "imu", "network",
        "additional_hardware", "background_service", "external_display",
    }
    assert all(value is False for value in perms.values())


def self_test():
    import ast
    import tempfile

    _assert_store()
    assert (COLS, ROWS) == (53, 21)
    assert MARGIN_X == 1 and MARGIN_Y == 1
    for line in LOGO:
        assert len(line) <= COLS
    assert any("#" in line for line in LOGO)
    needed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ")
    needed.update("!@#$%^&*()_+-=[]{}|;:'\",.<>/?`~\\")
    missing = [ch for ch in needed if ch not in font.GLYPHS]
    assert not missing, missing
    for spec in font._SPEC.values():
        rows = spec.split("/")
        assert len(rows) == 7
        assert all(len(row) == 5 for row in rows)

    title = render(new_state())
    assert (title.w, title.h) == (SCREEN_W, SCREEN_H)
    assert len(title.buf) == SCREEN_W * SCREEN_H * 3
    assert any(title.buf[i] != 0 for i in range(0, len(title.buf), 3))
    assert png_size(title.png()) == (SCREEN_W, SCREEN_H)

    state = new_state()
    assert apply_esc(state, 0.1) is False
    assert state["quit"] is False
    assert apply_esc(state, 0.7) is True
    assert state["quit"] is True

    assert key_char(KEY_F, False) == "f"
    assert key_char(KEY_F, True) == "F"
    assert key_char(KEY_X, False) == "x"
    assert key_char(KEY_Z, False) == "z"
    assert key_char(KEY_C, False) == "c"
    assert key_char(26, False) == "!"
    assert key_char(KEY_UP, False) is None

    info = {
        "xres": 320,
        "yres": 170,
        "xoffset": 0,
        "yoffset": 0,
        "bpp": 16,
        "channels": ((11, 5), (5, 6), (0, 5)),
        "line_length": 320 * 2,
        "smem_len": 320 * 170 * 2,
    }
    red = Surface(SCREEN_W, SCREEN_H)
    red.fill(0, 0, SCREEN_W, SCREEN_H, (255, 0, 0))
    target = MemoryTarget(info["smem_len"])
    blit_rgb(target, red.buf, info)
    assert target.buf[0:2] == b"\x00\xf8"
    assert pack_pixel(1, 2, 3, ((16, 8), (8, 8), (0, 8)), 32) == b"\x03\x02\x01\x00"

    icon = draw_icon()
    assert png_size(icon.png()) == (256, 256)

    with tempfile.TemporaryDirectory() as tmp:
        shot = dump_screenshots(tmp)
        data = open(os.path.join(tmp, "title.png"), "rb").read()
        assert png_size(data) == (SCREEN_W, SCREEN_H)
        assert shot.buf == title.buf

    with open(__file__, encoding="utf-8") as fh:
        source = fh.read()
    modules = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules.extend(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module.split(".")[0])
    allowed = {
        "json", "os", "struct", "sys", "zlib", "font", "fcntl", "mmap",
        "select", "signal", "time", "ast", "tempfile",
    }
    extra = set(modules) - allowed
    assert not extra, extra

    print("self-test ok")
    return 0


def main(argv):
    if "--self-test" in argv:
        return self_test()
    if "--write-icon" in argv:
        path = argv[argv.index("--write-icon") + 1]
        write_png(path, draw_icon())
        return 0
    if "--dump-screenshots" in argv:
        directory = argv[argv.index("--dump-screenshots") + 1]
        dump_screenshots(directory)
        return 0
    if not sys.platform.startswith("linux"):
        print("sol-ascent draws to the Linux framebuffer.", file=sys.stderr)
        return 1
    try:
        return run_device(new_state())
    except OSError as exc:
        print("sol-ascent: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
