import tempfile
import unittest
import wave
from pathlib import Path

from monitor import RATE, analyze, demo, observations, scan


class MonitoringTests(unittest.TestCase):
    def test_weather_and_alarm(self):
        rows = list(analyze(demo()))
        self.assertEqual(rows[7][-1], "Помехи погоды")
        self.assertEqual(rows[8][-2], (18 + 19) / 60)
        self.assertEqual([r[0] for r in rows if r[-1] == "Проверить"], ["Берег"])

    def test_empty_and_short(self):
        site, day, *_ = next(demo())
        for n in (0, 29):
            row = next(analyze([(site, day, 0, n, 0, 0)]))
            self.assertEqual(row[-1], "Мало данных")

    def test_history_expires(self):
        rows = list(demo())[:9]
        self.assertEqual(list(analyze(rows[:5] + rows[8:]))[-1][-1], "Сбор истории")

    def test_audio_pipeline(self):
        # Подменяем только классификатор. Файлы WAV и CSV читаются с диска.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = root / "input.csv"
            data = "site,date,wav,rain_mm,wind_ms\n"
            for name, seconds, value in [("a", 19, 1), ("b", 20, 0)]:
                with wave.open(str(root / (name + ".wav")), "wb") as file:
                    file.setparams((1, 2, RATE, 0, "NONE", "NONE"))
                    file.writeframes(bytes([value, 0]) * RATE * seconds)
                data += f"site,2026-01-01,{name}.wav,0,2\n"
            manifest.write_text(data)
            rows = list(observations(manifest, lambda block: bool(block[0])))
            self.assertEqual(rows[0][2:4], (1, 3))
            manifest.write_text(data + data.splitlines(True)[1])
            with self.assertRaises(ValueError):
                list(observations(manifest, lambda block: False))

    def test_wrong_rate(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "wrong.wav"
            with wave.open(str(path), "wb") as file:
                file.setparams((1, 2, 8000, 0, "NONE", "NONE"))
            with self.assertRaises(ValueError):
                scan(path, lambda block: False)
