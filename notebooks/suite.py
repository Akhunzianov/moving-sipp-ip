"""Interactive replay of one suite scenario in Jupyter."""
from io import BytesIO

import ipywidgets as widgets

from robot.episode import simulate
from robot.native import METHODS, ROOT
from robot.scenarios import read_input, select_world
from .playback import animate, frame


class SuiteViewer:
    """Keep the rendered trip separate from the notebook's worked examples."""

    def __init__(self):
        folder = ROOT / "experiments/suite"
        files = sorted(path.name for path in folder.glob("*.json.gz"))
        self.file = widgets.Dropdown(description="Файл", options=files,
                                     value="empty_64_64__seed-1009__p-0_02.json.gz",
                                     layout=widgets.Layout(width="100%"))
        self.profile = widgets.Dropdown(description="Профиль")
        self.radius = widgets.Dropdown(description="Обзор", value=20, options=[
            ("4 клетки", 4), ("10 клеток", 10), ("20 клеток", 20),
            ("40 клеток", 40), ("Полный обзор", "all")])
        self.method = widgets.Dropdown(description="Метод", options=METHODS, value="combined_cache")
        self.run = widgets.Button(description="Запустить", icon="play")
        self.gif = widgets.Button(description="Создать GIF", icon="film")
        self.tick = widgets.IntSlider(description="Такт", continuous_update=False,
                                      layout=widgets.Layout(width="100%"))
        self.status = widgets.Label()
        self.image = widgets.Image(layout=widgets.Layout(width="100%"))
        self.result = widgets.VBox([self.tick, self.image])
        self.panel = widgets.VBox([
            self.file, self.profile, self.radius, self.method,
            widgets.HBox([self.run, self.gif]), self.status, self.result,
        ], layout=widgets.Layout(max_width="1080px"))

        self.file.observe(self._load_file, names="value")
        for field in (self.profile, self.radius, self.method):
            field.observe(self._reset, names="value")
        self.run.on_click(self._simulate)
        self.gif.on_click(self._animate)
        self.tick.observe(self._show_frame, names="value")
        self._load_file()
        self.profile.value = "few-cluster-near"

    def _reset(self, change=None):
        self.trip = self.world = None
        self.result.layout.display = "none"
        self.gif.disabled = True
        self.status.value = "Выберите параметры и нажмите «Запустить»."

    def _load_file(self, change=None):
        self._reset()
        self.data = read_input(ROOT / "experiments/suite" / self.file.value)
        previous = self.profile.value
        self.profile.options = sorted(self.data["profiles"])
        if previous in self.profile.options:
            self.profile.value = previous

    def _simulate(self, button):
        self._reset()
        self.status.value = "Идёт расчёт поездки…"
        self.run.disabled = True
        try:
            self.world = select_world(self.data, self.profile.value)
            radius = None if self.radius.value == "all" else self.radius.value
            trip = simulate(self.world, radius, self.method.value)
            self.tick.value = 0
            self.tick.max = trip["tick"]
            self.trip = trip
            self._show_frame()
            self.result.layout.display = ""
            self.gif.disabled = False
        except Exception as error:
            self.status.value = f"Ошибка запуска — {error}"
            raise
        finally:
            self.run.disabled = False

    def _show_frame(self, change=None):
        if self.trip is None:
            return
        trip = self.trip
        self.status.value = (f"Исход — {trip['outcome']}   ·   Тактов — {trip['tick']}   ·   "
                             f"Запросов — {len(trip['events'])}")
        picture = frame(self.world, trip, self.tick.value, self.method.value)
        buffer = BytesIO()
        picture.save(buffer, format="PNG")
        self.image.format = "png"
        self.image.value = buffer.getvalue()

    def _animate(self, button):
        if self.trip is None:
            return
        self.gif.disabled = True
        self.status.value = "Создаётся GIF…"
        path = ROOT / "build/notebook/suite.gif"
        try:
            animate(self.world, self.trip, path, self.method.value,
                    stride=10, pause=False, max_frames=120)
            self.image.format = "gif"
            self.image.value = path.read_bytes()
            self.status.value = "Сохранено в build/notebook/suite.gif. Для просмотра кадра сдвиньте ползунок."
        except Exception as error:
            self.status.value = f"Ошибка создания GIF — {error}"
            raise
        finally:
            self.gif.disabled = False
