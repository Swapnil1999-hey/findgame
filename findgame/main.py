"""
Find Number Challenge  (Python + pygame)

Numbers move and bounce around a circle. Tap them in order (1, 2, 3 ...)
before the ring timer runs out. Three levels: Beginner, Middle, Advanced.

Run on a computer:
    pip install pygame
    python find_number_challenge.py

Run in a browser (WebAssembly):
    pip install pygbag
    put this file in a folder as main.py, then:  pygbag folder_name
    (see the guide for uploading the build to GitHub Pages)

Controls:
    Mouse click / touch   -> tap a number or a button
    SPACE or ENTER        -> Start / Restart
    ESC                   -> Stop the round (press again in the menu to quit)
"""
import asyncio
import json
import math
import os
import random
import sys
import time

import pygame

# ---------------------------------------------------------------- settings
W, H = 720, 880
D = 520                      # board diameter in pixels
CENTER = (W // 2, 130 + D // 2)
U = D / 100.0                # pixels per board unit (board is 100 x 100 units)
R = 42                       # radius (units) inside which numbers bounce

BG = (13, 17, 23)
FG = (243, 244, 246)
MUTED = (139, 147, 161)
ACCENT = (245, 158, 11)
BAD = (239, 68, 68)
GOOD = (34, 197, 94)
CARD = (22, 27, 34)

LEVELS = {
    "beginner": dict(name="Beginner", count=60, target=30, time=120, speed=3.0,
                     min=7.4, font=26, pen=0,
                     desc="60 numbers, slow movement. No penalty for wrong taps."),
    "middle": dict(name="Middle", count=100, target=50, time=100, speed=5.5,
                   min=6.2, font=20, pen=0,
                   desc="Find 1 to 50 in a crowd of 100 numbers. Medium speed."),
    "advanced": dict(name="Advanced", count=150, target=60, time=90, speed=9.0,
                     min=4.8, font=15, pen=3,
                     desc="150 numbers, fast movement. Wrong tap = -3 seconds."),
}
ORDER = ["beginner", "middle", "advanced"]

WEB = sys.platform == "emscripten"   # running inside a browser (pygbag)
BEST_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "find_number_best.json")


# ----------------------------------------------------------------- helpers
def load_best():
    try:
        if WEB:
            import platform
            raw = platform.window.localStorage.getItem("fnc-best")
            return json.loads(str(raw)) if raw else {}
        with open(BEST_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_best(best):
    try:
        if WEB:
            import platform
            platform.window.localStorage.setItem("fnc-best", json.dumps(best))
            return
        with open(BEST_FILE, "w", encoding="utf-8") as f:
            json.dump(best, f)
    except Exception:
        pass


def layout(count, min_dist):
    """Random non-overlapping start positions inside the circle (board units)."""
    pts, fails = [], 0
    while len(pts) < count:
        a = random.random() * 2 * math.pi
        r = math.sqrt(random.random()) * (R - 1)
        x, y = 50 + r * math.cos(a), 50 + r * math.sin(a)
        if all((px - x) ** 2 + (py - y) ** 2 >= min_dist ** 2 for px, py in pts):
            pts.append((x, y))
            fails = 0
        else:
            fails += 1
            if fails > 3000:
                min_dist -= 0.3
                fails = 0
    return pts


def fmt_time(seconds):
    s = max(0, math.ceil(seconds))
    return f"{s // 60}:{s % 60:02d}"


# -------------------------------------------------------------------- game
class Game:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((W, H))
        pygame.display.set_caption("Find Number Challenge")
        self.clock = pygame.time.Clock()
        self._fonts = {}
        self.best = load_best()

        self.level = "middle"
        self.running = False
        self.menu = True
        self.title = "Find Number Challenge"
        self.msg = "Numbers are moving! Pick a level and find them in order."
        self.start_label = "Start"

        self.objs = []
        self.next = 1
        self.lost = 0.0
        self.t0 = 0.0
        self.left = self.L["time"]
        self.shake = 0.0

        self.b_start = pygame.Rect(W // 2 - 160, 790, 150, 54)
        self.b_stop = pygame.Rect(W // 2 + 10, 790, 150, 54)
        self.card = pygame.Rect(W // 2 - 240, 170, 480, 540)
        self.b_levels = [pygame.Rect(self.card.x + 25 + i * 140, self.card.y + 190, 130, 68)
                         for i in range(3)]
        self.b_go = pygame.Rect(self.card.centerx - 100, self.card.bottom - 80, 200, 54)
        self.build()

    # ------------------------------------------------------------ basics
    @property
    def L(self):
        return LEVELS[self.level]

    def font(self, size):
        if size not in self._fonts:
            # pygame's built-in font works everywhere, including the browser
            f = pygame.font.Font(None, int(size * 1.3))
            f.set_bold(True)
            self._fonts[size] = f
        return self._fonts[size]

    def text(self, s, size, color, center=None, topleft=None):
        surf = self.font(size).render(s, True, color)
        rect = surf.get_rect()
        if center:
            rect.center = center
        if topleft:
            rect.topleft = topleft
        self.screen.blit(surf, rect)
        return rect

    def wrap(self, s, size, color, width, top):
        words, line, y = s.split(), "", top
        f = self.font(size)
        for w in words + [None]:
            test = (line + " " + w).strip() if w else line
            if w is None or f.size(test)[0] > width:
                if line:
                    self.text(line, size, color, center=(self.card.centerx, y))
                    y += size + 6
                line = w or ""
            else:
                line = test
        return y

    # ------------------------------------------------------------ logic
    def build(self):
        L = self.L
        pts = layout(L["count"], L["min"])
        nums = list(range(1, L["count"] + 1))
        random.shuffle(nums)
        f = self.font(L["font"])
        self.objs = []
        for n, (x, y) in zip(nums, pts):
            a = random.random() * 2 * math.pi
            v = L["speed"] * (0.6 + random.random() * 0.8)
            found = f.render(str(n), True, GOOD)
            found.set_alpha(46)
            self.objs.append(dict(
                n=n, x=x, y=y, vx=math.cos(a) * v, vy=math.sin(a) * v,
                s=f.render(str(n), True, FG), f=found, w=f.render(str(n), True, BAD),
                done=False, wrong=0.0))

    def pick_level(self, key):
        self.level = key
        self.next = 1
        self.left = self.L["time"]
        self.build()

    def start(self):
        self.next, self.lost = 1, 0.0
        self.build()
        self.left = self.L["time"]
        self.menu = False
        self.running = True
        self.t0 = time.perf_counter()

    def stop(self):
        if not self.running:
            return
        self.running = False
        self.menu = True
        self.title = "Game stopped"
        self.msg = f"You reached {self.next - 1}. Pick a level and play again."
        self.start_label = "Start"

    def finish(self, win, secs):
        self.running = False
        self.menu = True
        if win:
            self.title = "Shabaash! You won!"
            self.msg = f"You found 1 to {self.L['target']} in {secs:.1f} sec."
            old = self.best.get(self.level)
            if old is None or secs < old:
                self.best[self.level] = secs
                save_best(self.best)
                self.msg += " New best time!"
        else:
            self.title = "Time up!"
            self.msg = f"You reached {self.next - 1}. Try again!"
        self.start_label = "Play again"

    def tap_at(self, pos):
        hit = max(self.L["font"] * 0.8, 14)
        for o in reversed(self.objs):
            if o["done"]:
                continue
            px = CENTER[0] + (o["x"] - 50) * U
            py = CENTER[1] + (o["y"] - 50) * U
            if (px - pos[0]) ** 2 + (py - pos[1]) ** 2 <= hit ** 2:
                self.tap(o)
                return

    def tap(self, o):
        if not self.running:
            return
        if o["n"] == self.next:
            o["done"] = True
            self.next += 1
            if self.next > self.L["target"]:
                secs = time.perf_counter() - self.t0 + self.lost
                self.finish(True, secs)
        else:
            self.lost += self.L["pen"]
            o["wrong"] = 0.3
            self.shake = 0.25

    def update(self, dt):
        if self.running:
            for o in self.objs:
                o["x"] += o["vx"] * dt
                o["y"] += o["vy"] * dt
                dx, dy = o["x"] - 50, o["y"] - 50
                d = math.hypot(dx, dy)
                if d > R:
                    nx, ny = dx / d, dy / d
                    dot = o["vx"] * nx + o["vy"] * ny
                    if dot > 0:
                        o["vx"] -= 2 * dot * nx
                        o["vy"] -= 2 * dot * ny
                    o["x"], o["y"] = 50 + nx * R, 50 + ny * R
            elapsed = time.perf_counter() - self.t0 + self.lost
            self.left = self.L["time"] - elapsed
            if self.left <= 0:
                self.left = 0
                self.finish(False, self.L["time"])
        for o in self.objs:
            if o["wrong"] > 0:
                o["wrong"] = max(0.0, o["wrong"] - dt)
        if self.shake > 0:
            self.shake = max(0.0, self.shake - dt)

    # ------------------------------------------------------------ input
    def click(self, pos):
        if self.menu:
            for key, r in zip(ORDER, self.b_levels):
                if r.collidepoint(pos):
                    self.pick_level(key)
            if self.b_go.collidepoint(pos):
                self.start()
            return
        if self.b_start.collidepoint(pos):
            self.start()
        elif self.b_stop.collidepoint(pos):
            self.stop()
        else:
            self.tap_at(pos)

    # ------------------------------------------------------------ drawing
    def button(self, rect, label, fill, fg=(17, 17, 17), enabled=True):
        hover = enabled and rect.collidepoint(pygame.mouse.get_pos())
        col = tuple(min(255, c + 25) for c in fill) if hover else fill
        if not enabled:
            col = tuple(int(c * 0.4 + BG[i] * 0.6) for i, c in enumerate(fill))
        pygame.draw.rect(self.screen, col, rect, border_radius=rect.height // 2)
        self.text(label, 20, fg, center=rect.center)

    def draw_ring(self):
        pygame.draw.circle(self.screen, CARD, CENTER, int(48.5 * U), 4)
        fl = max(0.0, self.left) / self.L["time"]
        if fl <= 0:
            return
        r = 48.5 * U
        steps = max(2, int(240 * fl))
        a0 = 2 * math.pi * (1 - fl)
        pts = []
        for i in range(steps + 1):
            a = a0 + (2 * math.pi - a0) * i / steps
            pts.append((CENTER[0] + r * math.sin(a), CENTER[1] - r * math.cos(a)))
        if len(pts) > 1:
            pygame.draw.lines(self.screen, ACCENT, False, pts, 6)
        for p in (pts[0], pts[-1]):
            pygame.draw.circle(self.screen, ACCENT, (int(p[0]), int(p[1])), 3)

    def draw_board(self):
        sx = math.sin(self.shake * 80) * 5 if self.shake > 0 else 0
        for o in self.objs:
            surf = o["f"] if o["done"] else (o["w"] if o["wrong"] > 0 else o["s"])
            px = CENTER[0] + (o["x"] - 50) * U + sx
            py = CENTER[1] + (o["y"] - 50) * U
            self.screen.blit(surf, surf.get_rect(center=(px, py)))

    def draw_menu(self):
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((13, 17, 23, 225))
        self.screen.blit(veil, (0, 0))
        pygame.draw.rect(self.screen, CARD, self.card, border_radius=24)
        pygame.draw.rect(self.screen, (110, 80, 20), self.card, 2, border_radius=24)
        cx = self.card.centerx
        self.text(self.title, 30, FG, center=(cx, self.card.y + 48))
        self.wrap(self.msg, 17, MUTED, self.card.width - 60, self.card.y + 100)
        for key, r in zip(ORDER, self.b_levels):
            on = key == self.level
            pygame.draw.rect(self.screen, (60, 45, 15) if on else CARD, r, border_radius=14)
            pygame.draw.rect(self.screen, ACCENT if on else (75, 82, 95), r, 2, border_radius=14)
            lv = LEVELS[key]
            self.text(lv["name"], 18, FG, center=(r.centerx, r.y + 24))
            self.text(f"{lv['count']} nums, 1-{lv['target']}", 12, MUTED, center=(r.centerx, r.y + 48))
        y = self.wrap(self.L["desc"], 16, MUTED, self.card.width - 60, self.card.y + 295)
        b = self.best.get(self.level)
        if b is not None:
            self.text(f"Best ({self.L['name']}): {b:.1f} sec", 18, FG, center=(cx, y + 16))
        self.button(self.b_go, self.start_label, ACCENT)

    def draw(self):
        L = self.L
        self.screen.fill(BG)
        self.text(f"{L['time']} SECOND MEIN 1 to {L['target']}?", 34, FG, center=(W // 2, 38))
        self.text(fmt_time(self.left), 38, ACCENT, center=(W // 2, 86))
        self.draw_ring()
        self.draw_board()
        label = "Ab dhoondo: "
        f = self.font(26)
        w1, w2 = f.size(label)[0], f.size(str(self.next))[0]
        x0 = W // 2 - (w1 + w2) // 2
        self.text(label, 26, FG, topleft=(x0, 664))
        self.text(str(self.next), 26, ACCENT, topleft=(x0 + w1, 664))
        self.text(L["name"].upper(), 14, MUTED, center=(W // 2, 735))
        self.button(self.b_start, "Restart" if self.running else "Start", ACCENT)
        self.button(self.b_stop, "Stop", BAD, fg=(255, 255, 255), enabled=self.running)
        if self.menu:
            self.draw_menu()
        pygame.display.flip()

    # ------------------------------------------------------------ main loop
    async def run(self):
        while True:
            dt = min(0.05, self.clock.tick(60) / 1000.0)
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                    self.click(e.pos)
                elif e.type == pygame.KEYDOWN:
                    if e.key in (pygame.K_SPACE, pygame.K_RETURN):
                        self.start()
                    elif e.key == pygame.K_ESCAPE:
                        if self.running:
                            self.stop()
                        elif not WEB:
                            pygame.quit()
                            sys.exit()
            self.update(dt)
            self.draw()
            await asyncio.sleep(0)   # required so the browser stays responsive


async def main():
    await Game().run()


if __name__ == "__main__":
    asyncio.run(main())
