"""Build the anime-style hero covers for the exercise library muscle tiles.

Every cover shows the same original character (a lean hero with messy dark
hair, glowing blue eyes and blue lightning) and lights up one muscle group in
orange. Front-facing groups use the front pose; back, triceps, glutes,
hamstrings and calves use the back pose.

Run from the repository root:

    python scripts/build_muscle_covers.py

Output: static/img/muscles/<group>.svg (viewBox 0 0 200 320).
"""

from __future__ import annotations

import math
import random
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent / "static" / "img" / "muscles"

W, H = 200, 320
CX = 100

SKIN = "#eed6b0"
SKIN_SHADE = "#9a85a8"
SKIN_DEEP = "#7a6888"
LINE = "#5d4d6e"
PANTS = "#141a2e"
PANTS_SHADE = "#0b0f1d"
PANTS_LINE = "#2a3556"
HAIR = "#0d1020"
HAIR_LIGHT = "#2a3566"
BOLT = "#8fdcff"
BOLT_CORE = "#eaf8ff"
HIGHLIGHT_ID = "hl"


def mirror(path: str) -> str:
    """Wrap a left-side shape so it is also drawn mirrored on the right."""

    return (
        f'<g>{path}</g>'
        f'<g transform="translate({2 * CX} 0) scale(-1 1)">{path}</g>'
    )


def p(d: str, fill: str, extra: str = "") -> str:
    return f'<path d="{d}" fill="{fill}" {extra}/>'


def s(d: str, color: str = LINE, width: float = 0.9, extra: str = "") -> str:
    return (
        f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" '
        f'stroke-linecap="round" stroke-linejoin="round" {extra}/>'
    )


def hl(d: str) -> str:
    return p(d, f"url(#{HIGHLIGHT_ID})", 'filter="url(#glow)"')


# --------------------------------------------------------------------------
# Shared defs and backdrop
# --------------------------------------------------------------------------

DEFS = f"""
<defs>
  <radialGradient id="aura" cx="50%" cy="45%" r="55%">
    <stop offset="0" stop-color="#6f7bff" stop-opacity="0.45"/>
    <stop offset="0.5" stop-color="#4a2fb0" stop-opacity="0.22"/>
    <stop offset="1" stop-color="#140a3a" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="{HIGHLIGHT_ID}" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#ffb347"/>
    <stop offset="1" stop-color="#ff6a00"/>
  </linearGradient>
  <linearGradient id="skinGrad" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="#b9c8ff"/>
    <stop offset="0.25" stop-color="{SKIN}"/>
    <stop offset="0.75" stop-color="{SKIN}"/>
    <stop offset="1" stop-color="#b9c8ff"/>
  </linearGradient>
  <linearGradient id="hairGrad" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="{HAIR_LIGHT}"/>
    <stop offset="0.6" stop-color="{HAIR}"/>
  </linearGradient>
  <linearGradient id="faceShadow" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#140c26" stop-opacity="0.95"/>
    <stop offset="0.8" stop-color="#2a1a48" stop-opacity="0.55"/>
    <stop offset="1" stop-color="#2a1a48" stop-opacity="0"/>
  </linearGradient>
  <filter id="glow" x="-40%" y="-40%" width="180%" height="180%">
    <feGaussianBlur stdDeviation="2.2" result="b"/>
    <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <filter id="boltGlow" x="-50%" y="-50%" width="200%" height="200%">
    <feGaussianBlur stdDeviation="2.6" result="b"/>
    <feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <filter id="rim" x="-10%" y="-10%" width="120%" height="120%">
    <feGaussianBlur stdDeviation="1.4"/>
  </filter>
</defs>
"""


def bolt(points: str, width: float = 1.6) -> str:
    return (
        f'<path d="{points}" fill="none" stroke="{BOLT}" '
        f'stroke-width="{width}" stroke-linejoin="miter" filter="url(#boltGlow)"/>'
        f'<path d="{points}" fill="none" stroke="{BOLT_CORE}" '
        f'stroke-width="{width * 0.45:.2f}" stroke-linejoin="miter"/>'
    )


def lightning(seed: int, x0: float, y0: float, x1: float, y1: float,
              steps: int = 9, jitter: float = 7.0, branches: int = 2) -> str:
    """A jagged, branching bolt from (x0, y0) to (x1, y1). Deterministic."""

    rng = random.Random(seed)

    def zigzag(ax, ay, bx, by, n, j):
        pts = [(ax, ay)]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy) or 1
        nx, ny = -dy / length, dx / length
        for i in range(1, n):
            t = i / n + rng.uniform(-0.03, 0.03)
            off = rng.uniform(-j, j)
            pts.append((ax + dx * t + nx * off, ay + dy * t + ny * off))
        pts.append((bx, by))
        return pts

    def d(pts):
        return "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)

    main = zigzag(x0, y0, x1, y1, steps, jitter)
    out = bolt(d(main), 1.3)
    for _ in range(branches):
        k = rng.randint(2, len(main) - 3)
        bx, by = main[k]
        ang = math.atan2(y1 - y0, x1 - x0) + rng.choice([-1, 1]) * rng.uniform(0.5, 1.0)
        ln = rng.uniform(14, 26)
        out += bolt(d(zigzag(bx, by, bx + math.cos(ang) * ln, by + math.sin(ang) * ln, 4, 3.5)), 0.8)
    return out


BACKDROP = (
    f'<ellipse cx="{CX}" cy="150" rx="98" ry="156" fill="url(#aura)"/>'
    + lightning(3, 24, 14, 36, 128)
    + lightning(7, 178, 30, 162, 140)
    + lightning(11, 12, 170, 30, 262, 7, 6, 1)
    + lightning(19, 190, 186, 172, 280, 7, 6, 1)
    + lightning(31, 60, 4, 50, 70, 6, 5, 1)
    + lightning(37, 140, 2, 152, 64, 6, 5, 1)
    + lightning(41, 44, 236, 56, 312, 6, 5, 1)
    + lightning(43, 156, 240, 146, 314, 6, 5, 1)
    + lightning(47, 6, 64, 18, 150, 7, 5, 1)
    + lightning(53, 196, 84, 184, 176, 7, 5, 1)
    + '<g fill="#bfe9ff" opacity="0.75">'
    '<circle cx="34" cy="150" r="0.9"/><circle cx="168" cy="160" r="0.9"/>'
    '<circle cx="22" cy="104" r="0.7"/><circle cx="180" cy="118" r="0.7"/>'
    '<circle cx="40" cy="268" r="0.8"/><circle cx="160" cy="292" r="0.8"/>'
    '<circle cx="58" cy="36" r="0.6"/><circle cx="146" cy="24" r="0.6"/>'
    '<circle cx="150" cy="220" r="0.6"/><circle cx="50" cy="232" r="0.6"/>'
    "</g>"
)

# Lightning crackling around the clenched fists.
FIST_BOLTS = (
    lightning(23, 36, 182, 26, 222, 5, 4, 1)
    + lightning(29, 176, 96, 192, 70, 5, 4, 1)
    + lightning(59, 184, 112, 198, 132, 4, 3, 0)
    + lightning(61, 162, 98, 150, 76, 4, 3, 0)
)


# --------------------------------------------------------------------------
# Body pieces (left half, mirrored)
# --------------------------------------------------------------------------

# Coordinates are for the viewer's left side; mirror() draws the right side.
# Shapes that meet the centre line run to x=100.6 so the halves overlap.
NECK = "M90,54 L90,78 L100.6,82 L100.6,54 Z"
TORSO = (
    "M100.6,70 L92,67 C86,74 76,78 64,80 C61,88 60,98 62,110 "
    "C62,126 67,141 75,156 L100.6,156 Z"
)
DELTOID = "M65,79 C52,79 41,89 41,106 C43,112 48,113 52,110 C54,100 58,92 69,86 Z"
UPPER_ARM = "M43,102 C38,116 37,132 39,147 L56,149 C59,135 62,120 62,106 Z"
FOREARM = "M39,145 C33,158 33,176 37,191 L49,192 C51,177 57,161 56,147 Z"
FIST = "M35,188 C30,194 31,207 37,210 C45,213 52,209 52,201 C53,193 50,188 44,187 Z"

PANTS_WAIST = "M74,151 L100.6,151 L100.6,161 L73,161 Z"
LEG = (
    "M74,158 L100.6,158 L100.6,184 C99,206 97,232 95,252 C94,272 94,290 93,300 "
    "L76,300 C74,282 71,262 70,246 C67,220 68,186 74,158 Z"
)
SHOE = "M75,298 L93,298 C94,303 95,307 96,312 L68,312 C69,306 72,302 75,298 Z"

# Highlight shapes (front)
HL_CHEST = "M67,86 C61,93 60,102 63,109 C71,116 86,117 99.5,114 L99.5,86 C90,82 77,82 67,86 Z"
HL_SHOULDER = "M65,80 C53,80 42,89 42,105 C44,110 48,111 51,109 C54,100 58,92 68,86 Z"
HL_BICEPS = "M47,110 C44,122 44,134 47,145 L55,146 C58,135 60,123 59,112 Z"
HL_FOREARM = "M40,149 C35,160 35,176 38,189 L48,190 C50,177 55,162 55,150 Z"
HL_ABS = "M99.5,118 L84,118 C82,130 83,143 87,154 L99.5,154 Z"
HL_OBLIQUE = "M63,111 C63,126 68,140 75,154 L86,154 C82,142 81,129 83,118 C74,118 67,116 63,111 Z"
HL_QUAD = "M76,168 C71,190 71,214 75,238 L94,238 C97,214 99,190 98,170 Z"
HL_SHIN = "M74,252 C72,264 73,278 76,290 L91,290 C93,276 94,264 94,252 Z"

# Highlight shapes (back)
HL_TRAP = "M91,60 C85,70 75,76 65,80 C77,86 89,97 99.5,116 L99.5,62 Z"
HL_LAT = "M66,98 C63,116 68,135 78,152 L99.5,153 L99.5,122 C89,108 78,99 66,98 Z"
HL_TRICEP = "M44,106 C40,118 40,132 41,144 L51,145 C52,132 52,118 50,107 Z"
HL_GLUTE = "M76,161 C71,172 72,186 78,194 C87,200 96,198 99.5,192 L99.5,161 Z"
HL_HAM = "M75,198 C71,214 72,230 77,244 L95,244 C97,228 98,214 98,200 Z"
HL_CALF = "M72,250 C69,262 70,276 75,290 L91,290 C94,278 95,264 94,250 Z"

RIM_LIGHT = 'opacity="0.75" filter="url(#rim)"'

# The hero's other arm is bent, fist clenched at shoulder height (front view).
# These are absolute coordinates on the viewer's right.
R_UPPER_ARM = "M157,102 C164,113 166,130 163,146 L146,151 C141,139 138,122 138,106 Z"
R_FOREARM = "M146,151 C152,139 159,127 163,116 L179,119 C178,132 171,144 163,146 C160,152 151,155 146,151 Z"
R_FIST = "M163,118 C159,111 160,101 166,98 C173,95 181,98 182,106 C183,114 180,120 172,121 Z"
HL_R_BICEPS = "M141,110 C140,124 142,138 148,147 L157,145 C161,134 161,120 157,110 Z"
HL_R_FOREARM = "M149,149 C154,139 160,128 164,120 L177,122 C176,132 170,141 162,145 Z"


def raised_arm() -> str:
    return (
        p(R_UPPER_ARM, SKIN)
        + p(R_FOREARM, SKIN)
        + p(R_FIST, SKIN)
        + p("M157,102 C164,113 166,130 163,146 L159,146 C161,132 160,116 154,106 Z", SKIN_SHADE)
        + p("M179,119 C178,132 171,144 163,146 L165,141 C170,135 173,128 174,120 Z", SKIN_SHADE)
        + p("M138,106 C138,122 141,139 146,151 L149,148 C145,136 143,122 143,110 Z", SKIN_SHADE, 'opacity="0.6"')
        + p("M166,119 C172,121 178,120 182,112 C182,117 179,121 172,122 Z", SKIN_SHADE)
    )


def raised_arm_lines() -> str:
    return (
        s("M143,112 C143,126 145,138 149,146", LINE, 0.6)
        + s("M152,146 C156,138 161,130 165,121", LINE, 0.6)
        + s("M155,134 C158,128 160,124 161,120", "#8a76a0", 0.5)  # vein
        + s("M164,104 C168,102 175,102 180,104 M163,110 C168,109 175,109 181,111", LINE, 0.6)
        + s("M163,146 C166,130 165,114 157,102", "#8fdcff", 1.2, RIM_LIGHT)
        + s("M179,119 C178,132 171,144 163,146", "#8fdcff", 1.0, RIM_LIGHT)
    )


def arms() -> str:
    return (
        p(UPPER_ARM, SKIN)
        + p(FOREARM, SKIN)
        + p(FIST, SKIN)
        # arm shading (outer edge in cool shadow)
        + p("M43,102 C38,116 37,132 39,147 L43,147 C42,133 43,118 47,106 Z", SKIN_SHADE)
        + p("M39,145 C33,158 33,176 37,191 L41,191 C38,177 38,162 43,150 Z", SKIN_SHADE)
        + p("M39,147 L56,149 C55,145 53,142 50,141 C46,142 42,144 39,147 Z", SKIN_SHADE)
        + p("M35,196 C34,203 36,208 40,210 C38,205 38,200 39,196 Z", SKIN_SHADE)
    )


def front_body(highlights: list[str]) -> str:
    left = (
        p(TORSO, SKIN)
        # trap and collarbone shadow
        + p("M92,67 C86,74 76,78 64,80 C74,81 84,80 92,77 Z", SKIN_SHADE)
        # under-pec crescent
        + p("M62,107 C70,118 86,120 100.6,117 L100.6,113 C88,116 72,114 64,103 Z", SKIN_SHADE)
        # obliques / side shadow
        + p("M62,110 C62,126 67,141 75,156 L80,156 C73,141 68,127 67,113 Z", SKIN_SHADE)
        # ab block shadows
        + p("M84,124 C90,127 95,127 100.6,126 L100.6,128 C95,129 89,129 84,127 Z", SKIN_SHADE)
        + p("M83,134 C90,137 95,137 100.6,136 L100.6,138 C95,139 89,139 83,137 Z", SKIN_SHADE)
        + p("M84,144 C90,147 95,147 100.6,146 L100.6,148 C95,149 89,149 85,147 Z", SKIN_SHADE)
        # extra definition: upper-pec shadow, ab separations, iliac "V" line
        + p("M70,84 C80,82 90,83 100.6,86 L100.6,90 C92,87 82,86 72,88 Z", SKIN_SHADE, 'opacity="0.55"')
        + p("M97,118 L100.6,118 L100.6,154 L98,154 Z", SKIN_SHADE)
        + p("M80,146 C84,150 90,156 96,160 L92,160 C87,156 82,151 79,148 Z", SKIN_SHADE)
        + p(DELTOID, SKIN)
        + p("M41,106 C43,112 48,113 52,110 C53,103 55,97 59,92 C50,96 44,100 41,106 Z", SKIN_SHADE)
    )
    pants = (
        mirror(p(PANTS_WAIST, PANTS_SHADE))
        + mirror(p(LEG, PANTS) + p("M74,158 C68,186 67,220 70,246 C71,262 74,282 76,300 L80,300 C78,280 75,256 75,240 C73,214 74,186 78,160 Z", PANTS_SHADE) + p(SHOE, "#06080f"))
    )
    lines = mirror(
        s("M64,107 C72,115 86,117 100,114")  # pec line
        + s("M52,109 C54,100 58,92 68,86")  # deltoid split
        + s("M66,117 L73,120 M67,124 L75,126 M69,131 L77,132", LINE, 0.8)  # serratus
        + s("M83,118 C81,130 82,143 87,154", LINE, 0.8)  # oblique edge
        + s("M93,60 C94,68 96,74 100,78", LINE, 0.7)  # neck
        + s("M56,92 L60,100 M58,89 L63,97", LINE, 0.5)  # deltoid striations
        + s("M84,121 L90,122 M83,131 L90,132 M84,141 L90,142", LINE, 0.6)
        + s("M86,176 C84,186 84,192 86,200 M82,242 C83,252 82,260 80,268 M90,212 C89,224 88,234 88,244", PANTS_LINE, 0.8)
        + s("M64,80 C52,80 42,89 41,104", "#8fdcff", 1.2, RIM_LIGHT)
        + s("M68,190 C67,220 69,246 71,262 C73,280 75,296 76,300", "#5aa8ff", 1.0, 'opacity="0.6" filter="url(#rim)"')
    )
    left_arm_lines = (
        s("M48,112 C46,124 46,136 48,144", LINE, 0.6)  # bicep edge
        + s("M44,152 C42,164 42,176 43,188", LINE, 0.6)  # forearm
        + s("M46,158 C45,168 45,176 46,184", "#8a76a0", 0.5)  # vein
        + s("M37,200 C41,203 47,203 51,200 M38,194 C42,196 47,196 51,194", LINE, 0.6)  # knuckles
        + s("M41,104 C37,118 36,134 38,147 C32,160 32,176 36,191", "#8fdcff", 1.2, RIM_LIGHT)
    )
    centre = s("M100,86 L100,154", LINE, 0.9)
    return (
        arms()
        + raised_arm()
        + p(NECK, SKIN) + p("M100.6,54 L90,54 L90,62 C94,66 98,68 100.6,68 Z", SKIN_SHADE)
        + mirror(left)
        + pants
        + "".join(highlights)
        + lines
        + left_arm_lines
        + raised_arm_lines()
        + centre
        + s("M76,155 L124,155", PANTS_LINE, 0.8)
    )


def back_body(highlights: list[str]) -> str:
    left = (
        arms()
        + p(TORSO, SKIN)
        # traps-to-shoulder shadow, scapula and lat edges
        + p("M62,110 C62,126 67,141 75,156 L81,156 C73,140 68,124 67,110 Z", SKIN_SHADE)
        + p("M70,90 C78,94 86,102 92,112 C86,110 78,104 72,98 Z", SKIN_SHADE)
        + p("M68,100 C76,104 86,112 96,124 C88,124 78,118 70,110 Z", SKIN_SHADE, 'opacity="0.7"')
        + p("M100.6,90 L97,92 L97,150 L100.6,154 Z", SKIN_SHADE)
        + p(DELTOID, SKIN)
        + p("M41,106 C43,112 48,113 52,110 C53,103 55,97 59,92 C50,96 44,100 41,106 Z", SKIN_SHADE)
    )
    pants = mirror(p(PANTS_WAIST, PANTS_SHADE)) + mirror(
        p(LEG, PANTS)
        + p("M74,158 C68,186 67,220 70,246 C71,262 74,282 76,300 L80,300 C78,280 75,256 75,240 C73,214 74,186 78,160 Z", PANTS_SHADE)
        + p(SHOE, "#06080f")
    )
    lines = mirror(
        s("M52,109 C54,100 58,92 68,86")
        + s("M91,62 C85,70 75,76 65,80", LINE, 0.8)
        + s("M70,86 C80,90 90,100 99,116", LINE, 0.8)
        + s("M66,98 C64,116 68,135 78,152", LINE, 0.8)
        + s("M50,108 C51,120 51,132 50,144 M41,145 C45,143 51,143 55,146", LINE, 0.7)
        + s("M44,152 C42,164 42,176 43,188", LINE, 0.6)
        + s("M78,194 C87,200 96,198 100,192", PANTS_LINE, 0.9)
        + s("M86,208 C85,220 86,232 88,242 M80,254 C79,266 80,278 82,288", PANTS_LINE, 0.8)
        + s("M41,104 C37,118 36,134 38,147 C32,160 32,176 36,191", "#8fdcff", 1.2, RIM_LIGHT)
        + s("M64,80 C52,80 42,89 41,104", "#8fdcff", 1.2, RIM_LIGHT)
        + s("M68,190 C67,220 69,246 71,262 C73,280 75,296 76,300", "#5aa8ff", 1.0, 'opacity="0.6" filter="url(#rim)"')
    )
    spine = s("M100,86 L100,152", LINE, 1.0) + s("M100,161 L100,192", PANTS_LINE, 0.9)
    return (
        p(NECK, SKIN_SHADE)
        + mirror(left)
        + pants
        + "".join(highlights)
        + lines
        + spine
        + s("M76,155 L124,155", PANTS_LINE, 0.8)
    )


# --------------------------------------------------------------------------
# Head
# --------------------------------------------------------------------------

FACE = "M100.6,26 C93,26 88,30 88,38 L89,50 L95,61 L100.6,65 Z"

HAIR_FRONT = (
    "M80,52 L76,42 L72,34 L80,32 L76,22 L86,22 L86,13 L95,16 L100,8 L106,15 "
    "L114,10 L115,19 L124,18 L120,27 L128,32 L121,37 L124,48 L118,46 L116,57 "
    "L112,44 L108,55 L105,42 L99,54 L97,42 L92,57 L90,44 L85,55 L84,44 Z"
)
HAIR_BACK = (
    "M80,48 L74,38 L79,34 L74,24 L83,24 L80,13 L89,17 L90,6 L98,12 "
    "L103,2 L107,12 L115,6 L116,16 L125,13 L121,24 L128,28 L122,36 L126,46 "
    "L119,50 L116,60 L110,54 L105,62 L100,56 L95,62 L90,54 L85,60 L82,52 Z"
)


def head_front() -> str:
    return (
        mirror(
            p(FACE, SKIN)
            + p("M88,40 L89,50 L95,61 L100.6,65 L100.6,63 C96,58 92,50 92,42 Z", SKIN_SHADE)
            + p("M88,41 C84,41 84,50 89,52 Z", SKIN_SHADE)  # ear
            # glowing eye
            + p("M91,46.5 L98.5,45 L97.5,48 L92.5,48.6 Z", "#a8ecff", 'filter="url(#glow)"')
            + s("M90,44.6 L98.6,42.6", "#120e1c", 1.2)  # brow-line / upper lid
        )
        # hair casts a deep shadow over the upper face
        + p("M87,34 L113,34 L113,53 C106,55 94,55 87,53 Z", "url(#faceShadow)")
        + mirror(p("M91.5,46.8 L98,45.6 L97.2,47.8 L93,48.3 Z", "#d4f6ff", 'filter="url(#glow)"'))
        + s("M100,48 L99,55 L101,55.6", LINE, 0.6)  # nose
        # wide confident grin with teeth
        + p("M94,58.6 C98,61.6 103,61.4 107.5,57.6 C104,59 98,59.4 94,58.6 Z", "#f4efe8")
        + s("M93.5,58.4 C98,61.8 103,61.6 108,57.4", "#2a1a30", 0.8)
        + s("M94.5,58.6 C99,59.4 104,59 107.5,57.6", "#2a1a30", 0.4)
        + p(HAIR_FRONT, "url(#hairGrad)")
        + s("M90,14 C93,22 93,30 91,38 M106,10 C107,18 106,26 104,34 M117,18 C116,26 114,32 112,38", "#4a63b8", 0.8, 'opacity="0.75"')
    )


def head_back() -> str:
    return (
        mirror(p("M88,41 C84,41 84,50 89,52 Z", SKIN_SHADE))
        + p(HAIR_BACK, "url(#hairGrad)")
        + s("M92,14 C95,26 95,38 93,52 M108,12 C106,26 106,40 108,54 M100,8 C101,22 100,36 100,52", "#3d52a0", 0.8, 'opacity="0.75"')
    )



# --------------------------------------------------------------------------
# Covers
# --------------------------------------------------------------------------

FRONT, BACK = "front", "back"

COVERS: dict[str, tuple[str, list[str], str]] = {
    "chest": (FRONT, [mirror(hl(HL_CHEST))], ""),
    "shoulders": (FRONT, [mirror(hl(HL_SHOULDER))], ""),
    "biceps": (FRONT, [hl(HL_BICEPS) + hl(HL_R_BICEPS)], ""),
    "forearms": (FRONT, [hl(HL_FOREARM) + hl(HL_R_FOREARM)], ""),
    "core": (FRONT, [mirror(hl(HL_ABS) + hl(HL_OBLIQUE))], ""),
    "quadriceps": (FRONT, [mirror(hl(HL_QUAD))], ""),
    "back": (BACK, [mirror(hl(HL_TRAP) + hl(HL_LAT))], ""),
    "triceps": (BACK, [mirror(hl(HL_TRICEP))], ""),
    "glutes": (BACK, [mirror(hl(HL_GLUTE))], ""),
    "hamstrings": (BACK, [mirror(hl(HL_HAM))], ""),
    "calves": (BACK, [mirror(hl(HL_CALF))], ""),
    "full_body": (
        FRONT,
        [
            mirror(
                hl(HL_CHEST) + hl(HL_SHOULDER)
                + hl(HL_ABS) + hl(HL_OBLIQUE) + hl(HL_QUAD) + hl(HL_SHIN)
            ),
            hl(HL_BICEPS) + hl(HL_FOREARM) + hl(HL_R_BICEPS) + hl(HL_R_FOREARM),
        ],
        "",
    ),
    "cardio": (
        FRONT,
        [],
        # glowing heart over the left pec
        '<g filter="url(#glow)">'
        f'<path d="M108,96 C108,90 116,89 117,95 C118,89 126,90 126,96 '
        f'C126,103 117,108 117,111 C117,108 108,103 108,96 Z" fill="url(#{HIGHLIGHT_ID})"/>'
        "</g>"
        + bolt("M60,150 L70,146 L76,152 L86,146", 0.8)
        + bolt("M140,150 L130,146 L124,152 L114,146", 0.8),
    ),
}


def build(view: str, highlights: list[str], extra: str) -> str:
    body = front_body(highlights) if view == FRONT else back_body(highlights)
    head = head_front() if view == FRONT else head_back()
    # Enlarge the head a touch around the neck so the hero reads at tile size.
    head = f'<g transform="translate(100 66) scale(1.22) translate(-100 -66)">{head}</g>'
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
        f'width="{W}" height="{H}" aria-hidden="true">'
        + DEFS
        + BACKDROP
        # Shrink the figure slightly from the feet so the bigger head fits.
        + '<g transform="translate(100 314) scale(0.94) translate(-100 -314)">'
        + body
        + head
        + FIST_BOLTS
        + extra
        + "</g></svg>\n"
    )


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, (view, highlights, extra) in COVERS.items():
        (OUT_DIR / f"{name}.svg").write_text(build(view, highlights, extra))
        print(f"wrote {name}.svg")


if __name__ == "__main__":
    main()
