#!/usr/bin/env python3
"""Sol Ascent, a BBS-door RPG for the M5Stack CardputerZero.

One hero, a waystation, and the inner planets. The keypad is evdev.
Short ESC goes back. Holding ESC on the title quits.
"""

import datetime
import json
import os
import random
import struct
import sys
import zlib

import font
import mazes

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
GREEN = (80, 210, 90)
YELLOW = (230, 200, 70)
MAGENTA = (220, 100, 210)
BAR = (0, 28, 64)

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
KEY_S = 31
KEY_M = 50
KEY_DELETE = 111
# CardputerZero linux,keymap2 (Fn layer): Fn+F/X/Z/C are these codes.
# The Fn key itself is KEY_DVD (0x185). Sym is KEY_CD (0x17f).
KEY_SYM = 0x17F
KEY_FN = 0x185

SHIFT_KEYS = {KEY_LEFTSHIFT, KEY_RIGHTSHIFT}
DELETE_KEYS = {KEY_BACKSPACE, KEY_DELETE}
# On menus, F/X/Z/C move the cursor along with the arrow codes.
# On the name screen those four keys are letters.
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


def draw_line(surf, x0, y0, x1, y1, color):
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy
    while True:
        surf.set_px(x0, y0, color)
        if x0 == x1 and y0 == y1:
            break
        twice = 2 * err
        if twice > -dy:
            err -= dy
            x0 += sx
        if twice < dx:
            err += dx
            y0 += sy


def draw_circle(surf, cx, cy, radius, color):
    x = radius
    y = 0
    decision = 1 - radius
    while x >= y:
        for px, py in (
            (cx + x, cy + y), (cx + y, cy + x), (cx - y, cy + x), (cx - x, cy + y),
            (cx - x, cy - y), (cx - y, cy - x), (cx + y, cy - x), (cx + x, cy - y),
        ):
            surf.set_px(px, py, color)
        y += 1
        if decision < 0:
            decision += 2 * y + 1
        else:
            x -= 1
            decision += 2 * (y - x) + 1


def fill_circle(surf, cx, cy, radius, color):
    r2 = radius * radius
    for py in range(cy - radius, cy + radius + 1):
        for px in range(cx - radius, cx + radius + 1):
            if (px - cx) * (px - cx) + (py - cy) * (py - cy) <= r2:
                surf.set_px(px, py, color)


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


DAILY_FIGHTS = 20
HEAL_COST = 10
NAME_MAX = 12
TONIC_HEAL = 8
STEP_ENCOUNTER = 40
SAVE_VERSION = 10
XP_STEP = 20
DOUBLOON_GOLD = 15
PORTAL_GOAL = 8
STONE_GOAL = 9

DOOR_MSG = "The seal holds. Find this floor's stairs first."
DAY_MSG = "The day is spent. Come back tomorrow."
RELIC_LINE = "The portals were built and placed, not found."
EGG_LINE = "THE RED DRAGON ATE MY LUNCH"
VENUS_OPEN = "The Venus gate stands open."
MARS_OPEN = "The Mars gate stands open."
JUPITER_OPEN = "The Jupiter gate stands open."
SATURN_OPEN = "The Saturn gate stands open."
URANUS_OPEN = "The Uranus gate stands open."
NEPTUNE_OPEN = "The Neptune gate stands open."
PLUTO_OPEN = "The Pluto gate stands open."
VIGIL_OPEN = "The 8th key turns inward. Vigil is open."
SYSOP_LINE = "Sysop files reports. Daily turns are the watch."
DECODED_LINE = "Nine stones: someone stands behind the watchers."
EXILE_LINE = "Relics are lenses. They let the watchers reach Earth."
NAME_LINE = "Carved with your name before you were born."
ARCHIVIST_LINE = "The city has logged every climber and every turn."
LATCH_LINE = "The relics seat into the Star Latch."
LATCH_NINE = "All 9 Star Latch pieces lock in."
STONE_HOOK = "The nine stones agree: the watchers answer to someone else."
TILT_LINE = "The way out doesn't go past Pluto. It turns inward, to the galactic center."
CHOIR_LINE = "The watchers have spoken to us all along, through myth and old legends."
ICE_COST = 80
RING_SEAL_LINE = "The engines only fire in a set order, and the rings are the lock."
CARGO_LINE = "ORE PRICES CRASHED. AGAIN."
SATURN_COST = 60
STORM_LINE = "The giant planets are engines that charge the final jump."
GOD_COST = 40
WARDEN_LINE = "THE CINDER WARDEN bars the top of the stair."
COUNTESS_LINE = "THE VEILED COUNTESS waits where the clouds tear."
VEIL_LINE = "They were hidden on purpose, so only the stubborn would climb."
RING_LINE = "An empty ring, waiting for its other half."
COLOSSUS_LINE = "THE DUST COLOSSUS fills the rust hall."
DRAKE_CLASS = {
    "wedge": "Wedge once sailed with Drake.",
    "engineer": "The Engineer bought the star-map parts from Drake.",
    "vanguard": "The Vanguard order branded Drake a deserter.",
    "palmer": "Palmer had heard Drake's name in the hum.",
}
STONE_NO = {"mercury": 1, "venus": 2, "mars": 3, "jupiter": 4, "saturn": 5, "uranus": 6, "neptune": 7, "pluto": 8, "earth": 9}
SEARCH_STONES = ("earth", "jupiter", "saturn", "uranus", "neptune", "pluto")
STONE_PATH = ("mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune", "pluto", "earth")
ENDINGS = ("join", "watch", "dig")
EARTH_ITEMS = ("Anchor Stone", "Seed of Glass", "Old Earth Compass")
LENS_LINE = "Earth is one of the worlds being watched, not the prize."
PUZZLES = {
    "A": {
        "id": "anchor",
        "item": "Anchor Stone",
        "title": "ANCHOR STONE",
        "clue": "The middle weight must equal both outer rings.",
        "choices": ("Left ring heavy", "Middle equals both", "Right ring heavy"),
        "answer": 1,
    },
    "R": {
        "id": "glass",
        "item": "Seed of Glass",
        "title": "SEED OF GLASS",
        "clue": "The seed drinks only light that bends twice.",
        "choices": ("Straight beam", "Light bent twice", "The dark pane"),
        "answer": 1,
    },
    "C": {
        "id": "compass",
        "item": "Old Earth Compass",
        "title": "OLD EARTH COMPASS",
        "clue": "The painted sun is east. Old north faces away.",
        "choices": ("Face the sun", "Face away from the sun", "Face the stair"),
        "answer": 1,
    },
}
EARTH_EFFECT = {
    "Anchor Stone": {
        "vanguard": "You do not fall, and your guard holds.",
        "engineer": "The scrap turret keeps firing.",
        "palmer": "Chorus lasts twice as long.",
        "wedge": "The Corsair hook always steals.",
    },
    "Seed of Glass": {
        "vanguard": "Plates drink one killing blow.",
        "engineer": "A repair drone knits you once.",
        "palmer": "Hidden marks show on the map.",
        "wedge": "Caltrops and smoke. Escape holds.",
    },
    "Old Earth Compass": {
        "vanguard": "It points at a boss's weak guard.",
        "engineer": "Stairs, doors, and hatches show.",
        "palmer": "A watcher mark, and stronger spells.",
        "wedge": "Dead ends show. Ambushes thin.",
    },
}

CLASSES = (
    {
        "id": "vanguard",
        "name": "Vanguard",
        "role": "tank",
        "story": (
            "Juggernaut of the outer dock. Armor grew",
            "into the bone. They do not step aside.",
        ),
        "hp": 32, "atk": 6, "def": 7, "gold": 12, "tonics": 1, "run": 30,
    },
    {
        "id": "engineer",
        "name": "Engineer",
        "role": "inventor",
        "story": (
            "Inventor of the waystation yards. Every",
            "lock is a talk, and they brought tools.",
        ),
        "hp": 22, "atk": 7, "def": 4, "gold": 30, "tonics": 2, "run": 45,
    },
    {
        "id": "palmer",
        "name": "Palmer the Star-Seer",
        "role": "mage",
        "story": (
            "Mage of the pale sun. They read Mercury",
            "in a bowl of ash and answer in fire.",
        ),
        "hp": 16, "atk": 11, "def": 2, "gold": 18, "tonics": 1, "run": 40,
    },
    {
        "id": "wedge",
        "name": "Wedge",
        "role": "thief",
        "story": (
            "Thief and pirate. She cuts purses and",
            "cables with one knife. Locks know her.",
        ),
        "hp": 18, "atk": 9, "def": 3, "gold": 45, "tonics": 1, "run": 70,
    },
)

SCARAB_ART = (
    "       \\  /",
    "     .------.",
    "    /  .  .  \\",
    "   |    __    |",
    "    \\  /  \\  /",
    "     '------'",
    "       ||||",
)
TOTEM_ART = (
    "       \\ | /",
    "      .-'-'-.",
    "     /  o o  \\",
    "    |    ^    |",
    "     \\  '-'  /",
    "      '-----'",
    "        |||",
)
HOUND_ART = (
    "      /\\__/\\",
    "     (  ..  )",
    "     /  ..  \\",
    "    (   __   )",
    "     \\_/  \\_/",
)
KNIGHT_ART = (
    "      .[  ].",
    "     /| .. |\\",
    "    | | __ | |",
    "     \\|    |/",
    "      '----'",
)
MITE_ART = (
    "      .--.",
    "     ( .. )",
    "      \\__/",
    "     _/  \\_",
)
LAMPREY_ART = (
    "      .--.",
    "     ( oo )",
    "    /  ||  \\",
    "     \\ || /",
    "      '--'",
)
SULFUR_ART = (
    "      [##]",
    "     /|..|\\",
    "     | || |",
    "     | || |",
    "      '--'",
)
VEILWISP_ART = (
    "       .~.",
    "      ( . )",
    "     (  .  )",
    "      '---'",
)
JACKAL_ART = (
    "     /\\__/\\",
    "    (  ..  )",
    "     \\_||_/",
    "      /  \\",
)
DEVIL_ART = (
    "      .~~.",
    "    ~( .. )~",
    "     \\ || /",
    "      '--'",
)
SWARM_ART = (
    "     n  n  n",
    "    (.)(.)(.)",
    "     /\\/\\/\\",
)
DRONE_ART = (
    "      [==]",
    "     /|..|\\",
    "      [==]",
    "       ||",
)
COLOSSUS_ART = (
    "       .-------.",
    "      /  _____  \\",
    "     |  |     |  |",
    "     |  |     |  |",
    "    /|  |_____|  |\\",
    "   | |    | |    | |",
    "    \\|    | |    |/",
    "       _|_|_|_|_",
)
HATCH_ART = (
    "     \\ | /",
    "      (V)",
    "     / | \\",
)
SQUALL_ART = (
    "      .~~.",
    "     ( .. )",
    "      '--'",
)
JWISP_ART = (
    "     .-.",
    "    ( o )",
    "     '-'",
)
HOUND_ART = (
    "    /\\  /\\",
    "   (  ..  )",
    "    \\_==_/",
)
GOLEM_ART = (
    "     [##]",
    "    /|..|\\",
    "     |##|",
)
CYCLONE_ART = (
    "     .--.",
    "    /|..|\\",
    "     |  |",
    "     '--'",
)
SENTINEL_ART = (
    "     .o.",
    "    /| |\\",
    "     |_|",
)
KING_ART = (
    "      .-------.",
    "     /  .---.  \\",
    "    |  |  o  |  |",
    "    |  |     |  |",
    "   /|   '---'   |\\",
    "  | |    | |    | |",
    "   \\|    | |    |/",
    "      __|_|_|__",
)
SHARD_ART = (
    "      /\\",
    "     /  \\",
    "     \\  /",
    "      \\/",
)
DRIFTER_ART = (
    "     .--.",
    "    ( .. )",
    "     '--'",
)
STALKER_ART = (
    "     /\\_/\\",
    "    ( . . )",
    "     >   <",
)
SHEAR_ART = (
    "     [==]",
    "    /|++|\\",
    "     |  |",
)
HEX_ART = (
    "     ____",
    "    / __ \\",
    "    \\____/",
)
TITAN_ART = (
    "     [##]",
    "    /|##|\\",
    "     |  |",
    "     |__|",
)
RINGWRIGHT_ART = (
    "     .---------.",
    "    /  .-----.  \\",
    "   |  |  .-.  |  |",
    "   |  |  | |  |  |",
    "    \\  '-----'  /",
    "     '--|   |--'",
    "        |   |",
    "       _|___|_",
)
TILT_ART = (
    "      .~.",
    "     ( . )",
    "      '-'",
)
RIME_ART = (
    "     /\\_/\\",
    "    ( .. )",
    "     >  <",
)
AXIS_ART = (
    "     [||]",
    "    /|..|\\",
    "     [||]",
)
MIRROR_ART = (
    "     /\\  /\\",
    "    (  oo  )",
    "     \\_==_/",
)
CYAN_ART = (
    "     .--.",
    "    /|++|\\",
    "     |__|",
)
UNDER_ART = (
    "     .~~.",
    "    ( .. )",
    "    ~----~",
)
EEL_ART = (
    "    ~~~~",
    "   ( oo )~",
    "    ~~~~",
)
BELL_ART = (
    "     .--.",
    "    /    \\",
    "    \\____/",
    "      ||",
)
CANTICLE_ART = (
    "     .o.",
    "    /| |\\",
    "     | |",
)
TRIDENT_ART = (
    "     |||",
    "    /|#|\\",
    "     | |",
)
ORACLE_ART = (
    "      .-------.",
    "     /  .---.  \\",
    "    |  |  ~  |  |",
    "    |   '---'   |",
    "     \\    |    /",
    "      '---|---'",
    "          |",
    "        __|__",
)
WRAITH_ART = (
    "     .~~.",
    "    ( .. )",
    "     )  (",
)
EDGE_ART = (
    "     .--.",
    "    /|++|\\",
    "     |__|",
)
NULL_ART = (
    "     /\\  /\\",
    "    (  --  )",
    "     \\_==_/",
)
FOLD_ART = (
    "     /\\/\\",
    "    | ++ |",
    "     \\/\\/",
)
SHELF_ART = (
    "     [==]",
    "     |##|",
    "     [==]",
)
SERAPH_ART = (
    "     \\||/",
    "     (oo)",
    "      /\\",
)
EXILE_ART = (
    "      .-----.",
    "     /  .-.  \\",
    "    |  | o |  |",
    "    |   '-'   |",
    "     \\   |   /",
    "      '--|--'",
    "        / \\",
    "       /   \\",
)
ARCHIVIST_ART = (
    "     .---------.",
    "    /  .-----.  \\",
    "   |  |  # #  |  |",
    "   |  |  ---  |  |",
    "    \\  '-----'  /",
    "     '--|   |--'",
    "      [=|=|=|=]",
    "      [=|=|=|=]",
)
CHOIRMASTER_ART = (
    "      .---------.",
    "     /  .-----.  \\",
    "    |  |  o o  |  |",
    "    |  |   ^   |  |",
    "     \\  '-----'  /",
    "      '--|   |--'",
    "         |   |",
    "        _|___|_",
)
COUNTESS_ART = (
    "        .-----.",
    "       / .   . \\",
    "      |   ___   |",
    "      |  |   |  |",
    "     /|  |   |  |\\",
    "    | |  |   |  | |",
    "     \\|  |___|  |/",
    "        | | | |",
)
WARDEN_ART = (
    "         \\ | /",
    "        .-***-.",
    "       / o   o \\",
    "      |    ^    |",
    "      |   ===   |",
    "     /|  |   |  |\\",
    "     \\|__|___|__|/",
    "        | | | |",
)
GLYPH_ART = (
    "    +-------+",
    "    |   .   |",
    "    |  / \\  |",
    "    | .   . |",
    "    +-------+",
)

ENEMIES = (
    {
        "id": "rat",
        "name": "Quicksilver Rat",
        "hp": 8, "atk": 4, "def": 1, "xp": 6, "gold": 4,
        "art": (
            "       /\\_/\\",
            "      ( o.o )",
            "       > ^ <",
        ),
    },
    {
        "id": "wisp",
        "name": "Cinder Wisp",
        "hp": 6, "atk": 6, "def": 0, "xp": 7, "gold": 5,
        "art": (
            "        . .",
            "      .(   ).",
            "       (   )",
            "        '-' ",
        ),
    },
    {
        "id": "scarab",
        "name": "Brass Scarab",
        "hp": 12, "atk": 5, "def": 3, "xp": 10, "gold": 8,
        "art": SCARAB_ART,
    },
    {
        "id": "hound",
        "name": "Ash Hound",
        "hp": 16, "atk": 8, "def": 2, "xp": 14, "gold": 12,
        "art": HOUND_ART,
    },
    {
        "id": "knight",
        "name": "Slag Knight",
        "hp": 20, "atk": 7, "def": 5, "xp": 16, "gold": 14,
        "art": KNIGHT_ART,
    },
    {
        "id": "mite",
        "name": "Acid Mite",
        "hp": 18, "atk": 8, "def": 2, "xp": 16, "gold": 12,
        "art": MITE_ART,
    },
    {
        "id": "lamprey",
        "name": "Cloud Lamprey",
        "hp": 22, "atk": 9, "def": 3, "xp": 18, "gold": 14,
        "art": LAMPREY_ART,
    },
    {
        "id": "sulfur",
        "name": "Sulfur Knight",
        "hp": 26, "atk": 10, "def": 5, "xp": 22, "gold": 16,
        "art": SULFUR_ART,
    },
    {
        "id": "veilwisp",
        "name": "Veil Wisp",
        "hp": 24, "atk": 12, "def": 3, "xp": 24, "gold": 18,
        "art": VEILWISP_ART,
    },
    {
        "id": "jackal",
        "name": "Rust Jackal",
        "hp": 28, "atk": 12, "def": 4, "xp": 26, "gold": 18,
        "art": JACKAL_ART,
    },
    {
        "id": "devil",
        "name": "Dust Devil",
        "hp": 30, "atk": 13, "def": 3, "xp": 28, "gold": 20,
        "art": DEVIL_ART,
    },
    {
        "id": "swarm",
        "name": "Iron Mite Swarm",
        "hp": 34, "atk": 11, "def": 6, "xp": 30, "gold": 22,
        "art": SWARM_ART,
    },
    {
        "id": "drone",
        "name": "Watcher Drone",
        "hp": 32, "atk": 14, "def": 5, "xp": 32, "gold": 24,
        "art": DRONE_ART,
    },
    {"id": "squall", "name": "Squall Mote", "hp": 36, "atk": 14, "def": 5, "xp": 34, "gold": 22, "art": SQUALL_ART},
    {"id": "banded", "name": "Banded Wisp", "hp": 38, "atk": 15, "def": 4, "xp": 36, "gold": 24, "art": JWISP_ART},
    {"id": "hound", "name": "Thunder Hound", "hp": 40, "atk": 16, "def": 6, "xp": 38, "gold": 26, "art": HOUND_ART},
    {"id": "golem", "name": "Pressure Golem", "hp": 44, "atk": 15, "def": 8, "xp": 40, "gold": 28, "art": GOLEM_ART},
    {"id": "cyclone", "name": "Cyclone Knight", "hp": 42, "atk": 17, "def": 7, "xp": 42, "gold": 30, "art": CYCLONE_ART},
    {"id": "sentinel", "name": "Eye Sentinel", "hp": 46, "atk": 18, "def": 8, "xp": 44, "gold": 32, "art": SENTINEL_ART},
    {"id": "shard", "name": "Ring Shard", "hp": 48, "atk": 18, "def": 7, "xp": 46, "gold": 30, "art": SHARD_ART},
    {"id": "drifter", "name": "Ice Drifter", "hp": 50, "atk": 19, "def": 6, "xp": 48, "gold": 32, "art": DRIFTER_ART},
    {"id": "stalker", "name": "Cassini Stalker", "hp": 52, "atk": 20, "def": 8, "xp": 50, "gold": 34, "art": STALKER_ART},
    {"id": "shear", "name": "Shear Automaton", "hp": 54, "atk": 19, "def": 9, "xp": 52, "gold": 36, "art": SHEAR_ART},
    {"id": "hex", "name": "Hex Warden", "hp": 56, "atk": 21, "def": 8, "xp": 54, "gold": 38, "art": HEX_ART},
    {"id": "titan", "name": "Titan Golem", "hp": 58, "atk": 20, "def": 10, "xp": 56, "gold": 40, "art": TITAN_ART},
    {"id": "tilt", "name": "Tilt Wisp", "hp": 60, "atk": 21, "def": 8, "xp": 58, "gold": 36, "art": TILT_ART},
    {"id": "rime", "name": "Rime Stalker", "hp": 62, "atk": 22, "def": 9, "xp": 60, "gold": 38, "art": RIME_ART},
    {"id": "axis", "name": "Axis Drone", "hp": 64, "atk": 22, "def": 10, "xp": 62, "gold": 40, "art": AXIS_ART},
    {"id": "mirror", "name": "Mirror Hound", "hp": 66, "atk": 23, "def": 9, "xp": 64, "gold": 42, "art": MIRROR_ART},
    {"id": "cyan", "name": "Cyan Warden", "hp": 68, "atk": 23, "def": 11, "xp": 66, "gold": 44, "art": CYAN_ART},
    {"id": "undertow", "name": "Undertow Shade", "hp": 70, "atk": 24, "def": 10, "xp": 68, "gold": 42, "art": UNDER_ART},
    {"id": "eel", "name": "Methane Eel", "hp": 72, "atk": 24, "def": 9, "xp": 70, "gold": 44, "art": EEL_ART},
    {"id": "bell", "name": "Abyssal Bell", "hp": 74, "atk": 25, "def": 11, "xp": 72, "gold": 46, "art": BELL_ART},
    {"id": "canticle", "name": "Choir Canticle", "hp": 76, "atk": 25, "def": 10, "xp": 74, "gold": 48, "art": CANTICLE_ART},
    {"id": "trident", "name": "Trident Golem", "hp": 78, "atk": 26, "def": 12, "xp": 76, "gold": 50, "art": TRIDENT_ART},
    {"id": "wraith", "name": "Frost Wraith", "hp": 80, "atk": 26, "def": 11, "xp": 78, "gold": 46, "art": WRAITH_ART},
    {"id": "edge", "name": "Edge Sentinel", "hp": 82, "atk": 27, "def": 12, "xp": 80, "gold": 48, "art": EDGE_ART},
    {"id": "nullhound", "name": "Null Hound", "hp": 84, "atk": 28, "def": 11, "xp": 82, "gold": 50, "art": NULL_ART},
    {"id": "fold", "name": "Fold Watcher", "hp": 86, "atk": 28, "def": 12, "xp": 84, "gold": 52, "art": FOLD_ART},
    {"id": "shelf", "name": "Shelf Construct", "hp": 88, "atk": 29, "def": 13, "xp": 86, "gold": 54, "art": SHELF_ART},
    {"id": "seraph", "name": "Index Seraph", "hp": 90, "atk": 30, "def": 12, "xp": 88, "gold": 56, "art": SERAPH_ART},
)

TITLE_MENU = ("New game", "Continue", "Quit")
INT_FIELDS = (
    "level", "xp", "hp", "max_hp", "atk", "def", "gold", "tonics", "run", "fights_used",
)


def enemy_by_id(enemy_id):
    for spec in ENEMIES:
        if spec["id"] == enemy_id:
            return spec
    raise KeyError(enemy_id)


def class_by_id(class_id):
    for spec in CLASSES:
        if spec["id"] == class_id:
            return spec
    return None


def strike_damage(atk, defense, roll):
    return max(1, atk + roll - defense)


def incoming_damage(atk, defense, roll, defending):
    raw = atk + roll - defense
    if defending:
        raw = raw // 2
    return max(0, raw)


def grant_xp(hero, amount):
    hero["xp"] += amount
    leveled = False
    while hero["xp"] >= hero["level"] * XP_STEP:
        hero["xp"] -= hero["level"] * XP_STEP
        hero["level"] += 1
        hero["max_hp"] += 3
        hero["hp"] += 3
        hero["atk"] += 1
        hero["def"] += 1
        leveled = True
    return leveled


def make_hero(name, class_id, today):
    spec = class_by_id(class_id)
    return {
        "version": SAVE_VERSION,
        "name": name,
        "class_id": class_id,
        "level": 1,
        "xp": 0,
        "hp": spec["hp"],
        "max_hp": spec["hp"],
        "atk": spec["atk"],
        "def": spec["def"],
        "gold": spec["gold"],
        "tonics": spec["tonics"],
        "run": spec["run"],
        "fights_used": 0,
        "fight_date": today,
        "place": "mercury-1",
        "mazes": {"mercury-1": mazes.fresh("mercury-1")},
        "totems": [],
        "doubloons": 0,
        "got_doubloon": False,
        "doubloon_floors": [],
        "glyph_stones": [],
        "portal_keys": [],
        "relics": [],
        "bosses": [],
        "floor1_stairs": False,
        "stairs_found": [],
        "red_dragon": False,
        "star_ring_socket": "",
        "earth_clue": False,
        "items": [],
        "drake": "",
        "earth_unlocked": False,
        "earth_puzzles": [],
        "earth_item": "",
        "home_lens": False,
        "item_ready": True,
        "god_weapon": False,
        "god_strike": False,
        "god_level": 0,
        "saturn_weapon": False,
        "saturn_strike": False,
        "saturn_level": 0,
        "cargo_pod": False,
        "ice_weapon": False,
        "ice_strike": False,
        "ice_level": 0,
        "sysop_revealed": False,
        "latch_seated": False,
        "ending": "",
    }


def refresh_day(hero, today):
    if hero.get("fight_date") != today:
        hero["fight_date"] = today
        hero["fights_used"] = 0


def fights_left(hero, today):
    if hero.get("fight_date") != today:
        return DAILY_FIGHTS
    return max(0, DAILY_FIGHTS - int(hero.get("fights_used", 0)))


def spend_fight(hero, today):
    refresh_day(hero, today)
    if hero["fights_used"] >= DAILY_FIGHTS:
        return False
    hero["fights_used"] += 1
    return True


def state_today(state):
    pinned = state.get("today")
    if pinned:
        return pinned
    return datetime.date.today().isoformat()


def save_file_path():
    override = os.environ.get("SOL_ASCENT_SAVE")
    if override:
        if os.path.isdir(override):
            return os.path.join(override, "save.json")
        return override
    return os.path.join(os.path.expanduser("~"), ".config", "sol-ascent", "save.json")


def _int_field(value):
    return not isinstance(value, bool) and isinstance(value, int)


def _list_of_strings(value):
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def migrate_hero(data):
    if not isinstance(data, dict):
        return data
    version = data.get("version", 0)
    if not isinstance(version, int) or isinstance(version, bool) or version >= SAVE_VERSION:
        return data
    data = dict(data)
    maze = data.get("maze")
    if not isinstance(maze, dict):
        maze = mazes.fresh("mercury-1")
    totems = list(data.get("totems") or [])
    if data.get("totem") is True and "mercury-1" not in totems:
        totems.append("mercury-1")
    data["version"] = SAVE_VERSION
    data["mazes"] = data.get("mazes") if isinstance(data.get("mazes"), dict) else {}
    data["mazes"].setdefault("mercury-1", maze)
    data["place"] = data.get("place") if data.get("place") in mazes.FLOORS else maze.get("id", "mercury-1")
    data["totems"] = totems
    data["doubloons"] = data.get("doubloons") if _int_field(data.get("doubloons")) else 0
    data["got_doubloon"] = bool(data.get("got_doubloon"))
    stones = list(data.get("glyph_stones") or [])
    if data.get("glyph_stone") is True and "mercury" not in stones:
        stones.append("mercury")
    data["glyph_stones"] = stones
    pockets = list(data.get("doubloon_floors") or [])
    if data.get("got_doubloon") and "mercury-2" not in pockets:
        pockets.append("mercury-2")
    data["doubloon_floors"] = pockets
    data["portal_keys"] = list(data.get("portal_keys") or [])
    data["relics"] = list(data.get("relics") or [])
    data["bosses"] = list(data.get("bosses") or [])
    data["floor1_stairs"] = bool(data.get("floor1_stairs"))
    climbed = list(data.get("stairs_found") or [])
    if data["floor1_stairs"] and "mercury-1" not in climbed:
        climbed.append("mercury-1")
    data["stairs_found"] = climbed
    data["red_dragon"] = bool(data.get("red_dragon"))
    socket = data.get("star_ring_socket")
    data["star_ring_socket"] = socket if socket in ("", "empty", "open", "fitted") else ""
    data["earth_unlocked"] = bool(data.get("earth_unlocked"))
    data["earth_puzzles"] = list(data.get("earth_puzzles") or [])
    held = data.get("earth_item")
    data["earth_item"] = held if held in EARTH_ITEMS else ""
    data["home_lens"] = bool(data.get("home_lens"))
    data["item_ready"] = bool(data.get("item_ready", True))
    data["god_weapon"] = bool(data.get("god_weapon"))
    data["god_strike"] = bool(data.get("god_strike"))
    data["god_level"] = data.get("god_level") if _int_field(data.get("god_level")) else 0
    data["saturn_weapon"] = bool(data.get("saturn_weapon"))
    data["saturn_strike"] = bool(data.get("saturn_strike"))
    data["saturn_level"] = data.get("saturn_level") if _int_field(data.get("saturn_level")) else 0
    data["cargo_pod"] = bool(data.get("cargo_pod"))
    data["ice_weapon"] = bool(data.get("ice_weapon"))
    data["ice_strike"] = bool(data.get("ice_strike"))
    data["ice_level"] = data.get("ice_level") if _int_field(data.get("ice_level")) else 0
    data["sysop_revealed"] = bool(data.get("sysop_revealed"))
    data["latch_seated"] = bool(data.get("latch_seated"))
    ending = data.get("ending")
    data["ending"] = ending if ending in ENDINGS else ""
    data["earth_clue"] = bool(data.get("earth_clue"))
    data["items"] = list(data.get("items") or [])
    drake = data.get("drake")
    data["drake"] = drake if drake in ("", "with", "gone") else ""
    data.pop("totem", None)
    data.pop("maze", None)
    data.pop("glyph_stone", None)
    return data


def validate_maze(maze):
    if not isinstance(maze, dict) or maze.get("id") not in mazes.FLOORS:
        raise ValueError("save maze")
    x, y, facing = maze.get("x"), maze.get("y"), maze.get("facing")
    if not all(_int_field(value) for value in (x, y, facing)) or not 0 <= facing <= 3:
        raise ValueError("save maze pos")
    rows = mazes.rows_of(maze["id"])
    if not (0 <= y < len(rows) and 0 <= x < len(rows[0])):
        raise ValueError("save maze pos")
    if mazes.blocks(mazes.tile(maze["id"], x, y)):
        raise ValueError("save maze pos")
    visited = maze.get("visited")
    if not isinstance(visited, list) or any(not isinstance(item, str) for item in visited):
        raise ValueError("save visited")
    return maze


def validate_hero(data):
    if not isinstance(data, dict):
        raise ValueError("save is not an object")
    if data.get("version") != SAVE_VERSION:
        raise ValueError("save version")
    placed = data.get("mazes")
    if not isinstance(placed, dict) or not placed:
        raise ValueError("save maze")
    for maze in placed.values():
        validate_maze(maze)
    if data.get("place") not in placed:
        raise ValueError("save maze")
    for key in ("totems", "portal_keys", "relics", "bosses", "glyph_stones", "doubloon_floors", "stairs_found", "items", "earth_puzzles"):
        if not _list_of_strings(data.get(key)):
            raise ValueError("save " + key)
    if not _int_field(data.get("doubloons")):
        raise ValueError("save doubloons")
    for key in ("got_doubloon", "floor1_stairs", "red_dragon", "earth_clue", "earth_unlocked", "home_lens", "item_ready", "god_weapon", "god_strike", "saturn_weapon", "saturn_strike", "cargo_pod", "ice_weapon", "ice_strike", "sysop_revealed", "latch_seated"):
        if not isinstance(data.get(key), bool):
            raise ValueError("save " + key)
    if data.get("star_ring_socket") not in ("", "empty", "open", "fitted"):
        raise ValueError("save ring")
    if data.get("earth_item") not in ("",) + EARTH_ITEMS:
        raise ValueError("save earth item")
    if not _int_field(data.get("god_level")) or not _int_field(data.get("saturn_level")) or not _int_field(data.get("ice_level")):
        raise ValueError("save god level")
    if data.get("drake") not in ("", "with", "gone"):
        raise ValueError("save drake")
    if data.get("ending") not in ("",) + ENDINGS:
        raise ValueError("save ending")
    name = data.get("name")
    if not isinstance(name, str) or not name.isalpha() or not 1 <= len(name) <= NAME_MAX:
        raise ValueError("save name")
    if class_by_id(data.get("class_id")) is None:
        raise ValueError("save class")
    for field in INT_FIELDS:
        value = data.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("save " + field)
    if data["hp"] > data["max_hp"] or data["level"] < 1 or data["level"] > 99:
        raise ValueError("save range")
    if data["fights_used"] > DAILY_FIGHTS:
        raise ValueError("save fights")
    date = data.get("fight_date")
    if not isinstance(date, str) or len(date) != 10:
        raise ValueError("save date")
    return data


def save_hero(hero, path=None):
    path = path or save_file_path()
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    payload = json.dumps(hero, indent=2, sort_keys=True) + "\n"
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def load_hero(path=None):
    path = path or save_file_path()
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return validate_hero(migrate_hero(data)), None
    except FileNotFoundError:
        return None, "No save yet."
    except (OSError, ValueError, json.JSONDecodeError, KeyError, TypeError):
        return None, "Save is damaged. Start a new game."


def bank(state):
    hero = state.get("hero")
    if not hero:
        return True
    try:
        save_hero(hero)
    except OSError:
        state["notice"] = "Could not save."
        return False
    return True


def portrait_lines(enemy):
    return tuple(enemy.get("art") or ())


def spawn_enemy(spec):
    return {
        "name": spec["name"],
        "hp": spec["hp"],
        "max_hp": spec["hp"],
        "atk": spec["atk"],
        "def": spec["def"],
        "xp": spec["xp"],
        "gold": spec["gold"],
        "art": spec["art"],
    }


def spawn_warden():
    return {
        "name": "The Cinder Warden",
        "hp": 40,
        "max_hp": 40,
        "atk": 9,
        "def": 4,
        "xp": 50,
        "gold": 40,
        "art": WARDEN_ART,
        "boss": True,
        "reward": "cinder",
        "special": "cinder",
        "title": "CINDER WARDEN",
        "intro": WARDEN_LINE,
        "charging": False,
        "phase": 0,
    }


def spawn_countess():
    return {
        "name": "The Veiled Countess",
        "hp": 48,
        "max_hp": 48,
        "atk": 11,
        "def": 5,
        "xp": 70,
        "gold": 55,
        "art": COUNTESS_ART,
        "boss": True,
        "reward": "veil",
        "special": "veil",
        "title": "VEILED COUNTESS",
        "intro": COUNTESS_LINE,
        "charging": False,
        "phase": 0,
        "acid_left": 0,
        "def_cut": False,
    }


def spawn_oracle():
    return {
        "name": "The Sideways Oracle",
        "hp": 92,
        "max_hp": 92,
        "atk": 20,
        "def": 9,
        "xp": 160,
        "gold": 110,
        "art": ORACLE_ART,
        "boss": True,
        "reward": "tilt",
        "special": "tilt",
        "title": "SIDEWAYS ORACLE",
        "intro": "THE SIDEWAYS ORACLE turns the sky on its side.",
        "charging": False,
        "phase": 0,
    }


def grant_tilt(hero):
    if "uranus" not in hero["portal_keys"]:
        hero["portal_keys"].append("uranus")
    if "tilted-lens" not in hero["relics"]:
        hero["relics"].append("tilted-lens")
    if "sideways-oracle" not in hero["bosses"]:
        hero["bosses"].append("sideways-oracle")


def spawn_choirmaster():
    return {
        "name": "The Deep Choir-Master",
        "hp": 100,
        "max_hp": 100,
        "atk": 22,
        "def": 10,
        "xp": 180,
        "gold": 120,
        "art": CHOIRMASTER_ART,
        "boss": True,
        "reward": "choir",
        "special": "choir",
        "title": "DEEP CHOIR-MASTER",
        "intro": "THE DEEP CHOIR-MASTER begins the old song.",
        "charging": False,
        "phase": 0,
    }


def grant_choir(hero):
    if "neptune" not in hero["portal_keys"]:
        hero["portal_keys"].append("neptune")
    if "deep-choir" not in hero["relics"]:
        hero["relics"].append("deep-choir")
    if "deep-choir-master" not in hero["bosses"]:
        hero["bosses"].append("deep-choir-master")


def all_stones(hero):
    held = set(hero.get("glyph_stones") or [])
    return all(stone in held for stone in STONE_PATH)


def eight_keys(hero):
    keys = set(hero.get("portal_keys") or [])
    return all(key in keys for key in (
        "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune", "pluto",
    ))


def spawn_exile():
    return {
        "name": "The Exile",
        "hp": 108,
        "max_hp": 108,
        "atk": 23,
        "def": 11,
        "xp": 200,
        "gold": 130,
        "art": EXILE_ART,
        "boss": True,
        "reward": "exile",
        "special": "exile",
        "title": "THE EXILE",
        "intro": "THE EXILE wears a climber's outline.",
        "charging": False,
        "phase": 0,
    }


def grant_exile(hero):
    if "pluto" not in hero["portal_keys"]:
        hero["portal_keys"].append("pluto")
    if "exiles-name" not in hero["relics"]:
        hero["relics"].append("exiles-name")
    if "the-exile" not in hero["bosses"]:
        hero["bosses"].append("the-exile")
    hero["sysop_revealed"] = True
    if hero.get("drake") == "with":
        hero["drake"] = "gone"


def spawn_archivist():
    return {
        "name": "The Archivist",
        "hp": 120,
        "max_hp": 120,
        "atk": 25,
        "def": 12,
        "xp": 240,
        "gold": 150,
        "art": ARCHIVIST_ART,
        "boss": True,
        "reward": "archive",
        "special": "archive",
        "title": "THE ARCHIVIST",
        "intro": ARCHIVIST_LINE,
        "charging": False,
        "phase": 0,
    }


def grant_archivist(hero):
    if "the-archivist" not in hero["bosses"]:
        hero["bosses"].append("the-archivist")


def spawn_ringwright():
    return {
        "name": "The Ringwright",
        "hp": 84,
        "max_hp": 84,
        "atk": 18,
        "def": 8,
        "xp": 140,
        "gold": 100,
        "art": RINGWRIGHT_ART,
        "boss": True,
        "reward": "ring",
        "special": "ring",
        "title": "RINGWRIGHT",
        "intro": "THE RINGWRIGHT turns the rings toward you.",
        "charging": False,
        "phase": 0,
    }


def grant_ring(hero):
    if "saturn" not in hero["portal_keys"]:
        hero["portal_keys"].append("saturn")
    if "ring-seal" not in hero["relics"]:
        hero["relics"].append("ring-seal")
    if "ringwright" not in hero["bosses"]:
        hero["bosses"].append("ringwright")


def spawn_king():
    return {
        "name": "The Storm King",
        "hp": 72,
        "max_hp": 72,
        "atk": 16,
        "def": 7,
        "xp": 120,
        "gold": 90,
        "art": KING_ART,
        "boss": True,
        "reward": "storm",
        "special": "storm",
        "title": "STORM KING",
        "intro": "THE STORM KING fills the eye of the storm.",
        "charging": False,
        "phase": 0,
    }


def grant_storm(hero):
    if "jupiter" not in hero["portal_keys"]:
        hero["portal_keys"].append("jupiter")
    if "storm-core" not in hero["relics"]:
        hero["relics"].append("storm-core")
    if "storm-king" not in hero["bosses"]:
        hero["bosses"].append("storm-king")


def hero_power(hero):
    power = hero["atk"]
    if hero.get("god_weapon") and not hero.get("god_strike"):
        power += 3
    if hero.get("saturn_weapon") and not hero.get("saturn_strike"):
        power += 3
    if hero.get("ice_weapon") and not hero.get("ice_strike"):
        power += 3
    return power


def ice_weapon_ready(hero):
    if not hero.get("saturn_weapon") or hero.get("ice_weapon") or not hero.get("totems"):
        return False
    if "saturn" in hero.get("portal_keys", []):
        return True
    return hero.get("level", 1) >= hero.get("saturn_level", 0) + 5


def saturn_weapon_ready(hero):
    if not hero.get("god_weapon") or hero.get("saturn_weapon") or not hero.get("totems"):
        return False
    if "jupiter" in hero.get("portal_keys", []):
        return True
    return hero.get("level", 1) >= hero.get("god_level", 0) + 5


def spawn_colossus():
    return {
        "name": "The Dust Colossus",
        "hp": 58,
        "max_hp": 58,
        "atk": 13,
        "def": 6,
        "xp": 90,
        "gold": 70,
        "art": COLOSSUS_ART,
        "boss": True,
        "reward": "dust",
        "special": "sand",
        "title": "DUST COLOSSUS",
        "intro": COLOSSUS_LINE,
        "charging": False,
        "phase": 0,
    }


def grant_mars(hero):
    if "mars" not in hero["portal_keys"]:
        hero["portal_keys"].append("mars")
    if "red-reliquary" not in hero["relics"]:
        hero["relics"].append("red-reliquary")
    if "dust-colossus" not in hero["bosses"]:
        hero["bosses"].append("dust-colossus")
    hero["drake"] = "gone"


def drake_line(hero):
    return DRAKE_CLASS.get(hero.get("class_id"), "Drake's name was already in the book.")


def tragedy_lines():
    return (
        "THE GATE CLOSES",
        "The Colossus corners you both.",
        "Drake shoves you through the gate",
        "and stays behind.",
        "You hear it through the closing portal.",
        "You cannot go back.",
    )


def reliquary_lines(hero):
    return (
        "RED RELIQUARY",
        "Mars portal key is yours.",
        "Relic: Red Reliquary.",
        "A ledger of climbers the watchers ended.",
        "Drake's name is last, logged as scheduled,",
        "timed to this turn.",
        drake_line(hero),
        "Keys {} of {}.".format(len(hero.get("portal_keys", [])), PORTAL_GOAL),
    )


def grant_veil(hero):
    if "venus" not in hero["portal_keys"]:
        hero["portal_keys"].append("venus")
    if "veil-idol" not in hero["relics"]:
        hero["relics"].append("veil-idol")
    if "veiled-countess" not in hero["bosses"]:
        hero["bosses"].append("veiled-countess")
    hero["star_ring_socket"] = "empty"


def grant_cinder(hero):
    if "mercury" not in hero["portal_keys"]:
        hero["portal_keys"].append("mercury")
    if "cinder-glyph" not in hero["relics"]:
        hero["relics"].append("cinder-glyph")
    if "cinder-warden" not in hero["bosses"]:
        hero["bosses"].append("cinder-warden")


def show_banner(state, lines, nxt, planet="mercury"):
    state["screen"] = "banner"
    state["banner"] = list(lines)
    state["banner_next"] = nxt
    state["banner_planet"] = planet


def search_square(state):
    hero = state["hero"]
    maze = maze_of(hero)
    here = mazes.tile(maze["id"], maze["x"], maze["y"])
    if here == "T":
        if maze["id"] in hero["totems"]:
            state["notice"] = "The niche is empty. You have the totem."
            return "already"
        hero["totems"].append(maze["id"])
        hero["max_hp"] += 2
        hero["hp"] += 2
        state["screen"] = "totem"
        state["notice"] = ""
        return "totem"
    planet = mazes.FLOORS[maze["id"]]["planet"]
    if here == "O" and planet in SEARCH_STONES:
        if planet not in hero["glyph_stones"]:
            hero["glyph_stones"].append(planet)
            lines = [
                "OLD EARTH STONE",
                "A glyph nobody taught you.",
                "This one is {} of {}.".format(STONE_NO[planet], STONE_GOAL),
                "Stones held: {}.".format(len(hero["glyph_stones"])),
            ]
            if all_stones(hero):
                lines.append(DECODED_LINE)
            show_banner(state, tuple(lines), "maze", planet)
            return "stone"
        state["notice"] = "The niche is empty."
        return "seen"
    if here == "P":
        return claim_cargo(state)
    if here == "L":
        return claim_lens(state)
    found = claim_square(state, here)
    if found:
        return found
    state["notice"] = "You search. Pale dust."
    return "nothing"


def claim_cargo(state):
    hero = state["hero"]
    if hero.get("cargo_pod"):
        state["notice"] = "The pod is empty."
        return "seen"
    hero["cargo_pod"] = True
    show_banner(state, (
        "A BATTERED CARGO POD",
        CARGO_LINE,
    ), "maze", "saturn")
    return "cargo"


def claim_lens(state):
    hero = state["hero"]
    if hero.get("home_lens"):
        state["notice"] = "The lens is already yours."
        return "seen"
    hero["home_lens"] = True
    if "home-lens" not in hero["relics"]:
        hero["relics"].append("home-lens")
    show_banner(state, (
        "THE HOME LENS",
        "The ninth piece of the Star Latch.",
        LENS_LINE,
    ), "maze", "earth")
    return "lens"


def claim_square(state, here):
    hero = state["hero"]
    if here == "W" and not hero["red_dragon"]:
        hero["red_dragon"] = True
        show_banner(state, (
            "A CAVE DEAD END",
            "A warrior sits against the rock,",
            "a wooden sword across the knees.",
            "The sign reads:",
            EGG_LINE,
        ), "maze")
        return "egg"
    floor_id = maze_of(hero)["id"]
    if here == "G" and floor_id not in hero["doubloon_floors"]:
        hero["doubloon_floors"].append(floor_id)
        hero["got_doubloon"] = True
        hero["doubloons"] += 1
        show_banner(state, (
            "A GOLD DOUBLOON",
            "Tucked in a dead end.",
            "It sells for {} gold.".format(DOUBLOON_GOLD),
        ), "maze")
        return "doubloon"
    if here == "O" and mazes.FLOORS[floor_id]["planet"] not in SEARCH_STONES:
        stone = mazes.FLOORS[floor_id]["planet"]
        if stone not in hero["glyph_stones"]:
            hero["glyph_stones"].append(stone)
            number = STONE_NO.get(stone, len(hero["glyph_stones"]))
            lines = [
                "OLD EARTH STONE",
                "A glyph nobody taught you.",
                "This one is {} of {}.".format(number, STONE_GOAL),
                "Stones held: {}.".format(len(hero["glyph_stones"])),
            ]
            if all_stones(hero):
                lines.append(DECODED_LINE)
            show_banner(state, tuple(lines), "maze")
            return "stone"
    if here == "H" and not hero.get("earth_clue"):
        hero["earth_clue"] = True
        if "Half Star-Ring" not in hero["items"]:
            hero["items"].append("Half Star-Ring")
        show_banner(state, (
            "A BURIED HATCH",
            "Half a star-ring, etched (Venus sign).",
            "It fits an empty ring back on Venus.",
        ), "maze", "mars")
        return "hatch"
    if here == "P":
        return claim_cargo(state)
    if here == "L":
        return claim_lens(state)
    if here == "W":
        state["notice"] = "The warrior has not moved."
        return "seen"
    if here == "O" and mazes.FLOORS[maze_of(hero)["id"]]["planet"] in SEARCH_STONES:
        return None
    if here in ("G", "O", "H"):
        state["notice"] = "The niche is empty."
        return "seen"
    return None


def heal_hero(hero):
    if hero["hp"] >= hero["max_hp"]:
        return "You are already whole."
    if hero["gold"] < HEAL_COST:
        return "The medic wants 10 gold."
    hero["gold"] -= HEAL_COST
    hero["hp"] = hero["max_hp"]
    return "The medic knits you back together."


def earth_effect(hero):
    item = hero.get("earth_item") or ""
    return EARTH_EFFECT.get(item, {}).get(hero.get("class_id"), "")


def hero_guard(hero):
    guard = hero["def"]
    if hero.get("earth_item") == "Anchor Stone" and hero.get("class_id") == "vanguard":
        guard += 2
    return guard


def rest_glass(hero):
    if hero.get("earth_item") == "Seed of Glass":
        hero["item_ready"] = True


def strike_bonus(hero, enemy):
    bonus = 0
    if hero.get("earth_item") == "Old Earth Compass" and hero.get("class_id") == "vanguard" and enemy.get("boss"):
        bonus += 3
    if hero.get("earth_item") == "Old Earth Compass" and hero.get("class_id") == "palmer":
        bonus += 2
    return bonus


def apply_combat(hero, enemy, action, rng):
    logs = []
    defending = False
    if action == "attack":
        power = hero_power(hero)
        if hero.get("ice_strike"):
            power += 20
            hero["ice_strike"] = False
            logs.append("Ice weapon. One huge strike.")
        elif hero.get("saturn_strike"):
            power += 18
            hero["saturn_strike"] = False
            logs.append("Saturn weapon. One huge strike.")
        elif hero.get("god_strike"):
            power += 16
            hero["god_strike"] = False
            logs.append("God weapon. One huge strike.")
        damage = strike_damage(power + strike_bonus(hero, enemy), enemy["def"], rng.randrange(4))
        enemy["hp"] -= damage
        logs.append("You strike for {}.".format(damage))
        if hero.get("drake") == "with" and enemy["hp"] > 0:
            enemy["hp"] -= 2
            logs.append("Drake nicks them for 2.")
        if hero.get("class_id") == "wedge" and enemy["hp"] > 0:
            sure = hero.get("earth_item") == "Anchor Stone"
            if sure or rng.randrange(2) == 0:
                enemy["gold"] = max(0, enemy.get("gold", 0))
                hero["gold"] += 3
                logs.append("The hook steals 3 gold.")
    elif action == "defend":
        defending = True
        logs.append("You brace.")
        if hero.get("class_id") == "palmer":
            turns = 2 if hero.get("earth_item") == "Anchor Stone" else 1
            enemy["chorus"] = turns
            logs.append("Chorus. Your guard sings.")
    elif action == "run":
        if enemy.get("boss"):
            logs.append("The heat seals the door.")
        elif (
            hero.get("class_id") == "wedge"
            and hero.get("earth_item") == "Seed of Glass"
            and hero.get("item_ready")
        ):
            hero["item_ready"] = False
            enemy["hp"] -= 4
            logs.append("Caltrops and smoke. You are gone.")
            if enemy["hp"] <= 0:
                enemy["hp"] = 0
                hero["gold"] += enemy.get("gold", 0)
                grant_xp(hero, enemy.get("xp", 0))
                return logs, "win"
            return logs, "flee"
        elif rng.randrange(100) < hero["run"]:
            logs.append("You slip into the dark.")
            return logs, "flee"
        else:
            logs.append("The way back is shut.")
    elif action == "item":
        if hero["tonics"] <= 0:
            logs.append("No tonics.")
            return logs, "continue"
        if hero["hp"] >= hero["max_hp"]:
            logs.append("You are already whole.")
            return logs, "continue"
        hero["tonics"] -= 1
        hero["hp"] = min(hero["max_hp"], hero["hp"] + TONIC_HEAL)
        logs.append("Tonic. HP {}/{}.".format(hero["hp"], hero["max_hp"]))
    else:
        return logs, "continue"

    if enemy["hp"] <= 0:
        enemy["hp"] = 0
        hero["gold"] += enemy["gold"]
        if grant_xp(hero, enemy["xp"]):
            logs.append("Down. +{} XP  +{} gold. Level {}.".format(
                enemy["xp"], enemy["gold"], hero["level"]))
        else:
            logs.append("Down. +{} XP  +{} gold.".format(enemy["xp"], enemy["gold"]))
        return logs, "boss" if enemy.get("boss") else "win"

    if hero.get("class_id") == "engineer" and hero.get("earth_item") == "Anchor Stone" and enemy["hp"] > 0:
        enemy["hp"] -= 3
        logs.append("The scrap turret hits for 3.")
        if enemy["hp"] <= 0:
            enemy["hp"] = 0
            hero["gold"] += enemy.get("gold", 0)
            grant_xp(hero, enemy.get("xp", 0))
            logs.append("Down. The turret finishes it.")
            return logs, "boss" if enemy.get("boss") else "win"

    if (
        hero.get("class_id") == "engineer"
        and hero.get("earth_item") == "Seed of Glass"
        and hero.get("item_ready")
        and hero["hp"] * 2 < hero["max_hp"]
    ):
        hero["item_ready"] = False
        hero["hp"] = min(hero["max_hp"], hero["hp"] + 8)
        logs.append("The repair drone knits you.")

    if enemy.get("boss"):
        return boss_reply(hero, enemy, defending, rng, logs)

    guard = hero_guard(hero)
    if enemy.get("chorus"):
        guard += 2
        enemy["chorus"] -= 1
    damage = incoming_damage(enemy["atk"], guard, rng.randrange(3), defending)
    if damage <= 0:
        logs.append("{} glances off.".format(enemy["name"]))
    else:
        logs.append("{} hits for {}.".format(enemy["name"], damage))
    return logs, _finish_hit(hero, logs, damage)


def boss_reply(hero, enemy, defending, rng, logs):
    kind = enemy.get("special", "cinder")
    if enemy.get("charging"):
        enemy["charging"] = False
        if kind in ("tilt", "choir", "exile", "archive"):
            if defending:
                damage = max(1, incoming_damage(enemy["atk"], hero_guard(hero), rng.randrange(3), True) // 2)
                logs.append("You brace. The heavy turn scrapes for {}.".format(damage))
            else:
                damage = incoming_damage(enemy["atk"] + 13, hero_guard(hero), rng.randrange(3), False)
                logs.append("HEAVY TURN for {}.".format(damage))
            return logs, _finish_hit(hero, logs, damage)
        if kind == "ring":
            if defending:
                damage = max(1, incoming_damage(enemy["atk"], hero_guard(hero), rng.randrange(3), True) // 2)
                logs.append("You brace. Ring Lock scrapes for {}.".format(damage))
            else:
                damage = incoming_damage(enemy["atk"] + 12, hero_guard(hero), rng.randrange(3), False)
                logs.append("RING LOCK for {}.".format(damage))
            return logs, _finish_hit(hero, logs, damage)
        if kind == "storm":
            if defending:
                damage = max(1, incoming_damage(enemy["atk"], hero_guard(hero), rng.randrange(3), True) // 2)
                logs.append("You brace. Superbolt scrapes for {}.".format(damage))
            else:
                damage = incoming_damage(enemy["atk"] + 12, hero_guard(hero), rng.randrange(3), False)
                logs.append("SUPERBOLT for {}.".format(damage))
            return logs, _finish_hit(hero, logs, damage)
        if kind == "sand":
            if defending:
                damage = max(1, incoming_damage(enemy["atk"], hero_guard(hero), rng.randrange(3), True) // 2)
                logs.append("You brace. Sandfall scrapes for {}.".format(damage))
            else:
                damage = incoming_damage(enemy["atk"] + 10, hero_guard(hero), rng.randrange(3), False)
                logs.append("SANDFALL for {}.".format(damage))
            return logs, _finish_hit(hero, logs, damage)
        bonus = 6 if kind == "veil" else 8
        damage = incoming_damage(enemy["atk"] + bonus, hero_guard(hero), rng.randrange(3), defending)
        if kind == "veil":
            if not enemy.get("def_cut"):
                hero["def"] = max(0, hero["def"] - 1)
                enemy["def_cut"] = True
                logs.append("Your defense thins.")
            enemy["acid_left"] = 1
            logs.append("ACID VEIL for {}.".format(damage))
        else:
            logs.append("CINDER FLASH for {}.".format(damage))
        return logs, _finish_hit(hero, logs, damage)
    if kind == "veil" and enemy.get("acid_left"):
        damage = max(1, incoming_damage(enemy["atk"], hero_guard(hero), rng.randrange(3), defending) // 2)
        enemy["acid_left"] = 0
        logs.append("The acid bites again for {}.".format(damage))
        return logs, _finish_hit(hero, logs, damage)
    enemy["phase"] = enemy.get("phase", 0) + 1
    if enemy["phase"] >= 2:
        enemy["phase"] = 0
        enemy["charging"] = True
        if kind == "veil":
            logs.append("The Countess lifts her veil.")
        elif kind == "sand":
            logs.append("The Colossus lifts a wall of sand.")
        elif kind == "storm":
            logs.append("The Storm King gathers the eye.")
        elif kind == "ring":
            logs.append("The Ringwright locks the rings.")
        elif kind == "tilt":
            logs.append("The Oracle tips the horizon.")
        elif kind == "choir":
            logs.append("The Choir-Master draws a deep breath.")
        elif kind == "exile":
            logs.append("The Exile gathers the last cold.")
        elif kind == "archive":
            logs.append("The Archivist turns a heavy page.")
        else:
            logs.append("The Warden draws the sun in.")
        return logs, "continue"
    damage = incoming_damage(enemy["atk"], hero_guard(hero), rng.randrange(3), defending)
    if damage <= 0:
        logs.append("{} glances off.".format(enemy["name"]))
    else:
        logs.append("{} hits for {}.".format(enemy["name"], damage))
    return logs, _finish_hit(hero, logs, damage)


def _finish_hit(hero, logs, damage):
    hero["hp"] -= damage
    if hero["hp"] <= 0:
        if (
            hero.get("class_id") == "vanguard"
            and hero.get("earth_item") == "Seed of Glass"
            and hero.get("item_ready")
        ):
            hero["item_ready"] = False
            hero["hp"] = 1
            logs.append("Glass plates drink the killing blow.")
            return "continue"
        if hero.get("class_id") == "vanguard" and hero.get("earth_item") == "Anchor Stone":
            hero["hp"] = 1
            logs.append("The Anchor Stone keeps you standing.")
            return "continue"
        hero["hp"] = max(1, hero["max_hp"] // 2)
        hero["gold"] = hero["gold"] // 2
        logs.append("You drop. The dock hauls you back.")
        return "down"
    return "continue"


def push_log(state, line):
    state["log"].append(line)
    state["log"] = state["log"][-6:]


class Board:
    def __init__(self):
        self.chars = [[" " for _ in range(COLS)] for _ in range(ROWS)]
        self.colors = [[INK for _ in range(COLS)] for _ in range(ROWS)]
        self.bars = {}

    def write(self, col, row, text, color=INK):
        if row < 0 or row >= ROWS:
            return
        for index, ch in enumerate(text):
            c = col + index
            if 0 <= c < COLS:
                self.chars[row][c] = ch
                self.colors[row][c] = color

    def center_text(self, row, text, color=INK):
        text = text[:COLS]
        self.write((COLS - len(text)) // 2, row, text, color)

    def bar(self, row):
        if 0 <= row < ROWS:
            self.bars[row] = BAR

    def paint(self, backdrop=None):
        surf = Surface(SCREEN_W, SCREEN_H)
        if backdrop:
            backdrop(surf)
        else:
            surf.fill(0, 0, SCREEN_W, SCREEN_H, BG)
        for row, color in self.bars.items():
            y = MARGIN_Y + row * font.CELL_H
            surf.fill(0, y, SCREEN_W, font.CELL_H, color)
        for row in range(ROWS):
            y = MARGIN_Y + row * font.CELL_H
            for col in range(COLS):
                ch = self.chars[row][col]
                if ch != " ":
                    draw_glyph(
                        surf,
                        MARGIN_X + col * font.CELL_W,
                        y,
                        ch,
                        self.colors[row][col],
                    )
        return surf


def write_menu(board, items, cursor, row):
    for index, item in enumerate(items):
        mark = ">" if index == cursor else " "
        color = CYAN if index == cursor else INK
        if index == cursor:
            board.bar(row + index)
        board.write(1, row + index, mark + " " + item, color)


def footer(board, text):
    board.write(1, ROWS - 1, text[:COLS - 2], DIM)


def combat_items(hero):
    return ("Attack", "Defend", "Run", "Tonic x{}".format(hero["tonics"]))


def write_art(board, row, lines, color):
    if not lines:
        return row
    width = max(len(line) for line in lines)
    left = max(0, (COLS - width) // 2)
    for index, line in enumerate(lines):
        board.write(left, row + index, line, color)
    return row + len(lines)


def render_title(state, board):
    for index, line in enumerate(LOGO):
        board.center_text(index, line, AMBER)
    board.center_text(12, "a door of the inner planets", CYAN)
    write_menu(board, TITLE_MENU, state["cursor"], 14)
    if state.get("notice"):
        board.write(1, 18, state["notice"][:COLS - 2], RED)
    footer(board, "F/X move   OK select   hold ESC quit")


def render_name(state, board):
    board.center_text(1, "NAME THE HERO", AMBER)
    board.write(2, 4, "letters only", DIM)
    board.write(2, 6, (state["name"] + "_")[:NAME_MAX + 1], CYAN)
    board.write(2, 8, "F X Z C are letters here", DIM)
    if state.get("notice"):
        board.write(2, 10, state["notice"][:COLS - 4], RED)
    footer(board, "OK confirm   ESC back   hold ESC quit")


def render_class(state, board):
    board.center_text(0, "CHOOSE A CALLING", AMBER)
    board.write(1, 2, state.get("name") or "", CYAN)
    for index, spec in enumerate(CLASSES):
        mark = ">" if index == state["cursor"] else " "
        color = CYAN if index == state["cursor"] else INK
        if index == state["cursor"]:
            board.bar(4 + index)
        board.write(1, 4 + index, "{} {}".format(mark, spec["name"]), color)
    spec = CLASSES[state["cursor"] % len(CLASSES)]
    board.write(1, 9, spec["name"] + "  " + spec["role"], YELLOW)
    board.write(1, 10, spec["story"][0], INK)
    board.write(1, 11, spec["story"][1], INK)
    board.write(1, 13, "HP {}  ATK {}  DEF {}  GOLD {}".format(
        spec["hp"], spec["atk"], spec["def"], spec["gold"]), GREEN)
    footer(board, "F/X move   OK confirm   ESC back")


VIEW_X, VIEW_Y, VIEW_W, VIEW_H = 4, 4, 196, 152
# Insets from the viewport edge at depth 0..3. Depth 0 is the near frame.
VIEW_INSET = ((2, 2), (34, 26), (60, 46), (78, 58))
PANEL_X = 208


def view_box(depth):
    ix, iy = VIEW_INSET[depth]
    return (
        VIEW_X + ix,
        VIEW_Y + iy,
        VIEW_X + VIEW_W - 1 - ix,
        VIEW_Y + VIEW_H - 1 - iy,
    )


def draw_venus_scene(surf, pal):
    horizon = pal["horizon"]
    surf.fill(0, 0, SCREEN_W, horizon, pal["sky"])
    for y, height, color in pal["clouds"]:
        surf.fill(0, y, SCREEN_W, height, color)
    sx, sy, radius = pal["sun_at"]
    fill_circle(surf, sx, sy, radius, pal["sun"])
    draw_circle(surf, sx, sy, radius + 6, pal["heat"])
    surf.fill(0, horizon, SCREEN_W, SCREEN_H - horizon, pal["ground"])
    surf.fill(0, horizon, SCREEN_W, 2, pal["line"])
    surf.fill(0, 104, SCREEN_W, SCREEN_H - 104, (48, 28, 8))


def draw_earth_scene(surf, pal):
    horizon = pal["horizon"]
    surf.fill(0, 0, SCREEN_W, horizon, pal["sky"])
    for y, height, color in pal["clouds"]:
        surf.fill(0, y, SCREEN_W, height, color)
    sx, sy, radius = pal["sun_at"]
    fill_circle(surf, sx, sy, radius, pal["sun"])
    draw_circle(surf, 160, 118, 70, pal["heat"])
    surf.fill(40, horizon - 10, 18, 12, pal["ground"])
    surf.fill(70, horizon - 16, 10, 18, pal["ground"])
    surf.fill(0, horizon, SCREEN_W, SCREEN_H - horizon, pal["ground"])
    surf.fill(0, horizon, SCREEN_W, 2, pal["line"])
    surf.fill(0, 104, SCREEN_W, SCREEN_H - 104, (18, 36, 40))


def draw_jupiter_scene(surf, pal):
    horizon = pal["horizon"]
    surf.fill(0, 0, SCREEN_W, horizon, pal["sky"])
    for y, height, color in pal["clouds"]:
        surf.fill(0, y, SCREEN_W, height, color)
    fill_circle(surf, 168, horizon - 8, 16, pal["heat"])
    draw_circle(surf, 168, horizon - 8, 22, (120, 36, 24))
    sx, sy, radius = pal["sun_at"]
    fill_circle(surf, sx, sy, radius, pal["sun"])
    surf.fill(0, horizon, SCREEN_W, SCREEN_H - horizon, pal["ground"])
    surf.fill(0, horizon, SCREEN_W, 2, pal["line"])
    surf.fill(0, 104, SCREEN_W, SCREEN_H - 104, (28, 16, 8))


def draw_saturn_scene(surf, pal):
    horizon = pal["horizon"]
    surf.fill(0, 0, SCREEN_W, horizon, pal["sky"])
    for y, height, color in pal["clouds"]:
        surf.fill(0, y, SCREEN_W, height, color)
    draw_circle(surf, 160, horizon + 6, 54, pal["line"])
    draw_circle(surf, 160, horizon + 6, 46, pal["opening"])
    sx, sy, radius = pal["sun_at"]
    fill_circle(surf, sx, sy, radius, pal["sun"])
    surf.fill(0, horizon, SCREEN_W, SCREEN_H - horizon, pal["ground"])
    surf.fill(0, horizon, SCREEN_W, 2, pal["line"])
    surf.fill(0, 104, SCREEN_W, SCREEN_H - 104, (36, 26, 12))


def draw_uranus_scene(surf, pal):
    horizon = pal["horizon"]
    surf.fill(0, 0, SCREEN_W, horizon, pal["sky"])
    for y, height, color in pal["clouds"]:
        surf.fill(0, y, SCREEN_W, height, color)
    draw_line(surf, 150, 8, 178, horizon - 2, pal["line"])
    draw_line(surf, 156, 8, 184, horizon - 2, pal["opening"])
    sx, sy, radius = pal["sun_at"]
    fill_circle(surf, sx, sy, radius, pal["sun"])
    surf.fill(0, horizon, SCREEN_W, SCREEN_H - horizon, pal["ground"])
    surf.fill(0, horizon, SCREEN_W, 2, pal["line"])
    surf.fill(0, 104, SCREEN_W, SCREEN_H - 104, (12, 28, 34))


def draw_neptune_scene(surf, pal):
    horizon = pal["horizon"]
    surf.fill(0, 0, SCREEN_W, horizon, pal["sky"])
    for y, height, color in pal["clouds"]:
        surf.fill(0, y, SCREEN_W, height, color)
    for x in range(20, SCREEN_W, 28):
        surf.fill(x, 18, 10, 2, pal["line"])
    sx, sy, radius = pal["sun_at"]
    fill_circle(surf, sx, sy, radius, pal["sun"])
    surf.fill(0, horizon, SCREEN_W, SCREEN_H - horizon, pal["ground"])
    surf.fill(0, horizon, SCREEN_W, 2, pal["line"])
    surf.fill(0, 104, SCREEN_W, SCREEN_H - 104, (8, 14, 36))


def draw_pluto_scene(surf, pal):
    horizon = pal["horizon"]
    surf.fill(0, 0, SCREEN_W, horizon, pal["sky"])
    for y, height, color in pal["clouds"]:
        surf.fill(0, y, SCREEN_W, height, color)
    sx, sy, radius = pal["sun_at"]
    fill_circle(surf, sx, sy, radius, pal["sun"])
    surf.fill(0, horizon, SCREEN_W, SCREEN_H - horizon, pal["ground"])
    surf.fill(0, horizon, SCREEN_W, 2, pal["line"])
    surf.fill(0, 104, SCREEN_W, SCREEN_H - 104, (10, 12, 18))


def draw_vigil_scene(surf, pal):
    horizon = pal["horizon"]
    surf.fill(0, 0, SCREEN_W, horizon, pal["sky"])
    for y, height, color in pal["clouds"]:
        surf.fill(0, y, SCREEN_W, height, color)
    for x in range(16, SCREEN_W, 24):
        draw_line(surf, x, 10, x + 18, horizon - 4, pal["line"])
        surf.fill(x + 4, horizon - 16, 8, 10, pal["opening"])
    sx, sy, radius = pal["sun_at"]
    fill_circle(surf, sx, sy, radius, pal["sun"])
    surf.fill(0, horizon, SCREEN_W, SCREEN_H - horizon, pal["ground"])
    surf.fill(0, horizon, SCREEN_W, 2, pal["line"])
    surf.fill(0, 104, SCREEN_W, SCREEN_H - 104, (12, 8, 28))


def draw_planet_scene(surf, planet):
    pal = mazes.PLANETS[planet]
    if pal.get("frost"):
        draw_pluto_scene(surf, pal)
        return
    if pal.get("city"):
        draw_vigil_scene(surf, pal)
        return
    if pal.get("tilt"):
        draw_uranus_scene(surf, pal)
        return
    if pal.get("methane"):
        draw_neptune_scene(surf, pal)
        return
    if pal.get("rings"):
        draw_saturn_scene(surf, pal)
        return
    if pal.get("storm"):
        draw_jupiter_scene(surf, pal)
        return
    if pal.get("ruins"):
        draw_earth_scene(surf, pal)
        return
    if pal.get("clouds"):
        draw_venus_scene(surf, pal)
        return
    horizon = pal["horizon"]
    surf.fill(0, 0, SCREEN_W, horizon, pal["sky"])
    surf.fill(0, horizon, SCREEN_W, SCREEN_H - horizon, pal["ground"])
    sx, sy, radius = pal["sun_at"]
    fill_circle(surf, sx, sy, radius, pal["sun"])
    draw_circle(surf, sx, sy, radius + 3, pal["heat"])
    for px, py in pal["heat_dots"]:
        surf.set_px(px, py, pal["heat"])
        surf.set_px(px + 1, py, pal["heat"])
    surf.fill(0, horizon, SCREEN_W, 2, pal["line"])
    for cx, cy, radius in pal["craters"]:
        fill_circle(surf, cx, cy, radius, (14, 7, 5))
        draw_circle(surf, cx, cy, radius, pal["crater"])
    surf.fill(0, 104, SCREEN_W, SCREEN_H - 104, (8, 5, 6))


def draw_hub_scene(surf):
    pal = mazes.WAYSTATION
    surf.fill(0, 0, SCREEN_W, SCREEN_H, pal["night"])
    surf.fill(18, 8, 284, 52, pal["sky"])
    fill_circle(surf, 64, 32, 14, pal["sun"])
    surf.fill(18, 44, 284, 16, pal["ground"])
    surf.fill(18, 44, 284, 2, pal["sun"])
    surf.fill(14, 4, 4, 60, pal["frame"])
    surf.fill(302, 4, 4, 60, pal["frame"])
    surf.fill(14, 4, 292, 4, pal["frame"])
    surf.fill(14, 60, 292, 4, pal["frame"])
    surf.fill(0, 70, SCREEN_W, 3, pal["beam"])
    surf.fill(40, 70, 3, 100, pal["beam"])
    surf.fill(276, 70, 3, 100, pal["beam"])


def _side_span(box, fraction_top, fraction_bot):
    x0, y0, x1, y1 = box
    height = y1 - y0
    return y0 + height * fraction_top // 5, y1 - height * fraction_bot // 5


def draw_side(surf, side, near, far, kind, color, opening):
    n = view_box(near)
    f = view_box(far)
    if side == "L":
        nx, fx = n[0], f[0]
    else:
        nx, fx = n[2], f[2]
    draw_line(surf, nx, n[1], fx, f[1], color)
    draw_line(surf, nx, n[3], fx, f[3], color)
    if kind == "wall":
        draw_line(surf, nx, n[1], nx, n[3], color)
        draw_line(surf, fx, f[1], fx, f[3], color)
        mid_n = (n[1] + n[3]) // 2
        mid_f = (f[1] + f[3]) // 2
        draw_line(surf, nx, mid_n, fx, mid_f, color)
        return
    top_n, bot_n = _side_span(n, 1, 1)
    top_f, bot_f = _side_span(f, 1, 1)
    draw_line(surf, nx, n[1], nx, top_n, color)
    draw_line(surf, nx, bot_n, nx, n[3], color)
    draw_line(surf, nx, top_n, fx, top_f, opening)
    draw_line(surf, nx, bot_n, fx, bot_f, opening)
    pocket = fx - (8 if side == "L" else -8)
    draw_line(surf, fx, top_f, pocket, top_f, opening)
    draw_line(surf, fx, bot_f, pocket, bot_f, opening)
    draw_line(surf, pocket, top_f, pocket, bot_f, opening)


def draw_front(surf, depth, kind, pal):
    x0, y0, x1, y1 = view_box(depth)
    color = pal["door"] if kind == "D" else pal["line"]
    draw_line(surf, x0, y0, x1, y0, color)
    draw_line(surf, x1, y0, x1, y1, color)
    draw_line(surf, x1, y1, x0, y1, color)
    draw_line(surf, x0, y1, x0, y0, color)
    if kind == "D":
        pad_x = max(4, (x1 - x0) // 5)
        pad_y = max(4, (y1 - y0) // 6)
        draw_line(surf, x0 + pad_x, y0 + pad_y, x1 - pad_x, y0 + pad_y, color)
        draw_line(surf, x1 - pad_x, y0 + pad_y, x1 - pad_x, y1 - pad_y, color)
        draw_line(surf, x1 - pad_x, y1 - pad_y, x0 + pad_x, y1 - pad_y, color)
        draw_line(surf, x0 + pad_x, y1 - pad_y, x0 + pad_x, y0 + pad_y, color)
    elif kind == "#":
        mid = (x0 + x1) // 2
        draw_line(surf, mid, y0, mid, y1, color)


def maze_of(hero):
    placed = hero.setdefault("mazes", {})
    place = hero.get("place")
    if place not in placed:
        place = "mercury-1"
        hero["place"] = place
    if place not in placed:
        placed[place] = mazes.fresh(place)
    return placed[place]


def draw_corridor(surf, hero):
    maze = maze_of(hero)
    floor_id = maze["id"]
    pal = mazes.PLANETS[mazes.FLOORS[floor_id]["planet"]]
    surf.fill(VIEW_X, VIEW_Y, VIEW_W, VIEW_H // 2, pal["sky"])
    surf.fill(VIEW_X, VIEW_Y + VIEW_H // 2, VIEW_W, VIEW_H - VIEW_H // 2, pal["ground"])
    x, y, facing = maze["x"], maze["y"], maze["facing"]
    limit = 3
    front_kind = "."
    for dist in range(1, 4):
        nx, ny = mazes.neighbor(x, y, facing, dist, 0)
        ch = mazes.tile(floor_id, nx, ny)
        if mazes.blocks(ch):
            limit = dist
            front_kind = ch
            break
    outer = view_box(0)
    inner = view_box(limit)
    draw_line(surf, outer[0], outer[1], inner[0], inner[1], pal["opening"])
    draw_line(surf, outer[0], outer[3], inner[0], inner[3], pal["opening"])
    draw_line(surf, outer[2], outer[1], inner[2], inner[1], pal["opening"])
    draw_line(surf, outer[2], outer[3], inner[2], inner[3], pal["opening"])
    for dist in range(limit, 0, -1):
        for side, label in ((-1, "L"), (1, "R")):
            sx, sy = mazes.neighbor(x, y, facing, dist - 1, side)
            kind = "open" if not mazes.blocks(mazes.tile(floor_id, sx, sy)) else "wall"
            draw_side(surf, label, dist - 1, dist, kind, pal["line"], pal["opening"])
    if mazes.blocks(front_kind) or front_kind == "D":
        draw_front(surf, limit, front_kind if front_kind == "D" else "#", pal)
    else:
        draw_front(surf, limit, ".", pal)
    frame = view_box(0)
    draw_line(surf, frame[0], frame[1], frame[2], frame[1], pal["line"])
    draw_line(surf, frame[2], frame[1], frame[2], frame[3], pal["line"])
    draw_line(surf, frame[2], frame[3], frame[0], frame[3], pal["line"])
    draw_line(surf, frame[0], frame[3], frame[0], frame[1], pal["line"])


def draw_status_panel(surf, state):
    hero = state["hero"]
    maze = maze_of(hero)
    floor = mazes.FLOORS[maze["id"]]
    left = fights_left(hero, state_today(state))
    surf.fill(PANEL_X - 6, 0, SCREEN_W - PANEL_X + 6, SCREEN_H, (6, 8, 14))
    draw_line(surf, PANEL_X - 6, 0, PANEL_X - 6, SCREEN_H - 1, (70, 78, 96))
    lines = (
        (4, floor["title"], AMBER),
        (16, "HP {}/{}".format(hero["hp"], hero["max_hp"]), GREEN),
        (28, "Fights {}".format(left), CYAN),
        (40, "Face " + mazes.FACING_NAME[maze["facing"]], YELLOW),
        (52, "Keys {}/{}".format(len(hero.get("portal_keys", [])), PORTAL_GOAL), CYAN),
    )
    for y, text, color in lines:
        draw_text(surf, PANEL_X, y, text[:18], color)
    notice = state.get("notice") or "The corridor hums."
    for index, line in enumerate(wrap_text(notice, 18)[:5]):
        draw_text(surf, PANEL_X, 68 + index * font.CELL_H, line, INK)
    hint = ("F fwd  Z/C turn", "X about  S search", "M map   ESC dock")
    for index, line in enumerate(hint):
        draw_text(surf, PANEL_X, 132 + index * font.CELL_H, line, DIM)


def draw_automap(surf, hero):
    maze = maze_of(hero)
    floor_id = maze["id"]
    rows = mazes.rows_of(floor_id)
    visited = set(maze.get("visited") or [])
    cell = 14
    height = len(rows)
    width = len(rows[0])
    ox = VIEW_X + (VIEW_W - width * cell) // 2
    oy = VIEW_Y + (VIEW_H - height * cell) // 2
    surf.fill(VIEW_X, VIEW_Y, VIEW_W, VIEW_H, (8, 10, 16))

    def known(x, y):
        if secret_mark(hero, mazes.tile(floor_id, x, y)):
            return True
        if "{},{}".format(x, y) in visited:
            return True
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if "{},{}".format(x + dx, y + dy) in visited:
                return mazes.blocks(mazes.tile(floor_id, x, y))
        return False

    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if not known(x, y):
                continue
            if mazes.blocks(ch):
                color = (150, 64, 48) if ch == "D" else (28, 24, 22)
            elif ch == "X":
                color = CYAN
            elif ch == "T" and maze["id"] in hero.get("totems", []):
                color = MAGENTA
            elif ch == "B":
                color = RED
            elif secret_mark(hero, ch):
                color = MAGENTA
            elif x == maze["x"] and y == maze["y"]:
                color = AMBER
            else:
                color = (92, 68, 36)
            surf.fill(ox + x * cell + 1, oy + y * cell + 1, cell - 2, cell - 2, color)
    px = ox + maze["x"] * cell + cell // 2
    py = oy + maze["y"] * cell + cell // 2
    dx, dy = mazes.DIRS[maze["facing"]]
    draw_line(surf, px, py, px + dx * 5, py + dy * 5, (255, 244, 210))


def render_maze(state):
    surf = Surface(SCREEN_W, SCREEN_H)
    surf.fill(0, 0, SCREEN_W, SCREEN_H, (0, 0, 0))
    draw_corridor(surf, state["hero"])
    draw_status_panel(surf, state)
    return surf


def render_map(state):
    surf = Surface(SCREEN_W, SCREEN_H)
    surf.fill(0, 0, SCREEN_W, SCREEN_H, (0, 0, 0))
    draw_automap(surf, state["hero"])
    draw_status_panel(surf, state)
    draw_text(surf, VIEW_X + 8, VIEW_Y + VIEW_H - 12, "visited squares", DIM)
    return surf


def secret_mark(hero, ch):
    item = hero.get("earth_item")
    klass = hero.get("class_id")
    if item == "Seed of Glass" and klass == "palmer" and ch in "TOHG":
        return True
    if item == "Old Earth Compass" and klass == "engineer" and ch in "XDH":
        return True
    if item == "Old Earth Compass" and klass == "wedge" and ch in "GT":
        return True
    return False


def hub_items(hero):
    items = ["Heal (10 gold)", "View stats", "Save", "Mercury portal"]
    if hero.get("doubloons", 0) > 0:
        items.append("Sell doubloon")
    if "mercury" in hero.get("portal_keys", []):
        items.append("Venus portal")
    if "venus" in hero.get("portal_keys", []):
        items.append("Mars portal")
    if "mars" in hero.get("portal_keys", []):
        items.append("Jupiter portal")
    if "jupiter" in hero.get("portal_keys", []):
        items.append("Saturn portal")
    if "saturn" in hero.get("portal_keys", []):
        items.append("Uranus portal")
    if "uranus" in hero.get("portal_keys", []):
        items.append("Neptune portal")
    if "neptune" in hero.get("portal_keys", []):
        items.append("Pluto portal")
    if eight_keys(hero):
        items.append("Vigil portal")
    if hero.get("earth_unlocked"):
        items.append("Earth portal")
    if hero.get("totems") and not hero.get("god_weapon"):
        items.append("God Weapon")
    if saturn_weapon_ready(hero):
        items.append("God Weapon II")
    if ice_weapon_ready(hero):
        items.append("God Weapon III")
    return items


def render_hub(state, board):
    hero = state["hero"]
    spec = class_by_id(hero["class_id"])
    left = fights_left(hero, state_today(state))
    items = hub_items(hero)
    if state["cursor"] >= len(items):
        state["cursor"] = 0
    board.write(1, 9, "WAYSTATION", AMBER)
    fights = "{} {}/{}".format(
        "watch" if hero.get("sysop_revealed") else "fights", left, DAILY_FIGHTS)
    board.write(COLS - len(fights), 9, fights, CYAN)
    board.write(1, 10, "{}  -  {}".format(hero["name"], spec["name"]), INK)
    board.write(1, 11, "HP {}/{}  ATK {} DEF {}  GP {}".format(
        hero["hp"], hero["max_hp"], hero["atk"], hero["def"], hero["gold"]), GREEN)
    keys = "Keys {}/{}".format(len(hero.get("portal_keys", [])), PORTAL_GOAL)
    if "cinder-glyph" in hero.get("relics", []):
        keys += "  Cinder Glyph"
    if "veil-idol" in hero.get("relics", []):
        keys += "  Veil Idol"
    if "red-reliquary" in hero.get("relics", []):
        keys += "  Red Reliquary"
    board.write(1, 12, keys[:COLS - 2], CYAN)
    shown, local = items, state["cursor"]
    if len(items) > 6:
        start = max(0, min(state["cursor"] - 5, len(items) - 6))
        shown = items[start:start + 6]
        local = state["cursor"] - start
    write_menu(board, shown, local, 13)
    if state.get("notice"):
        notice = state.get("notice")
    elif hero.get("sysop_revealed"):
        notice = SYSOP_LINE
    else:
        notice = "The dock window faces Mercury."
    board.write(1, 19, notice[:COLS - 2], YELLOW if state.get("notice") or hero.get("sysop_revealed") else DIM)
    footer(board, "F/X move   OK select   ESC title")


def render_stats(state, board):
    hero = state["hero"]
    spec = class_by_id(hero["class_id"])
    pack = "tonic x{}".format(hero["tonics"]) if hero["tonics"] else "no tonics"
    if hero.get("totems"):
        pack += ", tiki x{}".format(len(hero["totems"]))
    if hero.get("doubloons"):
        pack += ", doubloon x{}".format(hero["doubloons"])
    if "cinder-glyph" in hero.get("relics", []):
        pack += ", Cinder Glyph"
    if "Half Star-Ring" in hero.get("items", []):
        pack += ", Half Star-Ring"
    if hero.get("earth_item"):
        pack += ", " + hero["earth_item"]
    if hero.get("home_lens"):
        pack += ", Home Lens"
    if hero.get("god_weapon"):
        pack += ", God Weapon"
    if hero.get("saturn_weapon"):
        pack += ", God Weapon II"
    if hero.get("ice_weapon"):
        pack += ", God Weapon III"
    if "red-reliquary" in hero.get("relics", []):
        pack += ", Red Reliquary"
    lines = (
        "{}  -  {}".format(hero["name"], spec["name"]),
        "Level {}   XP {}/{}".format(hero["level"], hero["xp"], hero["level"] * XP_STEP),
        "HP {}/{}".format(hero["hp"], hero["max_hp"]),
        "ATK {}   DEF {}   run {}%".format(hero["atk"], hero["def"], hero["run"]),
        "Gold {}".format(hero["gold"]),
        "Inventory: {}".format(pack),
        "Fights today {}/{}".format(fights_left(hero, state_today(state)), DAILY_FIGHTS),
        "Keys {}/{}   stones {}/{}".format(
            len(hero.get("portal_keys", [])), PORTAL_GOAL,
            len(hero.get("glyph_stones", [])), STONE_GOAL),
        "Floor 1 stairs open the door to floor 2.",
        earth_effect(hero) or "No Earth relic held.",
    )
    if all_stones(hero):
        lines = lines + (DECODED_LINE,)
    if "exiles-name" in hero.get("relics", []):
        lines = lines + ("Exile's Name: {}".format(hero["name"]),)
    board.center_text(0, "STATS", AMBER)
    row = 2
    for line in lines:
        parts = wrap_text(line, COLS - 4) if line.startswith("Inventory:") else (line[:COLS - 4],)
        for part in parts:
            if row >= ROWS - 1:
                break
            board.write(2, row, part, INK)
            row += 1
    footer(board, "OK or ESC back")


def render_combat(state, board):
    hero = state["hero"]
    enemy = state["enemy"]
    floor = mazes.FLOORS[maze_of(hero)["id"]]
    title = enemy.get("title") or floor["title"]
    pal = mazes.PLANETS[floor["planet"]]
    bright = floor["planet"] in ("jupiter", "saturn", "uranus", "neptune", "pluto", "vigil")
    if bright:
        board.bar(0)
    board.write(1, 0, title, AMBER)
    row = write_art(board, 1, portrait_lines(enemy), pal["art"])
    if bright:
        board.bar(row)
        board.bar(row + 1)
    board.center_text(row, enemy["name"], INK if bright else pal["label"])
    row += 1
    board.center_text(row, "HP {}/{}".format(max(enemy["hp"], 0), enemy["max_hp"]), INK if bright else pal["label"])
    row += 1
    if bright:
        for menu_row in range(row, row + 4):
            board.bar(menu_row)
        board.bar(16)
        board.bar(17)
        board.bar(18)
        board.bar(ROWS - 1)
    write_menu(board, combat_items(hero), state["cursor"], row)
    board.write(1, 16, "You {}/{}   tonic x{}".format(
        hero["hp"], hero["max_hp"], hero["tonics"]), GREEN)
    for index, line in enumerate(state.get("log", [])[-2:]):
        board.write(1, 17 + index, line[:COLS - 2], INK)
    if bright:
        board.write(1, ROWS - 1, "F/X move   OK select   ESC run", INK)
    else:
        footer(board, "F/X move   OK select   ESC run")


def shade_rows(board, rows):
    for row in rows:
        board.bar(row)


def render_puzzle(state, board):
    spec = PUZZLES[state.get("puzzle") or "A"]
    shade_rows(board, (0, 2, 5, 6, 7, 10, ROWS - 1))
    board.center_text(0, spec["title"], AMBER)
    board.write(1, 2, spec["clue"][:COLS - 2], INK)
    write_menu(board, spec["choices"], state["cursor"], 5)
    notice = state.get("notice") or ""
    if notice and notice != spec["clue"]:
        board.write(1, 10, notice[:COLS - 2], YELLOW)
    board.write(1, ROWS - 1, "F/X move   OK choose   ESC back", INK)


def render_choice(state, board):
    hero = state["hero"]
    held = hero.get("earth_item") or ""
    pending = state.get("pending_item") or ""
    shade_rows(board, (0, 2, 3, 5, 6, 8, 9, ROWS - 1))
    board.center_text(0, "KEEP ONLY ONE", AMBER)
    board.write(1, 2, "Held: {}".format(held)[:COLS - 2], INK)
    board.write(1, 3, EARTH_EFFECT.get(held, {}).get(hero["class_id"], "")[:COLS - 2], CYAN)
    board.write(1, 5, "New: {}".format(pending)[:COLS - 2], INK)
    board.write(1, 6, EARTH_EFFECT.get(pending, {}).get(hero["class_id"], "")[:COLS - 2], CYAN)
    write_menu(board, ("Keep " + held, "Take " + pending), state["cursor"], 8)
    board.write(1, ROWS - 1, "F/X move   OK choose   ESC back", INK)


def render_saturn(state, board):
    floors = saturn_floors(state["hero"])
    if state["cursor"] >= len(floors):
        state["cursor"] = 0
    shade_rows(board, (0, ROWS - 1))
    board.center_text(0, "SATURN FLOORS", AMBER)
    shown, local = floors, state["cursor"]
    if len(floors) > 8:
        start = max(0, min(state["cursor"] - 7, len(floors) - 8))
        shown = floors[start:start + 8]
        local = state["cursor"] - start
    for index in range(len(shown)):
        board.bar(2 + index)
    write_menu(board, shown, local, 2)
    board.write(1, ROWS - 1, "F/X move   OK enter   ESC dock", INK)


def on_saturn_key(state, code):
    floors = saturn_floors(state["hero"])
    delta = menu_delta(code)
    if delta:
        return move_cursor(state, delta, len(floors) or 1)
    if code == KEY_ESC:
        state["screen"] = "hub"
        state["cursor"] = 0
        return True
    if code not in CONFIRM_KEYS:
        return False
    floor_id = "saturn-{}".format(state["cursor"] + 1)
    enter_floor(state["hero"], floor_id)
    state["screen"] = "maze"
    state["cursor"] = 0
    state["notice"] = "Pale rings. The floor is quiet wind."
    state["log"] = []
    return True


def render_jupiter(state, board):
    floors = jupiter_floors(state["hero"])
    if state["cursor"] >= len(floors):
        state["cursor"] = 0
    shade_rows(board, (0, ROWS - 1))
    board.center_text(0, "JUPITER FLOORS", AMBER)
    shown, local = floors, state["cursor"]
    if len(floors) > 8:
        start = max(0, min(state["cursor"] - 7, len(floors) - 8))
        shown = floors[start:start + 8]
        local = state["cursor"] - start
    for index in range(len(shown)):
        board.bar(2 + index)
    write_menu(board, shown, local, 2)
    board.write(1, ROWS - 1, "F/X move   OK enter   ESC dock", INK)


def render_ice(state, board, planet):
    floors = ice_floors(state["hero"], planet)
    if state["cursor"] >= len(floors):
        state["cursor"] = 0
    shade_rows(board, (0, ROWS - 1))
    board.center_text(0, "{} FLOORS".format(planet.upper()), AMBER)
    shown, local = floors, state["cursor"]
    if len(floors) > 8:
        start = max(0, min(state["cursor"] - 7, len(floors) - 8))
        shown = floors[start:start + 8]
        local = state["cursor"] - start
    for index in range(len(shown)):
        board.bar(2 + index)
    write_menu(board, shown, local, 2)
    board.write(1, ROWS - 1, "F/X move   OK enter   ESC dock", INK)


def on_ice_key(state, code, planet):
    floors = ice_floors(state["hero"], planet)
    delta = menu_delta(code)
    if delta:
        return move_cursor(state, delta, len(floors) or 1)
    if code == KEY_ESC:
        state["screen"] = "hub"
        state["cursor"] = 0
        return True
    if code not in CONFIRM_KEYS:
        return False
    floor_id = "{}-{}".format(planet, state["cursor"] + 1)
    enter_floor(state["hero"], floor_id)
    state["screen"] = "maze"
    state["cursor"] = 0
    if planet == "uranus":
        state["notice"] = "Pale ice. The floor leans."
    else:
        state["notice"] = "Deep cobalt. The floor sings."
    state["log"] = []
    return True


def on_jupiter_key(state, code):
    floors = jupiter_floors(state["hero"])
    delta = menu_delta(code)
    if delta:
        return move_cursor(state, delta, len(floors) or 1)
    if code == KEY_ESC:
        state["screen"] = "hub"
        state["cursor"] = 0
        return True
    if code not in CONFIRM_KEYS:
        return False
    floor_id = "jupiter-{}".format(state["cursor"] + 1)
    enter_floor(state["hero"], floor_id)
    state["screen"] = "maze"
    state["cursor"] = 0
    state["notice"] = "Banded wind. The floor hums."
    state["log"] = []
    return True


def render_short(state, board, planet, last, label):
    floors = short_floors(state["hero"], planet, last, label)
    if state["cursor"] >= len(floors):
        state["cursor"] = 0
    shade_rows(board, (0, ROWS - 1))
    board.center_text(0, "{} FLOORS".format(label.upper()), AMBER)
    for index in range(len(floors)):
        board.bar(2 + index)
    write_menu(board, floors, state["cursor"], 2)
    board.write(1, ROWS - 1, "F/X move   OK enter   ESC dock", INK)


def on_short_key(state, code, planet, last, notice):
    floors = short_floors(state["hero"], planet, last, planet.title())
    delta = menu_delta(code)
    if delta:
        return move_cursor(state, delta, len(floors) or 1)
    if code == KEY_ESC:
        state["screen"] = "hub"
        state["cursor"] = 0
        return True
    if code not in CONFIRM_KEYS:
        return False
    floor_id = "{}-{}".format(planet, state["cursor"] + 1)
    enter_floor(state["hero"], floor_id)
    state["screen"] = "maze"
    state["cursor"] = 0
    state["notice"] = notice
    state["log"] = []
    return True


ENDING_MENU = (
    "Join the watchers",
    "Keep watching",
    "Keep digging",
)
ENDING_BLURB = (
    "Take a seat and watch humanity from the center.",
    "Refuse a seat. Leave the Latch open.",
    "Ask who stands behind the watchers.",
)
ENDING_EPILOGUE = {
    "join": (
        "YOU JOIN THE WATCHERS",
        "You take a seat. Earth turns below, small and watched.",
    ),
    "watch": (
        "YOU KEEP WATCHING",
        "You refuse the seat. The Latch stays open. You keep looking.",
    ),
    "dig": (
        "YOU KEEP DIGGING",
        "You ask who stands behind the watchers, and you follow.",
    ),
}


def render_ending(state, board):
    shade_rows(board, (0, 2, 4, 5, 6, 8, 9, 10, ROWS - 1))
    board.center_text(0, "THE LAST CHOICE", AMBER)
    board.write(1, 2, "Past the Archivist, three doors.", INK)
    write_menu(board, ENDING_MENU, state["cursor"], 4)
    board.write(1, 8, ENDING_BLURB[state["cursor"] % 3][:COLS - 2], CYAN)
    board.write(1, ROWS - 1, "F/X move   OK choose", INK)


def on_ending_key(state, code):
    delta = menu_delta(code)
    if delta:
        return move_cursor(state, delta, 3)
    if code not in CONFIRM_KEYS:
        return False
    hero = state["hero"]
    ending = ENDINGS[state["cursor"] % 3]
    hero["ending"] = ending
    lines = list(ENDING_EPILOGUE[ending])
    if all_stones(hero):
        lines.append(STONE_HOOK)
    show_banner(state, tuple(lines), "part2", "vigil")
    bank(state)
    return True


def render_part2(state, board):
    shade_rows(board, tuple(range(ROWS)))
    board.center_text(8, "PART 2", AMBER)
    board.center_text(10, "The climb is logged. The trail continues.", INK)
    footer(board, "OK title")


def on_part2_key(state, code):
    if code in CONFIRM_KEYS or code == KEY_ESC:
        state["screen"] = "title"
        state["cursor"] = 0
        state["notice"] = ""
        bank(state)
        return True
    return False


def render_totem(state, board):
    board.center_text(0, "A NICHE IN THE WALL", AMBER)
    write_art(board, 2, TOTEM_ART, MAGENTA)
    base = 2 + len(TOTEM_ART) + 1
    board.center_text(base, "A tiki totem grins in the dark.", INK)
    board.center_text(base + 1, "You take it. The wood is warm. +2 HP.", GREEN)
    footer(board, "OK continue")


def render_banner(state, board):
    row = 3
    for index, line in enumerate(state.get("banner") or []):
        if line in (EGG_LINE, RELIC_LINE, VEIL_LINE, RING_LINE, LENS_LINE, STORM_LINE, RING_SEAL_LINE, CARGO_LINE, TILT_LINE, CHOIR_LINE, DECODED_LINE, EXILE_LINE, NAME_LINE, ARCHIVIST_LINE, LATCH_LINE, LATCH_NINE, STONE_HOOK, SYSOP_LINE):
            color = YELLOW
        elif index == 0:
            color = AMBER
        else:
            color = INK
        for part in wrap_text(line, COLS - 2):
            if row >= ROWS - 1:
                return
            board.bar(row)
            board.center_text(row, part, color)
            row += 1
    if state.get("banner") and state["banner"][0] == "OLD EARTH STONE":
        write_art(board, 8, GLYPH_ART, CYAN)
    if state.get("banner") and state["banner"][0] == "A BURIED HATCH":
        write_art(board, 8, HATCH_ART, YELLOW)
    footer(board, "OK continue")


def render_message(state, board):
    for index, line in enumerate(wrap_text(state.get("notice") or "")[:ROWS - 1]):
        board.write(1, index, line, INK)


def render(state):
    screen = state.get("screen")
    if screen in ("maze", "floor") and state.get("hero"):
        return render_maze(state)
    if screen == "map" and state.get("hero"):
        return render_map(state)
    board = Board()
    backdrop = None
    if screen == "message":
        render_message(state, board)
    elif screen == "name":
        render_name(state, board)
    elif screen == "class":
        render_class(state, board)
    elif screen == "hub" and state.get("hero"):
        render_hub(state, board)
        backdrop = draw_hub_scene
    elif screen == "stats" and state.get("hero"):
        render_stats(state, board)
    elif screen == "combat" and state.get("hero") and state.get("enemy"):
        render_combat(state, board)
        planet = mazes.FLOORS[maze_of(state["hero"])["id"]]["planet"]
        backdrop = lambda surf, planet=planet: draw_planet_scene(surf, planet)
    elif screen == "totem":
        render_totem(state, board)
        backdrop = lambda surf: draw_planet_scene(surf, "mercury")
    elif screen == "saturn" and state.get("hero"):
        render_saturn(state, board)
        backdrop = lambda surf: draw_planet_scene(surf, "saturn")
    elif screen == "uranus" and state.get("hero"):
        render_ice(state, board, "uranus")
        backdrop = lambda surf: draw_planet_scene(surf, "uranus")
    elif screen == "neptune" and state.get("hero"):
        render_ice(state, board, "neptune")
        backdrop = lambda surf: draw_planet_scene(surf, "neptune")
    elif screen == "pluto" and state.get("hero"):
        render_short(state, board, "pluto", 2, "Pluto")
        backdrop = lambda surf: draw_planet_scene(surf, "pluto")
    elif screen == "vigil" and state.get("hero"):
        render_short(state, board, "vigil", 3, "Vigil")
        backdrop = lambda surf: draw_planet_scene(surf, "vigil")
    elif screen == "ending" and state.get("hero"):
        render_ending(state, board)
        backdrop = lambda surf: draw_planet_scene(surf, "vigil")
    elif screen == "part2":
        render_part2(state, board)
        backdrop = lambda surf: draw_planet_scene(surf, "vigil")
    elif screen == "jupiter" and state.get("hero"):
        render_jupiter(state, board)
        backdrop = lambda surf: draw_planet_scene(surf, "jupiter")
    elif screen == "puzzle" and state.get("hero"):
        render_puzzle(state, board)
        backdrop = lambda surf: draw_planet_scene(surf, "earth")
    elif screen == "choice" and state.get("hero"):
        render_choice(state, board)
        backdrop = lambda surf: draw_planet_scene(surf, "earth")
    elif screen == "banner":
        render_banner(state, board)
        planet = state.get("banner_planet") or "mercury"
        backdrop = lambda surf, planet=planet: draw_planet_scene(surf, planet)
    else:
        render_title(state, board)
    return board.paint(backdrop)


def new_state():
    return {
        "screen": "title",
        "cursor": 0,
        "name": "",
        "notice": "",
        "log": [],
        "hero": None,
        "enemy": None,
        "quit": False,
        "rng": random.Random(),
        "today": None,
    }


def move_cursor(state, delta, count):
    state["cursor"] = (state["cursor"] + delta) % count
    return True


def menu_delta(code):
    if code in PREV_KEYS:
        return -1
    if code in NEXT_KEYS:
        return 1
    return 0


def on_title_key(state, code):
    delta = menu_delta(code)
    if delta:
        state["notice"] = ""
        return move_cursor(state, delta, len(TITLE_MENU))
    if code not in CONFIRM_KEYS:
        return False
    item = TITLE_MENU[state["cursor"]]
    if item == "Quit":
        state["quit"] = True
        return True
    if item == "New game":
        state["screen"] = "name"
        state["name"] = ""
        state["notice"] = ""
        state["cursor"] = 0
        return True
    hero, err = load_hero()
    if err:
        state["notice"] = err
        return True
    state["hero"] = hero
    state["screen"] = "hub"
    state["cursor"] = 0
    state["log"] = []
    state["notice"] = "Welcome back, {}.".format(hero["name"])
    return True


def on_name_key(state, code, shift):
    if code == KEY_ESC:
        state["screen"] = "title"
        state["cursor"] = 0
        state["notice"] = ""
        return True
    if code in DELETE_KEYS:
        if state["name"]:
            state["name"] = state["name"][:-1]
            state["notice"] = ""
            return True
        return False
    if code in CONFIRM_KEYS:
        if not state["name"]:
            state["notice"] = "Enter a name."
            return True
        state["screen"] = "class"
        state["cursor"] = 0
        state["notice"] = ""
        return True
    ch = key_char(code, shift)
    if ch and ch.isalpha() and len(state["name"]) < NAME_MAX:
        state["name"] += ch
        state["notice"] = ""
        return True
    return False


def on_class_key(state, code):
    delta = menu_delta(code)
    if delta:
        return move_cursor(state, delta, len(CLASSES))
    if code == KEY_ESC:
        state["screen"] = "name"
        state["notice"] = ""
        return True
    if code not in CONFIRM_KEYS:
        return False
    spec = CLASSES[state["cursor"]]
    state["hero"] = make_hero(state["name"], spec["id"], state_today(state))
    state["screen"] = "hub"
    state["cursor"] = 0
    state["log"] = []
    state["notice"] = "The waystation takes your name."
    bank(state)
    return True


def on_hub_key(state, code):
    if state.get("hero"):
        rest_glass(state["hero"])
    delta = menu_delta(code)
    if delta:
        state["notice"] = ""
        items = hub_items(state["hero"]) if state.get("hero") else []
        return move_cursor(state, delta, len(items) or 1)
    if code == KEY_ESC:
        state["screen"] = "title"
        state["cursor"] = 0
        state["notice"] = ""
        return True
    if code not in CONFIRM_KEYS:
        return False
    hero = state["hero"]
    items = hub_items(hero)
    if state["cursor"] >= len(items):
        state["cursor"] = 0
    item = items[state["cursor"]]
    if item.startswith("Heal"):
        state["notice"] = heal_hero(hero)
        bank(state)
        return True
    if item == "View stats":
        state["screen"] = "stats"
        return True
    if item == "Save":
        if bank(state):
            state["notice"] = "Saved."
        return True
    if item.startswith("Sell"):
        if hero["doubloons"] > 0:
            hero["doubloons"] -= 1
            hero["gold"] += DOUBLOON_GOLD
            state["notice"] = "Sold a doubloon for {} gold.".format(DOUBLOON_GOLD)
            bank(state)
        return True
    if item.startswith("Venus"):
        enter_floor(hero, "venus-1")
        state["screen"] = "maze"
        state["cursor"] = 0
        state["notice"] = "Yellow haze. Acid on the tongue."
        state["log"] = []
        return True
    if item.startswith("Mars"):
        if hero.get("drake") == "":
            hero["drake"] = "with"
            show_banner(state, (
                "DRAKE OF THE DOCK",
                "A guide in a rust cloak waits.",
                "Drake offers to climb with you.",
                "He knows more about the relics",
                "than he is willing to say.",
            ), "enter-mars", "mars")
            bank(state)
            return True
        enter_floor(hero, "mars-1")
        state["screen"] = "maze"
        state["cursor"] = 0
        state["notice"] = "Red dust. The air tastes of iron."
        if hero.get("drake") == "with":
            state["notice"] = "Red dust. Drake walks at your shoulder."
        state["log"] = []
        return True
    if item.startswith("Jupiter"):
        state["screen"] = "jupiter"
        state["cursor"] = highest_jupiter(hero) - 1
        state["notice"] = ""
        return True
    if item.startswith("Saturn"):
        state["screen"] = "saturn"
        state["cursor"] = highest_saturn(hero) - 1
        state["notice"] = ""
        return True
    if item.startswith("Uranus"):
        state["screen"] = "uranus"
        state["cursor"] = highest_ice(hero, "uranus") - 1
        state["notice"] = ""
        return True
    if item.startswith("Neptune"):
        state["screen"] = "neptune"
        state["cursor"] = highest_ice(hero, "neptune") - 1
        state["notice"] = ""
        return True
    if item.startswith("Pluto"):
        state["screen"] = "pluto"
        state["cursor"] = highest_short(hero, "pluto", 2) - 1
        state["notice"] = ""
        return True
    if item.startswith("Vigil"):
        if not hero.get("latch_seated"):
            hero["latch_seated"] = True
            lines = ["THE STAR LATCH", LATCH_LINE]
            if hero.get("home_lens"):
                lines.append(LATCH_NINE)
            lines.append(VIGIL_OPEN)
            show_banner(state, tuple(lines), "vigil", "vigil")
            bank(state)
            return True
        state["screen"] = "vigil"
        state["cursor"] = highest_short(hero, "vigil", 3) - 1
        state["notice"] = ""
        return True
    if item == "God Weapon":
        if hero["gold"] < GOD_COST:
            state["notice"] = "The smith wants {} gold.".format(GOD_COST)
            return True
        hero["gold"] -= GOD_COST
        hero["god_weapon"] = True
        hero["god_strike"] = True
        hero["god_level"] = hero["level"]
        state["notice"] = "God Weapon. One huge strike, then it stays sharp."
        bank(state)
        return True
    if item == "God Weapon II":
        if hero["gold"] < SATURN_COST:
            state["notice"] = "The smith wants {} gold.".format(SATURN_COST)
            return True
        hero["gold"] -= SATURN_COST
        hero["saturn_weapon"] = True
        hero["saturn_strike"] = True
        hero["saturn_level"] = hero["level"]
        state["notice"] = "God Weapon II. One huge strike, then it stays sharp."
        bank(state)
        return True
    if item == "God Weapon III":
        if hero["gold"] < ICE_COST:
            state["notice"] = "The smith wants {} gold.".format(ICE_COST)
            return True
        hero["gold"] -= ICE_COST
        hero["ice_weapon"] = True
        hero["ice_strike"] = True
        hero["ice_level"] = hero["level"]
        state["notice"] = "God Weapon III. One huge strike, then it stays sharp."
        bank(state)
        return True
    if item.startswith("Earth"):
        enter_floor(hero, "earth-1")
        state["screen"] = "maze"
        state["cursor"] = 0
        state["notice"] = "Pale light. The ruin is quiet."
        state["log"] = []
        return True
    hero["place"] = "mercury-1"
    maze_of(hero)
    state["screen"] = "maze"
    state["cursor"] = 0
    state["notice"] = "Hot air. The walls are brass."
    state["log"] = []
    return True


def on_stats_key(state, code):
    if code in CONFIRM_KEYS or code == KEY_ESC:
        state["screen"] = "hub"
        return True
    return False


def begin_fight(state, foe):
    state["enemy"] = foe
    state["screen"] = "combat"
    state["cursor"] = 0
    if foe.get("boss"):
        state["log"] = [foe.get("intro") or WARDEN_LINE]
    else:
        state["log"] = ["A {} stirs.".format(foe["name"])]
    state["notice"] = state["log"][0]
    bank(state)


def door_landing(floor_id="mercury-1"):
    dx, dy = mazes.find_char(floor_id, "D")
    for facing, (ox, oy) in enumerate(mazes.DIRS):
        nx, ny = dx + ox, dy + oy
        if not mazes.blocks(mazes.tile(floor_id, nx, ny)):
            return nx, ny, (facing + 2) % 4
    return dx, dy, 0


def mark_stairs(hero, floor_id):
    found = hero.setdefault("stairs_found", [])
    if floor_id not in found:
        found.append(floor_id)
    if floor_id == "mercury-1":
        hero["floor1_stairs"] = True


def stairs_open(hero, floor_id):
    if floor_id in hero.get("stairs_found", []):
        return True
    return floor_id == "mercury-1" and bool(hero.get("floor1_stairs"))


def highest_jupiter(hero):
    best = 1
    for n in range(2, 13):
        if "jupiter-{}".format(n - 1) in hero.get("stairs_found", []):
            best = n
        else:
            break
    return best


def jupiter_floors(hero):
    top = highest_jupiter(hero)
    return ["Jupiter {}".format(n) for n in range(1, top + 1)]


def highest_saturn(hero):
    best = 1
    for n in range(2, 12):
        if "saturn-{}".format(n - 1) in hero.get("stairs_found", []):
            best = n
        else:
            break
    return best


def saturn_floors(hero):
    top = highest_saturn(hero)
    return ["Saturn {}".format(n) for n in range(1, top + 1)]


def highest_ice(hero, planet):
    best = 1
    for n in range(2, 8):
        if "{}-{}".format(planet, n - 1) in hero.get("stairs_found", []):
            best = n
        else:
            break
    return best


def ice_floors(hero, planet):
    top = highest_ice(hero, planet)
    label = "Uranus" if planet == "uranus" else "Neptune"
    return ["{} {}".format(label, n) for n in range(1, top + 1)]


def highest_short(hero, planet, last):
    best = 1
    for n in range(2, last + 1):
        if "{}-{}".format(planet, n - 1) in hero.get("stairs_found", []):
            best = n
        else:
            break
    return best


def short_floors(hero, planet, last, label):
    top = highest_short(hero, planet, last)
    return ["{} {}".format(label, n) for n in range(1, top + 1)]


def next_floor(floor_id):
    links = {
        "mercury-1": "mercury-2",
        "venus-1": "venus-2",
        "venus-2": "venus-3",
        "mars-1": "mars-2",
        "mars-2": "mars-3",
    }
    if floor_id.startswith("jupiter-"):
        n = int(floor_id.split("-")[1])
        if n < 12:
            return "jupiter-{}".format(n + 1)
        return None
    if floor_id.startswith("saturn-"):
        n = int(floor_id.split("-")[1])
        if n < 11:
            return "saturn-{}".format(n + 1)
        return None
    for planet in ("uranus", "neptune"):
        if floor_id.startswith(planet + "-"):
            n = int(floor_id.split("-")[1])
            if n < 7:
                return "{}-{}".format(planet, n + 1)
            return None
    if floor_id.startswith("pluto-"):
        n = int(floor_id.split("-")[1])
        if n < 2:
            return "pluto-{}".format(n + 1)
        return None
    if floor_id.startswith("vigil-"):
        n = int(floor_id.split("-")[1])
        if n < 3:
            return "vigil-{}".format(n + 1)
        return None
    return links.get(floor_id)


def upstairs(floor_id):
    return {
        "mercury-2": "mercury-1",
        "venus-2": "venus-1",
        "venus-3": "venus-2",
        "mars-2": "mars-1",
        "mars-3": "mars-2",
    }.get(floor_id) or (
        "jupiter-{}".format(int(floor_id.split("-")[1]) - 1)
        if floor_id.startswith("jupiter-") and floor_id != "jupiter-1"
        else (
            "saturn-{}".format(int(floor_id.split("-")[1]) - 1)
            if floor_id.startswith("saturn-") and floor_id != "saturn-1"
            else (
                "{}-{}".format(floor_id.split("-")[0], int(floor_id.split("-")[1]) - 1)
                if (
                    floor_id.startswith("uranus-")
                    or floor_id.startswith("neptune-")
                    or floor_id.startswith("pluto-")
                    or floor_id.startswith("vigil-")
                )
                and not floor_id.endswith("-1")
                else None
            )
        )
    )


def fit_or_enter_earth(state):
    hero = state["hero"]
    if (
        hero.get("star_ring_socket") == "empty"
        and hero.get("earth_clue")
        and "Half Star-Ring" in hero.get("items", [])
    ):
        hero["star_ring_socket"] = "open"
        hero["earth_unlocked"] = True
        show_banner(state, (
            "THE RING OPENS",
            "You fit the half star-ring.",
            "The empty socket takes it.",
            "A hidden way to Earth stands open.",
        ), "maze", "venus")
        bank(state)
        return True
    if hero.get("earth_unlocked"):
        enter_floor(hero, "earth-1")
        state["notice"] = "Pale light. The ruin is quiet."
        bank(state)
        return True
    state["notice"] = "An empty ring, waiting for its other half."
    return True


def open_puzzle(state, ch):
    state["screen"] = "puzzle"
    state["puzzle"] = ch
    state["cursor"] = 0
    state["notice"] = PUZZLES[ch]["clue"]


def take_earth_item(state, item, puzzle_id):
    hero = state["hero"]
    if puzzle_id not in hero["earth_puzzles"]:
        hero["earth_puzzles"].append(puzzle_id)
    held = hero.get("earth_item") or ""
    if held and held != item:
        state["pending_item"] = item
        state["screen"] = "choice"
        state["cursor"] = 0
        bank(state)
        return
    hero["earth_item"] = item
    hero["item_ready"] = True
    show_banner(state, (
        item.upper(),
        "You keep this one.",
        earth_effect(hero),
    ), "maze", "earth")
    bank(state)


def on_puzzle_key(state, code):
    spec = PUZZLES[state.get("puzzle") or "A"]
    delta = menu_delta(code)
    if delta:
        return move_cursor(state, delta, len(spec["choices"]))
    if code == KEY_ESC:
        state["screen"] = "maze"
        state["cursor"] = 0
        return True
    if code not in CONFIRM_KEYS:
        return False
    if state["cursor"] != spec["answer"]:
        state["notice"] = "The shrine stays shut. Try again."
        return True
    take_earth_item(state, spec["item"], spec["id"])
    return True


def on_choice_key(state, code):
    delta = menu_delta(code)
    if delta:
        return move_cursor(state, delta, 2)
    if code == KEY_ESC:
        state["screen"] = "maze"
        return True
    if code not in CONFIRM_KEYS:
        return False
    hero = state["hero"]
    if state["cursor"] == 1:
        hero["earth_item"] = state.get("pending_item") or hero.get("earth_item")
        hero["item_ready"] = True
    state["screen"] = "maze"
    state["cursor"] = 0
    state["notice"] = "You carry {}.".format(hero.get("earth_item") or "nothing")
    bank(state)
    return True


def enter_floor(hero, floor_id):
    hero.setdefault("mazes", {})
    if floor_id not in hero["mazes"]:
        hero["mazes"][floor_id] = mazes.fresh(floor_id)
    hero["place"] = floor_id


def step_forward(state):
    hero = state["hero"]
    maze = maze_of(hero)
    nx, ny = mazes.neighbor(maze["x"], maze["y"], maze["facing"])
    ch = mazes.tile(maze["id"], nx, ny)
    if ch == "D":
        nxt = next_floor(maze["id"])
        if nxt and stairs_open(hero, maze["id"]):
            enter_floor(hero, nxt)
            state["notice"] = "The seal breaks."
            bank(state)
            return True
        state["notice"] = DOOR_MSG
        return True
    if mazes.blocks(ch):
        state["notice"] = "A brass wall."
        return True
    maze["x"], maze["y"] = nx, ny
    mazes.mark_visited(maze, nx, ny)
    if ch == "X" and maze["id"] == "earth-1":
        hero["place"] = "venus-3"
        back = maze_of(hero)
        bx, by = mazes.find_char("venus-3", "B")
        back["x"], back["y"], back["facing"] = bx, by, 3
        mazes.mark_visited(back, bx, by)
        state["notice"] = "You step back to the ring room."
        bank(state)
        return True
    if ch == "X":
        mark_stairs(hero, maze["id"])
        above = upstairs(maze["id"])
        if above:
            hero["place"] = above
            back = maze_of(hero)
            if "D" in "".join(mazes.rows_of(above)):
                back["x"], back["y"], back["facing"] = door_landing(above)
                mazes.mark_visited(back, back["x"], back["y"])
            state["notice"] = "You climb back up."
        else:
            state["screen"] = "hub"
            state["cursor"] = 0
            state["notice"] = "You climb back to the waystation."
        bank(state)
        return True
    if ch == "B":
        bosses = {
            "mercury-2": ("cinder-warden", spawn_warden),
            "venus-3": ("veiled-countess", spawn_countess),
            "mars-3": ("dust-colossus", spawn_colossus),
            "jupiter-12": ("storm-king", spawn_king),
            "saturn-11": ("ringwright", spawn_ringwright),
            "uranus-7": ("sideways-oracle", spawn_oracle),
            "neptune-7": ("deep-choir-master", spawn_choirmaster),
            "pluto-2": ("the-exile", spawn_exile),
            "vigil-3": ("the-archivist", spawn_archivist),
        }
        boss_id, spawn = bosses.get(maze["id"], ("cinder-warden", spawn_warden))
        if boss_id not in hero["bosses"]:
            begin_fight(state, spawn())
            return True
        if maze["id"] == "venus-3":
            return fit_or_enter_earth(state)
        if maze["id"] == "vigil-3" and not hero.get("ending"):
            state["screen"] = "ending"
            state["cursor"] = 0
            return True
        state["notice"] = "The room is quiet now."
        return True
    if ch in PUZZLES:
        open_puzzle(state, ch)
        return True
    claimed = claim_square(state, ch)
    if claimed:
        bank(state)
        return True
    if ch in "TSOH":
        if hero.get("drake") == "with" and maze["id"].startswith("mars"):
            state["notice"] = "Drake: The dust remembers who climbed."
        else:
            state["notice"] = "The heat ticks. Nothing moves."
        return True
    if maze["id"].startswith("earth"):
        state["notice"] = "Pale light. Nothing hunts here."
        return True
    today = state_today(state)
    if fights_left(hero, today) <= 0:
        state["notice"] = DAY_MSG
        return True
    ambush = STEP_ENCOUNTER
    if hero.get("earth_item") == "Old Earth Compass" and hero.get("class_id") == "wedge":
        ambush = 20
    if state["rng"].randrange(100) >= ambush:
        if hero.get("drake") == "with" and maze["id"].startswith("mars") and state["rng"].randrange(4) == 0:
            state["notice"] = "Drake: The dust remembers who climbed."
        else:
            state["notice"] = "The heat ticks. Nothing moves."
        return True
    if not spend_fight(hero, today):
        state["notice"] = DAY_MSG
        return True
    pool = mazes.FLOORS[maze["id"]]["foes"]
    foe = spawn_enemy(enemy_by_id(pool[state["rng"].randrange(len(pool))]))
    begin_fight(state, foe)
    return True


def on_maze_key(state, code):
    maze = maze_of(state["hero"])
    if code in (KEY_UP, KEY_F):
        return step_forward(state)
    if code in (KEY_LEFT, KEY_Z):
        maze["facing"] = (maze["facing"] - 1) % 4
        state["notice"] = "Face " + mazes.FACING_NAME[maze["facing"]]
        return True
    if code in (KEY_RIGHT, KEY_C):
        maze["facing"] = (maze["facing"] + 1) % 4
        state["notice"] = "Face " + mazes.FACING_NAME[maze["facing"]]
        return True
    if code in (KEY_DOWN, KEY_X):
        maze["facing"] = (maze["facing"] + 2) % 4
        state["notice"] = "Face " + mazes.FACING_NAME[maze["facing"]]
        return True
    if code == KEY_S:
        found = search_square(state)
        if found in ("totem", "egg", "doubloon", "stone", "hatch", "lens", "cargo"):
            bank(state)
        return True
    if code == KEY_M:
        state["screen"] = "map"
        return True
    if code == KEY_ESC:
        state["screen"] = "hub"
        state["cursor"] = 0
        state["notice"] = "Back on the dock."
        bank(state)
        return True
    return False


def on_map_key(state, code):
    if code in (KEY_M, KEY_ESC) or code in CONFIRM_KEYS:
        state["screen"] = "maze"
        return True
    return False


def on_combat_key(state, code):
    if code == KEY_ESC:
        action = "run"
    else:
        delta = menu_delta(code)
        if delta:
            return move_cursor(state, delta, 4)
        if code not in CONFIRM_KEYS:
            return False
        action = ("attack", "defend", "run", "item")[state["cursor"]]
    logs, outcome = apply_combat(state["hero"], state["enemy"], action, state["rng"])
    for line in logs:
        push_log(state, line)
    if outcome == "continue":
        return True
    reward = state["enemy"].get("reward")
    state["enemy"] = None
    if outcome == "boss":
        if reward == "veil":
            grant_veil(state["hero"])
            show_banner(state, (
                "THE VEILED COUNTESS FALLS",
                "Venus portal key is yours.",
                "Relic: Veil Idol.",
                VEIL_LINE,
                RING_LINE,
                "Keys {} of {}.".format(len(state["hero"]["portal_keys"]), PORTAL_GOAL),
            ), "hub", "venus")
        elif reward == "tilt":
            grant_tilt(state["hero"])
            show_banner(state, (
                "THE SIDEWAYS ORACLE FALLS",
                "Uranus portal key is yours.",
                "Relic: Tilted Lens.",
                TILT_LINE,
                "Keys {} of {}.".format(len(state["hero"]["portal_keys"]), PORTAL_GOAL),
            ), "hub", "uranus")
        elif reward == "exile":
            grant_exile(state["hero"])
            show_banner(state, (
                "THE EXILE FALLS",
                "The Exile is Drake, rewritten as the lock.",
                "Drake warns: relics are lenses, not trophies.",
                EXILE_LINE,
                "Pluto portal key is yours.",
                "Relic: Exile's Name.",
                NAME_LINE,
                "Carved: {}.".format(state["hero"]["name"]),
                "Keys {} of {}.".format(len(state["hero"]["portal_keys"]), PORTAL_GOAL),
            ), "hub", "pluto")
        elif reward == "archive":
            grant_archivist(state["hero"])
            show_banner(state, (
                "THE ARCHIVIST FALLS",
                ARCHIVIST_LINE,
                "The shelves open on a choice.",
            ), "ending", "vigil")
        elif reward == "choir":
            grant_choir(state["hero"])
            show_banner(state, (
                "THE DEEP CHOIR-MASTER FALLS",
                "Neptune portal key is yours.",
                "Relic: Deep Choir.",
                CHOIR_LINE,
                "Keys {} of {}.".format(len(state["hero"]["portal_keys"]), PORTAL_GOAL),
            ), "hub", "neptune")
        elif reward == "ring":
            grant_ring(state["hero"])
            show_banner(state, (
                "THE RINGWRIGHT FALLS",
                "Saturn portal key is yours.",
                "Relic: Ring Seal.",
                RING_SEAL_LINE,
                "Keys {} of {}.".format(len(state["hero"]["portal_keys"]), PORTAL_GOAL),
            ), "hub", "saturn")
        elif reward == "storm":
            grant_storm(state["hero"])
            show_banner(state, (
                "THE STORM KING FALLS",
                "Jupiter portal key is yours.",
                "Relic: Storm Core.",
                STORM_LINE,
                "Keys {} of {}.".format(len(state["hero"]["portal_keys"]), PORTAL_GOAL),
            ), "hub", "jupiter")
        elif reward == "dust":
            grant_mars(state["hero"])
            show_banner(state, tragedy_lines(), "reliquary", "mars")
        else:
            grant_cinder(state["hero"])
            show_banner(state, (
                "THE CINDER WARDEN FALLS",
                "Mercury portal key is yours.",
                "Relic: Cinder Glyph.",
                RELIC_LINE,
                "Relics are watcher lenses.",
                "Together they form the Star Latch.",
                "Keys 1 of {}.".format(PORTAL_GOAL),
            ), "hub")
    elif outcome == "down":
        state["screen"] = "hub"
        state["cursor"] = 0
        state["notice"] = state["log"][-1] if state["log"] else "You drop."
    else:
        state["screen"] = "maze"
        state["cursor"] = 0
    bank(state)
    return True


def on_banner_key(state, code):
    if code in CONFIRM_KEYS or code == KEY_ESC:
        nxt = state.get("banner_next") or "maze"
        if nxt == "enter-mars":
            enter_floor(state["hero"], "mars-1")
            state["screen"] = "maze"
            state["cursor"] = 0
            state["notice"] = "Red dust. Drake walks at your shoulder."
            state["log"] = []
            return True
        if nxt == "reliquary":
            show_banner(state, reliquary_lines(state["hero"]), "hub", "mars")
            return True
        if nxt == "ending":
            state["screen"] = "ending"
            state["cursor"] = 0
            return True
        if nxt == "part2":
            state["screen"] = "part2"
            state["cursor"] = 0
            bank(state)
            return True
        if nxt == "vigil":
            state["screen"] = "vigil"
            state["cursor"] = highest_short(state["hero"], "vigil", 3) - 1
            return True
        state["screen"] = nxt
        state["cursor"] = 0
        keys = state["hero"].get("portal_keys", [])
        if state["screen"] == "hub" and "pluto" in keys:
            state["notice"] = SYSOP_LINE
        elif state["screen"] == "hub" and "neptune" in keys:
            state["notice"] = PLUTO_OPEN
        elif state["screen"] == "hub" and "uranus" in keys:
            state["notice"] = NEPTUNE_OPEN
        elif state["screen"] == "hub" and "saturn" in keys:
            state["notice"] = URANUS_OPEN
        elif state["screen"] == "hub" and "jupiter" in keys:
            state["notice"] = SATURN_OPEN
        elif state["screen"] == "hub" and "mars" in keys:
            state["notice"] = JUPITER_OPEN
        elif state["screen"] == "hub" and "venus" in keys:
            state["notice"] = MARS_OPEN
        elif state["screen"] == "hub" and "mercury" in keys:
            state["notice"] = "The Venus gate is lit."
        return True
    return False


def on_totem_key(state, code):
    if code in CONFIRM_KEYS or code == KEY_ESC:
        state["screen"] = "maze"
        state["notice"] = "The tiki totem is yours."
        return True
    return False


def on_key(state, code, shift=False, repeat=False):
    screen = state.get("screen")
    if screen == "name":
        return on_name_key(state, code, shift)
    if screen == "class":
        return on_class_key(state, code)
    if screen == "hub":
        return on_hub_key(state, code)
    if screen == "stats":
        return on_stats_key(state, code)
    if screen in ("floor", "maze"):
        return on_maze_key(state, code)
    if screen == "map":
        return on_map_key(state, code)
    if screen == "combat":
        return on_combat_key(state, code)
    if screen == "totem":
        return on_totem_key(state, code)
    if screen == "banner":
        return on_banner_key(state, code)
    if screen == "puzzle":
        return on_puzzle_key(state, code)
    if screen == "choice":
        return on_choice_key(state, code)
    if screen == "jupiter":
        return on_jupiter_key(state, code)
    if screen == "saturn":
        return on_saturn_key(state, code)
    if screen == "uranus":
        return on_ice_key(state, code, "uranus")
    if screen == "neptune":
        return on_ice_key(state, code, "neptune")
    if screen == "pluto":
        return on_short_key(state, code, "pluto", 2, "Charcoal dusk. The floor is frost.")
    if screen == "vigil":
        return on_short_key(state, code, "vigil", 3, "Indigo halls. The city is listening.")
    if screen == "ending":
        return on_ending_key(state, code)
    if screen == "part2":
        return on_part2_key(state, code)
    if screen == "message":
        return False
    return on_title_key(state, code)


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


def _read_fb_span(target, start, size):
    reader = getattr(target, "read", None)
    if reader is not None:
        target.seek(start)
        data = reader(size)
        if data is not None and len(data) == size:
            return bytearray(data)
    try:
        data = target[start:start + size]
    except Exception:
        return None
    if data is None or len(data) != size:
        return None
    return bytearray(data)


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
    row_bytes = width * pixel_bytes
    cache = {}

    def packed_pixel(index):
        key = (rgb[index], rgb[index + 1], rgb[index + 2])
        packed = cache.get(key)
        if packed is None:
            packed = pack_pixel(key[0], key[1], key[2], channels, bpp)
            cache[key] = packed
        return packed

    def pack_row(y):
        src = y * SCREEN_W * 3
        row = bytearray(row_bytes)
        pos = 0
        for x in range(width):
            packed = packed_pixel(src + x * 3)
            row[pos:pos + pixel_bytes] = packed
            pos += pixel_bytes
        return row

    if height <= 0 or width <= 0:
        return
    start = y0 * line + x0 * pixel_bytes
    end = (y0 + height - 1) * line + x0 * pixel_bytes + row_bytes
    if start < 0 or end > limit or row_bytes > line:
        raise OSError("framebuffer stride does not fit the screen")

    if x0 == 0:
        frame = bytearray(end - start)
        pad = line - row_bytes
        if pad:
            existing = _read_fb_span(target, start, len(frame))
            if existing is not None:
                frame[:] = existing
        for y in range(height):
            row = pack_row(y)
            offset = y * line
            frame[offset:offset + row_bytes] = row
        target.seek(start)
        target.write(frame)
        return

    for y in range(height):
        dest = (y0 + y) * line + x0 * pixel_bytes
        target.seek(dest)
        target.write(pack_row(y))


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

    def read(self, size):
        data = bytes(self.buf[self.pos:self.pos + size])
        self.pos += len(data)
        return data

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
    # Quit only on a finished ESC while the title is up. Anywhere else, ESC goes back.
    if state.get("screen") in (None, "title"):
        if held >= ESC_HOLD_SEC:
            state["quit"] = True
            return True
        return False
    return on_key(state, KEY_ESC)


# CSI arrows are ESC [ A/B/C/D. A lone ESC is not an arrow and is not a quit by itself.
_CSI_ARROW = {
    b"[A": "up", b"[B": "down", b"[C": "right", b"[D": "left",
    b"OA": "up", b"OB": "down", b"OC": "right", b"OD": "left",
}
_CODE_ARROW = {
    KEY_UP: "up", KEY_DOWN: "down", KEY_LEFT: "left", KEY_RIGHT: "right",
}
_ARROW_CODE = {"up": KEY_UP, "down": KEY_DOWN, "left": KEY_LEFT, "right": KEY_RIGHT}
_IGNORE_CODES = {KEY_SYM, KEY_FN, 464}


class InputDecoder:
    """Turn evdev codes or ANSI arrow bytes into actions. Unknown input is ignored."""

    def __init__(self):
        self.buf = bytearray()

    def feed_bytes(self, data):
        self.buf.extend(data)
        actions = []
        while self.buf:
            if self.buf[0] != 27:
                del self.buf[0]
                continue
            if len(self.buf) < 2:
                break
            if self.buf[1] not in (ord("["), ord("O")):
                del self.buf[0]
                actions.append("esc")
                continue
            if len(self.buf) < 3:
                break
            arrow = _CSI_ARROW.get(bytes(self.buf[1:3]))
            del self.buf[:3]
            if arrow:
                actions.append(arrow)
        return actions

    def flush(self):
        if bytes(self.buf) == b"\x1b":
            self.buf.clear()
            return ["esc"]
        self.buf.clear()
        return []

    def feed_event(self, code, value):
        if value not in (1, 2):
            return []
        if code in _IGNORE_CODES or code in SHIFT_KEYS:
            return []
        if code in _CODE_ARROW:
            return [_CODE_ARROW[code]]
        if code == KEY_ESC:
            return ["esc"]
        known = (
            code in LETTERS or code in DIGITS or code in SYM
            or code in CONFIRM_KEYS or code in DELETE_KEYS
            or code in (KEY_S, KEY_M, KEY_SPACE)
        )
        if known:
            return [("key", code)]
        return []


def apply_actions(state, actions, shift=False, repeat=False):
    changed = False
    for action in actions:
        if action == "esc":
            changed = apply_esc(state, 0) or changed
            continue
        if action in _ARROW_CODE:
            changed = on_key(state, _ARROW_CODE[action], shift, repeat) or changed
            continue
        if isinstance(action, tuple) and action[0] == "key":
            changed = on_key(state, action[1], shift, repeat) or changed
    return changed


def write_crash():
    import traceback

    path = os.path.join(os.path.dirname(save_file_path()), "crash.log")
    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            text = traceback.format_exc()
            fh.write(text if text.endswith("\n") else text + "\n")
    except OSError:
        pass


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
    state["screen"] = "message"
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
        decoder = InputDecoder()
        while not state["quit"]:
            try:
                ready, _, _ = select.select([kb["fd"]], [], [], 0.25)
            except InterruptedError:
                continue
            changed = False
            try:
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
                                if state.get("screen") in (None, "title"):
                                    state["quit"] = True
                            continue
                        changed = apply_actions(
                            state, decoder.feed_event(code, value), bool(shifts), value == 2,
                        ) or changed
                if changed and not state["quit"]:
                    present(info, render(state))
            except Exception:
                write_crash()
                state["quit"] = True
                return 1
        return 0
    finally:
        try:
            bank(state)
        except OSError:
            pass
        if info is not None:
            try:
                blank_framebuffer(info)
            except OSError:
                pass
            close_framebuffer(info)
        close_keyboard(kb)


SHOTS = ("title.png", "hub.png", "corridor.png", "boss.png", "jupiter.png", "totem.png")


def _shot_hero():
    hero = make_hero("Nyx", "wedge", "2026-12-08")
    hero["fights_used"] = 2
    return hero


def dump_screenshots(directory):
    os.makedirs(directory, exist_ok=True)
    title = render(new_state())
    write_png(os.path.join(directory, "title.png"), title)

    hub = new_state()
    hub["screen"] = "hub"
    hub["hero"] = _shot_hero()
    grant_cinder(hub["hero"])
    grant_veil(hub["hero"])
    hub["today"] = "2026-12-08"
    hub["cursor"] = hub_items(hub["hero"]).index("Mars portal")
    write_png(os.path.join(directory, "hub.png"), render(hub))

    corridor = _posed("venus-1", 4, 2, 1, "Yellow haze. The walls sweat.")
    write_png(os.path.join(directory, "corridor.png"), render(corridor))

    boss = new_state()
    boss["hero"] = _shot_hero()
    enter_floor(boss["hero"], "jupiter-12")
    boss["today"] = "2026-12-08"
    boss["screen"] = "combat"
    boss["enemy"] = spawn_king()
    boss["log"] = ["THE STORM KING fills the eye of the storm."]
    write_png(os.path.join(directory, "boss.png"), render(boss))

    jupiter = _posed("jupiter-1", 4, 2, 1, "Banded wind. The floor hums.")
    write_png(os.path.join(directory, "jupiter.png"), render(jupiter))

    totem = new_state()
    totem["screen"] = "totem"
    totem["hero"] = _shot_hero()
    write_png(os.path.join(directory, "totem.png"), render(totem))
    return title


PROOFS = (
    "floor2-corridor.png",
    "red-dragon.png",
    "cinder-warden.png",
    "cinder-glyph.png",
    "venus-portal.png",
    "venus-corridor.png",
    "venus-fight.png",
    "veiled-countess.png",
    "veil-idol.png",
    "mars-drake.png",
    "mars-corridor.png",
    "mars-fight.png",
    "mars-hatch.png",
    "dust-colossus.png",
    "mars-tragedy.png",
    "red-reliquary.png",
    "earth-unlock.png",
    "earth-corridor.png",
    "earth-puzzle.png",
    "earth-item-choice.png",
    "home-lens.png",
    "jupiter-portal.png",
    "jupiter-corridor.png",
    "jupiter-fight.png",
    "storm-king.png",
    "storm-core.png",
    "saturn-portal.png",
    "saturn-corridor.png",
    "saturn-fight.png",
    "saturn-cargo-pod.png",
    "ringwright.png",
    "ring-seal.png",
    "uranus-corridor.png",
    "sideways-oracle.png",
    "tilted-lens.png",
    "neptune-corridor.png",
    "deep-choir-master.png",
    "deep-choir.png",
    "pluto-corridor.png",
    "exile-drake.png",
    "exiles-name.png",
    "vigil-corridor.png",
    "archivist.png",
    "ending-choices.png",
    "part-2.png",
)


def _posed(floor_id, x, y, facing, notice):
    hero = _shot_hero()
    enter_floor(hero, floor_id)
    maze = maze_of(hero)
    maze["x"], maze["y"], maze["facing"] = x, y, facing
    mazes.mark_visited(maze, x, y)
    state = new_state()
    state["hero"] = hero
    state["screen"] = "maze"
    state["today"] = "2026-12-08"
    state["notice"] = notice
    return state


def dump_proofs(directory):
    os.makedirs(directory, exist_ok=True)
    hall = _posed("mercury-2", 3, 3, 1, "Heat in the upper halls.")
    write_png(os.path.join(directory, "floor2-corridor.png"), render(hall))

    egg = new_state()
    egg["hero"] = _shot_hero()
    egg["today"] = "2026-12-08"
    show_banner(egg, (
        "A CAVE DEAD END",
        "A warrior sits against the rock,",
        "a wooden sword across the knees.",
        "The sign reads:",
        EGG_LINE,
    ), "maze")
    write_png(os.path.join(directory, "red-dragon.png"), render(egg))

    fight = new_state()
    fight["screen"] = "combat"
    fight["hero"] = _shot_hero()
    fight["today"] = "2026-12-08"
    fight["enemy"] = spawn_warden()
    fight["log"] = [WARDEN_LINE]
    write_png(os.path.join(directory, "cinder-warden.png"), render(fight))

    relic = new_state()
    relic["hero"] = _shot_hero()
    grant_cinder(relic["hero"])
    show_banner(relic, (
        "THE CINDER WARDEN FALLS",
        "Mercury portal key is yours.",
        "Relic: Cinder Glyph.",
        RELIC_LINE,
        "Relics are watcher lenses.",
        "Together they form the Star Latch.",
        "Keys 1 of {}.".format(PORTAL_GOAL),
    ), "hub")
    write_png(os.path.join(directory, "cinder-glyph.png"), render(relic))

    hub = new_state()
    hub["screen"] = "hub"
    hub["hero"] = _shot_hero()
    grant_cinder(hub["hero"])
    hub["today"] = "2026-12-08"
    hub["cursor"] = hub_items(hub["hero"]).index("Venus portal")
    hub["notice"] = VENUS_OPEN
    write_png(os.path.join(directory, "venus-portal.png"), render(hub))

    haze = _posed("venus-1", 3, 1, 1, "Yellow haze. The walls sweat.")
    write_png(os.path.join(directory, "venus-corridor.png"), render(haze))

    mite = new_state()
    mite["hero"] = _shot_hero()
    enter_floor(mite["hero"], "venus-1")
    mite["today"] = "2026-12-08"
    mite["screen"] = "combat"
    mite["enemy"] = spawn_enemy(enemy_by_id("lamprey"))
    mite["log"] = ["A Cloud Lamprey stirs."]
    write_png(os.path.join(directory, "venus-fight.png"), render(mite))

    countess = new_state()
    countess["hero"] = _shot_hero()
    enter_floor(countess["hero"], "venus-3")
    countess["today"] = "2026-12-08"
    countess["screen"] = "combat"
    countess["enemy"] = spawn_countess()
    countess["log"] = [COUNTESS_LINE]
    write_png(os.path.join(directory, "veiled-countess.png"), render(countess))

    idol = new_state()
    idol["hero"] = _shot_hero()
    grant_cinder(idol["hero"])
    grant_veil(idol["hero"])
    show_banner(idol, (
        "THE VEILED COUNTESS FALLS",
        "Venus portal key is yours.",
        "Relic: Veil Idol.",
        VEIL_LINE,
        RING_LINE,
        "Keys {} of {}.".format(len(idol["hero"]["portal_keys"]), PORTAL_GOAL),
    ), "hub", "venus")
    write_png(os.path.join(directory, "veil-idol.png"), render(idol))

    dock = new_state()
    dock["screen"] = "hub"
    dock["hero"] = _shot_hero()
    grant_cinder(dock["hero"])
    grant_veil(dock["hero"])
    dock["today"] = "2026-12-08"
    dock["cursor"] = hub_items(dock["hero"]).index("Mars portal")
    dock["notice"] = "Drake offers to climb with you."
    write_png(os.path.join(directory, "mars-drake.png"), render(dock))

    rust = _posed("mars-1", 3, 1, 1, "Red dust. Drake walks at your shoulder.")
    rust["hero"]["drake"] = "with"
    write_png(os.path.join(directory, "mars-corridor.png"), render(rust))

    jackal = new_state()
    jackal["hero"] = _shot_hero()
    jackal["hero"]["drake"] = "with"
    enter_floor(jackal["hero"], "mars-1")
    jackal["today"] = "2026-12-08"
    jackal["screen"] = "combat"
    jackal["enemy"] = spawn_enemy(enemy_by_id("jackal"))
    jackal["log"] = ["A Rust Jackal stirs.", "Drake nicks them for 2."]
    write_png(os.path.join(directory, "mars-fight.png"), render(jackal))

    hatch = new_state()
    hatch["hero"] = _shot_hero()
    hatch["hero"]["earth_clue"] = True
    hatch["hero"]["items"] = ["Half Star-Ring"]
    show_banner(hatch, (
        "A BURIED HATCH",
        "Half a star-ring, etched (Venus sign).",
        "It fits an empty ring back on Venus.",
    ), "maze", "mars")
    write_png(os.path.join(directory, "mars-hatch.png"), render(hatch))

    colossus = new_state()
    colossus["hero"] = _shot_hero()
    colossus["hero"]["drake"] = "with"
    enter_floor(colossus["hero"], "mars-3")
    colossus["today"] = "2026-12-08"
    colossus["screen"] = "combat"
    colossus["enemy"] = spawn_colossus()
    colossus["log"] = [COLOSSUS_LINE]
    write_png(os.path.join(directory, "dust-colossus.png"), render(colossus))

    loss = new_state()
    loss["hero"] = _shot_hero()
    grant_cinder(loss["hero"])
    grant_veil(loss["hero"])
    grant_mars(loss["hero"])
    show_banner(loss, tragedy_lines(), "reliquary", "mars")
    write_png(os.path.join(directory, "mars-tragedy.png"), render(loss))

    book = new_state()
    book["hero"] = _shot_hero()
    grant_cinder(book["hero"])
    grant_veil(book["hero"])
    grant_mars(book["hero"])
    show_banner(book, reliquary_lines(book["hero"]), "hub", "mars")
    write_png(os.path.join(directory, "red-reliquary.png"), render(book))

    opened = new_state()
    opened["hero"] = _shot_hero()
    opened["hero"]["star_ring_socket"] = "open"
    opened["hero"]["earth_unlocked"] = True
    show_banner(opened, (
        "THE RING OPENS",
        "You fit the half star-ring.",
        "The empty socket takes it.",
        "A hidden way to Earth stands open.",
    ), "maze", "venus")
    write_png(os.path.join(directory, "earth-unlock.png"), render(opened))

    walk = _posed("earth-1", 4, 1, 1, "Pale light. The ruin is quiet.")
    write_png(os.path.join(directory, "earth-corridor.png"), render(walk))

    shrine = new_state()
    shrine["hero"] = _shot_hero()
    enter_floor(shrine["hero"], "earth-1")
    open_puzzle(shrine, "A")
    shrine["cursor"] = 1
    write_png(os.path.join(directory, "earth-puzzle.png"), render(shrine))

    pick = new_state()
    pick["hero"] = _shot_hero()
    pick["hero"]["earth_item"] = "Anchor Stone"
    pick["pending_item"] = "Seed of Glass"
    pick["screen"] = "choice"
    pick["cursor"] = 0
    write_png(os.path.join(directory, "earth-item-choice.png"), render(pick))

    lens = new_state()
    lens["hero"] = _shot_hero()
    lens["hero"]["home_lens"] = True
    show_banner(lens, (
        "THE HOME LENS",
        "The ninth piece of the Star Latch.",
        LENS_LINE,
    ), "maze", "earth")
    write_png(os.path.join(directory, "home-lens.png"), render(lens))

    gate = new_state()
    gate["screen"] = "hub"
    gate["hero"] = _shot_hero()
    grant_cinder(gate["hero"])
    grant_veil(gate["hero"])
    grant_mars(gate["hero"])
    gate["today"] = "2026-12-08"
    gate["cursor"] = hub_items(gate["hero"]).index("Jupiter portal")
    gate["notice"] = JUPITER_OPEN
    write_png(os.path.join(directory, "jupiter-portal.png"), render(gate))

    bands = _posed("jupiter-1", 4, 2, 1, "Banded wind. The floor hums.")
    write_png(os.path.join(directory, "jupiter-corridor.png"), render(bands))

    mote = new_state()
    mote["hero"] = _shot_hero()
    enter_floor(mote["hero"], "jupiter-1")
    mote["today"] = "2026-12-08"
    mote["screen"] = "combat"
    mote["enemy"] = spawn_enemy(enemy_by_id("squall"))
    mote["log"] = ["A Squall Mote stirs."]
    write_png(os.path.join(directory, "jupiter-fight.png"), render(mote))

    king = new_state()
    king["hero"] = _shot_hero()
    enter_floor(king["hero"], "jupiter-12")
    king["today"] = "2026-12-08"
    king["screen"] = "combat"
    king["enemy"] = spawn_king()
    king["log"] = ["THE STORM KING fills the eye of the storm."]
    write_png(os.path.join(directory, "storm-king.png"), render(king))

    core = new_state()
    core["hero"] = _shot_hero()
    grant_cinder(core["hero"])
    grant_veil(core["hero"])
    grant_mars(core["hero"])
    grant_storm(core["hero"])
    show_banner(core, (
        "THE STORM KING FALLS",
        "Jupiter portal key is yours.",
        "Relic: Storm Core.",
        STORM_LINE,
        "Keys {} of {}.".format(len(core["hero"]["portal_keys"]), PORTAL_GOAL),
    ), "hub", "jupiter")
    write_png(os.path.join(directory, "storm-core.png"), render(core))

    ringgate = new_state()
    ringgate["screen"] = "hub"
    ringgate["hero"] = _shot_hero()
    grant_cinder(ringgate["hero"])
    grant_veil(ringgate["hero"])
    grant_mars(ringgate["hero"])
    grant_storm(ringgate["hero"])
    ringgate["today"] = "2026-12-08"
    ringgate["cursor"] = hub_items(ringgate["hero"]).index("Saturn portal")
    ringgate["notice"] = SATURN_OPEN
    write_png(os.path.join(directory, "saturn-portal.png"), render(ringgate))

    rings = _posed("saturn-1", 4, 2, 1, "Pale rings. The floor is quiet wind.")
    write_png(os.path.join(directory, "saturn-corridor.png"), render(rings))

    shard = new_state()
    shard["hero"] = _shot_hero()
    enter_floor(shard["hero"], "saturn-1")
    shard["today"] = "2026-12-08"
    shard["screen"] = "combat"
    shard["enemy"] = spawn_enemy(enemy_by_id("shard"))
    shard["log"] = ["A Ring Shard stirs."]
    write_png(os.path.join(directory, "saturn-fight.png"), render(shard))

    podshot = new_state()
    podshot["hero"] = _shot_hero()
    show_banner(podshot, (
        "A BATTERED CARGO POD",
        CARGO_LINE,
    ), "maze", "saturn")
    write_png(os.path.join(directory, "saturn-cargo-pod.png"), render(podshot))

    wrightshot = new_state()
    wrightshot["hero"] = _shot_hero()
    enter_floor(wrightshot["hero"], "saturn-11")
    wrightshot["today"] = "2026-12-08"
    wrightshot["screen"] = "combat"
    wrightshot["enemy"] = spawn_ringwright()
    wrightshot["log"] = ["THE RINGWRIGHT turns the rings toward you."]
    write_png(os.path.join(directory, "ringwright.png"), render(wrightshot))

    seal = new_state()
    seal["hero"] = _shot_hero()
    grant_cinder(seal["hero"])
    grant_veil(seal["hero"])
    grant_mars(seal["hero"])
    grant_storm(seal["hero"])
    grant_ring(seal["hero"])
    show_banner(seal, (
        "THE RINGWRIGHT FALLS",
        "Saturn portal key is yours.",
        "Relic: Ring Seal.",
        RING_SEAL_LINE,
        "Keys {} of {}.".format(len(seal["hero"]["portal_keys"]), PORTAL_GOAL),
    ), "hub", "saturn")
    write_png(os.path.join(directory, "ring-seal.png"), render(seal))

    ice = _posed("uranus-1", 4, 2, 1, "Pale ice. The floor leans.")
    write_png(os.path.join(directory, "uranus-corridor.png"), render(ice))

    oracle = new_state()
    oracle["hero"] = _shot_hero()
    enter_floor(oracle["hero"], "uranus-7")
    oracle["today"] = "2026-12-08"
    oracle["screen"] = "combat"
    oracle["enemy"] = spawn_oracle()
    oracle["log"] = ["THE SIDEWAYS ORACLE turns the sky on its side."]
    write_png(os.path.join(directory, "sideways-oracle.png"), render(oracle))

    lens = new_state()
    lens["hero"] = _shot_hero()
    grant_cinder(lens["hero"])
    grant_veil(lens["hero"])
    grant_mars(lens["hero"])
    grant_storm(lens["hero"])
    grant_ring(lens["hero"])
    grant_tilt(lens["hero"])
    show_banner(lens, (
        "THE SIDEWAYS ORACLE FALLS",
        "Uranus portal key is yours.",
        "Relic: Tilted Lens.",
        TILT_LINE,
        "Keys {} of {}.".format(len(lens["hero"]["portal_keys"]), PORTAL_GOAL),
    ), "hub", "uranus")
    write_png(os.path.join(directory, "tilted-lens.png"), render(lens))

    deep = _posed("neptune-1", 4, 2, 1, "Deep cobalt. The floor sings.")
    write_png(os.path.join(directory, "neptune-corridor.png"), render(deep))

    choir = new_state()
    choir["hero"] = _shot_hero()
    enter_floor(choir["hero"], "neptune-7")
    choir["today"] = "2026-12-08"
    choir["screen"] = "combat"
    choir["enemy"] = spawn_choirmaster()
    choir["log"] = ["THE DEEP CHOIR-MASTER begins the old song."]
    write_png(os.path.join(directory, "deep-choir-master.png"), render(choir))

    song = new_state()
    song["hero"] = _shot_hero()
    grant_cinder(song["hero"])
    grant_veil(song["hero"])
    grant_mars(song["hero"])
    grant_storm(song["hero"])
    grant_ring(song["hero"])
    grant_tilt(song["hero"])
    grant_choir(song["hero"])
    show_banner(song, (
        "THE DEEP CHOIR-MASTER FALLS",
        "Neptune portal key is yours.",
        "Relic: Deep Choir.",
        CHOIR_LINE,
        "Keys {} of {}.".format(len(song["hero"]["portal_keys"]), PORTAL_GOAL),
    ), "hub", "neptune")
    write_png(os.path.join(directory, "deep-choir.png"), render(song))

    frost = _posed("pluto-1", 4, 2, 1, "Charcoal dusk. The floor is frost.")
    write_png(os.path.join(directory, "pluto-corridor.png"), render(frost))

    exile = new_state()
    exile["hero"] = _shot_hero()
    enter_floor(exile["hero"], "pluto-2")
    exile["today"] = "2026-12-08"
    exile["screen"] = "combat"
    exile["enemy"] = spawn_exile()
    exile["log"] = ["THE EXILE wears a climber's outline."]
    write_png(os.path.join(directory, "exile-drake.png"), render(exile))

    named = new_state()
    named["hero"] = _shot_hero()
    grant_cinder(named["hero"])
    grant_veil(named["hero"])
    grant_mars(named["hero"])
    grant_storm(named["hero"])
    grant_ring(named["hero"])
    grant_tilt(named["hero"])
    grant_choir(named["hero"])
    grant_exile(named["hero"])
    show_banner(named, (
        "THE EXILE FALLS",
        "The Exile is Drake, rewritten as the lock.",
        "Drake warns: relics are lenses, not trophies.",
        EXILE_LINE,
        "Pluto portal key is yours.",
        "Relic: Exile's Name.",
        NAME_LINE,
        "Carved: {}.".format(named["hero"]["name"]),
        "Keys {} of {}.".format(len(named["hero"]["portal_keys"]), PORTAL_GOAL),
    ), "hub", "pluto")
    write_png(os.path.join(directory, "exiles-name.png"), render(named))

    city = _posed("vigil-1", 4, 2, 1, "Indigo halls. The city is listening.")
    write_png(os.path.join(directory, "vigil-corridor.png"), render(city))

    keeper = new_state()
    keeper["hero"] = _shot_hero()
    enter_floor(keeper["hero"], "vigil-3")
    keeper["today"] = "2026-12-08"
    keeper["screen"] = "combat"
    keeper["enemy"] = spawn_archivist()
    keeper["log"] = [ARCHIVIST_LINE]
    write_png(os.path.join(directory, "archivist.png"), render(keeper))

    pick = new_state()
    pick["hero"] = _shot_hero()
    pick["screen"] = "ending"
    pick["cursor"] = 0
    write_png(os.path.join(directory, "ending-choices.png"), render(pick))

    sequel = new_state()
    sequel["hero"] = _shot_hero()
    sequel["screen"] = "part2"
    write_png(os.path.join(directory, "part-2.png"), render(sequel))


def png_size(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or data[12:16] != b"IHDR":
        raise AssertionError("not a png")
    return struct.unpack(">II", data[16:24])


def _assert_store():
    root = os.path.dirname(HERE)
    manifest = json.load(open(os.path.join(root, "app-builder.json"), encoding="utf-8"))
    assert manifest["package_name"] == "sol-ascent"
    assert manifest["version"] == "1.0.2-1"
    assert manifest["bin_name"] == "sol-ascent"
    store = manifest["store"]
    assert len(store["summary"].strip()) <= 80
    assert store["license"] == "MIT"
    assert store["categories"] == ["Games"]
    assert store["share_code"] == "SOLA"
    assert store["author"]["display_name"] == "Pickcurious"
    assert store["author"]["github"] == "Pickcurious"
    assert store.get("source_repo") == "https://github.com/Pickcurious/sol-ascent"
    assert store["icon"] == "assets/sol-ascent.png"
    assert store["screenshots"] == ["screenshots/" + name for name in SHOTS]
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

    def blit_rgb_reference(dest, pixels, fb):
        width = min(SCREEN_W, fb["xres"])
        height = min(SCREEN_H, fb["yres"])
        x0 = fb["xoffset"] + max(0, (fb["xres"] - SCREEN_W) // 2)
        y0 = fb["yoffset"] + max(0, (fb["yres"] - SCREEN_H) // 2)
        pixel_bytes = fb["bpp"] // 8
        row = bytearray(width * pixel_bytes)
        for y in range(height):
            src = y * SCREEN_W * 3
            pos = 0
            for x in range(width):
                i = src + x * 3
                packed = pack_pixel(pixels[i], pixels[i + 1], pixels[i + 2], fb["channels"], fb["bpp"])
                row[pos:pos + pixel_bytes] = packed
                pos += pixel_bytes
            dest.seek((y0 + y) * fb["line_length"] + x0 * pixel_bytes)
            dest.write(row)

    class CountingTarget:
        def __init__(self, inner):
            self.inner = inner
            self.writes = 0

        def seek(self, pos):
            return self.inner.seek(pos)

        def read(self, size):
            return self.inner.read(size)

        def write(self, data):
            self.writes += 1
            return self.inner.write(data)

    frame = render(new_state())
    expected = MemoryTarget(info["smem_len"])
    blit_rgb_reference(expected, frame.buf, info)
    counted = CountingTarget(MemoryTarget(info["smem_len"]))
    blit_rgb(counted, frame.buf, info)
    assert counted.writes == 1
    assert counted.inner.buf == expected.buf

    import io
    import time
    bio = io.BytesIO(b"\x00" * info["smem_len"])
    bio_counted = CountingTarget(bio)
    blit_rgb(bio_counted, frame.buf, info)
    assert bio_counted.writes == 1
    assert bio.getvalue() == bytes(expected.buf)

    padded = dict(info)
    padded["line_length"] = 320 * 2 + 8
    padded["smem_len"] = padded["line_length"] * 170
    padded_expected = MemoryTarget(padded["smem_len"])
    padded_expected.buf[:] = b"\x11" * padded["smem_len"]
    blit_rgb_reference(padded_expected, frame.buf, padded)
    padded_counted = CountingTarget(MemoryTarget(padded["smem_len"]))
    padded_counted.inner.buf[:] = b"\x11" * padded["smem_len"]
    blit_rgb(padded_counted, frame.buf, padded)
    assert padded_counted.writes == 1
    assert padded_counted.inner.buf == padded_expected.buf

    wide = dict(info)
    wide["xres"] = 400
    wide["line_length"] = 400 * 2
    wide["smem_len"] = 400 * 170 * 2
    wide_expected = MemoryTarget(wide["smem_len"])
    blit_rgb_reference(wide_expected, frame.buf, wide)
    wide_got = MemoryTarget(wide["smem_len"])
    blit_rgb(wide_got, frame.buf, wide)
    assert wide_got.buf == wide_expected.buf

    started = time.perf_counter()
    blit_rgb(MemoryTarget(info["smem_len"]), frame.buf, info)
    packed_s = time.perf_counter() - started
    assert packed_s < 0.25, packed_s
    self_test.blit_seconds = packed_s

    icon = draw_icon()
    assert png_size(icon.png()) == (256, 256)

    assert strike_damage(10, 3, 2) == 9
    assert strike_damage(2, 10, 0) == 1
    assert incoming_damage(5, 2, 1, False) == 4
    assert incoming_damage(5, 2, 1, True) == 2
    assert incoming_damage(2, 8, 0, False) == 0
    stats = {(spec["hp"], spec["atk"], spec["def"], spec["gold"]) for spec in CLASSES}
    assert len(stats) == 4
    assert [spec["id"] for spec in CLASSES] == ["vanguard", "engineer", "palmer", "wedge"]
    for spec in CLASSES:
        assert len(spec["story"]) == 2
        assert all(len(line) <= COLS - 2 for line in spec["story"])
    assert len(DOOR_MSG) <= COLS - 2
    rows = mazes.MERCURY_1
    assert len(rows) == 8 and all(len(row) == 8 for row in rows)
    start = mazes.find_char("mercury-1", "S")
    seen = set()
    stack = [start]
    while stack:
        cx, cy = stack.pop()
        if (cx, cy) in seen:
            continue
        seen.add((cx, cy))
        for facing in range(4):
            nx, ny = mazes.neighbor(cx, cy, facing)
            if not mazes.blocks(mazes.tile("mercury-1", nx, ny)):
                stack.append((nx, ny))
    assert mazes.find_char("mercury-1", "T") in seen
    assert mazes.find_char("mercury-1", "X") in seen
    door = mazes.find_char("mercury-1", "D")
    assert any(
        (door[0] + ox, door[1] + oy) in seen
        for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1))
    )
    fresh = mazes.fresh("mercury-1")
    assert (fresh["x"], fresh["y"], fresh["facing"]) == (1, 1, 1)
    for enemy in ENEMIES:
        lines = portrait_lines(enemy)
        assert lines
        assert all(len(line) <= COLS for line in lines)
    assert len(portrait_lines(enemy_by_id("scarab"))) >= 4
    assert enemy_by_id("hound")["atk"] > enemy_by_id("scarab")["atk"]
    assert len(mazes.MERCURY_2) == 10 and all(len(row) == 10 for row in mazes.MERCURY_2)
    seen2 = set()
    stack = [mazes.find_char("mercury-2", "S")]
    while stack:
        cx, cy = stack.pop()
        if (cx, cy) in seen2 or mazes.blocks(mazes.tile("mercury-2", cx, cy)):
            continue
        seen2.add((cx, cy))
        for facing in range(4):
            stack.append(mazes.neighbor(cx, cy, facing, 1, 0))
    for mark in "XTWGOB":
        spot = mazes.find_char("mercury-2", mark)
        assert spot in seen2, mark
        opens = [
            mazes.neighbor(spot[0], spot[1], facing, 1, 0)
            for facing in range(4)
            if not mazes.blocks(mazes.tile("mercury-2", *mazes.neighbor(spot[0], spot[1], facing, 1, 0)))
        ]
        if mark in "WGOB":
            assert len(opens) == 1, (mark, opens)
    assert RELIC_LINE == "The portals were built and placed, not found."
    assert EGG_LINE == "THE RED DRAGON ATE MY LUNCH"

    class Seq:
        def __init__(self, values):
            self.values = list(values)

        def randrange(self, n):
            value = self.values.pop(0)
            assert 0 <= value < n
            return value

    palmer = make_hero("Nyx", "palmer", "2026-12-08")
    palmer["xp"] = 18
    rat = {"name": "Quicksilver Rat", "hp": 5, "max_hp": 5, "atk": 4, "def": 0, "xp": 6, "gold": 4, "art": ()}
    logs, outcome = apply_combat(palmer, rat, "attack", Seq([0]))
    assert outcome == "win" and rat["hp"] == 0
    assert palmer["level"] == 2 and palmer["xp"] == 4
    assert palmer["atk"] == 12 and palmer["max_hp"] == 19
    assert palmer["gold"] == 22
    assert any("Level 2" in line for line in logs)

    tank = make_hero("Nyx", "vanguard", "2026-12-08")
    brute = {"name": "Brass Scarab", "hp": 30, "max_hp": 30, "atk": 9, "def": 0, "xp": 1, "gold": 1, "art": ()}
    _logs, outcome = apply_combat(tank, brute, "defend", Seq([2]))
    assert outcome == "continue" and tank["hp"] == 30

    thief = make_hero("Nyx", "wedge", "2026-12-08")
    _logs, outcome = apply_combat(thief, brute, "run", Seq([10]))
    assert outcome == "flee"
    _logs, outcome = apply_combat(thief, brute, "run", Seq([90, 0]))
    assert outcome == "continue"
    hurt = make_hero("Nyx", "vanguard", "2026-12-08")
    hurt["hp"] = 10
    hurt["tonics"] = 1
    weak = {"name": "Cinder Wisp", "hp": 20, "max_hp": 20, "atk": 1, "def": 0, "xp": 1, "gold": 1, "art": ()}
    _logs, outcome = apply_combat(hurt, weak, "item", Seq([0]))
    assert outcome == "continue" and hurt["tonics"] == 0 and hurt["hp"] == 18

    day = make_hero("Nyx", "engineer", "2026-12-08")
    for _ in range(DAILY_FIGHTS):
        assert spend_fight(day, "2026-12-08")
    assert fights_left(day, "2026-12-08") == 0
    assert spend_fight(day, "2026-12-08") is False
    assert fights_left(day, "2026-12-09") == DAILY_FIGHTS
    assert spend_fight(day, "2026-12-09")
    assert fights_left(day, "2026-12-09") == DAILY_FIGHTS - 1
    assert day["fight_date"] == "2026-12-09"

    seeker = make_hero("Nyx", "engineer", "2026-12-08")
    maze_of(seeker)["x"], maze_of(seeker)["y"] = 2, 1
    quiet = new_state()
    quiet["hero"] = seeker
    quiet["screen"] = "maze"
    assert search_square(quiet) == "nothing"
    tx, ty = mazes.find_char("mercury-1", "T")
    maze_of(seeker)["x"], maze_of(seeker)["y"] = tx, ty
    assert search_square(quiet) == "totem" and seeker["totems"] == ["mercury-1"]
    quiet["screen"] = "maze"
    assert search_square(quiet) == "already"
    warden = spawn_warden()
    guard = make_hero("Nyx", "vanguard", "2026-12-08")
    _logs, outcome = apply_combat(guard, warden, "attack", Seq([0, 0]))
    assert outcome == "continue" and warden["charging"] is False
    _logs, outcome = apply_combat(guard, warden, "attack", Seq([0]))
    assert warden["charging"] is True and any("sun" in line for line in _logs)
    before = guard["hp"]
    _logs, outcome = apply_combat(guard, warden, "defend", Seq([0]))
    assert outcome == "continue" and warden["charging"] is False and guard["hp"] < before
    assert any("CINDER FLASH" in line for line in _logs)
    weak_boss = spawn_warden()
    weak_boss["hp"] = 1
    _logs, outcome = apply_combat(guard, weak_boss, "attack", Seq([0]))
    assert outcome == "boss"
    grant_cinder(guard)
    grant_cinder(guard)
    assert guard["portal_keys"] == ["mercury"]
    assert guard["relics"] == ["cinder-glyph"]
    assert guard["bosses"] == ["cinder-warden"]
    lady = spawn_countess()
    noble = make_hero("Nyx", "vanguard", "2026-12-08")
    _logs, outcome = apply_combat(noble, lady, "attack", Seq([0, 0]))
    assert outcome == "continue" and lady["charging"] is False
    _logs, outcome = apply_combat(noble, lady, "attack", Seq([0]))
    assert lady["charging"] is True and any("veil" in line.lower() for line in _logs)
    defense = noble["def"]
    _logs, outcome = apply_combat(noble, lady, "defend", Seq([0]))
    assert lady["acid_left"] == 1 and noble["def"] == defense - 1
    assert any("ACID VEIL" in line for line in _logs)
    _logs, outcome = apply_combat(noble, lady, "attack", Seq([0, 0]))
    assert lady["acid_left"] == 0 and any("bites again" in line for line in _logs)
    grant_veil(noble)
    grant_veil(noble)
    assert noble["portal_keys"] == ["venus"]
    assert noble["relics"] == ["veil-idol"]
    assert noble["star_ring_socket"] == "empty"
    assert VEIL_LINE == "They were hidden on purpose, so only the stubborn would climb."
    for floor_id, marks in (
        ("venus-1", "XTGOD"),
        ("venus-2", "XTGD"),
        ("venus-3", "XTB"),
    ):
        rows = mazes.rows_of(floor_id)
        assert len(rows) == len(rows[0])
        seen_v = set()
        stack = [mazes.find_char(floor_id, "S")]
        while stack:
            cx, cy = stack.pop()
            if (cx, cy) in seen_v or mazes.blocks(mazes.tile(floor_id, cx, cy)):
                continue
            seen_v.add((cx, cy))
            for facing in range(4):
                stack.append(mazes.neighbor(cx, cy, facing, 1, 0))
        for mark in marks:
            spot = mazes.find_char(floor_id, mark)
            if mark == "D":
                assert any(
                    (spot[0] + ox, spot[1] + oy) in seen_v
                    for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                )
            else:
                assert spot in seen_v, (floor_id, mark)
    for planet, pal in mazes.PLANETS.items():
        assert len(pal["art"]) == 3 and len(pal["label"]) == 3, planet
    assert sum(mazes.PLANETS["venus"]["art"]) < sum(mazes.PLANETS["venus"]["sky"])
    assert sum(mazes.PLANETS["venus"]["label"]) < sum(mazes.PLANETS["venus"]["sky"])
    assert sum(mazes.PLANETS["mars"]["art"]) > sum(mazes.PLANETS["mars"]["sky"])
    for floor_id, marks in (
        ("mars-1", "SXTGOD"),
        ("mars-2", "SXTHD"),
        ("mars-3", "SXTGB"),
    ):
        rows = mazes.rows_of(floor_id)
        assert len(rows) == len(rows[0])
        seen_m = set()
        stack = [mazes.find_char(floor_id, "S")]
        while stack:
            cx, cy = stack.pop()
            if (cx, cy) in seen_m or mazes.blocks(mazes.tile(floor_id, cx, cy)):
                continue
            seen_m.add((cx, cy))
            for facing in range(4):
                stack.append(mazes.neighbor(cx, cy, facing, 1, 0))
        for mark in marks:
            spot = mazes.find_char(floor_id, mark)
            if mark == "D":
                assert any(
                    (spot[0] + ox, spot[1] + oy) in seen_m
                    for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                )
            else:
                assert spot in seen_m, (floor_id, mark)
    climber = make_hero("Nyx", "wedge", "2026-12-08")
    climber["portal_keys"] = ["mercury", "venus"]
    assert "Mars portal" in hub_items(climber)
    assert "Jupiter portal" not in hub_items(climber)
    gate = new_state()
    gate["hero"] = climber
    gate["screen"] = "hub"
    gate["cursor"] = hub_items(climber).index("Mars portal")
    assert on_key(gate, KEY_ENTER, False)
    assert gate["screen"] == "banner" and climber["drake"] == "with"
    assert on_key(gate, KEY_ENTER, False)
    assert gate["screen"] == "maze" and climber["place"] == "mars-1" and gate["quit"] is False
    dig = new_state()
    dig["hero"] = climber
    dig["screen"] = "maze"
    dig["today"] = "2026-12-08"
    enter_floor(climber, "mars-2")
    hx, hy = mazes.find_char("mars-2", "H")
    maze_of(climber)["x"], maze_of(climber)["y"] = hx, hy
    assert search_square(dig) == "hatch"
    assert climber["earth_clue"] is True
    assert "Half Star-Ring" in climber["items"]
    giant = spawn_colossus()
    guard = make_hero("Nyx", "vanguard", "2026-12-08")
    guard["drake"] = "with"
    _logs, outcome = apply_combat(guard, giant, "attack", Seq([0, 0]))
    assert outcome == "continue" and any("Drake nicks" in line for line in _logs)
    _logs, outcome = apply_combat(guard, giant, "attack", Seq([0, 0]))
    assert giant["charging"] is True and any("wall of sand" in line for line in _logs)
    before = guard["hp"]
    _logs, outcome = apply_combat(guard, giant, "defend", Seq([0]))
    assert any("Sandfall scrapes" in line for line in _logs)
    assert guard["hp"] < before and outcome == "continue"
    heavy = spawn_colossus()
    heavy["charging"] = True
    bare = make_hero("Nyx", "vanguard", "2026-12-08")
    bare_hp = bare["hp"]
    _logs, outcome = apply_combat(bare, heavy, "attack", Seq([0, 0]))
    assert any(line.startswith("SANDFALL") for line in _logs)
    assert bare["hp"] < bare_hp
    grant_mars(climber)
    grant_mars(climber)
    assert climber["portal_keys"].count("mars") == 1
    assert climber["drake"] == "gone"
    assert "red-reliquary" in climber["relics"]
    assert drake_line(climber) == "Wedge once sailed with Drake."
    assert "Jupiter portal" in hub_items(climber)
    back = new_state()
    back["hero"] = climber
    back["screen"] = "hub"
    back["cursor"] = hub_items(climber).index("Mars portal")
    assert on_key(back, KEY_ENTER, False)
    assert back["screen"] == "maze"
    back["screen"] = "hub"
    back["cursor"] = hub_items(climber).index("Jupiter portal")
    assert on_key(back, KEY_ENTER, False)
    assert back["screen"] == "jupiter" and back["quit"] is False
    assert on_key(back, KEY_ESC, False)
    assert back["screen"] == "hub"
    aged = make_hero("Nyx", "wedge", "2026-12-08")
    aged["version"] = 4
    aged.pop("earth_clue")
    aged.pop("items")
    aged.pop("drake")
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["SOL_ASCENT_SAVE"] = os.path.join(tmp, "save.json")
        save_hero(aged)
        lifted, err = load_hero()
        assert err is None and lifted["version"] == 10
        assert lifted["earth_unlocked"] is False and lifted["earth_item"] == ""
        assert lifted["earth_clue"] is False and lifted["items"] == [] and lifted["drake"] == ""
        assert lifted["mazes"]["mercury-1"]["x"] == aged["mazes"]["mercury-1"]["x"]
    os.environ.pop("SOL_ASCENT_SAVE", None)

    giant = make_hero("Nyx", "vanguard", "2026-12-08")
    giant["portal_keys"] = ["mercury", "venus", "mars"]
    assert "Jupiter portal" in hub_items(giant)
    assert "Saturn portal" not in hub_items(giant)
    giant["stairs_found"] = ["jupiter-1", "jupiter-2"]
    assert highest_jupiter(giant) == 3
    giant["totems"] = ["jupiter-1"]
    giant["gold"] = 40
    shop = new_state()
    shop["hero"] = giant
    shop["screen"] = "hub"
    shop["cursor"] = hub_items(giant).index("God Weapon")
    assert on_key(shop, KEY_ENTER, False)
    assert giant["god_weapon"] is True and giant["god_strike"] is True and giant["gold"] == 0
    foe = {"name": "Mote", "hp": 80, "max_hp": 80, "atk": 1, "def": 0, "xp": 1, "gold": 0, "art": ()}
    logs, outcome = apply_combat(giant, foe, "attack", Seq([0, 0]))
    assert giant["god_strike"] is False and any("huge strike" in line for line in logs)
    king = spawn_king()
    noble = make_hero("Nyx", "vanguard", "2026-12-08")
    noble["earth_item"] = "Old Earth Compass"
    _logs, outcome = apply_combat(noble, king, "attack", Seq([0, 0]))
    assert outcome == "continue" and king["charging"] is False
    _logs, outcome = apply_combat(noble, king, "attack", Seq([0]))
    assert king["charging"] is True and any("gathers the eye" in line for line in _logs)
    _logs, outcome = apply_combat(noble, king, "defend", Seq([0]))
    assert any("Superbolt scrapes" in line for line in _logs)
    grant_storm(noble)
    grant_storm(noble)
    assert noble["portal_keys"] == ["jupiter"]
    assert "storm-core" in noble["relics"]
    assert STORM_LINE == "The giant planets are engines that charge the final jump."
    noble["portal_keys"] = ["mars", "jupiter"]
    assert "Saturn portal" in hub_items(noble)
    dock = new_state()
    dock["hero"] = noble
    dock["screen"] = "hub"
    dock["cursor"] = hub_items(noble).index("Saturn portal")
    assert on_key(dock, KEY_ENTER, False)
    assert dock["screen"] == "saturn" and dock["quit"] is False
    assert on_key(dock, KEY_ESC, False)
    assert dock["screen"] == "hub"
    for n in range(1, 13):
        floor_id = "jupiter-{}".format(n)
        rows = mazes.rows_of(floor_id)
        assert len(rows) == len(rows[0])
        assert mazes.find_char(floor_id, "T")
        assert mazes.find_char(floor_id, "S")
        assert mazes.find_char(floor_id, "X")
    stone = new_state()
    stone["hero"] = giant
    stone["screen"] = "maze"
    enter_floor(giant, "jupiter-6")
    ox, oy = mazes.find_char("jupiter-6", "O")
    maze_of(giant)["x"], maze_of(giant)["y"] = ox, oy
    assert claim_square(stone, "O") is None
    assert search_square(stone) == "stone"
    assert "jupiter" in giant["glyph_stones"]
    old7 = make_hero("Nyx", "wedge", "2026-12-08")
    old7["version"] = 6
    for key in ("god_weapon", "god_strike", "god_level"):
        old7.pop(key)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["SOL_ASCENT_SAVE"] = os.path.join(tmp, "save.json")
        save_hero(old7)
        lifted7, err = load_hero()
        assert err is None and lifted7["version"] == 10
        assert lifted7["god_weapon"] is False and lifted7["god_level"] == 0
    os.environ.pop("SOL_ASCENT_SAVE", None)

    ringer = make_hero("Nyx", "vanguard", "2026-12-08")
    ringer["portal_keys"] = ["jupiter"]
    ringer["totems"] = ["saturn-1"]
    ringer["god_weapon"] = True
    ringer["god_level"] = 1
    assert "Saturn portal" in hub_items(ringer)
    assert "Uranus portal" not in hub_items(ringer)
    assert "God Weapon II" in hub_items(ringer)
    ringer["gold"] = 60
    shop2 = new_state()
    shop2["hero"] = ringer
    shop2["screen"] = "hub"
    shop2["cursor"] = hub_items(ringer).index("God Weapon II")
    assert on_key(shop2, KEY_ENTER, False)
    assert ringer["saturn_weapon"] is True and ringer["saturn_strike"] is True
    foe2 = {"name": "Shard", "hp": 90, "max_hp": 90, "atk": 1, "def": 0, "xp": 1, "gold": 0, "art": ()}
    logs, outcome = apply_combat(ringer, foe2, "attack", Seq([0, 0]))
    assert ringer["saturn_strike"] is False and any("Saturn weapon" in line for line in logs)
    wright = spawn_ringwright()
    brace = make_hero("Nyx", "vanguard", "2026-12-08")
    brace["earth_item"] = "Old Earth Compass"
    _logs, outcome = apply_combat(brace, wright, "attack", Seq([0, 0]))
    assert outcome == "continue"
    _logs, outcome = apply_combat(brace, wright, "attack", Seq([0]))
    assert wright["charging"] is True and any("locks the rings" in line for line in _logs)
    _logs, outcome = apply_combat(brace, wright, "defend", Seq([0]))
    assert any("Ring Lock scrapes" in line for line in _logs)
    grant_ring(brace)
    assert brace["portal_keys"] == ["saturn"] and "ring-seal" in brace["relics"]
    assert RING_SEAL_LINE == "The engines only fire in a set order, and the rings are the lock."
    brace["portal_keys"] = ["jupiter", "saturn"]
    assert "Uranus portal" in hub_items(brace)
    far = new_state()
    far["hero"] = brace
    far["screen"] = "hub"
    far["cursor"] = hub_items(brace).index("Uranus portal")
    assert on_key(far, KEY_ENTER, False)
    assert far["screen"] == "uranus" and far["quit"] is False
    for n in range(1, 12):
        floor_id = "saturn-{}".format(n)
        assert len(mazes.rows_of(floor_id)) == len(mazes.rows_of(floor_id)[0])
        assert mazes.find_char(floor_id, "T")
    pod = new_state()
    pod["hero"] = ringer
    pod["screen"] = "maze"
    enter_floor(ringer, "saturn-7")
    px, py = mazes.find_char("saturn-7", "P")
    maze_of(ringer)["x"], maze_of(ringer)["y"] = px, py
    assert search_square(pod) == "cargo"
    assert ringer["cargo_pod"] is True
    assert CARGO_LINE == "ORE PRICES CRASHED. AGAIN."
    stone5 = new_state()
    stone5["hero"] = ringer
    stone5["screen"] = "maze"
    enter_floor(ringer, "saturn-5")
    sx, sy = mazes.find_char("saturn-5", "O")
    maze_of(ringer)["x"], maze_of(ringer)["y"] = sx, sy
    assert claim_square(stone5, "O") is None
    assert search_square(stone5) == "stone"
    assert "saturn" in ringer["glyph_stones"]
    old8 = make_hero("Nyx", "wedge", "2026-12-08")
    old8["version"] = 7
    for key in ("saturn_weapon", "saturn_strike", "saturn_level", "cargo_pod"):
        old8.pop(key)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["SOL_ASCENT_SAVE"] = os.path.join(tmp, "save.json")
        save_hero(old8)
        lifted8, err = load_hero()
        assert err is None and lifted8["version"] == 10
        assert lifted8["saturn_weapon"] is False and lifted8["cargo_pod"] is False
    os.environ.pop("SOL_ASCENT_SAVE", None)

    ice = make_hero("Nyx", "vanguard", "2026-12-08")
    ice["portal_keys"] = ["saturn"]
    ice["totems"] = ["uranus-1"]
    ice["saturn_weapon"] = True
    ice["saturn_level"] = 1
    ice["gold"] = 80
    assert "Uranus portal" in hub_items(ice)
    assert "Neptune portal" not in hub_items(ice)
    assert "God Weapon III" in hub_items(ice)
    shop3 = new_state()
    shop3["hero"] = ice
    shop3["screen"] = "hub"
    shop3["cursor"] = hub_items(ice).index("God Weapon III")
    assert on_key(shop3, KEY_ENTER, False)
    assert ice["ice_weapon"] is True and ice["ice_strike"] is True
    foe3 = {"name": "Rime", "hp": 90, "max_hp": 90, "atk": 1, "def": 0, "xp": 1, "gold": 0, "art": ()}
    logs, outcome = apply_combat(ice, foe3, "attack", Seq([0, 0]))
    assert ice["ice_strike"] is False and any("Ice weapon" in line for line in logs)
    oracle = spawn_oracle()
    brace2 = make_hero("Nyx", "vanguard", "2026-12-08")
    brace2["earth_item"] = "Old Earth Compass"
    _logs, outcome = apply_combat(brace2, oracle, "attack", Seq([0, 0]))
    assert outcome == "continue"
    _logs, outcome = apply_combat(brace2, oracle, "attack", Seq([0]))
    assert oracle["charging"] is True and any("tips the horizon" in line for line in _logs)
    _logs, outcome = apply_combat(brace2, oracle, "defend", Seq([0]))
    assert any("heavy turn scrapes" in line for line in _logs)
    _logs, outcome = apply_combat(brace2, spawn_oracle(), "run", Seq([0]))
    assert any("heat seals" in line for line in _logs)
    grant_tilt(ice)
    assert ice["portal_keys"] == ["saturn", "uranus"] and "tilted-lens" in ice["relics"]
    assert TILT_LINE == "The way out doesn't go past Pluto. It turns inward, to the galactic center."
    assert "Neptune portal" in hub_items(ice)
    deepgate = new_state()
    deepgate["hero"] = ice
    deepgate["screen"] = "hub"
    deepgate["cursor"] = hub_items(ice).index("Neptune portal")
    assert on_key(deepgate, KEY_ENTER, False)
    assert deepgate["screen"] == "neptune"
    for n in range(1, 8):
        for planet in ("uranus", "neptune"):
            floor_id = "{}-{}".format(planet, n)
            assert len(mazes.rows_of(floor_id)) == len(mazes.rows_of(floor_id)[0])
            assert mazes.find_char(floor_id, "T")
    stone6 = new_state()
    stone6["hero"] = ice
    stone6["screen"] = "maze"
    enter_floor(ice, "uranus-4")
    sx, sy = mazes.find_char("uranus-4", "O")
    maze_of(ice)["x"], maze_of(ice)["y"] = sx, sy
    assert claim_square(stone6, "O") is None
    assert search_square(stone6) == "stone"
    assert "uranus" in ice["glyph_stones"]
    master = spawn_choirmaster()
    brace3 = make_hero("Nyx", "vanguard", "2026-12-08")
    brace3["earth_item"] = "Old Earth Compass"
    _logs, outcome = apply_combat(brace3, master, "attack", Seq([0, 0]))
    assert outcome == "continue"
    _logs, outcome = apply_combat(brace3, master, "attack", Seq([0]))
    assert master["charging"] is True and any("deep breath" in line for line in _logs)
    _logs, outcome = apply_combat(brace3, master, "defend", Seq([0]))
    assert any("heavy turn scrapes" in line for line in _logs)
    grant_choir(ice)
    assert "neptune" in ice["portal_keys"] and "deep-choir" in ice["relics"]
    assert CHOIR_LINE == "The watchers have spoken to us all along, through myth and old legends."
    assert "Pluto portal" in hub_items(ice)
    pluto = new_state()
    pluto["hero"] = ice
    pluto["screen"] = "hub"
    pluto["cursor"] = hub_items(ice).index("Pluto portal")
    assert on_key(pluto, KEY_ENTER, False)
    assert pluto["screen"] == "pluto" and pluto["quit"] is False
    stone7 = new_state()
    stone7["hero"] = ice
    stone7["screen"] = "maze"
    enter_floor(ice, "neptune-5")
    nx, ny = mazes.find_char("neptune-5", "O")
    maze_of(ice)["x"], maze_of(ice)["y"] = nx, ny
    assert claim_square(stone7, "O") is None
    assert search_square(stone7) == "stone"
    assert "neptune" in ice["glyph_stones"]
    old9 = make_hero("Nyx", "wedge", "2026-12-08")
    old9["version"] = 8
    for key in ("ice_weapon", "ice_strike", "ice_level"):
        old9.pop(key)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["SOL_ASCENT_SAVE"] = os.path.join(tmp, "save.json")
        save_hero(old9)
        lifted9, err = load_hero()
        assert err is None and lifted9["version"] == 10
        assert lifted9["ice_weapon"] is False and lifted9["ice_level"] == 0
    os.environ.pop("SOL_ASCENT_SAVE", None)

    edge = make_hero("Nyx", "vanguard", "2026-12-08")
    edge["portal_keys"] = ["neptune"]
    assert "Pluto portal" in hub_items(edge)
    assert "Vigil portal" not in hub_items(edge)
    frostgate = new_state()
    frostgate["hero"] = edge
    frostgate["screen"] = "hub"
    frostgate["cursor"] = hub_items(edge).index("Pluto portal")
    assert on_key(frostgate, KEY_ENTER, False)
    assert frostgate["screen"] == "pluto"
    for n, floor_id in ((1, "pluto-1"), (2, "pluto-2")):
        assert len(mazes.rows_of(floor_id)) == len(mazes.rows_of(floor_id)[0])
        assert mazes.find_char(floor_id, "T")
    stone8 = new_state()
    stone8["hero"] = edge
    stone8["screen"] = "maze"
    enter_floor(edge, "pluto-1")
    sx, sy = mazes.find_char("pluto-1", "O")
    maze_of(edge)["x"], maze_of(edge)["y"] = sx, sy
    assert claim_square(stone8, "O") is None
    assert search_square(stone8) == "stone"
    assert "pluto" in edge["glyph_stones"]
    exile = spawn_exile()
    brace4 = make_hero("Nyx", "vanguard", "2026-12-08")
    brace4["earth_item"] = "Old Earth Compass"
    _logs, outcome = apply_combat(brace4, exile, "attack", Seq([0, 0]))
    assert outcome == "continue"
    _logs, outcome = apply_combat(brace4, exile, "attack", Seq([0]))
    assert exile["charging"] is True and any("last cold" in line for line in _logs)
    _logs, outcome = apply_combat(brace4, exile, "defend", Seq([0]))
    assert any("heavy turn scrapes" in line for line in _logs)
    _logs, outcome = apply_combat(brace4, spawn_exile(), "run", Seq([0]))
    assert any("heat seals" in line for line in _logs)
    grant_exile(edge)
    assert "pluto" in edge["portal_keys"] and "exiles-name" in edge["relics"]
    assert edge["sysop_revealed"] is True
    assert NAME_LINE == "Carved with your name before you were born."
    edge["portal_keys"] = [
        "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune", "pluto",
    ]
    edge["home_lens"] = True
    assert "Vigil portal" in hub_items(edge)
    latch = new_state()
    latch["hero"] = edge
    latch["screen"] = "hub"
    latch["cursor"] = hub_items(edge).index("Vigil portal")
    assert on_key(latch, KEY_ENTER, False)
    assert latch["screen"] == "banner" and edge["latch_seated"] is True
    assert LATCH_NINE in latch["banner"]
    assert on_key(latch, KEY_ENTER, False)
    assert latch["screen"] == "vigil"
    for floor_id in ("vigil-1", "vigil-2", "vigil-3"):
        assert len(mazes.rows_of(floor_id)) == len(mazes.rows_of(floor_id)[0])
        assert mazes.find_char(floor_id, "T")
    for floor_id, spec in mazes.FLOORS.items():
        if floor_id in ("mercury-1",) or spec["planet"] == "earth" and floor_id != "earth-1":
            continue
        if spec["planet"] not in ("mercury", "venus", "mars", "earth", "jupiter", "saturn", "uranus", "neptune", "pluto", "vigil"):
            continue
        if floor_id == "mercury-1":
            continue
        sx, sy = mazes.find_char(floor_id, "S")
        exits = [
            mazes.tile(floor_id, sx + dx, sy + dy)
            for dx, dy in mazes.DIRS
            if mazes.tile(floor_id, sx + dx, sy + dy) != "#"
        ]
        assert exits and exits != ["X"], floor_id
        walker = make_hero("Nyx", "wedge", "2026-12-08")
        enter_floor(walker, floor_id)
        step = new_state()
        step["hero"] = walker
        step["screen"] = "maze"
        step["today"] = "2026-12-08"
        step["rng"] = Seq([99])
        maze = maze_of(walker)
        maze["facing"] = 1
        assert on_key(step, KEY_F)
        assert walker["place"] == floor_id and step["screen"] == "maze", floor_id
    assert len(SYSOP_LINE) <= COLS - 2
    packed = make_hero("Nyx", "vanguard", "2026-12-08")
    packed["totems"] = ["floor"] * 12
    packed["doubloons"] = 4
    packed["god_weapon"] = True
    packed["saturn_weapon"] = True
    packed["ice_weapon"] = True
    packed["earth_item"] = "Old Earth Compass"
    packed["home_lens"] = True
    stats_state = new_state()
    stats_state["hero"] = packed
    stats_state["screen"] = "stats"
    stats_board = Board()
    render_stats(stats_state, stats_board)
    joined = " ".join("".join(row) for row in stats_board.chars)
    assert "God Weapon III" in joined and "Home Lens" in joined
    keeper = spawn_archivist()
    brace5 = make_hero("Nyx", "vanguard", "2026-12-08")
    _logs, outcome = apply_combat(brace5, keeper, "attack", Seq([0, 0]))
    assert outcome == "continue"
    _logs, outcome = apply_combat(brace5, keeper, "attack", Seq([0]))
    assert keeper["charging"] is True and any("heavy page" in line for line in _logs)
    _logs, outcome = apply_combat(brace5, keeper, "defend", Seq([0]))
    assert any("heavy turn scrapes" in line for line in _logs)
    grant_archivist(edge)
    edge["glyph_stones"] = list(STONE_PATH)
    assert all_stones(edge)
    assert DECODED_LINE == "Nine stones: someone stands behind the watchers."
    choice = new_state()
    choice["hero"] = edge
    choice["screen"] = "ending"
    choice["cursor"] = 2
    assert on_key(choice, KEY_ENTER, False)
    assert edge["ending"] == "dig" and choice["screen"] == "banner"
    assert STONE_HOOK in choice["banner"]
    assert on_key(choice, KEY_ENTER, False)
    assert choice["screen"] == "part2"
    part = render(choice)
    assert part.buf
    assert on_key(choice, KEY_ENTER, False)
    assert choice["screen"] == "title" and edge["ending"] == "dig"
    old10 = make_hero("Nyx", "wedge", "2026-12-08")
    old10["version"] = 9
    for key in ("sysop_revealed", "latch_seated", "ending"):
        old10.pop(key)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["SOL_ASCENT_SAVE"] = os.path.join(tmp, "save.json")
        save_hero(old10)
        lifted10, err = load_hero()
        assert err is None and lifted10["version"] == 10
        assert lifted10["sysop_revealed"] is False and lifted10["ending"] == ""
    os.environ.pop("SOL_ASCENT_SAVE", None)

    seeker = make_hero("Nyx", "wedge", "2026-12-08")
    seeker["star_ring_socket"] = "empty"
    seeker["earth_clue"] = True
    seeker["items"] = ["Half Star-Ring"]
    seeker["bosses"] = ["veiled-countess"]
    ring = new_state()
    ring["hero"] = seeker
    ring["screen"] = "maze"
    enter_floor(seeker, "venus-3")
    bx, by = mazes.find_char("venus-3", "B")
    maze_of(seeker)["x"], maze_of(seeker)["y"] = bx, by
    assert fit_or_enter_earth(ring) is True
    assert seeker["star_ring_socket"] == "open" and seeker["earth_unlocked"] is True
    assert fit_or_enter_earth(ring) is True
    assert seeker["place"] == "earth-1"
    assert "Earth portal" in hub_items(seeker)
    quiet = new_state()
    quiet["hero"] = seeker
    quiet["screen"] = "maze"
    quiet["today"] = "2026-12-08"
    quiet["rng"] = Seq([0])
    maze_of(seeker)["facing"] = 1
    before = seeker["fights_used"]
    assert on_key(quiet, KEY_UP, False)
    assert quiet["screen"] == "maze" and seeker["fights_used"] == before
    puzzle = new_state()
    puzzle["hero"] = seeker
    open_puzzle(puzzle, "A")
    puzzle["cursor"] = 0
    assert on_key(puzzle, KEY_ENTER, False)
    assert puzzle["screen"] == "puzzle" and "Try again" in puzzle["notice"]
    puzzle["cursor"] = 1
    assert on_key(puzzle, KEY_ENTER, False)
    assert seeker["earth_item"] == "Anchor Stone"
    assert "anchor" in seeker["earth_puzzles"]
    open_puzzle(puzzle, "R")
    puzzle["cursor"] = 1
    assert on_key(puzzle, KEY_ENTER, False)
    assert puzzle["screen"] == "choice"
    puzzle["cursor"] = 1
    assert on_key(puzzle, KEY_ENTER, False)
    assert seeker["earth_item"] == "Seed of Glass"
    assert earth_effect(seeker) == "Caltrops and smoke. Escape holds."
    lens_state = new_state()
    lens_state["hero"] = seeker
    lens_state["screen"] = "maze"
    enter_floor(seeker, "earth-1")
    lx, ly = mazes.find_char("earth-1", "L")
    maze_of(seeker)["x"], maze_of(seeker)["y"] = lx, ly
    assert claim_square(lens_state, "L") == "lens"
    assert seeker["home_lens"] is True and "home-lens" in seeker["relics"]
    ox, oy = mazes.find_char("earth-1", "O")
    maze_of(seeker)["x"], maze_of(seeker)["y"] = ox, oy
    assert claim_square(lens_state, "O") is None
    assert "earth" not in seeker["glyph_stones"]
    assert search_square(lens_state) == "stone"
    assert "earth" in seeker["glyph_stones"]
    tank = make_hero("Nyx", "vanguard", "2026-12-08")
    tank["earth_item"] = "Anchor Stone"
    assert hero_guard(tank) == tank["def"] + 2
    tank["hp"] = 1
    logs, outcome = apply_combat(tank, {"name": "Rat", "hp": 9, "max_hp": 9, "atk": 20, "def": 0, "xp": 1, "gold": 1, "art": ()}, "defend", Seq([2]))
    assert outcome == "continue" and tank["hp"] == 1
    glass = make_hero("Nyx", "vanguard", "2026-12-08")
    glass["earth_item"] = "Seed of Glass"
    glass["item_ready"] = True
    glass["hp"] = 1
    _logs, outcome = apply_combat(glass, {"name": "Rat", "hp": 9, "max_hp": 9, "atk": 20, "def": 0, "xp": 1, "gold": 1, "art": ()}, "defend", Seq([2]))
    assert outcome == "continue" and glass["hp"] == 1 and glass["item_ready"] is False
    rest_glass(glass)
    assert glass["item_ready"] is True
    for mark in "SXARCLO":
        assert mazes.find_char("earth-1", mark)
    old = make_hero("Nyx", "wedge", "2026-12-08")
    old["version"] = 5
    for key in ("earth_unlocked", "earth_puzzles", "earth_item", "home_lens", "item_ready"):
        old.pop(key)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["SOL_ASCENT_SAVE"] = os.path.join(tmp, "save.json")
        save_hero(old)
        lifted6, err = load_hero()
        assert err is None and lifted6["version"] == 10
        assert lifted6["earth_unlocked"] is False and lifted6["home_lens"] is False
        assert lifted6["earth_item"] == "" and lifted6["earth_puzzles"] == []
    os.environ.pop("SOL_ASCENT_SAVE", None)

    naming = new_state()
    naming["screen"] = "name"
    for code, shift in ((KEY_F, False), (KEY_X, False), (KEY_Z, True), (KEY_C, False)):
        assert on_key(naming, code, shift)
    assert naming["name"] == "fxZc"
    assert on_key(naming, 2, False) is False
    assert on_key(naming, KEY_SPACE, False) is False
    assert on_key(naming, 26, False) is False
    assert naming["name"] == "fxZc"
    assert on_key(naming, KEY_UP, False) is False
    assert on_key(naming, KEY_BACKSPACE, False)
    assert naming["name"] == "fxZ"
    naming["name"] = ""
    assert on_key(naming, KEY_ENTER, False)
    assert naming["screen"] == "name" and naming["notice"] == "Enter a name."
    naming["name"] = "Nyx"
    assert on_key(naming, KEY_ENTER, False)
    assert naming["screen"] == "class"

    hub = new_state()
    hub["screen"] = "hub"
    hub["hero"] = make_hero("Nyx", "wedge", "2026-12-08")
    hub["cursor"] = 0
    keys_before = len(hub_items(hub["hero"]))
    decoder = InputDecoder()
    assert decoder.feed_bytes(b"\x1b[B") == ["down"]
    assert apply_actions(hub, ["down"]) is True
    assert hub["cursor"] == 1 and hub["quit"] is False and hub["screen"] == "hub"
    assert decoder.feed_bytes(b"\x1b[A\x1b[C\x1b[D") == ["up", "right", "left"]
    assert apply_actions(hub, ["up"]) is True
    assert hub["cursor"] == 0 and hub["quit"] is False
    assert decoder.feed_event(KEY_DOWN, 1) == ["down"]
    assert decoder.feed_event(KEY_UP, 1) == ["up"]
    assert decoder.feed_event(KEY_LEFT, 1) == ["left"]
    assert decoder.feed_event(KEY_RIGHT, 1) == ["right"]
    assert decoder.feed_event(KEY_FN, 1) == []
    assert decoder.feed_event(KEY_SYM, 1) == []
    assert decoder.feed_event(9999, 1) == []
    assert decoder.feed_event(KEY_UP, 0) == []
    assert apply_actions(hub, decoder.feed_event(9999, 1)) is False
    assert hub["quit"] is False and hub["screen"] == "hub"
    assert decoder.feed_bytes(b"\x1b") == []
    assert decoder.feed_bytes(b"[A") == ["up"]
    assert decoder.feed_bytes(b"\x1b[Z") == []
    assert hub["quit"] is False
    assert decoder.feed_bytes(b"\x1b") == []
    assert decoder.flush() == ["esc"]
    assert apply_actions(hub, ["esc"]) is True
    assert hub["screen"] == "title" and hub["quit"] is False
    held = new_state()
    held["screen"] = "hub"
    held["hero"] = hub["hero"]
    assert apply_esc(held, 2.0) is True
    assert held["screen"] == "title" and held["quit"] is False
    walk = new_state()
    walk["hero"] = make_hero("Nyx", "vanguard", "2026-12-08")
    walk["screen"] = "maze"
    walk["today"] = "2026-12-08"
    walk["rng"] = Seq([99])
    start = (walk["hero"]["mazes"]["mercury-1"]["x"], walk["hero"]["mazes"]["mercury-1"]["y"])
    assert apply_actions(walk, decoder.feed_event(KEY_UP, 1)) is True
    moved = (walk["hero"]["mazes"]["mercury-1"]["x"], walk["hero"]["mazes"]["mercury-1"]["y"])
    assert moved != start and walk["quit"] is False
    assert keys_before >= 4
    crash_env = os.environ.get("SOL_ASCENT_SAVE")
    with tempfile.TemporaryDirectory() as crash_dir:
        os.environ["SOL_ASCENT_SAVE"] = os.path.join(crash_dir, "save.json")
        try:
            raise RuntimeError("arrow-test")
        except RuntimeError:
            write_crash()
        crash_text = open(os.path.join(crash_dir, "crash.log"), encoding="utf-8").read()
        assert "RuntimeError" in crash_text and "arrow-test" in crash_text
    if crash_env is None:
        os.environ.pop("SOL_ASCENT_SAVE", None)
    else:
        os.environ["SOL_ASCENT_SAVE"] = crash_env

    menu = new_state()
    assert on_key(menu, KEY_X, False)
    assert menu["cursor"] == 1 and menu["screen"] == "title"
    assert on_key(menu, KEY_F, False)
    assert menu["cursor"] == 0
    assert on_key(menu, KEY_DOWN, False)
    assert menu["cursor"] == 1
    menu["screen"] = "name"
    menu["name"] = ""
    assert on_key(menu, KEY_X, False)
    assert menu["name"] == "x" and menu["cursor"] == 1

    with tempfile.TemporaryDirectory() as tmp:
        shot = dump_screenshots(tmp)
        assert shot.buf == title.buf
        for name in SHOTS:
            data = open(os.path.join(tmp, name), "rb").read()
            assert png_size(data) == (SCREEN_W, SCREEN_H), name
        proof_dir = os.path.join(tmp, "proof")
        dump_proofs(proof_dir)
        blobs = []
        for name in PROOFS:
            data = open(os.path.join(proof_dir, name), "rb").read()
            assert png_size(data) == (SCREEN_W, SCREEN_H), name
            blobs.append(data)
        assert len(set(blobs)) == len(PROOFS)

        previous = os.environ.get("SOL_ASCENT_SAVE")
        os.environ["SOL_ASCENT_SAVE"] = tmp
        try:
            assert save_file_path() == os.path.join(tmp, "save.json")
            path = os.path.join(tmp, "hero.json")
            os.environ["SOL_ASCENT_SAVE"] = path
            hero = make_hero("Nyx", "wedge", "2026-12-08")
            hero["totems"] = ["mercury-1"]
            save_hero(hero)
            assert not os.path.exists(path + ".tmp")
            loaded, err = load_hero()
            assert err is None and loaded == hero

            legacy = dict(hero)
            legacy["version"] = 1
            legacy.pop("mazes", None)
            legacy.pop("place", None)
            save_hero(legacy)
            migrated, err = load_hero()
            assert err is None and migrated["version"] == 10
            assert migrated["place"] == "mercury-1"
            assert migrated["earth_clue"] is False and migrated["drake"] == ""
            assert (migrated["mazes"]["mercury-1"]["x"], migrated["mazes"]["mercury-1"]["y"]) == (1, 1)
            assert "maze" not in migrated

            old = make_hero("Nyx", "wedge", "2026-12-08")
            v2 = dict(old)
            v2["version"] = 2
            v2["maze"] = old["mazes"]["mercury-1"]
            v2["totem"] = True
            del v2["mazes"]
            del v2["place"]
            save_hero(v2)
            migrated, err = load_hero()
            assert err is None and migrated["version"] == 10
            assert migrated["totems"] == ["mercury-1"]
            assert "totem" not in migrated and "maze" not in migrated

            walker = make_hero("Nyx", "wedge", "2026-12-08")
            here = maze_of(walker)
            walk = new_state()
            walk["hero"] = walker
            walk["screen"] = "maze"
            walk["today"] = "2026-12-08"
            walk["rng"] = Seq([90])
            assert on_key(walk, KEY_F)
            assert (here["x"], here["y"]) == (2, 1)
            assert walk["screen"] == "maze"
            assert on_key(walk, KEY_Z)
            assert here["facing"] == 0
            assert on_key(walk, KEY_C)
            assert here["facing"] == 1
            assert on_key(walk, KEY_X)
            assert here["facing"] == 3
            here["x"], here["y"], here["facing"] = 1, 1, 3
            assert on_key(walk, KEY_UP)
            assert (here["x"], here["y"]) == (1, 1)
            assert walk["notice"] == "A brass wall."
            here["x"], here["y"], here["facing"] = 1, 5, 2
            assert on_key(walk, KEY_F)
            assert (here["x"], here["y"]) == (1, 5)
            assert walk["notice"] == DOOR_MSG
            walker["floor1_stairs"] = True
            assert on_key(walk, KEY_F)
            assert walker["place"] == "mercury-2"
            assert (maze_of(walker)["x"], maze_of(walker)["y"]) == mazes.find_char("mercury-2", "S")
            walker["fights_used"] = DAILY_FIGHTS
            walker["fight_date"] = "2026-12-08"
            walker["place"] = "mercury-1"
            here = maze_of(walker)
            here["x"], here["y"], here["facing"] = 1, 1, 1
            walk["screen"] = "maze"
            assert on_key(walk, KEY_F)
            assert walk["screen"] == "maze" and walk["notice"] == DAY_MSG
            assert (here["x"], here["y"]) == (2, 1)
            walker["fights_used"] = 0
            here["x"], here["y"] = 1, 1
            walk["rng"] = Seq([0, 0])
            assert on_key(walk, KEY_F)
            assert walk["screen"] == "combat" and walker["fights_used"] == 1
            assert (here["x"], here["y"]) == (2, 1)

            with open(path, "w", encoding="utf-8") as fh:
                fh.write("{not json")
            loaded, err = load_hero()
            assert loaded is None and "damaged" in err

            with open(path, "w", encoding="utf-8") as fh:
                fh.write("{}")
            loaded, err = load_hero()
            assert loaded is None and "damaged" in err

            os.remove(path)
            loaded, err = load_hero()
            assert loaded is None and err == "No save yet."

            play = new_state()
            play["today"] = "2026-12-08"
            assert on_key(play, KEY_ENTER, False)
            assert play["screen"] == "name"
            assert on_key(play, 30, True)
            assert on_key(play, 32, False)
            assert on_key(play, 30, False)
            assert play["name"] == "Ada"
            assert on_key(play, KEY_ENTER, False)
            play["cursor"] = 3
            assert on_key(play, KEY_ENTER, False)
            assert play["screen"] == "hub" and play["hero"]["class_id"] == "wedge"
            play["cursor"] = 2
            assert on_key(play, KEY_ENTER, False)
            assert play["notice"] == "Saved."
            assert on_key(play, KEY_ESC, False)
            assert play["screen"] == "title"
            play["cursor"] = 1
            assert on_key(play, KEY_ENTER, False)
            assert play["screen"] == "hub" and play["hero"]["name"] == "Ada"

            with open(path, "w", encoding="utf-8") as fh:
                fh.write("[]")
            back = new_state()
            back["cursor"] = 1
            assert on_key(back, KEY_ENTER, False)
            assert back["screen"] == "title" and "damaged" in back["notice"]
        finally:
            if previous is None:
                os.environ.pop("SOL_ASCENT_SAVE", None)
            else:
                os.environ["SOL_ASCENT_SAVE"] = previous

    with open(__file__, encoding="utf-8") as fh:
        source = fh.read()
    assert "os.replace" in source
    modules = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules.extend(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module.split(".")[0])
    allowed = {
        "json", "os", "struct", "sys", "zlib", "font", "mazes", "fcntl", "mmap",
        "select", "signal", "time", "ast", "tempfile", "datetime", "random",
        "traceback", "io",
    }
    extra = set(modules) - allowed
    assert not extra, extra

    packed_s = getattr(self_test, "blit_seconds", None)
    if packed_s is None:
        print("self-test ok")
    else:
        print("self-test ok  blit_rgb {:.1f} ms".format(packed_s * 1000))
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
