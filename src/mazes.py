# Floor maps for Sol Ascent. Each string is one row.
# '#' wall, '.' floor, 'S' start, 'T' hidden totem (search only),
# 'X' stairs, 'D' sealed door, 'B' boss, 'W' dead warrior,
# 'G' doubloon, 'O' Old Earth glyph stone, 'H' buried hatch.
# Earth: 'A' Anchor Stone, 'R' Seed of Glass, 'C' Old Earth Compass, 'L' Home Lens.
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

# Venus. Each floor's X marks the stairs; the D on that floor then opens.
# O is Venus's Old Earth stone (2 of 9). B on floor 3 is the Veiled Countess.
VENUS_1 = (
    "##########",
    "#S......##",
    "#X######D#",
    "#........#",
    "#.#.##.#T#",
    "#.#.#..###",
    "###.#....#",
    "#.#G##.#.#",
    "#..#...#O#",
    "##########",
)
VENUS_2 = (
    "###########",
    "#S.......##",
    "#X#######D#",
    "#.........#",
    "#.#.##.##.#",
    "#.#.#..#T##",
    "#.#.#.##.##",
    "###.#.....#",
    "#.#G##.#..#",
    "#..#...#..#",
    "###########",
)
VENUS_3 = (
    "############",
    "#S........##",
    "#X########B#",
    "#..........#",
    "#.#.##.##..#",
    "#.#.#..#.#.#",
    "#.#.#.##.#.#",
    "###.#....#.#",
    "#.#T##.#...#",
    "#..#...#.#.#",
    "#........#.#",
    "############",
)

# Mars. H on floor 2 is the buried hatch with half a star-ring.
# O is Mars's Old Earth stone (3 of 9). B is the Dust Colossus.
MARS_1 = (
    "###########",
    "#S.......##",
    "#X#######D#",
    "#.........#",
    "#.#.##.##.#",
    "#.#.#..#T##",
    "#.#.#.##.##",
    "###.#.....#",
    "#.#G##.#..#",
    "#..#...#O##",
    "###########",
)
MARS_2 = (
    "############",
    "#S........##",
    "#X########D#",
    "#..........#",
    "#.#.##.##..#",
    "#.#.#..#.#.#",
    "#.#.#.##.#.#",
    "###.#....#.#",
    "#.#H##.#...#",
    "#..#...#.#.#",
    "#........#T#",
    "############",
)
MARS_3 = (
    "#############",
    "#S.........##",
    "#X#########B#",
    "#...........#",
    "#.#.##.##.#.#",
    "#.#.#..#.#..#",
    "#.#.#.##.##.#",
    "###.#.....#.#",
    "#.#T##.#....#",
    "#..#...#.##.#",
    "#......#....#",
    "#.#G#......##",
    "#############",
)

# Secret Earth sanctum. No fights. X returns to the Venus ring room.
# A, R, and C are the three puzzle chambers. L is the Home Lens.
# O is glyph stone 9, and it only appears if you search.
EARTH_1 = (
    "##########",
    "#SX.#....#",
    "#.#.#.##A#",
    "#.#...#..#",
    "#.#.###R.#",
    "#.#......#",
    "#.###.##.#",
    "#...#.#C##",
    "#.#.#L..O#",
    "##########",
)

JUPITER_1 = (
    "##########",
    "###T#D####",
    "#SX......#",
    "########.#",
    "#........#",
    "#.########",
    "#........#",
    "########.#",
    "#........#",
    "##########",
)
JUPITER_2 = (
    "##########",
    "###T#G#D##",
    "#SX......#",
    "########.#",
    "#........#",
    "#.########",
    "#........#",
    "########.#",
    "#........#",
    "##########",
)
JUPITER_3 = (
    "###########",
    "###T#D#####",
    "#SX.......#",
    "#########.#",
    "#.........#",
    "#.#########",
    "#.........#",
    "#########.#",
    "#.........#",
    "#.#########",
    "###########",
)
JUPITER_4 = (
    "###########",
    "###T#D#####",
    "#SX.......#",
    "#########.#",
    "#.........#",
    "#.#########",
    "#.........#",
    "#########.#",
    "#.........#",
    "#.#########",
    "###########",
)
JUPITER_5 = (
    "###########",
    "###T#G#D###",
    "#SX.......#",
    "#########.#",
    "#.........#",
    "#.#########",
    "#.........#",
    "#########.#",
    "#.........#",
    "#.#########",
    "###########",
)
JUPITER_6 = (
    "############",
    "###T#O#D####",
    "#SX........#",
    "##########.#",
    "#..........#",
    "#.##########",
    "#..........#",
    "##########.#",
    "#..........#",
    "#.##########",
    "#..........#",
    "############",
)
JUPITER_7 = (
    "############",
    "###T#D######",
    "#SX........#",
    "##########.#",
    "#..........#",
    "#.##########",
    "#..........#",
    "##########.#",
    "#..........#",
    "#.##########",
    "#..........#",
    "############",
)
JUPITER_8 = (
    "############",
    "###T#G#D####",
    "#SX........#",
    "##########.#",
    "#..........#",
    "#.##########",
    "#..........#",
    "##########.#",
    "#..........#",
    "#.##########",
    "#..........#",
    "############",
)
JUPITER_9 = (
    "#############",
    "###T#D#######",
    "#SX.........#",
    "###########.#",
    "#...........#",
    "#.###########",
    "#...........#",
    "###########.#",
    "#...........#",
    "#.###########",
    "#...........#",
    "###########.#",
    "#############",
)
JUPITER_10 = (
    "#############",
    "###T#D#######",
    "#SX.........#",
    "###########.#",
    "#...........#",
    "#.###########",
    "#...........#",
    "###########.#",
    "#...........#",
    "#.###########",
    "#...........#",
    "###########.#",
    "#############",
)
JUPITER_11 = (
    "#############",
    "###T#G#D#####",
    "#SX.........#",
    "###########.#",
    "#...........#",
    "#.###########",
    "#...........#",
    "###########.#",
    "#...........#",
    "#.###########",
    "#...........#",
    "###########.#",
    "#############",
)
JUPITER_12 = (
    "#############",
    "###T#B#######",
    "#SX.........#",
    "###########.#",
    "#...........#",
    "#.###########",
    "#...........#",
    "###########.#",
    "#...........#",
    "#.###########",
    "#...........#",
    "###########.#",
    "#############",
)

SATURN_1 = (
    "##########",
    "###T#D####",
    "#SX......#",
    "########.#",
    "#........#",
    "#.########",
    "#........#",
    "########.#",
    "#........#",
    "##########",
)
SATURN_2 = (
    "##########",
    "###T#G#D##",
    "#SX......#",
    "########.#",
    "#........#",
    "#.########",
    "#........#",
    "########.#",
    "#........#",
    "##########",
)
SATURN_3 = (
    "###########",
    "###T#D#####",
    "#SX.......#",
    "#########.#",
    "#.........#",
    "#.#########",
    "#.........#",
    "#########.#",
    "#.........#",
    "#.#########",
    "###########",
)
SATURN_4 = (
    "###########",
    "###T#G#D###",
    "#SX.......#",
    "#########.#",
    "#.........#",
    "#.#########",
    "#.........#",
    "#########.#",
    "#.........#",
    "#.#########",
    "###########",
)
SATURN_5 = (
    "###########",
    "###T#O#D###",
    "#SX.......#",
    "#########.#",
    "#.........#",
    "#.#########",
    "#.........#",
    "#########.#",
    "#.........#",
    "#.#########",
    "###########",
)
SATURN_6 = (
    "############",
    "###T#D######",
    "#SX........#",
    "##########.#",
    "#..........#",
    "#.##########",
    "#..........#",
    "##########.#",
    "#..........#",
    "#.##########",
    "#..........#",
    "############",
)
SATURN_7 = (
    "############",
    "###T#P#D####",
    "#SX........#",
    "##########.#",
    "#..........#",
    "#.##########",
    "#..........#",
    "##########.#",
    "#..........#",
    "#.##########",
    "#..........#",
    "############",
)
SATURN_8 = (
    "############",
    "###T#G#D####",
    "#SX........#",
    "##########.#",
    "#..........#",
    "#.##########",
    "#..........#",
    "##########.#",
    "#..........#",
    "#.##########",
    "#..........#",
    "############",
)
SATURN_9 = (
    "#############",
    "###T#D#######",
    "#SX.........#",
    "###########.#",
    "#...........#",
    "#.###########",
    "#...........#",
    "###########.#",
    "#...........#",
    "#.###########",
    "#...........#",
    "###########.#",
    "#############",
)
SATURN_10 = (
    "#############",
    "###T#G#D#####",
    "#SX.........#",
    "###########.#",
    "#...........#",
    "#.###########",
    "#...........#",
    "###########.#",
    "#...........#",
    "#.###########",
    "#...........#",
    "###########.#",
    "#############",
)
SATURN_11 = (
    "#############",
    "###T#B#######",
    "#SX.........#",
    "###########.#",
    "#...........#",
    "#.###########",
    "#...........#",
    "###########.#",
    "#...........#",
    "#.###########",
    "#...........#",
    "###########.#",
    "#############",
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
    "venus-1": {
        "planet": "venus",
        "title": "VENUS 1",
        "rows": VENUS_1,
        "foes": ("mite", "lamprey"),
    },
    "venus-2": {
        "planet": "venus",
        "title": "VENUS 2",
        "rows": VENUS_2,
        "foes": ("lamprey", "sulfur"),
    },
    "venus-3": {
        "planet": "venus",
        "title": "VENUS 3",
        "rows": VENUS_3,
        "foes": ("sulfur", "veilwisp"),
    },
    "mars-1": {
        "planet": "mars",
        "title": "MARS 1",
        "rows": MARS_1,
        "foes": ("jackal", "devil"),
    },
    "mars-2": {
        "planet": "mars",
        "title": "MARS 2",
        "rows": MARS_2,
        "foes": ("devil", "swarm"),
    },
    "mars-3": {
        "planet": "mars",
        "title": "MARS 3",
        "rows": MARS_3,
        "foes": ("swarm", "drone"),
    },
    "earth-1": {
        "planet": "earth",
        "title": "EARTH",
        "rows": EARTH_1,
        "foes": (),
    },
    "jupiter-1": {
        "planet": "jupiter",
        "title": "JUPITER 1",
        "rows": JUPITER_1,
        "foes": ('squall', 'banded'),
    },
    "jupiter-2": {
        "planet": "jupiter",
        "title": "JUPITER 2",
        "rows": JUPITER_2,
        "foes": ('squall', 'banded'),
    },
    "jupiter-3": {
        "planet": "jupiter",
        "title": "JUPITER 3",
        "rows": JUPITER_3,
        "foes": ('banded', 'hound'),
    },
    "jupiter-4": {
        "planet": "jupiter",
        "title": "JUPITER 4",
        "rows": JUPITER_4,
        "foes": ('banded', 'hound'),
    },
    "jupiter-5": {
        "planet": "jupiter",
        "title": "JUPITER 5",
        "rows": JUPITER_5,
        "foes": ('hound', 'golem'),
    },
    "jupiter-6": {
        "planet": "jupiter",
        "title": "JUPITER 6",
        "rows": JUPITER_6,
        "foes": ('hound', 'golem'),
    },
    "jupiter-7": {
        "planet": "jupiter",
        "title": "JUPITER 7",
        "rows": JUPITER_7,
        "foes": ('golem', 'cyclone'),
    },
    "jupiter-8": {
        "planet": "jupiter",
        "title": "JUPITER 8",
        "rows": JUPITER_8,
        "foes": ('golem', 'cyclone'),
    },
    "jupiter-9": {
        "planet": "jupiter",
        "title": "JUPITER 9",
        "rows": JUPITER_9,
        "foes": ('cyclone', 'sentinel'),
    },
    "jupiter-10": {
        "planet": "jupiter",
        "title": "JUPITER 10",
        "rows": JUPITER_10,
        "foes": ('cyclone', 'sentinel'),
    },
    "jupiter-11": {
        "planet": "jupiter",
        "title": "JUPITER 11",
        "rows": JUPITER_11,
        "foes": ('sentinel', 'cyclone'),
    },
    "jupiter-12": {
        "planet": "jupiter",
        "title": "JUPITER 12",
        "rows": JUPITER_12,
        "foes": ('sentinel', 'golem'),
    },
    "saturn-1": {
        "planet": "saturn",
        "title": "SATURN 1",
        "rows": SATURN_1,
        "foes": ('shard', 'drifter'),
    },
    "saturn-2": {
        "planet": "saturn",
        "title": "SATURN 2",
        "rows": SATURN_2,
        "foes": ('shard', 'drifter'),
    },
    "saturn-3": {
        "planet": "saturn",
        "title": "SATURN 3",
        "rows": SATURN_3,
        "foes": ('drifter', 'stalker'),
    },
    "saturn-4": {
        "planet": "saturn",
        "title": "SATURN 4",
        "rows": SATURN_4,
        "foes": ('stalker', 'shear'),
    },
    "saturn-5": {
        "planet": "saturn",
        "title": "SATURN 5",
        "rows": SATURN_5,
        "foes": ('stalker', 'shear'),
    },
    "saturn-6": {
        "planet": "saturn",
        "title": "SATURN 6",
        "rows": SATURN_6,
        "foes": ('shear', 'hex'),
    },
    "saturn-7": {
        "planet": "saturn",
        "title": "SATURN 7",
        "rows": SATURN_7,
        "foes": ('shear', 'hex'),
    },
    "saturn-8": {
        "planet": "saturn",
        "title": "SATURN 8",
        "rows": SATURN_8,
        "foes": ('hex', 'titan'),
    },
    "saturn-9": {
        "planet": "saturn",
        "title": "SATURN 9",
        "rows": SATURN_9,
        "foes": ('hex', 'titan'),
    },
    "saturn-10": {
        "planet": "saturn",
        "title": "SATURN 10",
        "rows": SATURN_10,
        "foes": ('titan', 'stalker'),
    },
    "saturn-11": {
        "planet": "saturn",
        "title": "SATURN 11",
        "rows": SATURN_11,
        "foes": ('titan', 'hex'),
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
        "art": (230, 200, 70),
        "label": (230, 80, 70),
    },
    "venus": {
        "sky": (168, 112, 28),
        "ground": (92, 58, 16),
        "sun": (230, 190, 90),
        "heat": (210, 160, 60),
        "line": (255, 214, 90),
        "opening": (196, 140, 40),
        "door": (120, 70, 24),
        "horizon": 78,
        "sun_at": (70, 36, 28),
        "clouds": (
            (14, 8, (196, 140, 48)),
            (28, 5, (150, 96, 24)),
            (46, 7, (210, 160, 64)),
            (62, 4, (130, 82, 20)),
        ),
        "art": (28, 14, 6),
        "label": (20, 8, 4),
    },
    "mars": {
        "sky": (88, 32, 22),
        "ground": (46, 16, 12),
        "sun": (176, 84, 36),
        "heat": (140, 58, 28),
        "line": (214, 112, 52),
        "opening": (156, 64, 32),
        "door": (120, 40, 24),
        "crater": (64, 24, 16),
        "horizon": 80,
        "sun_at": (250, 26, 8),
        "heat_dots": (
            (16, 20), (40, 40), (72, 16), (100, 48), (130, 22),
            (160, 36), (190, 18), (220, 44), (260, 20), (290, 40),
            (48, 60), (150, 56), (210, 64), (300, 58),
        ),
        "craters": ((36, 90, 3), (110, 92, 4), (200, 88, 3), (280, 92, 3)),
        "art": (255, 228, 176),
        "label": (255, 236, 200),
    },
    "earth": {
        "sky": (168, 206, 214),
        "ground": (46, 78, 72),
        "sun": (236, 244, 230),
        "heat": (210, 226, 220),
        "line": (36, 72, 78),
        "opening": (70, 110, 104),
        "door": (28, 52, 58),
        "horizon": 76,
        "sun_at": (248, 24, 7),
        "clouds": (
            (12, 6, (196, 220, 222)),
            (26, 4, (150, 188, 192)),
            (42, 5, (214, 232, 228)),
        ),
        "ruins": True,
        "art": (16, 36, 42),
        "label": (12, 28, 34),
    },
    "jupiter": {
        "sky": (214, 168, 78),
        "ground": (92, 58, 28),
        "sun": (236, 210, 140),
        "heat": (196, 72, 42),
        "line": (72, 40, 18),
        "opening": (140, 92, 40),
        "door": (88, 36, 22),
        "horizon": 78,
        "sun_at": (40, 22, 6),
        "clouds": (
            (8, 7, (232, 196, 110)),
            (20, 6, (186, 132, 52)),
            (32, 7, (236, 214, 150)),
            (46, 6, (168, 108, 42)),
            (58, 8, (220, 176, 88)),
        ),
        "storm": True,
        "art": (28, 14, 8),
        "label": (20, 10, 6),
    },
    "saturn": {
        "sky": (228, 206, 140),
        "ground": (120, 96, 48),
        "sun": (244, 232, 190),
        "heat": (210, 180, 100),
        "line": (72, 52, 24),
        "opening": (150, 120, 60),
        "door": (96, 68, 28),
        "horizon": 80,
        "sun_at": (36, 20, 6),
        "clouds": (
            (8, 6, (240, 224, 170)),
            (18, 5, (206, 176, 96)),
            (28, 6, (236, 214, 150)),
            (40, 5, (188, 156, 78)),
            (52, 7, (226, 200, 120)),
        ),
        "rings": True,
        "art": (32, 20, 8),
        "label": (24, 14, 6),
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
