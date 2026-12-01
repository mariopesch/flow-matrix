"""Rocket Run: a runner with a rocket pack dashes through an endless lab, one player.

Hold the button to fire the rocket pack and rise, let go to drop back down.
Dodge laser bars and homing missiles (a blinking "!" warns you where they come
in), collect coins, and grab a shield bubble to survive one hit. The run gets
faster the farther you go. Score = distance in meters + 5 per coin.
"""
import math
import random

from .base import GREY, WHITE, Game, centered, scale
from .. import pixelfont

GRAVITY = 85.0
THRUST = 190.0          # upwards acceleration while holding
MAX_VY = 42.0
RUNNER = (0, 170, 255)
SKIN = (255, 200, 150)
PACK = (150, 150, 165)
LASER = (255, 40, 60)
LASER_HOT = (255, 170, 170)
NODE = (255, 200, 60)
COIN = (255, 210, 40)
MISSILE = (230, 230, 240)
SHIELD = (90, 200, 255)
WALL = (35, 38, 52)
WALL_LINE = (70, 76, 100)
PX_PER_M = 4.0          # how many pixels make a meter


class RocketRun(Game):
    id = "rocket"
    title = "Rocket Run"
    players = "1"
    max_players = 1
    controls = {"type": "tap", "button": "boost", "label": "HOLD"}
    PW, PH = 3, 5            # runner size

    def reset(self):
        self.top, self.bottom = 2, self.h - 3   # playable rows top..bottom
        self.x = 14
        self.y = float(self.bottom - self.PH + 1)
        self.vy = 0.0
        self.speed = 30.0
        self.dist = 0.0
        self.coins = 0
        self.play_t = 0.0
        self.shield = False
        self.inv = 0.0
        self.lasers = []          # [x1, y1, x2, y2]  (x scrolls)
        self.coin_list = []       # [x, y]
        self.pickups = []         # [x, y] shield bubbles
        self.missiles = []        # dict(state, y, x, t)
        self.particles = []
        self.next_obstacle = self.w + 20.0
        self.next_missile = 14.0
        self.next_shield = random.uniform(25, 40)
        self.end_at = None
        self.boosting = False

    @property
    def score(self):
        return int(self.dist / PX_PER_M) + 5 * self.coins

    # ------------------------------------------------------------ spawning
    def _spawn(self):
        x = float(self.w + 2)
        room = self.bottom - self.top + 1
        kind = random.choices(["vbar", "hbar", "diag", "pair", "coins"], [3, 2, 3, 1, 2])[0]
        if self.dist < 60 * PX_PER_M and kind == "pair":
            kind = "vbar"
        length = random.randint(8, min(15, 9 + int(self.dist / (100 * PX_PER_M)) * 2))
        if kind == "vbar":
            y = random.randint(self.top, self.bottom - length + 1)
            self.lasers.append([x, y, x, y + length - 1])
            width = 1
        elif kind == "hbar":
            y = random.randint(self.top + 1, self.bottom - 1)
            self.lasers.append([x, y, x + length, y])
            width = length
        elif kind == "diag":
            d = int(length * 0.7)
            y = random.randint(self.top, self.bottom - d)
            if random.random() < 0.5:
                self.lasers.append([x, y, x + d, y + d])
            else:
                self.lasers.append([x, y + d, x + d, y])
            width = d
        elif kind == "pair":  # top and bottom bar with a gap to squeeze through
            gap = random.randint(9, 11)
            g0 = random.randint(self.top + 3, self.bottom - gap - 2)
            self.lasers.append([x, self.top, x, g0 - 1])
            self.lasers.append([x, g0 + gap, x, self.bottom])
            width = 1
        else:  # a little block or wave of coins
            y0 = random.randint(self.top + 2, self.bottom - 6)
            n = random.randint(6, 12)
            wave = random.random() < 0.5
            for k in range(n):
                yy = y0 + (round(2.5 * math.sin(k * 0.7)) if wave else (k % 2) * 2)
                self.coin_list.append([x + k * 3, max(self.top, min(self.bottom, yy))])
            width = n * 3
        # coins between obstacles now and then
        if kind != "coins" and random.random() < 0.35:
            y = random.randint(self.top + 1, self.bottom - 1)
            for k in range(4):
                self.coin_list.append([x + width + 6 + k * 3, y])
            width += 18
        gap = max(16.0, 30.0 - self.dist / (40 * PX_PER_M))
        self.next_obstacle = x + width + gap + random.uniform(0, 10)

    def _launch_missile(self):
        self.missiles.append({"state": "warn", "t": 0.0, "y": self.y + 2, "x": float(self.w + 3)})

    # ------------------------------------------------------------ physics
    def _scroll(self, dt):
        dx = self.speed * dt
        self.dist += dx
        for l in self.lasers:
            l[0] -= dx
            l[2] -= dx
        for c in self.coin_list:
            c[0] -= dx
        for p in self.pickups:
            p[0] -= dx
        self.lasers = [l for l in self.lasers if max(l[0], l[2]) > -2]
        self.coin_list = [c for c in self.coin_list if c[0] > -2]
        self.pickups = [p for p in self.pickups if p[0] > -4]
        self.next_obstacle -= dx
        if self.next_obstacle <= self.w + 2:
            self._spawn()

    def _move_runner(self, dt, boost):
        self.boosting = boost
        self.vy += (GRAVITY - (THRUST if boost else 0.0)) * dt
        self.vy = max(-MAX_VY, min(MAX_VY, self.vy))
        self.y += self.vy * dt
        if self.y < self.top:
            self.y, self.vy = float(self.top), 0.0
        floor = self.bottom - self.PH + 1
        if self.y > floor:
            self.y, self.vy = float(floor), 0.0
        if boost and random.random() < 0.8:
            self.particles.append([self.x - 0.5, self.y + self.PH, random.uniform(-8, -2),
                                   random.uniform(15, 30), random.uniform(0.15, 0.35),
                                   random.choice(((255, 160, 40), (255, 90, 20), (255, 230, 120)))])

    def _hits_rect(self, x, y, pad=0.0):
        return (self.x - pad <= x < self.x + self.PW + pad and
                self.y - pad <= y < self.y + self.PH + pad)

    def _laser_hit(self, l):
        x1, y1, x2, y2 = l
        n = int(max(abs(x2 - x1), abs(y2 - y1)) * 2) + 1
        for k in range(n + 1):
            t = k / n
            if self._hits_rect(x1 + (x2 - x1) * t + 0.5, y1 + (y2 - y1) * t + 0.5, -0.2):
                return True
        return False

    def _move_missiles(self, dt):
        for m in list(self.missiles):
            m["t"] += dt
            if m["state"] == "warn":
                # the warning follows you for a moment, then locks
                if m["t"] < 1.2:
                    m["y"] += (self.y + 2 - m["y"]) * min(1.0, dt * 4)
                if m["t"] >= 1.7:
                    m["state"] = "fly"
            else:
                m["x"] -= (self.speed + 85.0) * dt
                if random.random() < 0.7:
                    self.particles.append([m["x"] + 4, m["y"] + random.uniform(-0.5, 0.5), 20.0, 0.0,
                                           0.25, (160, 160, 170)])
                if m["x"] < -6:
                    self.missiles.remove(m)

    def _move_particles(self, dt):
        for p in list(self.particles):
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[4] -= dt
            if p[4] <= 0:
                self.particles.remove(p)

    def _burst(self, x, y, color, n=14):
        for _ in range(n):
            a, v = random.uniform(0, 2 * math.pi), random.uniform(6, 26)
            self.particles.append([x, y, v * math.cos(a), v * math.sin(a), random.uniform(0.3, 0.9), color])

    def _hit(self):
        if self.inv > 0:
            return
        if self.shield:
            self.shield = False
            self.inv = 1.5
            self._burst(self.x + 1, self.y + 2, SHIELD)
            self.event(0, "power")
            return
        self._burst(self.x + 1, self.y + 2, RUNNER, 20)
        self._burst(self.x + 1, self.y + 2, (255, 120, 40), 10)
        self.end_at = self.play_t + 1.6
        self.event(0, "miss")

    # ------------------------------------------------------------ loop
    def idle(self, dt):
        self._move_particles(dt)
        if self.phase != "lobby":
            return
        # demo run in the background: a bobbing autopilot, no collisions
        self.play_t += dt
        self._scroll(dt)
        target = (self.top + self.bottom) / 2 + math.sin(self.play_t * 0.9) * 8
        self._move_runner(dt, self.y + 2 > target and self.vy > -12)

    def update_play(self, dt):
        self.play_t += dt
        self._move_particles(dt)
        self.inv = max(0.0, self.inv - dt)
        if self.end_at is not None:
            if self.play_t >= self.end_at:
                m = int(self.dist / PX_PER_M)
                self.finish("GAME OVER", (255, 90, 60), "%dM - %d COINS" % (m, self.coins), score=self.score)
            return
        self.speed = min(54.0, 30.0 + self.play_t * 0.2)
        self._scroll(dt)
        self._move_runner(dt, self.held(0, "boost") or self.pressed(0, "boost"))

        if self.play_t >= self.next_missile:
            self._launch_missile()
            if self.play_t > 90 and random.random() < 0.3:
                self.missiles[-1]["t"] = -0.5  # a second one shortly after
                self._launch_missile()
            self.next_missile = self.play_t + random.uniform(6.0, 10.0) / (1 + self.play_t / 150)
        if self.play_t >= self.next_shield and not self.shield and not self.pickups:
            self.pickups.append([float(self.w + 3), random.uniform(self.top + 3, self.bottom - 4)])
            self.next_shield = self.play_t + random.uniform(30, 45)
        self._move_missiles(dt)

        for c in list(self.coin_list):
            if self._hits_rect(c[0] + 0.5, c[1] + 0.5, 0.6):
                self.coin_list.remove(c)
                self.coins += 1
                if self.coins % 10 == 0:
                    self.event(0, "hit")
        for p in list(self.pickups):
            if self._hits_rect(p[0] + 1, p[1] + 1, 1.0):
                self.pickups.remove(p)
                self.shield = True
                self.event(0, "power")
        for l in self.lasers:
            if self._laser_hit(l):
                self._hit()
                break
        for m in list(self.missiles):
            if m["state"] == "fly" and self._hits_rect(m["x"] + 0.5, m["y"] + 0.5, 0.5):
                self.missiles.remove(m)
                self._hit()

    # ------------------------------------------------------------ phones
    def hud(self):
        if self.phase not in ("playing", "over"):
            return ""
        return "%d m · %d coins · score %d%s" % (int(self.dist / PX_PER_M), self.coins, self.score,
                                                 " · shield" if self.shield else "")

    def play_message(self, side):
        return "Hold to fly up · let go to drop"

    # ------------------------------------------------------------ drawing
    def draw_game(self, img, d):
        W, H = self.w, self.h
        # corridor: ceiling and floor, with pillars scrolling at half speed
        d.rectangle([0, 0, W - 1, self.top - 1], fill=WALL)
        d.rectangle([0, self.bottom + 1, W - 1, H - 1], fill=WALL)
        d.line([0, self.top - 1, W - 1, self.top - 1], fill=WALL_LINE)
        d.line([0, self.bottom + 1, W - 1, self.bottom + 1], fill=WALL_LINE)
        off = int(self.dist * 0.5) % 24
        for x in range(-off, W, 24):
            d.line([x, self.top, x, self.bottom], fill=(18, 20, 30))
            d.rectangle([x + 8, self.top + 6, x + 14, self.top + 10], fill=(16, 22, 36))
        off = int(self.dist) % 6
        for x in range(-off, W, 6):
            d.point((x, H - 1), fill=WALL_LINE)

        if self.phase == "playing":
            txt = "%dM" % int(self.dist / PX_PER_M)
            pixelfont.draw_text(img, (W - 2 - pixelfont.text_width(txt), self.top + 1), txt, scale(GREY, 0.5))
            pixelfont.draw_text(img, (2, self.top + 1), str(self.coins), scale(COIN, 0.5))
        for c in self.coin_list:
            col = COIN if (int(c[0]) + int(self.t * 6)) % 4 else (255, 250, 200)
            d.point((int(c[0]), int(c[1])), fill=col)
        for p in self.pickups:
            x, y = int(p[0]), int(p[1])
            pulse = scale(SHIELD, 0.7 + 0.3 * math.sin(self.t * 8))
            d.ellipse([x - 1, y - 1, x + 3, y + 3], outline=pulse)
            d.point((x + 1, y + 1), fill=WHITE)
        flick = int(self.t * 15) % 3
        for x1, y1, x2, y2 in self.lasers:
            d.line([int(x1), int(y1), int(x2), int(y2)], fill=LASER_HOT if flick == 0 else LASER)
            d.point((int(x1), int(y1)), fill=NODE)
            d.point((int(x2), int(y2)), fill=NODE)
        for m in self.missiles:
            y = int(round(m["y"]))
            if m["state"] == "warn":
                if m["t"] >= 0 and int(m["t"] * (10 if m["t"] > 1.2 else 5)) % 2 == 0:
                    col = (255, 60, 40) if m["t"] > 1.2 else (255, 200, 40)
                    pixelfont.draw_text(img, (W - 3, y - 2), "!", col)
            else:
                x = int(m["x"])
                d.line([x, y, x + 3, y], fill=MISSILE)
                d.point((x, y), fill=(255, 80, 60))
                d.point((x + 3, y - 1), fill=(150, 150, 160))
                d.point((x + 3, y + 1), fill=(150, 150, 160))
        for x, y, _, _, life, col in self.particles:
            d.point((int(x), int(y)), fill=scale(col, min(1.0, life * 2.5)))

        if self.end_at is None and not (self.inv > 0 and int(self.t * 10) % 2):
            self._draw_runner(img, d)

        if self.phase == "playing" and self.play_t < 2.5:
            centered(img, 13, "HOLD TO FLY", WHITE)

    def _draw_runner(self, img, d):
        x, y = int(self.x), int(round(self.y))
        on_floor = y >= self.bottom - self.PH + 1 and not self.boosting
        d.point((x + 1, y), fill=SKIN)                       # head
        d.line([x + 1, y + 1, x + 1, y + 2], fill=RUNNER)    # body
        d.point((x + 2, y + 1), fill=RUNNER)                 # arm
        d.line([x, y + 1, x, y + 2], fill=PACK)              # rocket pack
        if on_floor:  # running legs
            step = int(self.t * 12) % 2
            d.point((x + (0 if step else 2), y + 3), fill=RUNNER)
            d.point((x + 1, y + 3), fill=RUNNER)
            d.point((x + (2 if step else 0), y + 4), fill=RUNNER)
            d.point((x + 1, y + 4), fill=RUNNER)
        else:
            d.line([x + 1, y + 3, x + 1, y + 4], fill=RUNNER)
            d.point((x + 2, y + 4), fill=RUNNER)
        if self.boosting:
            d.point((x, y + 3), fill=(255, 220, 90) if int(self.t * 20) % 2 else (255, 120, 30))
        if self.shield:
            col = scale(SHIELD, 0.6 + 0.3 * math.sin(self.t * 6))
            d.ellipse([x - 2, y - 2, x + 4, y + 6], outline=col)
