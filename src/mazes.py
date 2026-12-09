# Floor maps for Sol Ascent. Each string is one row.
# '#' wall, '.' floor, 'S' start, 'T' hidden totem (search only),
# 'X' stairs, 'D' sealed door, 'B' boss, 'W' dead warrior,
# 'G' doubloon, 'O' Old Earth glyph stone.
# Floor 1's D opens after the hero has stepped on floor 1's X.
# Later floors are another entry in FLOORS. Planets only supply colors.

# Facing 0 north, 1 east, 2 south, 3 west. Vectors are (dx, dy).
DIRS = ((0, -1), (1, 0), (0, 1), (-1, 0))
FACING_NAME = ("N", "E", "S", "W")

MERCURY_1 = (
    "########",
    "#S..#..#",
    "###.#.##",
    "#.....##",
    "#.###..#",
    "#.#T#.X#",
    "#D....##",
    "########",
)

# 10x10. S faces east into the halls. X is the stair back to floor 1.
# T, W, G, O, and B are dead ends. B is the Cinder Warden, top right.
MERCURY_2 = (
    "##########",
    "#S......##",
    "#X######B#",
    "#........#",
    "#.#.##.#T#",
    "#W#.#..###",
    "###.#....#",
    "#.#G##.#.#",
    "#..#...#O#",
    "##########",
)

FLOORS = {
    "mercury-1": {
        "planet": "mercury",
        "title": "MERCURY 1",
        "rows": MERCURY_1,
        "foes": ("rat", "wisp", "scarab"),
    },
    "mercury-2": {
        "planet": "mercury",
        "title": "MERCURY 2",
        "rows": MERCURY_2,
        "foes": ("hound", "knight", "scarab"),
    },
}

# Backdrop colors. Add a planet here when its floor exists.
PLANETS = {
    "mercury": {
        "sky": (42, 16, 12),
        "ground": (24, 12, 8),
        "sun": (232, 148, 42),
        "heat": (176, 78, 32),
        "line": (214, 164, 72),
        "opening": (148, 96, 42),
        "door": (196, 72, 54),
        "crater": (120, 64, 32),
        "horizon": 82,
        "sun_at": (52, 36, 22),
        "heat_dots": (
            (18, 22), (30, 48), (70, 18), (88, 52), (110, 28),
            (140, 16), (168, 44), (190, 24), (220, 36), (250, 18),
            (280, 48), (300, 22), (96, 64), (200, 58), (40, 70),
        ),
        "craters": ((40, 88, 4), (120, 90, 3), (210, 88, 4), (286, 90, 3)),
    },
}

WAYSTATION = {
    "night": (5, 7, 16),
    "sky": (36, 14, 10),
    "ground": (18, 10, 8),
    "sun": (230, 150, 48),
    "frame": (48, 56, 72),
    "beam": (32, 38, 52),
}


def rows_of(floor_id):
    return FLOORS[floor_id]["rows"]


def tile(floor_id, x, y):
    rows = rows_of(floor_id)
    if y < 0 or x < 0 or y >= len(rows) or x >= len(rows[0]):
        return "#"
    return rows[y][x]


def blocks(ch):
    return ch in ("#", "D")


def find_char(floor_id, ch):
    for y, row in enumerate(rows_of(floor_id)):
        x = row.find(ch)
        if x >= 0:
            return x, y
    raise ValueError(ch)


def neighbor(x, y, facing, forward=1, side=0):
    """side -1 is left, +1 is right, relative to facing."""
    dx, dy = DIRS[facing]
    lx, ly = DIRS[(facing - 1) % 4]
    # side -1 walks the left vector; side +1 walks its opposite.
    return x + dx * forward - lx * side, y + dy * forward - ly * side


def fresh(floor_id):
    x, y = find_char(floor_id, "S")
    facing = 1
    for candidate in (1, 2, 0, 3):
        nx, ny = neighbor(x, y, candidate)
        if not blocks(tile(floor_id, nx, ny)):
            facing = candidate
            break
    return {
        "id": floor_id,
        "x": x,
        "y": y,
        "facing": facing,
        "visited": ["{},{}".format(x, y)],
    }


def mark_visited(maze, x, y):
    key = "{},{}".format(x, y)
    if key not in maze["visited"]:
        maze["visited"].append(key)
    return key
