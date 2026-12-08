#!/usr/bin/env python3
"""Sol Ascent, a BBS-door RPG for the M5Stack CardputerZero.

One hero, a waystation, and the first floor of Mercury. The keypad is
evdev. Short ESC goes back. Holding ESC quits and blanks the framebuffer.
"""

import datetime
import json
import os
import random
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
KEY_DELETE = 111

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
TOTEM_CHANCE = 35
ENCOUNTER_CHANCE = 65
SAVE_VERSION = 1
XP_STEP = 20

DOOR_MSG = "Locked. Floor 2's boss still holds the portal key."
DAY_MSG = "The day is spent. Come back tomorrow."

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
)

TITLE_MENU = ("New game", "Continue", "Quit")
HUB_MENU = ("Heal (10 gold)", "View stats", "Save", "Mercury portal")
FLOOR_MENU = ("Explore", "Search", "Stairs to the dock", "Floor 2 door")
INT_FIELDS = (
    "level", "xp", "hp", "max_hp", "atk", "def", "gold", "tonics", "run", "fights_used",
)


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
        "totem": False,
        "fights_used": 0,
        "fight_date": today,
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


def validate_hero(data):
    if not isinstance(data, dict):
        raise ValueError("save is not an object")
    if data.get("version") != SAVE_VERSION:
        raise ValueError("save version")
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
    if not isinstance(data.get("totem"), bool):
        raise ValueError("save totem")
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
        return validate_hero(data), None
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


def roll_encounter(rng):
    if rng.randrange(100) >= ENCOUNTER_CHANCE:
        return None
    return spawn_enemy(ENEMIES[rng.randrange(len(ENEMIES))])


def search_floor(hero, rng):
    if hero.get("totem"):
        return "already"
    if rng.randrange(100) < TOTEM_CHANCE:
        hero["totem"] = True
        hero["max_hp"] += 2
        hero["hp"] += 2
        return "totem"
    return "nothing"


def heal_hero(hero):
    if hero["hp"] >= hero["max_hp"]:
        return "You are already whole."
    if hero["gold"] < HEAL_COST:
        return "The medic wants 10 gold."
    hero["gold"] -= HEAL_COST
    hero["hp"] = hero["max_hp"]
    return "The medic knits you back together."


def apply_combat(hero, enemy, action, rng):
    logs = []
    defending = False
    if action == "attack":
        damage = strike_damage(hero["atk"], enemy["def"], rng.randrange(4))
        enemy["hp"] -= damage
        logs.append("You strike for {}.".format(damage))
    elif action == "defend":
        defending = True
        logs.append("You brace.")
    elif action == "run":
        if rng.randrange(100) < hero["run"]:
            logs.append("You slip into the dark.")
            return logs, "flee"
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
        return logs, "win"

    damage = incoming_damage(enemy["atk"], hero["def"], rng.randrange(3), defending)
    hero["hp"] -= damage
    if damage <= 0:
        logs.append("{} glances off.".format(enemy["name"]))
    else:
        logs.append("{} hits for {}.".format(enemy["name"], damage))
    if hero["hp"] <= 0:
        hero["hp"] = max(1, hero["max_hp"] // 2)
        hero["gold"] = hero["gold"] // 2
        logs.append("You drop. The dock hauls you back.")
        return logs, "down"
    return logs, "continue"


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

    def paint(self):
        surf = Surface(SCREEN_W, SCREEN_H)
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


def render_hub(state, board):
    hero = state["hero"]
    spec = class_by_id(hero["class_id"])
    left = fights_left(hero, state_today(state))
    board.write(1, 0, "WAYSTATION", AMBER)
    fights = "fights {}/{}".format(left, DAILY_FIGHTS)
    board.write(COLS - len(fights), 0, fights, CYAN)
    board.write(1, 1, "{}  -  {}".format(hero["name"], spec["name"]), INK)
    board.write(1, 2, "HP {}/{}  ATK {} DEF {}  GP {}".format(
        hero["hp"], hero["max_hp"], hero["atk"], hero["def"], hero["gold"]), GREEN)
    board.write(1, 3, "-" * (COLS - 2), DIM)
    write_menu(board, HUB_MENU, state["cursor"], 5)
    notice = state.get("notice") or "The dock hums. Mercury hangs low."
    board.write(1, 11, notice[:COLS - 2], YELLOW if state.get("notice") else DIM)
    if hero.get("totem"):
        board.write(1, 12, "Tiki totem warm in the pack.", MAGENTA)
    footer(board, "F/X move   OK select   ESC title")


def render_stats(state, board):
    hero = state["hero"]
    spec = class_by_id(hero["class_id"])
    pack = "tonic x{}".format(hero["tonics"]) if hero["tonics"] else "no tonics"
    if hero.get("totem"):
        pack += ", tiki totem"
    lines = (
        "{}  -  {}".format(hero["name"], spec["name"]),
        "Level {}   XP {}/{}".format(hero["level"], hero["xp"], hero["level"] * XP_STEP),
        "HP {}/{}".format(hero["hp"], hero["max_hp"]),
        "ATK {}   DEF {}   run {}%".format(hero["atk"], hero["def"], hero["run"]),
        "Gold {}".format(hero["gold"]),
        "Inventory: {}".format(pack),
        "Fights today {}/{}".format(fights_left(hero, state_today(state)), DAILY_FIGHTS),
        "Mercury floor 1 open. Floor 2 is locked.",
    )
    board.center_text(0, "STATS", AMBER)
    for index, line in enumerate(lines):
        board.write(2, 2 + index, line[:COLS - 4], INK)
    footer(board, "OK or ESC back")


def render_floor(state, board):
    hero = state["hero"]
    left = fights_left(hero, state_today(state))
    board.write(1, 0, "MERCURY FLOOR 1", AMBER)
    fights = "fights {}".format(left)
    board.write(COLS - len(fights), 0, fights, CYAN)
    board.write(1, 1, "Cinders, brass, and a low sun.", DIM)
    write_menu(board, FLOOR_MENU, state["cursor"], 3)
    for index, line in enumerate(state.get("log", [])[-3:]):
        board.write(1, 9 + index, line[:COLS - 2], INK)
    if state.get("notice"):
        board.write(1, 13, state["notice"][:COLS - 2], YELLOW)
    footer(board, "F/X move   OK select   ESC dock")


def render_combat(state, board):
    hero = state["hero"]
    enemy = state["enemy"]
    board.write(1, 0, "MERCURY FLOOR 1", AMBER)
    row = write_art(board, 2, portrait_lines(enemy), YELLOW)
    board.center_text(row, enemy["name"], RED)
    row += 1
    board.center_text(row, "HP {}/{}".format(max(enemy["hp"], 0), enemy["max_hp"]), RED)
    row += 2
    write_menu(board, combat_items(hero), state["cursor"], row)
    board.write(1, 16, "You {}/{}   tonic x{}".format(
        hero["hp"], hero["max_hp"], hero["tonics"]), GREEN)
    for index, line in enumerate(state.get("log", [])[-2:]):
        board.write(1, 17 + index, line[:COLS - 2], INK)
    footer(board, "F/X move   OK select   ESC run")


def render_totem(state, board):
    board.center_text(0, "A NICHE IN THE WALL", AMBER)
    write_art(board, 2, TOTEM_ART, MAGENTA)
    base = 2 + len(TOTEM_ART) + 1
    board.center_text(base, "A tiki totem grins in the dark.", INK)
    board.center_text(base + 1, "You take it. The wood is warm. +2 HP.", GREEN)
    footer(board, "OK continue")


def render_message(state, board):
    for index, line in enumerate(wrap_text(state.get("notice") or "")[:ROWS - 1]):
        board.write(1, index, line, INK)


def render(state):
    board = Board()
    screen = state.get("screen")
    if screen == "message":
        render_message(state, board)
    elif screen == "name":
        render_name(state, board)
    elif screen == "class":
        render_class(state, board)
    elif screen == "hub" and state.get("hero"):
        render_hub(state, board)
    elif screen == "stats" and state.get("hero"):
        render_stats(state, board)
    elif screen == "floor" and state.get("hero"):
        render_floor(state, board)
    elif screen == "combat" and state.get("hero") and state.get("enemy"):
        render_combat(state, board)
    elif screen == "totem":
        render_totem(state, board)
    else:
        render_title(state, board)
    return board.paint()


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
    delta = menu_delta(code)
    if delta:
        state["notice"] = ""
        return move_cursor(state, delta, len(HUB_MENU))
    if code == KEY_ESC:
        state["screen"] = "title"
        state["cursor"] = 0
        state["notice"] = ""
        return True
    if code not in CONFIRM_KEYS:
        return False
    item = HUB_MENU[state["cursor"]]
    hero = state["hero"]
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
    state["screen"] = "floor"
    state["cursor"] = 0
    state["notice"] = ""
    state["log"] = ["The portal opens onto Mercury."]
    return True


def on_stats_key(state, code):
    if code in CONFIRM_KEYS or code == KEY_ESC:
        state["screen"] = "hub"
        return True
    return False


def on_floor_key(state, code):
    delta = menu_delta(code)
    if delta:
        state["notice"] = ""
        return move_cursor(state, delta, len(FLOOR_MENU))
    if code == KEY_ESC:
        state["screen"] = "hub"
        state["cursor"] = 0
        state["notice"] = "Back on the dock."
        return True
    if code not in CONFIRM_KEYS:
        return False
    item = FLOOR_MENU[state["cursor"]]
    hero = state["hero"]
    today = state_today(state)
    if item == "Explore":
        if fights_left(hero, today) <= 0:
            state["notice"] = DAY_MSG
            return True
        foe = roll_encounter(state["rng"])
        if foe is None:
            push_log(state, "Quiet cinders. Nothing moves.")
            state["notice"] = ""
            return True
        if not spend_fight(hero, today):
            state["notice"] = DAY_MSG
            return True
        state["enemy"] = foe
        state["screen"] = "combat"
        state["cursor"] = 0
        state["log"] = ["A {} stirs.".format(foe["name"])]
        state["notice"] = ""
        return True
    if item == "Search":
        found = search_floor(hero, state["rng"])
        if found == "totem":
            state["screen"] = "totem"
            state["notice"] = ""
            bank(state)
            return True
        if found == "already":
            state["notice"] = "The niche is empty. You have the totem."
            return True
        state["notice"] = "Ash, bolts, and no totem."
        return True
    if item.startswith("Stairs"):
        state["screen"] = "hub"
        state["cursor"] = 0
        state["notice"] = "You climb back to the waystation."
        bank(state)
        return True
    state["notice"] = DOOR_MSG
    return True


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
    state["enemy"] = None
    if outcome == "down":
        state["screen"] = "hub"
        state["cursor"] = 0
        state["notice"] = state["log"][-1] if state["log"] else "You drop."
    else:
        state["screen"] = "floor"
        state["cursor"] = 0
    bank(state)
    return True


def on_totem_key(state, code):
    if code in CONFIRM_KEYS or code == KEY_ESC:
        state["screen"] = "floor"
        state["cursor"] = 1
        push_log(state, "The tiki totem is yours.")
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
    if screen == "floor":
        return on_floor_key(state, code)
    if screen == "combat":
        return on_combat_key(state, code)
    if screen == "totem":
        return on_totem_key(state, code)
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


SHOTS = ("title.png", "class.png", "hub.png", "combat.png", "totem.png")


def _shot_hero():
    hero = make_hero("Nyx", "wedge", "2026-12-08")
    hero["fights_used"] = 2
    return hero


def _shot_scarab():
    spec = next(item for item in ENEMIES if item["id"] == "scarab")
    return spawn_enemy(spec)


def dump_screenshots(directory):
    os.makedirs(directory, exist_ok=True)
    title = render(new_state())
    write_png(os.path.join(directory, "title.png"), title)

    classes = new_state()
    classes["screen"] = "class"
    classes["name"] = "Nyx"
    classes["cursor"] = 2
    write_png(os.path.join(directory, "class.png"), render(classes))

    hub = new_state()
    hub["screen"] = "hub"
    hub["hero"] = _shot_hero()
    hub["today"] = "2026-12-08"
    write_png(os.path.join(directory, "hub.png"), render(hub))

    combat = new_state()
    combat["screen"] = "combat"
    combat["hero"] = _shot_hero()
    combat["today"] = "2026-12-08"
    combat["enemy"] = _shot_scarab()
    combat["log"] = ["A Brass Scarab stirs."]
    write_png(os.path.join(directory, "combat.png"), render(combat))

    totem = new_state()
    totem["screen"] = "totem"
    totem["hero"] = _shot_hero()
    write_png(os.path.join(directory, "totem.png"), render(totem))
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
    for enemy in ENEMIES:
        lines = portrait_lines(enemy)
        assert lines
        assert all(len(line) <= COLS for line in lines)
    assert len(portrait_lines(ENEMIES[2])) >= 4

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

    found = set()
    for seed in range(80):
        seeker = make_hero("Nyx", "engineer", "2026-12-08")
        found.add(search_floor(seeker, random.Random(seed)))
    assert found == {"totem", "nothing"}
    seeker["totem"] = True
    assert search_floor(seeker, random.Random(0)) == "already"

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

        previous = os.environ.get("SOL_ASCENT_SAVE")
        os.environ["SOL_ASCENT_SAVE"] = tmp
        try:
            assert save_file_path() == os.path.join(tmp, "save.json")
            path = os.path.join(tmp, "hero.json")
            os.environ["SOL_ASCENT_SAVE"] = path
            hero = make_hero("Nyx", "wedge", "2026-12-08")
            hero["totem"] = True
            save_hero(hero)
            assert not os.path.exists(path + ".tmp")
            loaded, err = load_hero()
            assert err is None and loaded == hero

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
        "json", "os", "struct", "sys", "zlib", "font", "fcntl", "mmap",
        "select", "signal", "time", "ast", "tempfile", "datetime", "random",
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
