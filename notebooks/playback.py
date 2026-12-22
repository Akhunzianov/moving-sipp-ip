"""Render recorded steps. No planner decisions are made in this module."""
from functools import lru_cache
from math import cos, sin, pi
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from robot.world import position

INK = "#152d49"
GREEN = "#00796c"
RED = "#bf492d"
BLUE = "#245bb8"
GREY = "#52677e"
LIGHT = "#e3eaf0"
WHITE = "#ffffff"


@lru_cache(None)
def font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(name, size)


def robot_pose(trace, tick):
    """Accelerations are quadratic in time. Rotations take place at rest."""
    for step in trace["executed"]:
        if step["start"] <= tick < step["end"]:
            u = (tick - step["start"]) / (step["end"] - step["start"])
            r, c, heading, _ = step["from"]
            nr, nc = step["to"][:2]
            if step["action"] == "accelerate":
                u = u*u
            elif step["action"] == "brake":
                u = 1 - (1-u)**2
            elif step["action"] in ("left", "right"):
                heading += u if step["action"] == "left" else -u
            return r+(nr-r)*u, c+(nc-c)*u, heading
    state = trace["executed"][-1]["to"] if trace["executed"] else trace["events"][0]["state"]
    return state[:3]


def frame(world, trace, tick, title, show_hidden=True):
    """A frame contains the actual robot, last plan and optional hidden obstacles."""
    if not 0 <= tick <= trace["tick"]:
        raise ValueError("Tick outside this episode")
    event = next(e for e in reversed(trace["events"]) if e["tick"] <= tick)
    result = event["result"]
    grid = world["grid"]
    h, w = len(grid), len(grid[0])
    scale = min(994/w, 494/h)
    width, height = 1080, round(h*scale)+258
    image = Image.new("RGB", (width, height), WHITE)
    draw = ImageDraw.Draw(image)

    def label(x, y, text, size=20, color=INK, bold=False, anchor="lm"):
        draw.text((x, y), text, color, font(size, bold), anchor=anchor)

    def xy(row, col):
        return ((width-w*scale)/2+(col+.5)*scale, 106+(row+.5)*scale)

    def box(x, y, d):
        return x-d, y-d, x+d, y+d

    label(42, 34, title, 30, bold=True)
    label(1034, 35, f"Такт {tick}", 27, BLUE, True, "rm")
    radius = trace["radius"]
    label(42, 76, "Полный обзор" if radius is None else f"Радиус обзора {radius} кл.", 19, GREY)
    label(1034, 76, f"Последнее решение в такт {event['tick']}", 19, GREY, anchor="rm")

    # Clip the last decision's field of view to the map.
    if radius is not None:
        mask = Image.new("L", image.size)
        ImageDraw.Draw(mask).ellipse(box(*xy(*event["state"][:2]), radius*scale), fill=255)
        clip = (round((width-scale*w)/2), 106, round((width+scale*w)/2), round(106+h*scale))
        image.paste("#dcf3ed", clip, mask.crop(clip))

    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if cell == "#" or scale > 18:
                draw.rectangle(box(*xy(r, c), scale/2),
                               fill=INK if cell == "#" else None,
                               outline="#cbd8df" if scale > 18 else None)

    r, c, heading = robot_pose(trace, tick)
    x, y = xy(r, c)
    route = [(x, y)] + [xy(*s["to"][:2]) for s in result["steps"] if s["end"] > tick]
    if len(route) > 1:
        draw.line(route, GREEN, width=4, joint="curve")
    gx, gy = xy(*world["goal"][:2])
    d = max(7, scale*.36)
    draw.polygon([(gx-d, gy), (gx, gy-d), (gx+d, gy), (gx, gy+d)], fill=BLUE)

    tracks = list(world["carts"])
    for revision in world.get("revisions", []):
        if revision["tick"] <= tick:
            tracks[revision["cart"]] = revision["track"]
    for i, track in enumerate(tracks):
        p = position(track, tick)
        if p is None:
            continue
        rect = box(*xy(*p), max(2, scale*.29))
        if i in event["visible"]:
            draw.rectangle(rect, RED)
        elif show_hidden:
            draw.rectangle(rect, outline="#8b9db0", width=max(1, int(scale*.05)))

    d = max(7, scale*.42)
    draw.ellipse(box(x, y, d+2), WHITE)
    draw.ellipse(box(x, y, d), GREEN)
    angles = [-heading*pi/2 + offset for offset in (0, 2.45, -2.45)]
    draw.polygon([(x+.68*d*cos(a), y+.68*d*sin(a)) for a in angles], WHITE)

    footer = height-119
    for px, color, name in [(43, GREEN, "Робот и путь"), (264, BLUE, "Цель"),
                            (407, RED, "В плане"), (592, "#8b9db0", "Вне обзора")]:
        if not show_hidden and name == "Вне обзора":
            continue
        draw.ellipse(box(px+7, footer, 7), color)
        label(px+23, footer, name, 18)
    label(1034, footer, f"Раскрытия: {result['expansions']}", 18, GREY, anchor="rm")
    if tick == trace["tick"]:
        state = {"arrived": "Робот достиг цели", "no_path": "Нет пути",
                 "conflict": "Конфликт при движении"}.get(trace["outcome"], trace["outcome"])
    elif result["certified"]:
        state = "План сохранён без поиска"
    else:
        state = "Первый план" if not event["tick"] else "Новый поиск"
    label(42, footer+47, state, 26, GREEN if result["certified"] else INK, True)
    if result["cost_ticks"] is not None:
        label(1034, footer+47, f"Прибытие в такт {result['cost_ticks']}", 24, BLUE, True, "rm")
    if "probe" in world:
        target = world["probe"]
        times = [f"[{a}, {b}]" for rr, cc, a, b in event["reservations"] if [rr, cc] == target]
        note = "Занятость перекрёстка в плане    " + (", ".join(times) or "нет ограничений")
    else:
        past = [e for e in trace["events"] if e["tick"] <= tick]
        saved = sum(e["result"]["certified"] for e in past)
        note = f"Решений с начала поездки   {len(past)}       Из них без поиска   {saved}"
    label(42, footer+88, note, 19, GREY)
    return image


def animate(world, trace, destination, title, stride=2, pause=True, max_frames=None):
    """Include all decisions by default. Bound memory for long notebook previews."""
    marks = {e["tick"] for e in trace["events"]}
    ticks = sorted(set(range(0, trace["tick"], stride)) | marks | {trace["tick"]})
    if max_frames is not None and len(ticks) > max_frames:
        if max_frames < 2:
            raise ValueError("A preview needs at least two frames")
        # Sample in simulation time, always including the start and finish.
        stride = trace["tick"] / (max_frames - 1)
        ticks = [round(i * stride) for i in range(max_frames)]
    durations = [max(20, round((b-a)*100/stride)) + (950 if pause and a in marks else 0)
                 for a, b in zip(ticks, ticks[1:])] + [1800]
    frames = [frame(world, trace, t, title).quantize(colors=128) for t in ticks]
    Path(destination).parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(destination, save_all=True, append_images=frames[1:],
                   duration=durations, loop=0, optimize=True)
