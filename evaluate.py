"""Проверка детектора на коротких размеченных звуках ESC-50."""
import argparse
import csv
import json
from io import BytesIO, StringIO
from pathlib import Path
from urllib.request import urlopen

from monitor import RATE, SECONDS, THRESHOLD, load_model

ROOT = "https://raw.githubusercontent.com/karolpiczak/ESC-50/master/"
CATEGORIES = ("chirping_birds", "rain", "wind", "dog")


def download(name):
    with urlopen(ROOT + name, timeout=60) as response:
        return response.read()


def prepare(content):
    """В ESC-50 файлы моно по 5 с. Дополняем тишиной до штатного блока."""
    import numpy as np
    from scipy.io import wavfile
    from scipy.signal import resample_poly

    rate, signal = wavfile.read(BytesIO(content))
    if signal.ndim != 1 or signal.dtype != np.int16 or len(signal) != rate * 5:
        raise ValueError("Ожидался пятисекундный монофайл PCM16")
    samples = resample_poly(signal.astype(np.float32), RATE, rate)
    pcm = np.clip(np.rint(samples), -32768, 32767).astype("<i2")
    return pcm.tobytes().ljust(RATE * SECONDS * 2, b"\0")


def metrics(rows):
    tp = sum(r["expected"] and r["detected"] for r in rows)
    fp = sum(not r["expected"] and r["detected"] for r in rows)
    fn = sum(r["expected"] and not r["detected"] for r in rows)
    return dict(tp=tp, fp=fp, fn=fn, tn=len(rows)-tp-fp-fn,
                precision=tp/(tp+fp) if tp+fp else None,
                recall=tp/(tp+fn) if tp+fn else None)


def evaluate(fold):
    metadata = download("meta/esc50.csv").decode("utf-8-sig")
    selected = [r for r in csv.DictReader(StringIO(metadata))
                if int(r["fold"]) == fold and r["category"] in CATEGORIES]
    if any(sum(r["category"] == c for r in selected) != 8 for c in CATEGORIES):
        raise ValueError("Проверьте состав ESC-50")
    detect = load_model()
    rows = []
    for item in selected:
        name = item["filename"]
        detected = detect(prepare(download("audio/" + name)))
        rows.append(dict(filename=name, category=item["category"],
                         expected=item["category"] == "chirping_birds", detected=detected))
        print(name, detected, flush=True)
    out = Path("evaluation")
    out.mkdir(exist_ok=True)
    with (out / f"fold{fold}.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = json.dumps(dict(fold=fold, threshold=THRESHOLD, **metrics(rows)), indent=2)
    print(summary)
    (out / f"fold{fold}.json").write_text(summary, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fold", type=int, choices=range(1, 6), default=1)
    evaluate(parser.parse_args().fold)
