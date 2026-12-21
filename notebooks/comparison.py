"""Animate real C++ expansions on the two updates in turn.json.

The film advances one expansion per frame, never one millisecond per frame.
All methods execute the same physical prefix in this particular example.
"""
from functools import lru_cache
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont

from robot.episode import simulate
from robot.native import ROOT, encode
from robot.world import position
from .playback import robot_pose

METHODS = {"astar": "A* по времени", "static": "SIPP-IP", "combined_cache": "Наш метод с кэшем"}
INK, GREY = "#141414", "#555555"
ROBOT, CART = "#1565c0", "#d05b13"
SEARCH = {"astar": "#d57c27", "static": "#8256ad", "combined_cache": "#226bc1"}
WIDTH, HEIGHT = 1600, 900


def record(world, method):
    """Match the trace binary against the production solver, query by query."""
    trip = simulate(world, world["radius"], method)
    payload = "".join(encode(world, e) for e in trip["events"])
    process = subprocess.run([ROOT / "build/trace", method], input=payload, text=True,
                             capture_output=True, check=True)
    stream = iter(process.stderr.splitlines())
    queries = {}
    for event, line in zip(trip["events"], process.stdout.splitlines(), strict=True):
        original, traced = event["result"], json.loads(line)
        for key in ("status", "hits", "misses", "cost_ticks", "certified", "steps", "expansions"):
            if original[key] != traced[key]:
                raise ValueError(f"{method} trace mismatch on {key}")
        nodes = [tuple(map(int, next(stream).split())) for _ in range(traced["expansions"])]
        if any(row != 2 for row, *_ in nodes):
            raise ValueError("This one-dimensional display requires the central aisle")
        if sum(node[4] for node in nodes) != traced["hits"]:
            raise ValueError(f"{method} trace mismatch on cache hits")
        queries[event["tick"]] = nodes
    if next(stream, None) is not None:
        raise ValueError("Unassigned expansion")
    return trip, queries


@lru_cache(None)
def font(size, bold):
    return ImageFont.truetype("FreeSerifBold.ttf" if bold else "FreeSerif.ttf", size)


def draw_map(d, cx, col, row, cart_col, tick, event_tick, shown):
    """13 columns of the original five-row map. Follow the moving start."""
    pitch, top = 34, 261
    first = min(int(col), 8)
    left = cx - 6*pitch

    def x(c):
        return round(left + (c-first)*pitch)

    def y(r):
        return round(top + r*pitch)

    queried = {c for _, c, *_ in shown}
    restored = {c for _, c, _, _, hit in shown if hit}
    for c in range(first, first+13):
        for r in range(5):
            ink = '#f6f7f9' if r != 2 else 'white'
            if r == 2 and c in queried and tick == event_tick:
                ink = '#c9def8'
            if r == 2 and c == 13 and 60 <= tick < 120:
                ink = '#ffd8bb'
            d.rectangle((x(c)-17, y(r)-17, x(c)+17, y(r)+17), ink, '#b8c2ce')
            if r == 2 and c == 13 and tick == event_tick == 60:
                d.text((x(c), y(r)), "13", "#8c3d0a", font=font(26, True), anchor="mm")
            if r == 2 and tick == event_tick and c in restored:
                d.rectangle((x(c)-16, y(r)-16, x(c)+16, y(r)+16), outline=ROBOT, width=3)
        if c in (4, 8, 12, 16, 20):
            d.text((x(c), y(4)+40), str(c), '#343d48', font=font(31, True), anchor='mm')

    if first < 8:
        d.text((x(first+12)+10, y(0)), "Цель 20 →", INK, font=font(31, True), anchor="rm")
    else:
        d.line((x(20), y(2), x(20), y(2)-44), INK, 3)
        d.polygon([(x(20), y(2)-44), (x(20)+16, y(2)-36), (x(20), y(2)-28)], INK)

    if first <= cart_col <= first+12.5:
        px, py = x(cart_col), y(row)
        ink = CART if tick >= 40 else "#aaaeb3"
        if 40 <= tick < 60:
            for c in (14, 15):
                d.polygon([(x(c)-6, y(1)-8), (x(c)+6, y(1)), (x(c)-6, y(1)+8)], ink)
        if 60 <= tick < 119:
            d.polygon([(x(13)-8, y(3)-6), (x(13)+8, y(3)-6), (x(13), y(3)+6)], ink)
        d.rectangle((px-12, py-12, px+12, py+12), fill=ink)
        d.rectangle((px-6, py-6, px+6, py+6), outline='white', width=2)
    px, py = x(col), y(2)
    d.ellipse((px-14, py-14, px+14, py+14), ROBOT)
    if 100 <= tick < 120 or tick == 200:
        d.rectangle((px-5, py-5, px+5, py+5), fill='white')
    else:
        d.polygon([(px-4, py-7), (px+8, py), (px-4, py+7)], 'white')


def render(world, trips, searches, event_tick, tick, count):
    """Freeze motion during search, then execute the common plan."""
    image = Image.new("RGB", (WIDTH, HEIGHT), "white")
    d = ImageDraw.Draw(image)

    def label(px, py, s, size=44, bold=False, anchor="mm", color=INK):
        d.text((px, py), s, font=font(size, bold), fill=color, anchor=anchor)

    turn = event_tick == 60
    title = "Тележка поворачивает поперёк пути" if turn else "Тележка едет в соседнем ряду"
    label(92, 82, title, 67, True, "lm")
    label(1502, 85, f"{tick/10:g} с".replace(".", ","), 50, anchor="rm")
    track = world["revisions"][0]["track"] if tick >= 60 else world["carts"][0]
    row, cart_col = position(track, tick)
    for j, (method, name) in enumerate(METHODS.items()):
        cx = 294 + j*506
        nodes = searches[method][event_tick]
        label(cx, 179, name, 45, True)
        _, col, _ = robot_pose(trips[method], tick)
        draw_map(d, cx, col, row, cart_col, tick, event_tick, nodes[:count])

        if tick < event_tick:
            label(cx, 588, "В пути", 44, color=GREY)
            continue
        n = min(count, len(nodes))
        label(cx, 535, str(n), 68, True, color=SEARCH[method])
        term = "раскрытых состояний"
        if n // 10 != 1 and n % 10 == 1:
            term = "раскрытое состояние"
        elif n // 10 != 1 and 2 <= n % 10 <= 4:
            term = "раскрытых состояния"
        label(cx, 606, term, 39)
        if not nodes:
            status = "Прежний план"
        elif n < len(nodes):
            status = "Идёт поиск"
        elif method == 'combined_cache':
            event = next(e for e in trips[method]['events'] if e['tick'] == event_tick)
            hits = event['result']['hits']
            status = f"Из кэша — {hits} из {n}"
        else:
            status = "Поиск завершён"
        label(cx, 688, status, 43, True)

    if tick < event_tick:
        note = "Синий круг — робот, квадрат — тележка"
    elif turn and tick > event_tick:
        if tick < 100:
            note = "Торможение перед перекрёстком"
        elif tick < 120:
            note = "Ожидание до 12 с"
        elif tick < 200:
            note = "Путь свободен"
        else:
            note = "Прибытие в 20 с"
    elif turn:
        note = "Торможение, ожидание 2 с, прибытие в 20 с"
    else:
        note = "Плановое прибытие в 14 с у всех трёх методов"
    label(800, 809, note, 46)
    return image


def export():
    world = json.loads((ROOT / "examples/turn.json").read_text())
    trips, searches = {}, {}
    for method in METHODS:
        trips[method], searches[method] = record(world, method)
        if trips[method]["executed"] != trips["astar"]["executed"]:
            raise ValueError("This comparison requires the same motion for each method")
    clips = []
    for start, stop in [(0, 40), (40, 60)]:
        steps = max(len(seq[stop]) for seq in searches.values())
        frames = [(t, 0, 140) for t in range(start, stop, 2)]
        frames += [(stop, 0, 1000)]
        frames += [(stop, n, 145) for n in range(1, steps+1)]
        frames[-1] = (stop, steps, 3100 if stop == 60 else 5000)
        if stop == 60:
            # Show the robot actually stopping, waiting, and proceeding to the flag.
            frames += [(t, steps, 100) for t in range(62, 200, 2)]
            frames += [(200, steps, 2400)]
        images, durations = [], []
        for tick, n, duration in frames:
            im = render(world, trips, searches, stop, tick, n)
            images.append(im.quantize(colors=128))
            durations.append(duration)
        clips.extend(zip(images, durations))
    frames, durations = zip(*clips)
    frames[0].save(ROOT / "examples/comparison.gif", save_all=True, append_images=frames[1:],
                   loop=0, duration=durations, optimize=True)


if __name__ == "__main__":
    export()
