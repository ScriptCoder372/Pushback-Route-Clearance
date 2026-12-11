"""
Pushback Route Clearance Toy
A standalone Pygame desktop application simulating aircraft pushback routing.
"""

import pygame
import math
import sys

# ─────────────────────────── Constants ──────────────────────────────────────

SCREEN_W, SCREEN_H = 1100, 760
FPS = 60
TITLE = "Pushback Route Clearance Toy"

# Colours
C_TARMAC       = (45,  48,  52)
C_APRON        = (62,  67,  74)
C_TAXIWAY      = (55,  60,  66)
C_LINE_YELLOW  = (255, 210,  40)
C_LINE_WHITE   = (230, 230, 230)
C_LINE_RED     = (220,  50,  50)
C_GRASS        = ( 58,  90,  45)
C_BUILDING     = ( 90,  95, 105)
C_BUILDING2    = (100, 105, 115)
C_CONE         = (255, 120,   0)
C_CONE_STRIPE  = (255, 255, 255)
C_VEHICLE      = ( 30, 120, 200)
C_VEHICLE2     = ( 20,  80, 150)
C_AIRCRAFT     = (210, 215, 225)
C_AIRCRAFT_RED = (255,  80,  80)
C_COCKPIT      = (140, 200, 255)
C_ENGINE       = (100, 100, 110)
C_ROUTE        = ( 80, 200, 120)
C_ROUTE_DIM    = ( 40, 100,  60)
C_ALERT_BG     = (180,  30,  30)
C_SUCCESS_BG   = ( 30, 140,  60)
C_BTN_NORMAL   = ( 70,  75,  85)
C_BTN_HOVER    = ( 95, 100, 115)
C_BTN_PRESS    = ( 50,  55,  65)
C_BTN_BORDER   = (130, 135, 150)
C_TEXT         = (240, 240, 240)
C_TEXT_DIM     = (160, 165, 175)
C_HUD_BG       = ( 20,  22,  26, 200)
C_SHADOW       = (  0,   0,   0, 120)

# Layout
CANVAS_X,  CANVAS_Y  = 10,  10
CANVAS_W,  CANVAS_H  = 780, 680
BTN_X = CANVAS_X + CANVAS_W + 20
BTN_Y_START = 220
BTN_W, BTN_H = 260, 48
BTN_GAP = 16

# Aircraft
AIRCRAFT_SCALE = 1.0
PUSH_SPEED = 1.8          # px per frame along route
TURN_SPEED = 2.2          # degrees per frame
DEVIATION_LIMIT = 38      # px from route centreline → alert

# Route waypoints (pushback path — nose starts at stand, tail pushes back)
# We define the route the TAIL traces (i.e. the pushback direction)
ROUTE_WAYPOINTS = [
    (430, 530),  # gate / stand position
    (430, 440),
    (390, 380),
    (340, 320),
    (310, 265),
    (310, 200),
    (310, 150),  # clear of stand — pushback complete
]

# Static obstacle definitions  (cx, cy, kind)  kind: "cone" | "vehicle"
OBSTACLES = [
    (250, 320, "cone"),
    (270, 350, "cone"),
    (370, 290, "cone"),
    (490, 360, "cone"),
    (510, 390, "cone"),
    (160, 260, "vehicle"),
    (560, 450, "vehicle"),
]

# ─────────────────────────── Helper: draw rounded rect ──────────────────────

def draw_rrect(surf, colour, rect, radius=8, alpha=None):
    if alpha is not None:
        tmp = pygame.Surface((rect[2], rect[3]), pygame.SRCALPHA)
        pygame.draw.rect(tmp, (*colour, alpha), (0, 0, rect[2], rect[3]), border_radius=radius)
        surf.blit(tmp, (rect[0], rect[1]))
    else:
        pygame.draw.rect(surf, colour, rect, border_radius=radius)

# ─────────────────────────── Button ─────────────────────────────────────────

class Button:
    def __init__(self, x, y, w, h, label, colour=None):
        self.rect   = pygame.Rect(x, y, w, h)
        self.label  = label
        self.colour = colour or C_BTN_NORMAL
        self.hovered = False
        self.pressed = False
        self._font  = None

    def get_font(self, fonts):
        return fonts["btn"]

    def draw(self, surf, fonts):
        col = C_BTN_PRESS if self.pressed else (C_BTN_HOVER if self.hovered else self.colour)
        draw_rrect(surf, col, self.rect, radius=8)
        pygame.draw.rect(surf, C_BTN_BORDER, self.rect, width=1, border_radius=8)
        txt = self.get_font(fonts).render(self.label, True, C_TEXT)
        surf.blit(txt, txt.get_rect(center=self.rect.center))

    def update(self, events):
        mx, my = pygame.mouse.get_pos()
        self.hovered = self.rect.collidepoint(mx, my)
        clicked = False
        for ev in events:
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.hovered:
                self.pressed = True
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                if self.pressed and self.hovered:
                    clicked = True
                self.pressed = False
        return clicked

# ─────────────────────────── Aircraft ───────────────────────────────────────

class Aircraft:
    """Top-view narrow-body airliner drawn with Pygame primitives."""

    def __init__(self, pos, angle=270.0):
        self.pos   = list(pos)          # nose position in canvas coords
        self.angle = angle              # degrees; 270 = nose pointing up
        self.alert = False              # collision / deviation flag

    def reset(self, pos, angle=270.0):
        self.pos   = list(pos)
        self.angle = angle
        self.alert = False

    # Bounding polygon in world space (for collision)
    def get_hull(self):
        """Returns list of (x,y) points for a rough fuselage rectangle."""
        s = math.sin(math.radians(self.angle))
        c = math.cos(math.radians(self.angle))
        # fuselage half-dims
        fl, fw = 52, 9
        corners = [(-fw, -fl), (fw, -fl), (fw, fl), (-fw, fl)]
        hull = []
        for (lx, ly) in corners:
            wx = self.pos[0] + lx * c - ly * s
            wy = self.pos[1] + lx * s + ly * c
            hull.append((wx, wy))
        return hull

    def get_rect(self):
        hull = self.get_hull()
        xs = [p[0] for p in hull]
        ys = [p[1] for p in hull]
        return pygame.Rect(min(xs), min(ys), max(xs)-min(xs), max(ys)-min(ys))

    def draw(self, surf):
        px, py = int(self.pos[0]), int(self.pos[1])
        angle  = self.angle
        body_colour = C_AIRCRAFT_RED if self.alert else C_AIRCRAFT

        def rot(lx, ly):
            s = math.sin(math.radians(angle))
            c = math.cos(math.radians(angle))
            return (px + lx * c - ly * s, py + lx * s + ly * c)

        # ── Fuselage ──
        fuselage = [rot(*v) for v in [
            (-8, -52), (8, -52), (10, -10), (10, 40), (6, 55), (0, 60),
            (-6, 55), (-10, 40), (-10, -10)
        ]]
        pygame.draw.polygon(surf, body_colour, fuselage)
        pygame.draw.polygon(surf, (80, 85, 95), fuselage, 1)

        # ── Nose ──
        nose = [rot(*v) for v in [(-6, -52), (6, -52), (0, -62)]]
        pygame.draw.polygon(surf, body_colour, nose)

        # ── Cockpit windows ──
        cwpts = [rot(*v) for v in [(-4, -50), (4, -50), (3, -44), (-3, -44)]]
        pygame.draw.polygon(surf, C_COCKPIT, cwpts)

        # ── Wings ──
        wing_l = [rot(*v) for v in [(-10, -5), (-52, 20), (-52, 28), (-10, 20)]]
        wing_r = [rot(*v) for v in [( 10, -5), ( 52, 20), ( 52, 28), ( 10, 20)]]
        pygame.draw.polygon(surf, body_colour, wing_l)
        pygame.draw.polygon(surf, (80, 85, 95), wing_l, 1)
        pygame.draw.polygon(surf, body_colour, wing_r)
        pygame.draw.polygon(surf, (80, 85, 95), wing_r, 1)

        # ── Engines ──
        for sign in (-1, 1):
            ex, ey = rot(sign * 34, 14)
            eng_pts = [rot(*v) for v in [
                (sign*28, 8), (sign*40, 8), (sign*42, 22), (sign*26, 22)
            ]]
            pygame.draw.polygon(surf, C_ENGINE, eng_pts)
            pygame.draw.polygon(surf, (60, 65, 75), eng_pts, 1)

        # ── Horizontal stabilisers ──
        stab_l = [rot(*v) for v in [(-6, 44), (-28, 52), (-28, 58), (-6, 54)]]
        stab_r = [rot(*v) for v in [( 6, 44), ( 28, 52), ( 28, 58), ( 6, 54)]]
        pygame.draw.polygon(surf, body_colour, stab_l)
        pygame.draw.polygon(surf, body_colour, stab_r)

        # ── Tail fin ──
        tail = [rot(*v) for v in [(0, 44), (-4, 35), (4, 35)]]
        pygame.draw.polygon(surf, (150, 40, 40) if self.alert else (180, 185, 195), tail)

        # ── Alert ring ──
        if self.alert:
            pygame.draw.circle(surf, C_AIRCRAFT_RED, (px, py), 68, 2)

# ─────────────────────────── Canvas Renderer ────────────────────────────────

class ApronCanvas:
    """Renders the airport apron background onto a surface."""

    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.surf = pygame.Surface((w, h))
        self._bake()

    def _bake(self):
        """Pre-render the static background."""
        s = self.surf
        s.fill(C_GRASS)

        # Main apron slab
        pygame.draw.rect(s, C_APRON, (50, 50, 680, 580), border_radius=6)

        # Taxiway spine (vertical)
        pygame.draw.rect(s, C_TAXIWAY, (260, 50, 100, 580))

        # Taxiway crossbar (horizontal)
        pygame.draw.rect(s, C_TAXIWAY, (50, 380, 680, 90))

        # Gate apron boxes (parking stands)
        stands = [
            (340, 430, 180, 160),
            (50,  430, 100, 160),
            (590, 430, 140, 160),
        ]
        for r in stands:
            pygame.draw.rect(s, C_APRON, r)
            pygame.draw.rect(s, (55, 60, 68), r, 2)

        # ── Terminal building ──
        pygame.draw.rect(s, C_BUILDING,  (330, 550, 400, 90),  border_radius=4)
        pygame.draw.rect(s, C_BUILDING2, (335, 555, 390, 80),  border_radius=3)
        # Windows
        for i in range(8):
            wx = 350 + i * 47
            pygame.draw.rect(s, (140, 200, 255), (wx, 565, 28, 20), border_radius=2)

        # ── Small maintenance building ──
        pygame.draw.rect(s, C_BUILDING, (55, 60, 120, 70), border_radius=3)
        pygame.draw.rect(s, (80, 90, 100), (65, 70, 40, 30), border_radius=2)  # door

        # ── Taxiway yellow centreline ──
        for seg_y in range(50, 630, 18):
            pygame.draw.rect(s, C_LINE_YELLOW, (308, seg_y, 8, 11))

        # ── Horizontal taxiway centreline ──
        for seg_x in range(50, 730, 18):
            pygame.draw.rect(s, C_LINE_YELLOW, (seg_x, 422, 11, 8))

        # ── Gate stop bars (white) ──
        for gx in (360, 390, 420, 450, 480):
            pygame.draw.rect(s, C_LINE_WHITE, (gx, 545, 6, 30))

        # ── Apron edge markings ──
        pygame.draw.rect(s, C_LINE_WHITE, (50, 50, 680, 580), 2)

        # ── Stand lead-in lines (dashed yellow) ──
        for sx in (380, 430, 475):
            for dy in range(480, 545, 16):
                pygame.draw.rect(s, C_LINE_YELLOW, (sx, dy, 4, 9))

# ─────────────────────────── Obstacle Renderer ──────────────────────────────

def draw_cone(surf, cx, cy):
    """Draw a traffic cone."""
    # Base
    pygame.draw.polygon(surf, C_CONE, [
        (cx - 9, cy + 10), (cx + 9, cy + 10), (cx, cy - 14)
    ])
    # Stripe
    pygame.draw.line(surf, C_CONE_STRIPE, (cx - 5, cy + 1), (cx + 5, cy + 1), 2)
    # Base plate
    pygame.draw.ellipse(surf, (200, 90, 0), (cx - 10, cy + 8, 20, 6))


def draw_vehicle(surf, cx, cy):
    """Draw a small ground-support vehicle (tug)."""
    body = pygame.Rect(cx - 18, cy - 10, 36, 20)
    pygame.draw.rect(surf, C_VEHICLE,  body, border_radius=3)
    pygame.draw.rect(surf, C_VEHICLE2, body, 1, border_radius=3)
    # Cab
    pygame.draw.rect(surf, C_VEHICLE2, (cx + 2, cy - 14, 14, 10), border_radius=2)
    # Wheels
    for wx, wy in [(cx - 14, cy + 10), (cx + 8, cy + 10),
                   (cx - 14, cy - 12), (cx + 8, cy - 12)]:
        pygame.draw.circle(surf, (30, 30, 30), (wx, wy), 4)
    # Arrow (indicates direction)
    pygame.draw.polygon(surf, (255, 220, 50), [
        (cx - 18, cy), (cx - 24, cy - 4), (cx - 24, cy + 4)
    ])


def draw_obstacles(surf, obstacles):
    for (cx, cy, kind) in obstacles:
        if kind == "cone":
            draw_cone(surf, cx, cy)
        else:
            draw_vehicle(surf, cx, cy)

# ─────────────────────────── Route Renderer ─────────────────────────────────

def draw_route(surf, waypoints, progress_idx, show_guidelines):
    if not show_guidelines:
        # Draw only the completed portion faintly
        if progress_idx > 0:
            pts = waypoints[:progress_idx + 1]
            if len(pts) >= 2:
                pygame.draw.lines(surf, C_ROUTE_DIM, False, pts, 2)
        return

    # Full ghost route (upcoming)
    if len(waypoints) >= 2:
        pygame.draw.lines(surf, (*C_ROUTE, 80), False, waypoints, 3)

    # Completed segments
    if progress_idx > 0:
        pts = waypoints[:progress_idx + 1]
        if len(pts) >= 2:
            pygame.draw.lines(surf, C_ROUTE, False, pts, 4)

    # Waypoint dots
    for i, wp in enumerate(waypoints):
        col = C_ROUTE if i <= progress_idx else (80, 160, 100)
        r   = 6 if i == 0 or i == len(waypoints) - 1 else 4
        pygame.draw.circle(surf, col, wp, r)
        if i == len(waypoints) - 1:
            pygame.draw.circle(surf, (255, 255, 255), wp, r, 1)

    # Deviation corridor (dashed lines parallel to route)
    for i in range(len(waypoints) - 1):
        p1 = pygame.Vector2(waypoints[i])
        p2 = pygame.Vector2(waypoints[i + 1])
        seg = p2 - p1
        if seg.length() == 0:
            continue
        perp = pygame.Vector2(-seg.y, seg.x).normalize() * DEVIATION_LIMIT
        for sign in (1, -1):
            off = perp * sign
            lp1 = p1 + off
            lp2 = p2 + off
            # Dashed
            total = (lp2 - lp1).length()
            if total == 0:
                continue
            direction = (lp2 - lp1) / total
            dash, gap = 10, 7
            d = 0.0
            while d < total:
                start = lp1 + direction * d
                end   = lp1 + direction * min(d + dash, total)
                pygame.draw.line(surf, (*C_LINE_RED, 100),
                                 (int(start.x), int(start.y)),
                                 (int(end.x),   int(end.y)), 1)
                d += dash + gap


# ─────────────────────────── Collision Detection ────────────────────────────

def point_to_segment_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    if dx == dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def aircraft_deviation(pos, waypoints, progress_idx):
    """Minimum distance from aircraft centre to the active route segment."""
    if progress_idx >= len(waypoints) - 1:
        return 0.0
    min_dist = float("inf")
    for i in range(max(0, progress_idx - 1), min(progress_idx + 2, len(waypoints) - 1)):
        p1 = waypoints[i]
        p2 = waypoints[i + 1]
        d = point_to_segment_dist(pos[0], pos[1], p1[0], p1[1], p2[0], p2[1])
        if d < min_dist:
            min_dist = d
    return min_dist


def check_obstacle_collision(pos, obstacles, threshold=52):
    """True if aircraft centre is within threshold of any obstacle."""
    for (cx, cy, _) in obstacles:
        if math.hypot(pos[0] - cx, pos[1] - cy) < threshold:
            return True
    return False


# ─────────────────────────── HUD / UI ────────────────────────────────────────

def draw_hud(surf, fonts, state):
    """Side-panel HUD: status text, speed, heading, deviation."""
    px = BTN_X
    # Header
    hdr = fonts["title"].render("PUSHBACK OPS", True, C_TEXT)
    surf.blit(hdr, (px, 30))
    sub = fonts["small"].render("Route Clearance Toy", True, C_TEXT_DIM)
    surf.blit(sub, (px, 60))

    # Separator
    pygame.draw.line(surf, C_BTN_BORDER, (px, 80), (px + BTN_W, 80), 1)

    # Status box
    status_text  = state.get("status", "STANDBY")
    status_col   = (80, 200, 120) if state.get("ok") else (220, 80, 80)
    if state.get("complete"):
        status_text = "COMPLETE"
        status_col  = (80, 200, 120)
    draw_rrect(surf, status_col, (px, 92, BTN_W, 36), radius=6, alpha=60)
    draw_rrect(surf, status_col, (px, 92, BTN_W, 36), radius=6)
    st_surf = fonts["status"].render(status_text, True, C_TEXT)
    surf.blit(st_surf, st_surf.get_rect(center=(px + BTN_W // 2, 92 + 18)))

    # Metrics
    metrics = [
        ("Heading",   f"{state.get('heading', 0):.0f}°"),
        ("Speed",     f"{state.get('speed', 0):.1f} kt"),
        ("Deviation", f"{state.get('deviation', 0):.1f} m"),
        ("Progress",  f"{state.get('progress', 0):.0f}%"),
    ]
    my = 148
    for label, val in metrics:
        l_surf = fonts["small"].render(label, True, C_TEXT_DIM)
        v_surf = fonts["metric"].render(val,   True, C_TEXT)
        surf.blit(l_surf, (px, my))
        surf.blit(v_surf, (px + BTN_W - v_surf.get_width(), my))
        pygame.draw.line(surf, (60, 65, 75), (px, my + 22), (px + BTN_W, my + 22), 1)
        my += 28

    # Guidelines toggle indicator
    gl = state.get("guidelines", True)
    gl_col = (80, 180, 100) if gl else (160, 60, 60)
    ind = fonts["small"].render("● Guidelines", True, gl_col)
    surf.blit(ind, (px, my + 6))


def draw_alert_banner(surf, fonts, message):
    banner = pygame.Rect(CANVAS_X, CANVAS_Y + CANVAS_H - 44, CANVAS_W, 40)
    draw_rrect(surf, C_ALERT_BG, banner, radius=5, alpha=210)
    draw_rrect(surf, C_ALERT_BG, banner, radius=5)
    txt = fonts["alert"].render(f"⚠  {message}", True, (255, 255, 200))
    surf.blit(txt, txt.get_rect(center=banner.center))


def draw_success_banner(surf, fonts):
    banner = pygame.Rect(CANVAS_X + 80, CANVAS_Y + CANVAS_H // 2 - 40, CANVAS_W - 160, 80)
    draw_rrect(surf, C_SUCCESS_BG, banner, radius=10, alpha=220)
    draw_rrect(surf, C_SUCCESS_BG, banner, radius=10)
    pygame.draw.rect(surf, (100, 220, 140), banner, 2, border_radius=10)
    t1 = fonts["big"].render("PUSHBACK COMPLETE", True, (220, 255, 220))
    t2 = fonts["small"].render("Aircraft clear of stand — hand off to tower", True, (180, 230, 180))
    surf.blit(t1, t1.get_rect(center=(banner.centerx, banner.centery - 12)))
    surf.blit(t2, t2.get_rect(center=(banner.centerx, banner.centery + 16)))


# ─────────────────────────── Main Game ──────────────────────────────────────

def main():
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
    pygame.display.set_caption(TITLE)
    clock  = pygame.time.Clock()

    # ── Fonts ──
    def mf(size, bold=False):
        try:
            return pygame.font.SysFont("segoeui" if bold else "segoeui", size, bold=bold)
        except Exception:
            return pygame.font.Font(None, size)

    fonts = {
        "title":  mf(22, bold=True),
        "btn":    mf(15, bold=True),
        "small":  mf(13),
        "metric": mf(14, bold=True),
        "status": mf(15, bold=True),
        "alert":  mf(15, bold=True),
        "big":    mf(24, bold=True),
    }

    # ── Bake static background ──
    canvas = ApronCanvas(CANVAS_W, CANVAS_H)

    # ── Buttons ──
    buttons = {
        "reset":    Button(BTN_X, BTN_Y_START,            BTN_W, BTN_H, "↺  Reset Pushback"),
        "guidelines": Button(BTN_X, BTN_Y_START + BTN_H + BTN_GAP, BTN_W, BTN_H, "⊟  Toggle Guidelines"),
        "complete": Button(BTN_X, BTN_Y_START + 2*(BTN_H + BTN_GAP), BTN_W, BTN_H, "✓  Complete Route"),
    }

    # ── State ──
    def initial_state():
        return {
            "aircraft_pos":   list(ROUTE_WAYPOINTS[0]),
            "aircraft_angle": 270.0,
            "progress_idx":   0,          # which waypoint we are aiming for next
            "t_along_seg":    0.0,        # 0.0–1.0 fraction along current segment
            "deviation":      0.0,
            "alert":          False,
            "alert_msg":      "",
            "complete":       False,
            "guidelines":     True,
            "speed":          0.0,
            "heading":        270.0,
            "status":         "PUSHBACK READY",
            "ok":             True,
            "autopush":       False,       # True while Spacebar held / auto-advancing
        }

    state = initial_state()
    aircraft = Aircraft(ROUTE_WAYPOINTS[0], 270.0)

    # ── Route surface (alpha) for guidelines ──
    route_surf = pygame.Surface((CANVAS_W, CANVAS_H), pygame.SRCALPHA)

    # ── Helper: target angle toward next waypoint ──
    def target_heading(pos, wp):
        dx = wp[0] - pos[0]
        dy = wp[1] - pos[1]
        return math.degrees(math.atan2(dx, -dy)) % 360   # 0=up, CW

    def lerp_angle(current, target, speed):
        diff = (target - current + 540) % 360 - 180
        step = max(-speed, min(speed, diff))
        return (current + step) % 360

    running = True
    complete_timer = 0

    while running:
        dt = clock.tick(FPS)
        events = pygame.event.get()

        for ev in events:
            if ev.type == pygame.QUIT:
                running = False
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    running = False
                if ev.key == pygame.K_SPACE and not state["complete"]:
                    state["autopush"] = True
                if ev.key == pygame.K_r:
                    state = initial_state()
                    aircraft.reset(ROUTE_WAYPOINTS[0], 270.0)
                if ev.key == pygame.K_g:
                    state["guidelines"] = not state["guidelines"]
            if ev.type == pygame.KEYUP:
                if ev.key == pygame.K_SPACE:
                    state["autopush"] = False

        # ── Button interactions ──
        if buttons["reset"].update(events):
            state = initial_state()
            aircraft.reset(ROUTE_WAYPOINTS[0], 270.0)

        if buttons["guidelines"].update(events):
            state["guidelines"] = not state["guidelines"]

        if buttons["complete"].update(events):
            if not state["complete"]:
                state["complete"] = True
                state["status"]   = "COMPLETE"
                state["ok"]       = True
                complete_timer = FPS * 4

        # ── Auto-push logic (SPACE or in-progress push) ──
        keys = pygame.key.get_pressed()
        pushing = (keys[pygame.K_SPACE] or state["autopush"]) and not state["complete"]

        if pushing and not state["complete"]:
            idx = state["progress_idx"]
            if idx < len(ROUTE_WAYPOINTS) - 1:
                p1 = pygame.Vector2(ROUTE_WAYPOINTS[idx])
                p2 = pygame.Vector2(ROUTE_WAYPOINTS[idx + 1])
                seg_len = (p2 - p1).length()

                if seg_len > 0:
                    state["t_along_seg"] += PUSH_SPEED / seg_len

                    if state["t_along_seg"] >= 1.0:
                        state["t_along_seg"] = 0.0
                        state["progress_idx"] += 1
                        if state["progress_idx"] >= len(ROUTE_WAYPOINTS) - 1:
                            state["complete"] = True
                            state["status"]   = "COMPLETE"
                            complete_timer = FPS * 4
                        idx = state["progress_idx"]

                    if not state["complete"]:
                        p1 = pygame.Vector2(ROUTE_WAYPOINTS[state["progress_idx"]])
                        p2 = pygame.Vector2(ROUTE_WAYPOINTS[min(state["progress_idx"] + 1,
                                                                 len(ROUTE_WAYPOINTS) - 1)])
                        new_pos = p1.lerp(p2, state["t_along_seg"])
                        state["aircraft_pos"] = [new_pos.x, new_pos.y]
                        aircraft.pos = [new_pos.x, new_pos.y]

                # Steer toward target
                if idx < len(ROUTE_WAYPOINTS) - 1:
                    tgt = target_heading(aircraft.pos, ROUTE_WAYPOINTS[idx + 1])
                    state["aircraft_angle"] = lerp_angle(
                        state["aircraft_angle"], tgt, TURN_SPEED)
                    aircraft.angle = state["aircraft_angle"]

                state["speed"] = PUSH_SPEED * 60 / 40   # simulated knots label
            else:
                state["speed"] = 0.0
        else:
            # Allow manual heading with arrow keys when not auto-pushing
            if not state["complete"]:
                turn = 0
                if keys[pygame.K_LEFT]  or keys[pygame.K_a]: turn = -TURN_SPEED
                if keys[pygame.K_RIGHT] or keys[pygame.K_d]: turn =  TURN_SPEED
                if keys[pygame.K_UP]    or keys[pygame.K_w]:
                    # Move forward along heading
                    rad = math.radians(state["aircraft_angle"])
                    state["aircraft_pos"][0] += math.sin(rad)  * PUSH_SPEED
                    state["aircraft_pos"][1] -= math.cos(rad)  * PUSH_SPEED
                    aircraft.pos = list(state["aircraft_pos"])
                    state["speed"] = PUSH_SPEED * 60 / 40
                elif keys[pygame.K_DOWN] or keys[pygame.K_s]:
                    rad = math.radians(state["aircraft_angle"])
                    state["aircraft_pos"][0] -= math.sin(rad)  * PUSH_SPEED
                    state["aircraft_pos"][1] += math.cos(rad)  * PUSH_SPEED
                    aircraft.pos = list(state["aircraft_pos"])
                    state["speed"] = PUSH_SPEED * 60 / 40
                else:
                    state["speed"] = 0.0
                if turn:
                    state["aircraft_angle"] = (state["aircraft_angle"] + turn) % 360
                    aircraft.angle = state["aircraft_angle"]

        # ── Collision / deviation checks ──
        dev = aircraft_deviation(state["aircraft_pos"], ROUTE_WAYPOINTS, state["progress_idx"])
        state["deviation"] = dev
        obs_hit = check_obstacle_collision(state["aircraft_pos"], OBSTACLES)

        alert = False
        alert_msg = ""
        if obs_hit:
            alert = True
            alert_msg = "OBSTACLE CONFLICT — Halt pushback!"
        elif dev > DEVIATION_LIMIT and not state["complete"]:
            alert = True
            alert_msg = f"DEVIATION ALERT — {dev:.0f} m off centreline"

        state["alert"]     = alert
        state["alert_msg"] = alert_msg
        aircraft.alert     = alert

        if not state["complete"]:
            # Update heading metric
            state["heading"] = state["aircraft_angle"]
            # Progress %
            total_segs = len(ROUTE_WAYPOINTS) - 1
            state["progress"] = (state["progress_idx"] + state["t_along_seg"]) / total_segs * 100.0

            if alert:
                state["status"] = "ALERT"
                state["ok"]     = False
            elif pushing:
                state["status"] = "PUSHING BACK"
                state["ok"]     = True
            else:
                state["status"] = "STANDBY"
                state["ok"]     = True

        # ── Render ──
        screen.fill((28, 30, 34))

        # Canvas border shadow
        draw_rrect(screen, (0, 0, 0), (CANVAS_X + 4, CANVAS_Y + 4, CANVAS_W, CANVAS_H),
                   radius=6, alpha=100)

        # Blit apron background
        screen.blit(canvas.surf, (CANVAS_X, CANVAS_Y))

        # Route layer (alpha surface)
        route_surf.fill((0, 0, 0, 0))
        draw_route(route_surf, ROUTE_WAYPOINTS, state["progress_idx"], state["guidelines"])
        screen.blit(route_surf, (CANVAS_X, CANVAS_Y))

        # Obstacles
        obs_layer = pygame.Surface((CANVAS_W, CANVAS_H), pygame.SRCALPHA)
        draw_obstacles(obs_layer, OBSTACLES)
        screen.blit(obs_layer, (CANVAS_X, CANVAS_Y))

        # Aircraft
        ac_layer = pygame.Surface((CANVAS_W, CANVAS_H), pygame.SRCALPHA)
        aircraft.draw(ac_layer)
        screen.blit(ac_layer, (CANVAS_X, CANVAS_Y))

        # Alert banner
        if alert:
            draw_alert_banner(screen, fonts, alert_msg)

        # Success overlay
        if state["complete"]:
            draw_success_banner(screen, fonts)
            complete_timer -= 1

        # Canvas border
        pygame.draw.rect(screen, C_BTN_BORDER, (CANVAS_X, CANVAS_Y, CANVAS_W, CANVAS_H), 1, border_radius=4)

        # HUD
        hud_state = {**state}
        draw_hud(screen, fonts, hud_state)

        # Buttons
        for btn in buttons.values():
            btn.draw(screen, fonts)

        # Controls legend
        legend_y = BTN_Y_START + 3 * (BTN_H + BTN_GAP) + 20
        legend = [
            ("SPACE", "Auto-push along route"),
            ("W / ↑", "Move forward"),
            ("S / ↓", "Move backward"),
            ("A/D ◀▶", "Steer"),
            ("R",     "Reset"),
            ("G",     "Toggle guidelines"),
            ("ESC",   "Quit"),
        ]
        lx = BTN_X
        for key, desc in legend:
            k_s = fonts["small"].render(key,  True, (200, 210, 100))
            d_s = fonts["small"].render(desc, True, C_TEXT_DIM)
            screen.blit(k_s, (lx, legend_y))
            screen.blit(d_s, (lx + 80, legend_y))
            legend_y += 20

        pygame.display.flip()

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
