"""Flutter Gates: tap to flap a firefly through gaps in scrolling gates, 1-4 players.

Every tap gives your firefly a small lift; gravity does the rest. Fly through as
many gates as you can - they come faster and the gaps get narrower. Hitting a
gate or the ground ends your flight. With friends, everybody flies the same
course at once and whoever stays in the air longest wins.
"""
import math
import random

from .base import COLORS, GREY, WHITE, Game, scale
from .. import pixelfont

GRAVITY = 105.0      # px/s^2
FLAP = -33.0         # px/s upwards after a tap
MAX_FALL = 48.0
GATE_W = 4
GROUND = (60, 40, 30)
GATE = (40, 190, 120)
GATE_EDGE = (120, 255, 180)

# 3x3 firefly, wings up / wings down
BIRD = (["#.#", "###", ".#."], ["...", "###", "#.#"])
BIRD_PX = tuple([(x, y) for y, row in enumerate(f) for x, ch in enumerate(row) if ch == "#"] for f in BIRD)


class FlutterGates(Game):
    id = "flutter"
    title = "Flutter Gates"
    players = "1-4"
    max_players = 4
    controls = {"type": "tap", "button": "flap", "label": "TAP"}

    def reset(self):
        self.play_t = 0.0
        self.floor = self.h - 2           # ground rows below this line
        self.speed = 22.0
        self.gates = []                   # [x, gap_top, gap_size, passed]
        self.next_gate = self.w + 10.0
        self.scroll = 0.0
        self.particles = []
        self.stars = [(random.uniform(0, self.w), random.randrange(0, self.floor - 2),
                       random.choice((0.15, 0.3))) for _ in range(14)]
        self.birds = []
        for i in range(self.max_players):
            self.birds.append({"x": 14 + 4 * i, "y": self.h / 2 - 3 + 2 * i, "vy": 0.0,
                               "alive": True, "score": 0, "died": None, "flap_t": -1.0})
        self.end_at = None
        self.racers = []

    def name(self, i):
        return "P%d" % (i + 1)

    # ------------------------------------------------------------ helpers
    def _flying(self):
        """Birds on screen: the autopilot demo in the lobby, else the racers."""
        if self.phase == "lobby":
            return [0]
        if self.phase == "countdown":  # whoever is in when the race starts
            self.racers = [i for i in range(self.max_players) if self.slots[i] is not None]
        return self.racers

    def _gap(self):
        n = max((b["score"] for b in self.birds), default=0)
        return max(10, 14 - n // 8)

    def _spawn_gate(self):
        gap = self._gap()
        if self.gates:
            prev = self.gates[-1][1] + self.gates[-1][2] / 2
            centre = prev + random.uniform(-9, 9)
        else:
            centre = self.floor / 2
        lo, hi = 2 + gap / 2, self.floor - 2 - gap / 2
        centre = max(lo, min(hi, centre))
        self.gates.append([float(self.w + 1), int(round(centre - gap / 2)), gap, set()])
        spacing = max(24.0, 34.0 - self.play_t * 0.15)
        self.next_gate = self.w + 1 + GATE_W + spacing

    def _scroll(self, dt):
        dx = self.speed * dt
        self.scroll += dx
        for g in self.gates:
            g[0] -= dx
        self.gates = [g for g in self.gates if g[0] > -GATE_W - 1]
        self.next_gate -= dx
        if self.next_gate <= self.w + 1:
            self._spawn_gate()

    def _collides(self, b):
        x0, y0 = b["x"], b["y"]
        if y0 + 3 > self.floor:
            return True
        for gx, top, gap, _ in self.gates:
            if gx < x0 + 3 and gx + GATE_W > x0:
                if y0 < top or y0 + 3 > top + gap:
                    return True
        return False

    def _move_bird(self, i, dt, flap):
        b = self.birds[i]
        if flap:
            b["vy"] = FLAP
            b["flap_t"] = self.t
        b["vy"] = min(MAX_FALL, b["vy"] + GRAVITY * dt)
        b["y"] += b["vy"] * dt
        if b["y"] < 0:
            b["y"], b["vy"] = 0.0, 0.0

    def _demo_flap(self, b):
        """Autopilot for the lobby background."""
        target = self.floor / 2
        for gx, top, gap, _ in self.gates:
            if gx + GATE_W >= b["x"]:
                target = top + gap / 2 + 1
                break
        return b["y"] > target and b["vy"] > -5

    def _burst(self, x, y, color):
        for _ in range(10):
            a, v = random.uniform(0, 2 * math.pi), random.uniform(6, 22)
            self.particles.append([x, y, v * math.cos(a), v * math.sin(a), random.uniform(0.3, 0.8), color])

    def _move_particles(self, dt):
        for p in list(self.particles):
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += 40 * dt
            p[4] -= dt
            if p[4] <= 0:
                self.particles.remove(p)

    # ------------------------------------------------------------ loop
    def idle(self, dt):
        self._move_particles(dt)
        if self.phase != "lobby":
            # countdown: hover in place so everybody can find their firefly
            for i in self._flying():
                b = self.birds[i]
                b["y"] = self.h / 2 - 3 + 2 * i + math.sin(self.t * 5 + i) * 1.5
                b["vy"] = 0.0
            return
        self.play_t += dt
        self._scroll(dt)
        b = self.birds[0]
        self._move_bird(0, dt, self._demo_flap(b))
        if self._collides(b) or b["y"] > self.floor:
            b["y"], b["vy"] = self.floor / 2, FLAP

    def update_play(self, dt):
        self.play_t += dt
        self._move_particles(dt)
        flying = self._flying()
        if self.end_at is not None:
            if self.play_t >= self.end_at:
                self._end(flying)
            return
        self.speed = min(36.0, 22.0 + self.play_t * 0.25)
        self._scroll(dt)
        for i in flying:
            b = self.birds[i]
            if not b["alive"]:
                continue
            if self.slots[i] is None:  # left the game
                b["alive"], b["died"] = False, self.play_t
                continue
            self._move_bird(i, dt, self.pressed(i, "flap"))
            for g in self.gates:
                if i not in g[3] and g[0] + GATE_W < b["x"]:
                    g[3].add(i)
                    b["score"] += 1
                    self.event(i, "hit")
            if self._collides(b):
                b["alive"], b["died"] = False, self.play_t
                self._burst(b["x"] + 1, b["y"] + 1, COLORS[i])
                self.event(i, "miss")
        if not any(self.birds[i]["alive"] for i in flying):
            self.end_at = self.play_t + 1.5

    def _end(self, flying):
        best = max(self.birds[i]["score"] for i in flying)
        if len(flying) == 1:
            self.finish("GAME OVER", (255, 90, 60), "%d GATES" % best, score=best)
            return
        last = max(self.birds[i]["died"] for i in flying)
        top = [i for i in flying if self.birds[i]["died"] == last]
        if len(top) > 1:  # crashed in the same frame: more gates wins
            most = max(self.birds[i]["score"] for i in top)
            top = [i for i in top if self.birds[i]["score"] == most]
        if len(top) == 1:
            w = top[0]
            self.finish("P%d WINS" % (w + 1), COLORS[w], "%d GATES" % self.birds[w]["score"],
                        winner=w, score=best)
        else:
            self.finish("DRAW", WHITE, "%d GATES" % best, score=best)

    # ------------------------------------------------------------ phones
    def hud(self):
        if self.phase not in ("playing", "over"):
            return ""
        parts = ["P%d %d%s" % (i + 1, self.birds[i]["score"], "" if self.birds[i]["alive"] else " ✕")
                 for i in self._flying()]
        return " · ".join(parts) + (" · best %d" % self.best if self.best else "")

    def play_message(self, side):
        if side not in self.racers:
            return "Race in progress - you are in the next one"
        if not self.birds[side]["alive"]:
            n = self.birds[side]["score"]
            return "Crashed after %d gate%s%s" % (n, "" if n == 1 else "s",
                                                 " - watch the others" if len(self.racers) > 1 else "")
        return "Tap to flap · fly through the gaps"

    def _message(self, side):
        if side is not None and self.phase == "lobby" and len(self.humans()) == 1:
            return "Press Start to fly alone, or wait for friends" + (
                " · best %d" % self.best if self.best else "")
        if (side is not None and self.phase == "over" and self.result and len(self.racers) > 1
                and side in self.racers):
            r, mine = self.result, self.birds[side]["score"]
            msg = "🏆 You win!" if r["winner"] == side else "Draw" if r["winner"] is None else "You lose."
            return "%s · %d gate%s" % (msg, mine, "" if mine == 1 else "s") + (" · new best!" if r["new_best"] else "")
        return super()._message(side)

    # ------------------------------------------------------------ drawing
    def draw_game(self, img, d):
        W, H, fl = self.w, self.h, self.floor
        for x, y, f in self.stars:
            X = int((x - self.scroll * f) % W)
            d.point((X, y), fill=(40, 46, 70))
        for gx, top, gap, _ in self.gates:
            x0 = int(round(gx))
            if top > 0:
                d.rectangle([x0, 0, x0 + GATE_W - 1, top - 1], fill=GATE)
                d.line([x0 - 1, top - 1, x0 + GATE_W, top - 1], fill=GATE_EDGE)
            if top + gap < fl:
                d.rectangle([x0, top + gap, x0 + GATE_W - 1, fl - 1], fill=GATE)
                d.line([x0 - 1, top + gap, x0 + GATE_W, top + gap], fill=GATE_EDGE)
        d.rectangle([0, fl, W - 1, H - 1], fill=GROUND)
        off = int(self.scroll) % 4
        for x in range(-off, W, 4):
            d.point((x, fl), fill=(110, 80, 50))
        for x, y, _, _, life, col in self.particles:
            d.point((int(x), int(y)), fill=scale(col, min(1.0, life * 1.5)))

        px = img.load()
        for i in self._flying():
            b = self.birds[i]
            if not b["alive"]:
                continue
            frame = 0 if self.t - b["flap_t"] < 0.12 or int(self.t * 6) % 2 else 1
            col = COLORS[i]
            for dx, dy in BIRD_PX[frame]:
                X, Y = int(b["x"]) + dx, int(round(b["y"])) + dy
                if 0 <= X < W and 0 <= Y < H:
                    px[X, Y] = col

        if self.phase in ("playing", "over"):
            flying = self._flying()
            if len(flying) == 1:
                txt = str(self.birds[flying[0]]["score"])
                pixelfont.draw_text(img, ((W - pixelfont.text_width(txt)) // 2, 1), txt, WHITE)
            else:
                x = 2
                for i in flying:
                    col = COLORS[i] if self.birds[i]["alive"] else scale(GREY, 0.6)
                    x = pixelfont.draw_text(img, (x, 1), str(self.birds[i]["score"]), col) + 4
