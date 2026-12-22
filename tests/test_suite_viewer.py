"""Optional Jupyter checks. The command-line project needs no notebook dependencies."""
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
import tempfile
import unittest


@unittest.skipUnless(find_spec("ipywidgets") and find_spec("PIL"), "Install notebooks/requirements.txt")
class SuiteViewerTests(unittest.TestCase):
    def setUp(self):
        from notebooks.suite import SuiteViewer

        self.viewer = SuiteViewer()
        self.viewer.run.click()

    def test_select_and_seek(self):
        viewer = self.viewer
        self.assertEqual(viewer.tick.max, 680, viewer.status.value)
        first = bytes(viewer.image.value)
        viewer.tick.value = 340
        self.assertNotEqual(first, bytes(viewer.image.value))

        viewer.file.value = "warehouse-10-20-10-2-2__seed-1013__p-0_02.json.gz"
        self.assertIsNone(viewer.trip)
        self.assertTrue(viewer.gif.disabled)
        viewer.profile.value = "few-cluster-repeated"
        viewer.radius.value = "all"
        viewer.method.value = "static"
        viewer.run.click()
        self.assertEqual(viewer.tick.value, 0)
        self.assertEqual(viewer.tick.max, 1345)
        self.assertIsNone(viewer.trip["radius"])
        self.assertEqual(viewer.trip["method"], "static")

    def test_preview_includes_last_tick(self):
        from PIL import Image
        from notebooks.playback import animate

        viewer = self.viewer
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "preview.gif"
            animate(viewer.world, viewer.trip, path, viewer.method.value, max_frames=3)
            viewer.tick.value = viewer.tick.max
            with Image.open(path) as gif, Image.open(BytesIO(viewer.image.value)) as final:
                self.assertEqual(gif.n_frames, 3)
                gif.seek(2)
                expected = final.convert("RGB").quantize(colors=128).convert("RGB")
                self.assertTrue(gif.convert("RGB").tobytes() == expected.tobytes())
