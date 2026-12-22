"""Акустический мониторинг птиц. Время в журнале местное."""
import argparse
import csv
from collections import defaultdict
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
from statistics import median

import sys
import wave

RATE = 16000
SECONDS = 10
THRESHOLD = 0.30
MIN_BLOCKS = 30
HISTORY = 7


def load_model():
    """Загружаем YAMNet один раз за запуск, только для настоящих записей."""
    import numpy as np
    import tensorflow_hub as hub

    model = hub.load("https://tfhub.dev/google/yamnet/1")
    with open(model.class_map_path().numpy().decode(), encoding="utf-8") as file:
        labels = list(csv.DictReader(file))
    # Индекс берём из карты модели, чтобы не зависеть от порядка строк.
    bird = next(int(r["index"]) for r in labels if r["display_name"] == "Bird")

    def detect(data):
        samples = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0
        scores, _, _ = model(samples)
        # Учитываем короткие сигналы даже в основном тихом интервале.
        return bool(np.max(scores.numpy()[:, bird]) >= THRESHOLD)

    return detect


def scan(path, detect):
    """Читаем по одному блоку. Неполный хвост не входит в знаменатель."""
    hits = total = 0
    size = RATE * SECONDS
    with wave.open(str(path), "rb") as audio:
        if (audio.getframerate(), audio.getnchannels(), audio.getsampwidth()) != (RATE, 1, 2):
            raise ValueError(f"{path}: нужен WAV PCM16, моно, 16000 Гц")
        while data := audio.readframes(size):
            if len(data) < size * 2:
                break
            hits += int(detect(data))
            total += 1
    return hits, total


def observations(manifest, detect):
    """Объединяем записи одной точки за утренний сеанс."""
    groups = defaultdict(list)
    seen = set()
    with manifest.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            site = row["site"].strip()
            day = datetime.strptime(row["date"], "%Y-%m-%d").date()
            path = (manifest.parent / row["wav"]).resolve()
            rain = float(row["rain_mm"])
            wind = float(row["wind_ms"])
            if not site or path in seen or not (0 <= rain < float("inf") and 0 <= wind < float("inf")):
                raise ValueError(f"Проверьте точку, повтор файла и погоду: {row}")
            seen.add(path)
            hits, total = scan(path, detect)
            groups[site, day].append((hits, total, rain, wind))
    for (site, day), values in sorted(groups.items()):
        # Суммируем интервалы, чтобы короткий файл не получил вес длинного.
        hits, total, rain, wind = zip(*values)
        yield site, day, sum(hits), sum(total), max(rain), max(wind)


def demo():
    """Вымышленные счётчики после классификации для проверки логики."""
    for site, counts in [("Берег", [18, 19, 17, 18, 20, 18, 19, 3, 4]),
                         ("Роща", [12, 14, 11, 12, 13, 12, 14, 13, 12])]:
        for i, count in enumerate(counts):
            day = datetime(2026, 5, 1).date() + timedelta(days=i)
            yield site, day, count, 30, int(i == 7), 2


def analyze(rows):
    history = defaultdict(dict)
    for site, day, hits, total, rain, wind in rows:
        rate = hits / total if total else None
        # Используем только предыдущие календарные дни без сильных помех.
        previous = history[site]
        values = [previous[day - timedelta(days=i)] for i in range(1, HISTORY + 1)
                  if day - timedelta(days=i) in previous]
        base = median(values) if len(values) >= 5 else None
        if total < MIN_BLOCKS:
            state = "Мало данных"
        elif rain > 0 or wind >= 5:
            state = "Помехи погоды"
        else:
            previous[day] = rate
            if base is None:
                state = "Сбор истории"
            elif base >= 0.2 and rate <= base / 2:
                state = "Проверить"
            else:
                state = "Без сигнала тревоги"
        yield site, day, hits, total, rain, wind, rate, base, state


def percent(value):
    return "—" if value is None else f"{value:.1%}"


def report(rows, out, simulated):
    out.mkdir(parents=True, exist_ok=True)
    title = "ДЕМО · Вымышленные данные" if simulated else "YAMNet · Наблюдения"
    alerts = []
    lines = []
    header = "site date hits blocks rain_mm wind_ms rate baseline status".split()
    with (out / "daily.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        for row in rows:
            writer.writerow(row)
            site, day, hits, total, rain, wind, rate, base, state = row
            alarm = state == "Проверить"
            if alarm:
                alerts.append(f"{site} · {day} · {percent(rate)} при медиане {percent(base)}")
            lines.append(f"""<tr class="{'alarm' if alarm else ''}">
            <td>{escape(site)}<td>{day}<td>{hits}/{total}
            <td><meter max="1" value="{rate or 0}"></meter> {percent(rate)}
            <td>{percent(base)}<td>{rain:g} / {wind:g}<td>{state}</tr>""")
    if not lines:
        raise ValueError("Журнал пуст")
    message = "\n".join(alerts) or "Тревог нет"
    (out / "alerts.txt").write_text(title + "\n" + message, encoding="utf-8")
    page = f"""<!doctype html><html lang="ru"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Голоса леса</title><style>
    body{{font:16px system-ui;color:#153e37;background:#f3f6f1;margin:4% auto;max-width:1060px;padding:12px}}
    section,div{{background:white;padding:18px;border-radius:16px;overflow:auto}}
    table{{width:100%;border-collapse:collapse;white-space:nowrap}}
    td,th{{text-align:left;padding:9px;border-bottom:1px solid #dae7df}}
    .alarm{{background:#ffe5cb;color:#842d0b}}meter{{width:110px}}
    </style><strong>{title}</strong><h1>Голоса леса</h1>
    <section><b>Сеансов для проверки · {len(alerts)}</b>
    <p>{escape(message).replace(chr(10), '<br>')}</p>
    Прослушайте запись и проверьте микрофон. Спад слышимости не доказывает исчезновение птиц.</section>
    <h2>Доля интервалов с голосами птиц</h2>
    <p>Один интервал длится 10 секунд. Медиана рассчитана за предыдущие 7 дней.
    Прочерк означает нехватку данных.</p>
    <div><table><tr><th>Точка<th>Дата<th>Есть / всего<th>Активность<th>Медиана
    <th>Осадки, мм / ветер, м/с<th>Статус</tr>{''.join(lines)}</table></div></html>"""
    (out / "index.html").write_text(page, encoding="utf-8")
    return title, message


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true")
    source.add_argument("--manifest", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    data = demo() if args.demo else observations(args.manifest, load_model())
    folder = args.out or Path("demo_report" if args.demo else "report")
    title, message = report(list(analyze(data)), folder, args.demo)
    print(title, message, (folder / "index.html").resolve(), sep="\n")
