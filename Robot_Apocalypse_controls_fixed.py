"""
ROBOT APOCALYPSE
A complete, self-contained top-down survival game built with Pygame.

Controls:
  WASD / Arrow keys : Move
  SPACE              : Energy attack
  Q                  : Dash
  ESC                : Pause / resume
  ENTER              : Start / continue
  R                  : Restart after win / loss
"""

import math
import json
import random
import sys
from pathlib import Path

import pygame

# ---------------------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------------------
pygame.init()

SCREEN_W, SCREEN_H = 960, 540
VIEW_W, VIEW_H = 480, 270
FPS = 60
WORLD_W, WORLD_H = 1600, 1200
TILE = 32

WHITE = (235, 242, 248)
CYAN = (55, 225, 255)
RED = (245, 65, 65)
GREEN = (65, 220, 105)
DARK = (10, 15, 22)
PANEL = (17, 27, 38)
YELLOW = (255, 210, 65)

window = pygame.display.set_mode((SCREEN_W, SCREEN_H))
pygame.display.set_caption("ROBOT APOCALYPSE")
view = pygame.Surface((VIEW_W, VIEW_H))
clock = pygame.time.Clock()

FONT = pygame.font.Font(None, 16)
SMALL = pygame.font.Font(None, 12)
MED = pygame.font.Font(None, 24)
LARGE = pygame.font.Font(None, 48)
TITLE = pygame.font.Font(None, 62)

SAVE_FILE = Path(__file__).with_name("save_data.json")

# ---------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------
def clamp(value, low, high):
    return max(low, min(high, value))


def draw_text(surface, text, font, color, x, y, center=False):
    image = font.render(str(text), True, color)
    rect = image.get_rect()
    if center:
        rect.center = (int(x), int(y))
    else:
        rect.topleft = (int(x), int(y))
    surface.blit(image, rect)
    return rect


def line_clear(start, end, obstacles):
    for obstacle in obstacles:
        if obstacle.clipline(start, end):
            return False
    return True


def load_best_score():
    try:
        return int(json.loads(SAVE_FILE.read_text()).get("best_score", 0))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return 0


def save_best_score(score):
    try:
        SAVE_FILE.write_text(json.dumps({"best_score": int(score)}, indent=2))
    except OSError:
        pass


# ---------------------------------------------------------------------
# WORLD
# ---------------------------------------------------------------------
def make_world():
    random.seed(17)
    obstacles = []
    decorations = []

    # Place trees and rocks away from the central starting area.
    for _ in range(230):
        tx = random.randint(2, WORLD_W // TILE - 3)
        ty = random.randint(2, WORLD_H // TILE - 3)
        x, y = tx * TILE, ty * TILE

        if abs(x - WORLD_W // 2) < 150 and abs(y - WORLD_H // 2) < 150:
            continue

        kind = random.choice(("tree", "tree", "rock", "scrap"))
        if kind == "tree":
            rect = pygame.Rect(x + 7, y + 7, 18, 20)
        elif kind == "rock":
            rect = pygame.Rect(x + 8, y + 10, 17, 15)
        else:
            rect = pygame.Rect(x + 6, y + 9, 20, 13)

        if any(rect.inflate(8, 8).colliderect(o) for o in obstacles):
            continue
        obstacles.append(rect)
        decorations.append((rect, kind))

    return obstacles, decorations


def draw_world(surface, camera_x, camera_y, decorations):
    surface.fill((49, 91, 54))

    start_x = max(0, camera_x // TILE)
    start_y = max(0, camera_y // TILE)
    end_x = min(WORLD_W // TILE, (camera_x + VIEW_W) // TILE + 2)
    end_y = min(WORLD_H // TILE, (camera_y + VIEW_H) // TILE + 2)

    # Deterministic tile variation.
    for ty in range(start_y, end_y):
        for tx in range(start_x, end_x):
            seed = (tx * 73856093) ^ (ty * 19349663)
            rng = random.Random(seed)
            color = rng.choice(((49, 91, 54), (52, 96, 57), (46, 86, 51)))
            sx, sy = tx * TILE - camera_x, ty * TILE - camera_y
            pygame.draw.rect(surface, color, (sx, sy, TILE, TILE))

            if abs(tx - (WORLD_W // TILE) // 2) < 2 or abs(ty - (WORLD_H // TILE) // 2) < 2:
                pygame.draw.rect(surface, (104, 88, 66), (sx, sy, TILE, TILE))
                pygame.draw.rect(surface, (113, 96, 72), (sx + 1, sy + 1, TILE - 2, TILE - 2))

    for rect, kind in decorations:
        x, y = rect.x - camera_x, rect.y - camera_y
        if not (-35 < x < VIEW_W + 35 and -35 < y < VIEW_H + 35):
            continue
        if kind == "tree":
            pygame.draw.rect(surface, (83, 51, 32), (x + 7, y + 12, 5, 12))
            pygame.draw.rect(surface, (21, 65, 37), (x - 2, y - 1, 22, 17))
            pygame.draw.rect(surface, (34, 105, 48), (x + 2, y - 5, 15, 13))
            pygame.draw.rect(surface, (60, 135, 58), (x + 5, y - 2, 7, 5))
        elif kind == "rock":
            pygame.draw.rect(surface, (91, 101, 108), (x, y + 4, 18, 12))
            pygame.draw.rect(surface, (137, 147, 151), (x + 4, y + 3, 9, 5))
        else:
            pygame.draw.rect(surface, (72, 78, 82), (x, y + 4, 20, 10))
            pygame.draw.rect(surface, (150, 153, 143), (x + 4, y + 2, 8, 4))


# ---------------------------------------------------------------------
# ACTORS
# ---------------------------------------------------------------------
class Player:
    def __init__(self):
        self.rect = pygame.Rect(WORLD_W // 2 - 7, WORLD_H // 2 - 8, 14, 16)
        self.hp = 100
        self.max_hp = 100
        self.speed = 125
        self.facing = pygame.Vector2(1, 0)
        self.anim_time = 0.0
        self.attack_until = 0
        self.attack_cooldown = 420
        self.last_attack = -9999
        self.invulnerable_until = 0
        self.dash_until = 0
        self.dash_cooldown_until = 0
        self.kills = 0
        self.score = 0

    def move(self, dx, dy, dt, obstacles, now):
        moving = dx != 0 or dy != 0
        if moving:
            length = math.hypot(dx, dy)
            dx, dy = dx / length, dy / length
            self.facing.update(dx, dy)
            self.anim_time += dt * 11
        else:
            self.anim_time += dt * 2

        speed = self.speed * (2.25 if now < self.dash_until else 1)
        old_x = self.rect.x
        self.rect.x += round(dx * speed * dt)
        self.rect.clamp_ip(pygame.Rect(0, 0, WORLD_W, WORLD_H))
        if any(self.rect.colliderect(o) for o in obstacles):
            self.rect.x = old_x

        old_y = self.rect.y
        self.rect.y += round(dy * speed * dt)
        self.rect.clamp_ip(pygame.Rect(0, 0, WORLD_W, WORLD_H))
        if any(self.rect.colliderect(o) for o in obstacles):
            self.rect.y = old_y

    def attack(self, enemies, now):
        if now - self.last_attack < self.attack_cooldown:
            return False
        self.last_attack = now
        self.attack_until = now + 190

        # Attack cone: nearest enemy in front and within range.
        candidates = []
        for enemy in enemies:
            offset = pygame.Vector2(enemy.rect.center) - pygame.Vector2(self.rect.center)
            distance = offset.length()
            if distance <= 52:
                direction = offset.normalize() if distance else self.facing
                dot = self.facing.dot(direction)
                if dot > 0.05:
                    candidates.append((distance, enemy))
        if not candidates:
            return True

        candidates.sort(key=lambda item: item[0])
        target = candidates[0][1]
        damage = 42 if target.kind == "scout" else 32
        target.hp -= damage
        target.flash_until = now + 130
        target.hit_text_until = now + 550
        target.last_damage = damage
        if target.hp <= 0:
            enemies.remove(target)
            self.kills += 1
            self.score += target.points
        return True

    def dash(self, now):
        if now >= self.dash_cooldown_until:
            self.dash_until = now + 180
            self.dash_cooldown_until = now + 1900
            return True
        return False

    def draw(self, surface, camera_x, camera_y, now):
        x, y = self.rect.x - camera_x, self.rect.y - camera_y
        bob = int(abs(math.sin(self.anim_time)) * 1)
        swing = int(math.sin(self.anim_time) * 2)
        body_y = y + bob

        pygame.draw.rect(surface, (27, 34, 37), (x + 1, y + 14, 13, 3))
        pygame.draw.rect(surface, (66, 77, 91), (x + 2, y + 11 + swing, 4, 5))
        pygame.draw.rect(surface, (66, 77, 91), (x + 9, y + 11 - swing, 4, 5))
        pygame.draw.rect(surface, (95, 113, 129), (x + 1, body_y + 5, 13, 9))
        pygame.draw.rect(surface, (184, 199, 208), (x + 1, body_y, 13, 8))
        pygame.draw.rect(surface, CYAN, (x + 3, body_y + 3, 3, 2))
        pygame.draw.rect(surface, CYAN, (x + 9, body_y + 3, 3, 2))

        if now < self.invulnerable_until and (now // 70) % 2 == 0:
            pygame.draw.rect(surface, WHITE, (x - 2, y - 2, 18, 21), 1)

        if now < self.attack_until:
            fx, fy = self.facing.x, self.facing.y
            cx = int(x + 7 + fx * 19)
            cy = int(body_y + 8 + fy * 14)
            if abs(fx) > abs(fy):
                points = [(cx - int(fx * 4), cy - 8), (cx + int(fx * 4), cy), (cx - int(fx * 4), cy + 8)]
            else:
                points = [(cx - 8, cy - int(fy * 4)), (cx, cy + int(fy * 4)), (cx + 8, cy - int(fy * 4))]
            pygame.draw.lines(surface, (80, 245, 255), False, points, 3)
            pygame.draw.circle(surface, WHITE, (cx, cy), 2)


class Enemy:
    STATS = {
        "scout":  {"hp": 65,  "speed": 68, "damage": 8,  "cooldown": 900,  "points": 100, "color": (170, 52, 55)},
        "heavy":  {"hp": 145, "speed": 39, "damage": 15, "cooldown": 1150, "points": 220, "color": (170, 105, 45)},
        "tank":   {"hp": 260, "speed": 27, "damage": 23, "cooldown": 1450, "points": 450, "color": (112, 65, 135)},
        "boss":   {"hp": 900, "speed": 34, "damage": 28, "cooldown": 950,  "points": 2000, "color": (160, 40, 115)},
    }

    def __init__(self, x, y, kind="scout"):
        self.kind = kind
        stats = self.STATS[kind]
        self.max_hp = stats["hp"]
        self.hp = stats["hp"]
        self.speed = stats["speed"]
        self.damage = stats["damage"]
        self.cooldown = stats["cooldown"]
        self.points = stats["points"]
        size = 25 if kind == "boss" else (20 if kind == "tank" else 16)
        self.rect = pygame.Rect(x, y, size, size)
        self.last_attack = 0
        self.flash_until = 0
        self.hit_text_until = 0
        self.last_damage = 0
        self.path = []
        self.path_target = None
        self.next_path_time = 0
        self.spawn = (x, y)
        self.color = stats["color"]
        self.anim = random.random() * 5

    def draw(self, surface, camera_x, camera_y, now):
        x, y = self.rect.x - camera_x, self.rect.y - camera_y
        size = self.rect.width
        color = WHITE if now < self.flash_until else self.color
        pygame.draw.rect(surface, (30, 25, 30), (x + 1, y + size - 4, size, 5))
        pygame.draw.rect(surface, color, (x, y + 5, size, size - 5))
        pygame.draw.rect(surface, tuple(min(255, c + 35) for c in color), (x + 2, y, size - 4, 9))
        eye_color = (255, 70, 55) if self.kind != "boss" else (255, 220, 55)
        pygame.draw.rect(surface, eye_color, (x + 4, y + 3, 4, 3))
        pygame.draw.rect(surface, eye_color, (x + size - 8, y + 3, 4, 3))

        # Health bar
        bar_w = size + 6
        pygame.draw.rect(surface, (45, 18, 22), (x - 3, y - 6, bar_w, 3))
        hp_w = int(bar_w * max(0, self.hp) / self.max_hp)
        pygame.draw.rect(surface, (240, 55, 55), (x - 3, y - 6, hp_w, 3))
        if self.kind == "boss":
            draw_text(surface, "WARLORD", SMALL, YELLOW, x + size // 2, y - 17, center=True)


# ---------------------------------------------------------------------
# PATHFINDING
# ---------------------------------------------------------------------
def build_blocked_cells(obstacles):
    blocked = set()
    for rect in obstacles:
        left = rect.left // TILE
        right = (rect.right - 1) // TILE
        top = rect.top // TILE
        bottom = (rect.bottom - 1) // TILE
        for cy in range(top, bottom + 1):
            for cx in range(left, right + 1):
                blocked.add((cx, cy))
    return blocked


def astar(start, goal, blocked):
    if start == goal:
        return []
    open_heap = [(0, start)]
    came_from = {}
    cost = {start: 0}
    max_x, max_y = WORLD_W // TILE, WORLD_H // TILE

    while open_heap:
        _, current = __import__("heapq").heappop(open_heap)
        if current == goal:
            path = []
            while current != start:
                path.append(current)
                current = came_from[current]
            path.reverse()
            return path

        x, y = current
        for nxt in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            nx, ny = nxt
            if not (0 <= nx < max_x and 0 <= ny < max_y):
                continue
            if nxt in blocked and nxt != goal:
                continue
            new_cost = cost[current] + 1
            if nxt not in cost or new_cost < cost[nxt]:
                cost[nxt] = new_cost
                priority = new_cost + abs(goal[0] - nx) + abs(goal[1] - ny)
                came_from[nxt] = current
                __import__("heapq").heappush(open_heap, (priority, nxt))
    return []


def update_enemies(enemies, player, obstacles, blocked, dt, now, pickups, particles):
    for enemy in enemies[:]:
        distance = math.hypot(player.rect.centerx - enemy.rect.centerx,
                              player.rect.centery - enemy.rect.centery)
        target = (player.rect.centerx // TILE, player.rect.centery // TILE)
        current = (enemy.rect.centerx // TILE, enemy.rect.centery // TILE)

        if now >= enemy.next_path_time or enemy.path_target != target:
            enemy.path = astar(current, target, blocked)
            enemy.path_target = target
            enemy.next_path_time = now + 500

        if distance > 26 and enemy.path:
            cell = enemy.path[0]
            wx, wy = cell[0] * TILE + TILE // 2, cell[1] * TILE + TILE // 2
            vx, vy = wx - enemy.rect.centerx, wy - enemy.rect.centery
            length = math.hypot(vx, vy)
            if length > 2:
                step_x = round(vx / length * enemy.speed * dt)
                step_y = round(vy / length * enemy.speed * dt)

                old_x = enemy.rect.x
                enemy.rect.x += step_x
                if any(enemy.rect.colliderect(o) for o in obstacles):
                    enemy.rect.x = old_x
                    enemy.path = []

                old_y = enemy.rect.y
                enemy.rect.y += step_y
                if any(enemy.rect.colliderect(o) for o in obstacles):
                    enemy.rect.y = old_y
                    enemy.path = []
            else:
                enemy.path.pop(0)

        # Enemies can only strike if no tree/rock blocks line of sight.
        visible = line_clear(enemy.rect.center, player.rect.center, obstacles)
        if distance < 31 and visible and now - enemy.last_attack >= enemy.cooldown:
            if now >= player.invulnerable_until:
                player.hp = max(0, player.hp - enemy.damage)
                player.invulnerable_until = now + 420
                particles.append(Particle(player.rect.centerx, player.rect.centery, (255, 90, 80), 8))
            enemy.last_attack = now

        # Boss occasionally creates a radial burst of hostile sparks.
        if enemy.kind == "boss" and distance < 115 and now - enemy.last_attack > 1700:
            enemy.last_attack = now
            for angle in range(0, 360, 45):
                rad = math.radians(angle)
                particles.append(Particle(enemy.rect.centerx, enemy.rect.centery,
                                          (255, 95, 45), 14,
                                          velocity=(math.cos(rad) * 75, math.sin(rad) * 75),
                                          hostile=True))


# ---------------------------------------------------------------------
# PICKUPS AND PARTICLES
# ---------------------------------------------------------------------
class Pickup:
    def __init__(self, x, y, kind):
        self.rect = pygame.Rect(x - 6, y - 6, 12, 12)
        self.kind = kind
        self.bob = random.random() * 6

    def draw(self, surface, camera_x, camera_y):
        x, y = self.rect.x - camera_x, self.rect.y - camera_y + int(math.sin(self.bob) * 2)
        color = GREEN if self.kind == "medkit" else CYAN
        pygame.draw.rect(surface, (20, 30, 35), (x - 2, y - 2, 16, 16))
        pygame.draw.rect(surface, color, (x, y, 12, 12))
        if self.kind == "medkit":
            pygame.draw.rect(surface, WHITE, (x + 5, y + 2, 2, 8))
            pygame.draw.rect(surface, WHITE, (x + 2, y + 5, 8, 2))
        else:
            pygame.draw.rect(surface, WHITE, (x + 5, y + 2, 2, 8))


class Particle:
    def __init__(self, x, y, color, life=12, velocity=None, hostile=False):
        self.x, self.y = float(x), float(y)
        self.color = color
        self.life = life
        self.max_life = life
        if velocity is None:
            angle = random.random() * math.tau
            speed = random.uniform(20, 85)
            self.vx, self.vy = math.cos(angle) * speed, math.sin(angle) * speed
        else:
            self.vx, self.vy = velocity
        self.hostile = hostile
        self.size = random.randint(1, 3)

    def update(self, dt):
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vx *= 0.94
        self.vy *= 0.94
        self.life -= 1

    def draw(self, surface, camera_x, camera_y):
        if self.life > 0:
            pygame.draw.rect(surface, self.color,
                             (int(self.x - camera_x), int(self.y - camera_y),
                              self.size, self.size))


# ---------------------------------------------------------------------
# GAME SETUP / WAVES
# ---------------------------------------------------------------------
def random_spawn_away_from_player(player, obstacles):
    for _ in range(100):
        angle = random.random() * math.tau
        distance = random.randint(190, 290)
        x = clamp(int(player.rect.centerx + math.cos(angle) * distance), 30, WORLD_W - 50)
        y = clamp(int(player.rect.centery + math.sin(angle) * distance), 30, WORLD_H - 50)
        candidate = pygame.Rect(x, y, 18, 18)
        if not any(candidate.colliderect(o.inflate(10, 10)) for o in obstacles):
            return x, y
    return player.rect.centerx + 180, player.rect.centery + 120


def create_wave(wave, player, obstacles):
    enemies = []
    count = 4 + wave * 2
    for i in range(count):
        x, y = random_spawn_away_from_player(player, obstacles)
        if wave == 1:
            kind = "scout"
        elif wave == 2:
            kind = random.choices(("scout", "heavy"), weights=(65, 35))[0]
        else:
            kind = random.choices(("scout", "heavy", "tank"), weights=(35, 45, 20))[0]
        enemies.append(Enemy(x, y, kind))

    if wave == 3:
        x, y = random_spawn_away_from_player(player, obstacles)
        enemies.append(Enemy(x, y, "boss"))
    return enemies


def new_game():
    obstacles, decorations = make_world()
    player = Player()
    blocked = build_blocked_cells(obstacles)
    enemies = create_wave(1, player, obstacles)
    return {
        "obstacles": obstacles, "decorations": decorations, "blocked": blocked,
        "player": player, "enemies": enemies, "pickups": [], "particles": [],
        "wave": 1, "wave_break_until": 0, "message": "WAVE 1: SCOUTS INBOUND",
        "message_until": pygame.time.get_ticks() + 2200,
        "pickup_milestones": set(),
        "state": "playing", "score_saved": False
    }


# ---------------------------------------------------------------------
# DRAWING
# ---------------------------------------------------------------------
def draw_bar(surface, x, y, width, height, value, maximum, fill, back=(65, 30, 35)):
    pygame.draw.rect(surface, back, (x, y, width, height))
    amount = int(width * clamp(value / maximum, 0, 1))
    if amount:
        pygame.draw.rect(surface, fill, (x, y, amount, height))


def draw_hud(surface, game, now, best_score):
    player = game["player"]
    pygame.draw.rect(surface, (9, 16, 23), (5, 5, 170, 43))
    draw_text(surface, "ROBOT APOCALYPSE", SMALL, CYAN, 10, 8)
    draw_text(surface, f"HP {player.hp}/{player.max_hp}", FONT, WHITE, 10, 21)
    draw_bar(surface, 65, 24, 100, 7, player.hp, player.max_hp, GREEN)

    draw_text(surface, f"WAVE {game['wave']}/3", FONT, YELLOW, VIEW_W - 82, 8)
    draw_text(surface, f"KILLS {player.kills}", SMALL, WHITE, VIEW_W - 82, 25)
    draw_text(surface, f"SCORE {player.score}", SMALL, WHITE, VIEW_W - 82, 37)

    dash_ready = now >= player.dash_cooldown_until
    draw_text(surface, "Q DASH: READY" if dash_ready else "Q DASH: RECHARGING",
              SMALL, CYAN if dash_ready else (130, 145, 155), 8, VIEW_H - 14)

    if game["message"] and now < game["message_until"]:
        draw_text(surface, game["message"], FONT, YELLOW, VIEW_W // 2, 13, center=True)

    # Keep the essential controls visible during gameplay.
    draw_text(surface, "MOVE: WASD / ARROWS   ATTACK: SPACE   DASH: Q   PAUSE: ESC",
              SMALL, (205, 220, 228), VIEW_W // 2, VIEW_H - 14, center=True)


def draw_overlay(surface, title, subtitle, lines=None):
    shade = pygame.Surface((VIEW_W, VIEW_H), pygame.SRCALPHA)
    shade.fill((4, 8, 14, 205))
    surface.blit(shade, (0, 0))
    draw_text(surface, title, TITLE, CYAN, VIEW_W // 2, 65, center=True)
    draw_text(surface, subtitle, MED, WHITE, VIEW_W // 2, 105, center=True)
    if lines:
        for i, line in enumerate(lines):
            draw_text(surface, line, FONT, (190, 205, 215),
                      VIEW_W // 2, 145 + i * 19, center=True)


# ---------------------------------------------------------------------
# MAIN LOOP
# ---------------------------------------------------------------------
def main():
    best_score = load_best_score()
    state = "menu"
    game = None
    running = True
    held_keys = set()

    while running:
        dt = min(clock.tick(FPS) / 1000.0, 0.05)
        now = pygame.time.get_ticks()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

            elif event.type == pygame.WINDOWFOCUSLOST:
                held_keys.clear()

            elif event.type == pygame.KEYUP:
                held_keys.discard(event.key)

            if event.type == pygame.KEYDOWN:
                held_keys.add(event.key)
                if state == "menu":
                    if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        held_keys.clear()
                        game = new_game()
                        state = "playing"
                    elif event.key == pygame.K_ESCAPE:
                        running = False

                elif state == "playing":
                    if event.key == pygame.K_ESCAPE:
                        state = "paused"
                    elif event.key == pygame.K_SPACE:
                        player = game["player"]
                        if player.attack(game["enemies"], now):
                            game["message"] = "ENERGY STRIKE!"
                            game["message_until"] = now + 450
                    elif event.key == pygame.K_q:
                        if game["player"].dash(now):
                            game["message"] = "BOOST DASH!"
                            game["message_until"] = now + 500

                elif state == "paused":
                    if event.key == pygame.K_ESCAPE:
                        state = "playing"
                    elif event.key == pygame.K_RETURN:
                        state = "playing"
                    elif event.key == pygame.K_q:
                        state = "menu"

                elif state in ("won", "lost"):
                    if event.key == pygame.K_r:
                        game = new_game()
                        state = "playing"
                    elif event.key in (pygame.K_RETURN, pygame.K_ESCAPE):
                        state = "menu"

        if state == "playing" and game:
            player = game["player"]
            # Continuous movement from tracked KEYDOWN / KEYUP events.
            dx = int(pygame.K_d in held_keys or pygame.K_RIGHT in held_keys) - int(
                pygame.K_a in held_keys or pygame.K_LEFT in held_keys
            )
            dy = int(pygame.K_s in held_keys or pygame.K_DOWN in held_keys) - int(
                pygame.K_w in held_keys or pygame.K_UP in held_keys
            )

            player.move(dx, dy, dt, game["obstacles"], now)

            update_enemies(game["enemies"], player, game["obstacles"],
                           game["blocked"], dt, now, game["pickups"], game["particles"])

            # Hostile boss sparks damage the player if they touch.
            for particle in game["particles"][:]:
                if particle.hostile:
                    spark_rect = pygame.Rect(int(particle.x), int(particle.y), 5, 5)
                    if spark_rect.colliderect(player.rect) and now >= player.invulnerable_until:
                        player.hp = max(0, player.hp - 5)
                        player.invulnerable_until = now + 250
                        particle.life = 0

            # Enemy death drops occasional supplies.
            # Defeated enemies are removed in Player.attack; drops are generated here
            # through score/kill milestones to keep the combat loop simple.
            if (
                player.kills > 0
                and player.kills % 3 == 0
                and player.kills not in game["pickup_milestones"]
            ):
                game["pickup_milestones"].add(player.kills)
                game["pickups"].append(
                    Pickup(
                        player.rect.centerx + random.randint(-45, 45),
                        player.rect.centery + random.randint(-45, 45),
                        random.choice(("medkit", "energy"))
                    )
                )

            for pickup in game["pickups"][:]:
                pickup.bob += dt * 5
                if player.rect.colliderect(pickup.rect):
                    if pickup.kind == "medkit":
                        player.hp = min(player.max_hp, player.hp + 35)
                        game["message"] = "MEDKIT COLLECTED +35 HP"
                    else:
                        player.dash_cooldown_until = min(player.dash_cooldown_until, now)
                        game["message"] = "ENERGY CELL: DASH RECHARGED"
                    game["message_until"] = now + 1200
                    game["pickups"].remove(pickup)

            for particle in game["particles"][:]:
                particle.update(dt)
                if particle.life <= 0:
                    game["particles"].remove(particle)

            if not game["enemies"]:
                if game["wave"] < 3:
                    if game["wave_break_until"] == 0:
                        game["wave_break_until"] = now + 2500
                        game["message"] = f"WAVE {game['wave']} CLEARED"
                        game["message_until"] = now + 2200
                    elif now >= game["wave_break_until"]:
                        game["wave"] += 1
                        game["enemies"] = create_wave(game["wave"], player, game["obstacles"])
                        game["wave_break_until"] = 0
                        game["message"] = f"WAVE {game['wave']}: HOSTILES INBOUND"
                        game["message_until"] = now + 2200
                else:
                    state = "won"
                    if not game["score_saved"]:
                        best_score = max(best_score, player.score)
                        save_best_score(best_score)
                        game["score_saved"] = True

            if player.hp <= 0:
                state = "lost"
                if not game["score_saved"]:
                    best_score = max(best_score, player.score)
                    save_best_score(best_score)
                    game["score_saved"] = True

        # -------------------------------------------------------------
        # RENDER
        # -------------------------------------------------------------
        if state == "menu":
            view.fill((8, 17, 27))
            # Decorative moving scan lines and robot silhouette.
            for y in range(0, VIEW_H, 12):
                pygame.draw.line(view, (13, 29, 40), (0, y), (VIEW_W, y))
            pygame.draw.rect(view, (30, 50, 66), (VIEW_W // 2 - 24, 153, 48, 48))
            pygame.draw.rect(view, (90, 125, 145), (VIEW_W // 2 - 19, 143, 38, 30))
            pygame.draw.rect(view, CYAN, (VIEW_W // 2 - 12, 154, 7, 5))
            pygame.draw.rect(view, CYAN, (VIEW_W // 2 + 5, 154, 7, 5))
            draw_text(view, "ROBOT", TITLE, WHITE, VIEW_W // 2, 42, center=True)
            draw_text(view, "APOCALYPSE", TITLE, CYAN, VIEW_W // 2, 82, center=True)
            draw_text(view, "SURVIVE THE MACHINE UPRISING", FONT, YELLOW, VIEW_W // 2, 119, center=True)
            draw_text(view, "WASD / ARROWS  MOVE     SPACE  ENERGY STRIKE", SMALL, WHITE, VIEW_W // 2, 216, center=True)
            draw_text(view, "Q  DASH     ESC  QUIT", SMALL, WHITE, VIEW_W // 2, 231, center=True)
            draw_text(view, "PRESS ENTER TO START", MED, GREEN, VIEW_W // 2, 190, center=True)
            draw_text(view, f"BEST SCORE: {best_score}", SMALL, (160, 180, 195), VIEW_W // 2, 254, center=True)

        elif game:
            player = game["player"]
            camera_x = clamp(player.rect.centerx - VIEW_W // 2, 0, WORLD_W - VIEW_W)
            camera_y = clamp(player.rect.centery - VIEW_H // 2, 0, WORLD_H - VIEW_H)

            draw_world(view, camera_x, camera_y, game["decorations"])

            # Draw pickups, enemies, player and particles in approximate depth order.
            for pickup in game["pickups"]:
                pickup.draw(view, camera_x, camera_y)
            for enemy in sorted(game["enemies"], key=lambda e: e.rect.bottom):
                enemy.draw(view, camera_x, camera_y, now)
            player.draw(view, camera_x, camera_y, now)
            for particle in game["particles"]:
                particle.draw(view, camera_x, camera_y)

            draw_hud(view, game, now, best_score)

            if state == "paused":
                draw_overlay(view, "PAUSED", "The wasteland can wait.",
                             ["ENTER / ESC  RESUME", "Q  RETURN TO MAIN MENU"])
            elif state == "won":
                draw_overlay(view, "MISSION COMPLETE", "The Warlord has been destroyed.",
                             [f"FINAL SCORE: {player.score}", f"ROBOTS DESTROYED: {player.kills}",
                              "R  PLAY AGAIN", "ENTER  MAIN MENU"])
            elif state == "lost":
                draw_overlay(view, "SYSTEM FAILURE", "Your robot has been destroyed.",
                             [f"FINAL SCORE: {player.score}", f"ROBOTS DESTROYED: {player.kills}",
                              "R  TRY AGAIN", "ENTER  MAIN MENU"])

        scaled = pygame.transform.scale(view, (SCREEN_W, SCREEN_H))
        window.blit(scaled, (0, 0))
        pygame.display.flip()

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
