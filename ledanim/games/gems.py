"""Gem Clash: a two-player falling-gem duel, 1-2 players (the computer fills in).

Pairs of gems fall into each player's well (6 x 13). Gems of one color that touch
stay put until a crash gem (blinking) of the same color lands next to them: then
the whole connected group shatters. Same-colored gems that form a rectangle of at
least 2 x 2 fuse into a power gem, which is worth more. Chains (clears caused by
gems falling after a clear) multiply the damage.

Damage arrives at the opponent as counter gems: dim gems that count down with each
of their pieces and then turn into normal gems. Which color lands in which column
is decided by the attacker's attack pattern, picked on the phone before the match.
A prism appears every 25 pieces; it shatters every gem of the color it lands on.
"""
import random

from .base import GREY, WHITE, Game, scale
from .. import pixelfont

COLS, ROWS = 6, 13
CELL = 2
GEM_COLORS = [(255, 40, 40), (40, 220, 60), (50, 110, 255), (255, 200, 0)]
GEM_HEX = ["#ff2828", "#28dc3c", "#326eff", "#ffc800"]
NORMAL, CRASH, COUNTER, PRISM = "n", "c", "t", "p"
SPAWN_COL = 2           # pivot column; the second gem starts above it
COUNTER_TURNS = 5       # pieces until a counter gem turns into a normal gem
MAX_DROP = 5 * COLS     # most counter gems dropped at once; the rest waits
PRISM_EVERY = 25
CRASH_CHANCE = 0.2

R, G, B, Y = 0, 1, 2, 3
PATTERNS = [  # 4 rows x 6 columns, top row lands first; "factor" scales damage sent
    {"id": "pillars", "name": "Pillars", "factor": 1.0,
     "desc": "Each column its own color",
     "grid": [[R, G, B, Y, R, G]] * 4},
    {"id": "bands", "name": "Bands", "factor": 1.25,
     "desc": "One color per row · hits harder, but easy to clear",
     "grid": [[R] * 6, [G] * 6, [B] * 6, [Y] * 6]},
    {"id": "stairs", "name": "Stairs", "factor": 1.0,
     "desc": "Diagonal stripes",
     "grid": [[(c + r) % 4 for c in range(COLS)] for r in range(4)]},
    {"id": "split", "name": "Split", "factor": 1.0,
     "desc": "Two halves that swap colors",
     "grid": [[R, R, R, G, G, G], [B, B, B, Y, Y, Y], [G, G, G, R, R, R], [Y, Y, Y, B, B, B]]},
    {"id": "checker", "name": "Checker", "factor": 0.8,
     "desc": "Hard to clear · sends fewer gems",
     "grid": [[R, G, R, G, R, G], [B, Y, B, Y, B, Y], [G, R, G, R, G, R], [Y, B, Y, B, Y, B]]},
    {"id": "random", "name": "Random", "factor": 1.0,
     "desc": "A new mix every time",
     "grid": None},
]
PATTERN_BY_ID = {p["id"]: p for p in PATTERNS}
# a partly filled row of counter gems fills the columns in this order
FILL_ORDER = [0, 5, 2, 3, 1, 4]
# satellite offsets around the pivot, clockwise: up, right, down, left
ROT = [(0, -1), (1, 0), (0, 1), (-1, 0)]


class Gem:
    __slots__ = ("color", "kind", "timer", "power")

    def __init__(self, color, kind=NORMAL, timer=0):
        self.color, self.kind, self.timer = color, kind, timer
        self.power = None  # (x, y, w, h) of the power gem it belongs to

    def copy(self):
        g = Gem(self.color, self.kind, self.timer)
        g.power = self.power
        return g


def new_grid():
    return [[None] * COLS for _ in range(ROWS)]


def copy_grid(grid):
    return [[g.copy() if g else None for g in row] for row in grid]


def matches(a, b):
    """Gems that join one group: same color, neither a counter gem nor a prism."""
    return (a and b and a.color == b.color and a.kind in (NORMAL, CRASH)
            and b.kind in (NORMAL, CRASH))


# ------------------------------------------------------------------ board rules
def fall_step(grid):
    """Move every unsupported gem (or whole power gem) down one row. True if any moved."""
    moved = False
    done = set()
    for y in range(ROWS - 2, -1, -1):
        for x in range(COLS):
            g = grid[y][x]
            if g is None or id(g) in done:
                continue
            if g.power:
                px, py, pw, ph = g.power
                if (x, y) != (px, py + ph - 1):
                    continue  # move the whole block from its bottom-left cell
                bottom = py + ph - 1
                if bottom + 1 >= ROWS or any(grid[bottom + 1][cx] for cx in range(px, px + pw)):
                    for cy in range(py, py + ph):
                        for cx in range(px, px + pw):
                            done.add(id(grid[cy][cx]))
                    continue
                for cy in range(bottom, py - 1, -1):
                    for cx in range(px, px + pw):
                        grid[cy + 1][cx] = grid[cy][cx]
                        grid[cy][cx] = None
                rect = (px, py + 1, pw, ph)
                for cy in range(py + 1, py + ph + 1):
                    for cx in range(px, px + pw):
                        grid[cy][cx].power = rect
                        done.add(id(grid[cy][cx]))
                moved = True
            elif grid[y + 1][x] is None:
                grid[y + 1][x], grid[y][x] = g, None
                done.add(id(g))
                moved = True
    return moved


def settle(grid):
    while fall_step(grid):
        pass


def _plain(grid, x, y, color):
    g = grid[y][x]
    return g is not None and g.kind == NORMAL and g.power is None and g.color == color


def _set_power(grid, rect):
    x, y, w, h = rect
    for cy in range(y, y + h):
        for cx in range(x, x + w):
            grid[cy][cx].power = rect


def form_power(grid):
    """Grow existing power gems by whole rows/columns, then fuse new 2x2+ rectangles."""
    grown = True
    while grown:
        grown = False
        seen = set()
        for row in grid:
            for g in row:
                if not g or not g.power or g.power in seen:
                    continue
                seen.add(g.power)
                x, y, w, h = g.power
                c = g.color
                for nx, ny, nw, nh, cells in (
                        (x, y - 1, w, h + 1, [(cx, y - 1) for cx in range(x, x + w)]),
                        (x, y, w, h + 1, [(cx, y + h) for cx in range(x, x + w)]),
                        (x - 1, y, w + 1, h, [(x - 1, cy) for cy in range(y, y + h)]),
                        (x, y, w + 1, h, [(x + w, cy) for cy in range(y, y + h)])):
                    if all(0 <= cx < COLS and 0 <= cy < ROWS and _plain(grid, cx, cy, c)
                           for cx, cy in cells):
                        _set_power(grid, (nx, ny, nw, nh))
                        grown = True
                        break
                if grown:
                    break
            if grown:
                break
    while True:
        best = None
        for y in range(ROWS - 1):
            for x in range(COLS - 1):
                g = grid[y][x]
                if not g or not _plain(grid, x, y, g.color):
                    continue
                c = g.color
                max_w = 0
                while x + max_w < COLS and _plain(grid, x + max_w, y, c):
                    max_w += 1
                width, h = max_w, 0
                while y + h < ROWS:
                    run = 0
                    while run < width and _plain(grid, x + run, y + h, c):
                        run += 1
                    if run < 2:
                        break
                    width, h = run, h + 1
                    if h >= 2 and (best is None or width * h > best[2] * best[3]):
                        best = (x, y, width, h)
        if best is None:
            return
        _set_power(grid, best)


def find_clears(grid):
    """Cells that shatter now: groups touched by a same-colored crash gem, plus
    counter gems right next to them."""
    clear = set()
    for y in range(ROWS):
        for x in range(COLS):
            g = grid[y][x]
            if not g or g.kind != CRASH or (x, y) in clear:
                continue
            if not any(0 <= x + dx < COLS and 0 <= y + dy < ROWS and matches(g, grid[y + dy][x + dx])
                       for dx, dy in ROT):
                continue
            stack, group = [(x, y)], {(x, y)}
            while stack:
                cx, cy = stack.pop()
                for dx, dy in ROT:
                    nx, ny = cx + dx, cy + dy
                    if (0 <= nx < COLS and 0 <= ny < ROWS and (nx, ny) not in group
                            and matches(g, grid[ny][nx])):
                        group.add((nx, ny))
                        stack.append((nx, ny))
            clear |= group
    if clear:
        for cx, cy in list(clear):
            for dx, dy in ROT:
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < COLS and 0 <= ny < ROWS and grid[ny][nx] and grid[ny][nx].kind == COUNTER:
                    clear.add((nx, ny))
    return clear


def prism_clears(grid):
    """Prisms shatter every gem of the color they rest on (or just vanish on the floor)."""
    clear = set()
    for y in range(ROWS):
        for x in range(COLS):
            g = grid[y][x]
            if g and g.kind == PRISM:
                clear.add((x, y))
                below = grid[y + 1][x] if y + 1 < ROWS else None
                if below and below.kind != PRISM:
                    for yy in range(ROWS):
                        for xx in range(COLS):
                            o = grid[yy][xx]
                            if o and o.color == below.color and o.kind != PRISM:
                                clear.add((xx, yy))
    return clear


def damage(grid, cells, chain, prism=False):
    """Attack value of shattering `cells` as step `chain` (1, 2, ...) of a chain."""
    value = 0.0
    for x, y in cells:
        g = grid[y][x]
        value += 0.5 if g.kind == COUNTER else 2.0 if g.power else 1.0
    if prism:
        value *= 0.5
    return value * chain


def remove(grid, cells):
    for x, y in cells:
        grid[y][x] = None
    for row in grid:  # power gems with a missing cell break apart
        for g in row:
            if g and g.power:
                px, py, pw, ph = g.power
                if any(grid[cy][cx] is None for cy in range(py, py + ph) for cx in range(px, px + pw)):
                    g.power = None


def resolve_all(grid):
    """Resolve everything at once (for the computer's look-ahead). Returns damage."""
    total, chain = 0.0, 0
    settle(grid)
    p = prism_clears(grid)
    if p:
        total += damage(grid, p, 1, prism=True)
        remove(grid, p)
        settle(grid)
    while True:
        form_power(grid)
        cells = find_clears(grid)
        if not cells:
            return total
        chain += 1
        total += damage(grid, cells, chain)
        remove(grid, cells)
        settle(grid)


def heights(grid):
    out = []
    for x in range(COLS):
        y = 0
        while y < ROWS and grid[y][x] is None:
            y += 1
        out.append(ROWS - y)
    return out


# ------------------------------------------------------------------ one player's well
class Board:
    def __init__(self, side, pattern):
        self.side = side
        self.pattern = pattern
        self.grid = new_grid()
        self.piece = None         # {"x", "y", "rot", "gems": [pivot, satellite]}
        self.state = "spawn"      # spawn | piece | resolve | dead
        self.step, self.step_t = "", 0.0
        self.fall_acc = 0.0
        self.lock_t = 0.0
        self.pieces = 0
        self.next = [self._rand_pair(), self._rand_pair()]
        self.chain = 0
        self.turn_damage = 0.0
        self.flashing = set()
        self.incoming = 0         # counter gems waiting to drop on this board
        self.attacker_pattern = None
        self.score = 0
        self.max_chain = 0
        self.chain_show = (0, 0.0)  # (chain, time left) for the matrix
        self.hit_flash = 0.0
        self.move_t = {"left": 0.0, "right": 0.0}
        self.ai_plan = None
        self.ai_t = 0.0

    def _rand_pair(self):
        pair = []
        for _ in range(2):
            kind = CRASH if random.random() < CRASH_CHANCE else NORMAL
            pair.append(Gem(random.randrange(4), kind))
        return pair

    # ---------------------------------------------------------- piece
    def cells(self, x=None, y=None, rot=None):
        p = self.piece
        x = p["x"] if x is None else x
        y = p["y"] if y is None else y
        rot = p["rot"] if rot is None else rot
        dx, dy = ROT[rot]
        return [(x, y), (x + dx, y + dy)]

    def free(self, cells):
        for x, y in cells:
            if not 0 <= x < COLS or y >= ROWS:
                return False
            if y >= 0 and self.grid[y][x] is not None:
                return False
        return True

    def spawn(self):
        gems = self.next.pop(0)
        self.pieces += 1
        if self.pieces % PRISM_EVERY == 0:
            gems[1] = Gem(-1, PRISM)
        self.next.append(self._rand_pair())
        self.piece = {"x": SPAWN_COL, "y": 0, "rot": 0, "gems": gems}
        self.fall_acc = self.lock_t = 0.0
        self.ai_plan = None
        if not self.free(self.cells()):
            self.piece = None
            self.state = "dead"
            return False
        self.state = "piece"
        return True

    def shift(self, dx):
        p = self.piece
        if p and self.free(self.cells(x=p["x"] + dx)):
            p["x"] += dx
            return True
        return False

    def rotate(self, d):
        p = self.piece
        if not p:
            return False
        rot = (p["rot"] + d) % 4
        for kx, ky in ((0, 0), (-ROT[rot][0], 0), (0, -1)):  # wall / floor kicks
            if self.free(self.cells(x=p["x"] + kx, y=p["y"] + ky, rot=rot)):
                p["x"] += kx
                p["y"] += ky
                p["rot"] = rot
                return True
        # squeezed in a one-wide gap: swap the two gems instead
        if rot % 2 == 0:
            p["gems"].reverse()
            return True
        return False

    def can_fall(self):
        return self.free([(x, y + 1) for x, y in self.cells()])

    def lock(self):
        for (x, y), g in zip(self.cells(), self.piece["gems"]):
            if y >= 0:
                self.grid[y][x] = g
        self.piece = None
        self.state = "resolve"
        self.chain = 0
        self.turn_damage = 0.0
        self._begin("fall")

    # ---------------------------------------------------------- resolving
    def _begin(self, step):
        self.step, self.step_t = step, 0.0

    def update_resolve(self, dt):
        """Animated resolution. Returns 'turn' when this player's turn is complete."""
        self.step_t += dt
        if self.step == "fall":
            if self.step_t < 0.03:
                return None
            self.step_t = 0.0
            if not fall_step(self.grid):
                self._begin("prism" if self.chain == 0 else "match")
        elif self.step == "prism":
            cells = prism_clears(self.grid)
            if cells:
                self.turn_damage += damage(self.grid, cells, 1, prism=True)
                self.flashing = cells
                self._begin("flash")
            else:
                self._begin("match")
        elif self.step == "match":
            form_power(self.grid)
            cells = find_clears(self.grid)
            if cells:
                self.chain += 1
                self.turn_damage += damage(self.grid, cells, self.chain)
                self.flashing = cells
                if self.chain >= 2:
                    self.chain_show = (self.chain, 1.5)
                self.max_chain = max(self.max_chain, self.chain)
                self._begin("flash")
            else:
                return "turn"
        elif self.step == "flash":
            if self.step_t >= 0.4:
                self.score += len(self.flashing) * 10 * max(1, self.chain)
                remove(self.grid, self.flashing)
                self.flashing = set()
                self._begin("fall")
        elif self.step == "garbage":
            if self.step_t >= 0.03:
                self.step_t = 0.0
                if not fall_step(self.grid):
                    return "done"
        return None

    def tick_counters(self):
        for row in self.grid:
            for g in row:
                if g and g.kind == COUNTER:
                    g.timer -= 1
                    if g.timer <= 0:
                        g.kind, g.timer = NORMAL, 0

    def drop_counters(self):
        """Drop waiting counter gems in the attacker's pattern. True if any dropped."""
        n = min(self.incoming, MAX_DROP)
        if n <= 0:
            return False
        self.incoming -= n
        pat = self.attacker_pattern or PATTERN_BY_ID["random"]
        grid = pat["grid"] or [[random.randrange(4) for _ in range(COLS)] for _ in range(4)]
        stacks = [[] for _ in range(COLS)]
        for k in range(n):
            r, i = divmod(k, COLS)
            col = FILL_ORDER[i] if n - r * COLS < COLS else i
            stacks[col].append(grid[r % len(grid)][col])
        for x, colors in enumerate(stacks):
            # the pattern's first row ends up lowest, right on top of the stack
            top = next((y for y in range(ROWS) if self.grid[y][x]), ROWS)
            for k, c in enumerate(colors):
                y = top - 1 - k
                if y >= 0:
                    self.grid[y][x] = Gem(c, COUNTER, COUNTER_TURNS)
        self.hit_flash = 0.6
        self._begin("garbage")
        return True

    # ---------------------------------------------------------- computer player
    def plan_ai(self, skill):
        """Pick a (column, rotation) for the current piece by trying every placement."""
        options = []
        base_h = heights(self.grid)
        for rot in range(4):
            for x in range(COLS):
                dx, dy = ROT[rot]
                if not 0 <= x + dx < COLS:
                    continue
                grid = copy_grid(self.grid)
                cols = {}
                ok = True
                gems = self.piece["gems"]
                order = [(0, gems[0]), (1, gems[1])]
                if dy < 0:
                    pass  # pivot lands first, satellite on top
                elif dy > 0:
                    order.reverse()
                for idx, g in order:
                    cx = x + (dx if idx == 1 else 0)
                    h = base_h[cx] + cols.get(cx, 0)
                    if h >= ROWS:
                        ok = False
                        break
                    grid[ROWS - 1 - h][cx] = g.copy()
                    cols[cx] = cols.get(cx, 0) + 1
                if not ok:
                    continue
                touch = 0
                for cx in cols:
                    y = ROWS - base_h[cx] - cols[cx]
                    for yy in range(y, y + cols[cx]):
                        g = grid[yy][cx]
                        for ddx, ddy in ROT:
                            nx, ny = cx + ddx, yy + ddy
                            if 0 <= nx < COLS and 0 <= ny < ROWS and matches(g, grid[ny][nx]):
                                touch += 1
                dmg = resolve_all(grid)
                hs = heights(grid)
                danger = max(hs[SPAWN_COL], hs[SPAWN_COL + 1])
                score = dmg * 12 + touch * 1.5 - sum(h * h for h in hs) * 0.04
                score -= max(0, danger - 8) * 25
                options.append((score + random.uniform(0, 3 * (1 - skill)), x, rot))
        if not options:
            return (SPAWN_COL, 0)
        options.sort(reverse=True)
        pick = options[0] if random.random() < skill else random.choice(options[:4])
        return (pick[1], pick[2])


# ------------------------------------------------------------------ the game
class GemClash(Game):
    """Two wells side by side. Shatter gems to bury the other player in counter gems;
    whoever's well overflows at the top loses."""
    id = "gems"
    title = "Gem Clash"
    players = "1-2"
    max_players = 2
    controls = {"type": "keys", "rows": [
        [{"b": "ccw", "label": "↺", "keys": ["z", "q"]},
         {"b": "cw", "label": "↻", "keys": ["x", "e", "arrowup", "w", " "]}],
        [{"b": "left", "label": "◀", "keys": ["arrowleft", "a"]},
         {"b": "down", "label": "▼", "keys": ["arrowdown", "s"]},
         {"b": "right", "label": "▶", "keys": ["arrowright", "d"]}]]}
    FPS = 50
    REPEAT_DELAY, REPEAT_EVERY = 0.17, 0.06
    SOFT_DROP = 20.0      # rows per second while ▼ is held
    LOCK_DELAY = 0.4
    AI_SKILL = 0.75
    AI_STEP = 0.13        # seconds between the computer's moves

    def start(self):
        self.choice = {0: "pillars", 1: "stairs"}
        self.wins = [0, 0]
        self._who = [None, None]
        super().start()

    # ------------------------------------------------------------ state
    def reset(self):
        for i in (0, 1):  # a new player in a slot starts with a clean tally
            if self.slots[i] != self._who[i]:
                self._who[i] = self.slots[i]
                self.wins = [0, 0]
        self.boards = [Board(i, self._pattern(i)) for i in (0, 1)]
        self.match_t = 0.0
        self.loser = None
        self.end_t = 0.0

    def _pattern(self, i):
        if self.slots[i] is None:  # the computer picks something different each match
            return random.choice([p for p in PATTERNS if p["id"] != "random"])
        return PATTERN_BY_ID[self.choice.get(i, "pillars")]

    def gravity(self):
        return 1.2 + min(3.0, self.match_t / 40.0)  # rows per second, slowly faster

    def hud(self):
        if not hasattr(self, "boards"):
            return ""
        a, b = self.boards
        return "%d : %d   ·   wins %d–%d" % (a.score, b.score, self.wins[0], self.wins[1])

    def play_message(self, side):
        b = self.boards[side]
        bits = []
        if b.incoming:
            bits.append("⚠ %d counter gems incoming" % b.incoming)
        if b.chain_show[1] > 0:
            bits.append("Chain ×%d!" % b.chain_show[0])
        if not bits:
            bits.append("Attack: %s" % b.pattern["name"])
            if self.slots[1 - side] is None:
                bits.append("vs computer")
        return " · ".join(bits)

    def view_extra(self, side):
        other = 1 - side
        if self.slots[other] is None:
            note = "The computer picks its own pattern."
        else:
            note = "Player %d attacks with %s." % (other + 1, PATTERN_BY_ID[self.choice.get(other, "pillars")]["name"])
        options = [{"id": p["id"], "name": p["name"], "desc": p["desc"],
                    "grid": [[GEM_HEX[c] for c in row] for row in p["grid"]] if p["grid"] else None}
                   for p in PATTERNS]
        return {"picker": {"title": "Your attack pattern", "button": "pat:",
                           "options": options, "selected": self.choice.get(side, "pillars"),
                           "note": "Counter gems land on your opponent in these colors. " + note,
                           "open": self.phase in ("lobby", "over")}}

    # ------------------------------------------------------------ loop
    def _take_picks(self):
        if self.phase == "playing":
            return
        for i in (0, 1):
            for b in self._presses.get(i, ()):
                if b.startswith("pat:") and b[4:] in PATTERN_BY_ID:
                    self.choice[i] = b[4:]
                    if self.phase in ("lobby", "countdown") and self.slots[i] is not None:
                        self.boards[i].pattern = PATTERN_BY_ID[b[4:]]

    def idle(self, dt):
        self._take_picks()
        for b in self.boards:
            b.hit_flash = max(0.0, b.hit_flash - dt)
            b.chain_show = (b.chain_show[0], max(0.0, b.chain_show[1] - dt))

    def update_play(self, dt):
        self.match_t += dt
        self.idle(dt)
        if self.loser is not None:
            self.end_t += dt
            if self.end_t >= 1.5:
                w = 1 - self.loser
                self.wins[w] += 1
                self.event(w, "point")
                self.event(self.loser, "miss")
                a, b = self.boards
                self.finish("%s WINS" % self.name(w), self.COLORS[w],
                            "WINS %d-%d   BEST CHAIN %d" % (self.wins[0], self.wins[1],
                                                           self.boards[w].max_chain), winner=w)
            return
        for i, b in enumerate(self.boards):
            self._update_board(i, b, dt)
        dead = [i for i, b in enumerate(self.boards) if b.state == "dead"]
        if dead:
            self.loser = dead[0] if len(dead) == 1 else random.choice(dead)

    def _update_board(self, i, b, dt):
        if b.state == "spawn":
            if b.spawn():
                b.ai_t = 0.0
        elif b.state == "piece":
            self._control(i, b, dt)
        elif b.state == "resolve":
            done = b.update_resolve(dt)
            if done == "turn":
                self._end_turn(i, b)
            elif done == "done":
                b.state = "spawn"

    def _control(self, i, b, dt):
        soft = False
        if self.slots[i] is None:
            soft = self._ai(b, dt)
        else:
            if self.pressed(i, "cw"):
                b.rotate(1)
            if self.pressed(i, "ccw"):
                b.rotate(-1)
            for name, dx in (("left", -1), ("right", 1)):
                if self.pressed(i, name):
                    b.shift(dx)
                    b.move_t[name] = -self.REPEAT_DELAY
                elif self.held(i, name):
                    b.move_t[name] += dt
                    while b.move_t[name] >= self.REPEAT_EVERY:
                        b.move_t[name] -= self.REPEAT_EVERY
                        b.shift(dx)
            soft = self.held(i, "down")
        speed = self.SOFT_DROP if soft else self.gravity()
        if b.can_fall():
            b.lock_t = 0.0
            b.fall_acc += speed * dt
            while b.fall_acc >= 1 and b.can_fall():
                b.fall_acc -= 1
                b.piece["y"] += 1
                if soft:
                    b.score += 1
        else:
            b.fall_acc = 0.0
            b.lock_t += dt
            if b.lock_t >= (0.05 if soft else self.LOCK_DELAY):
                b.lock()
                self.event(i, "hit")

    def _ai(self, b, dt):
        if b.ai_plan is None:
            b.ai_plan = b.plan_ai(self.AI_SKILL)
        b.ai_t += dt
        if b.ai_t < self.AI_STEP:
            return False
        tx, trot = b.ai_plan
        p = b.piece
        if p["rot"] != trot:
            b.ai_t = 0.0
            if not b.rotate(1 if (trot - p["rot"]) % 4 != 3 else -1):
                b.ai_plan = (tx, p["rot"])
            return False
        if p["x"] != tx:
            b.ai_t = 0.0
            if not b.shift(1 if tx > p["x"] else -1):
                b.ai_plan = (p["x"], trot)
            return False
        return True

    def _end_turn(self, i, b):
        """A piece and everything it set off are done: send damage, tick and drop counters."""
        other = self.boards[1 - i]
        if b.turn_damage > 0:
            sent = int(b.turn_damage * b.pattern["factor"] * 0.5 + 0.5)
            cancel = min(sent, b.incoming)
            b.incoming -= cancel
            sent -= cancel
            if sent:
                other.incoming += sent
                other.attacker_pattern = b.pattern
                self.event(i, "power")
        b.tick_counters()
        if b.incoming and b.drop_counters():
            self.event(i, "miss")
        else:
            b.state = "spawn"

    # ------------------------------------------------------------ drawing
    def _layout(self):
        bw = COLS * CELL
        y0 = self.h - 1 - ROWS * CELL
        margin = 3 if self.w >= 64 else 2
        return [margin, self.w - margin - bw], y0

    def draw_game(self, img, d):
        xs, y0 = self._layout()
        bw = COLS * CELL
        for i, b in enumerate(self.boards):
            x0 = xs[i]
            frame = scale(self.COLORS[i], 0.35 if self.slots[i] is not None else 0.18)
            if b.hit_flash > 0 and int(self.t * 12) % 2:
                frame = (255, 60, 40)
            if self.loser == i:
                frame = scale((255, 40, 40), 0.5 + 0.5 * (int(self.t * 6) % 2))
            d.line([x0 - 1, y0, x0 - 1, self.h - 1], fill=frame)
            d.line([x0 + bw, y0, x0 + bw, self.h - 1], fill=frame)
            d.line([x0 - 1, self.h - 1, x0 + bw, self.h - 1], fill=frame)
            self._draw_grid(d, b, x0, y0)
            if b.piece and self.phase == "playing":
                off = 1 if b.fall_acc >= 0.5 and b.can_fall() else 0
                for (cx, cy), g in zip(b.cells(), b.piece["gems"]):
                    if cy >= 0:
                        self._draw_gem(d, g, x0 + cx * CELL, y0 + cy * CELL + off)
            self._draw_incoming(d, b, x0, y0)
        if self.w >= 64:
            self._draw_middle(img, d, xs, y0)

    def _draw_gem(self, d, g, x, y, flash=False):
        if g.kind == PRISM:
            col = GEM_COLORS[int(self.t * 10) % 4]
            d.rectangle([x, y, x + 1, y + 1], fill=col)
            d.point((x + (int(self.t * 10) % 2), y), fill=WHITE)
            return
        col = GEM_COLORS[g.color]
        if flash:
            col = WHITE if int(self.t * 16) % 2 else col
            d.rectangle([x, y, x + 1, y + 1], fill=col)
        elif g.kind == CRASH:
            on = int(self.t * 4) % 2
            d.rectangle([x, y, x + 1, y + 1], fill=scale(col, 0.35))
            d.point([(x, y), (x + 1, y + 1)], fill=col if on else scale(col, 0.7))
            d.point([(x + 1, y), (x, y + 1)], fill=scale(WHITE, 0.8) if on else scale(col, 0.35))
        elif g.kind == COUNTER:
            f = 0.6 if g.timer <= 1 and int(self.t * 6) % 2 else 0.22
            d.rectangle([x, y, x + 1, y + 1], fill=scale(col, f))
            d.point((x, y), fill=scale(col, f + 0.25))
        else:
            d.rectangle([x, y, x + 1, y + 1], fill=col)

    def _draw_grid(self, d, b, x0, y0):
        for y in range(ROWS):
            for x in range(COLS):
                g = b.grid[y][x]
                if g is None:
                    continue
                px, py = x0 + x * CELL, y0 + y * CELL
                flash = (x, y) in b.flashing
                if g.power and not flash:
                    rx, ry, rw, rh = g.power
                    col = GEM_COLORS[g.color]
                    edge = x in (rx, rx + rw - 1) or y in (ry, ry + rh - 1)
                    shine = 0.5 + 0.5 * (((x + y + int(self.t * 6)) % 6) == 0)
                    d.rectangle([px, py, px + 1, py + 1],
                                fill=col if edge else scale(col, 0.45 + 0.4 * shine))
                    # top-left highlight of the whole block
                    if (x, y) == (rx, ry):
                        d.point((px, py), fill=scale(WHITE, 0.9))
                else:
                    self._draw_gem(d, g, px, py, flash)

    def _draw_incoming(self, d, b, x0, y0):
        """Waiting counter gems as dots above the well: one dot per gem, red for full rows."""
        n = b.incoming
        if not n:
            return
        rows, rest = divmod(n, COLS)
        x = x0
        for _ in range(min(rows, 6)):
            d.line([x, 1, x + 1, 1], fill=(255, 60, 40))
            x += 3
        for k in range(rest):
            if x <= x0 + COLS * CELL - 1:
                d.point((x, 1), fill=(255, 200, 120))
                x += 2

    def _draw_middle(self, img, d, xs, y0):
        bw = COLS * CELL
        left, right = xs[0] + bw + 2, xs[1] - 3
        mid = self.w // 2
        # next pieces, right beside each well
        for i, b in enumerate(self.boards):
            nx = left if i == 0 else right - 1
            for k, g in enumerate(reversed(b.next[0])):
                self._draw_gem(d, g, nx, y0 + k * CELL)
        if right - left < 24 or self.phase == "lobby":
            return
        x = mid - pixelfont.text_width("%d-%d" % tuple(self.wins)) // 2
        x = pixelfont.draw_text(img, (x, 1), str(self.wins[0]), self.COLORS[0])
        x = pixelfont.draw_text(img, (x, 1), "-", GREY)
        pixelfont.draw_text(img, (x, 1), str(self.wins[1]), self.COLORS[1])
        # attack patterns as 6 x 4 dots
        for i, b in enumerate(self.boards):
            px = left + 4 if i == 0 else right - 3 - COLS
            pat = b.pattern["grid"]
            for r in range(4):
                for c in range(COLS):
                    col = GEM_COLORS[pat[r][c]] if pat else GEM_COLORS[(c * 7 + r * 3 + int(self.t * 3)) % 4]
                    d.point((px + c, 9 + r), fill=scale(col, 0.8))
        # big chain announcements
        for i, b in enumerate(self.boards):
            chain, left_t = b.chain_show
            if left_t > 0 and self.phase == "playing":
                text = "X%d" % chain
                tx = left + 3 if i == 0 else right - 2 - pixelfont.text_width(text)
                pixelfont.draw_text(img, (tx, 17), text, WHITE if int(self.t * 8) % 2 else self.COLORS[i])
        if self.phase == "playing" and right - left >= 40:
            for i, b in enumerate(self.boards):
                s = str(b.score)
                tx = left + 3 if i == 0 else right - 2 - pixelfont.text_width(s)
                pixelfont.draw_text(img, (tx, self.h - 1 - pixelfont.HEIGHT), s, scale(self.COLORS[i], 0.8))

    def _draw_lobby(self, img):
        super()._draw_lobby(img)
        if self.w < 64:
            return
        for i, b in enumerate(self.boards):  # each side's attack pattern under its name
            px = 6 if i == 0 else self.w - 6 - COLS
            pat = b.pattern["grid"]
            for r in range(4):
                for c in range(COLS):
                    col = GEM_COLORS[pat[r][c]] if pat else GEM_COLORS[(c * 7 + r * 3 + int(self.t * 3)) % 4]
                    img.putpixel((px + c, 20 + r), col)
