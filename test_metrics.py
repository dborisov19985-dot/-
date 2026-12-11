"""Тестирование метрик схожести: генерация искажённых копий изображения,
расчёт 6 метрик (те же, что в приложении) и построение графиков.

CLI:  python test_metrics.py путь/к/картинке.png
Django: run_test(pil_image, save_variants=False) -> {'table': [...], 'plots': {имя: png_bytes}}
"""

CLI:  python test_metrics.py путь/к/картинке.png
Django: run_test(pil_image, save_variants=False) -> {'table': [...], 'plots': {имя: png_bytes}}
"""

from __future__ import annotations

import argparse
import csv
import io
import os

import cv2
import numpy as np
from PIL import Image, ImageFilter
from skimage.metrics import (
    mean_squared_error,
    peak_signal_noise_ratio,
    structural_similarity,
)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ---------------------------------------------------------------------------
# Уровни искажений (29 вариантов)
# ---------------------------------------------------------------------------

DISTORTIONS = {
    "Шум": [5, 10, 15, 20, 25],
    "Гамма": [0.5, 0.7, 1.3, 1.6, 2.0],
    "Размытие": [1, 2, 3, 4, 5],
    "Резкость": [50, 100, 150, 200],
    "Масштаб": [0.5, 0.7, 1.2, 1.4, 2.0],
    "JPEG": [10, 30, 50, 70, 90],
}

METRIC_LABELS = [
    ("mse", "MSE"),
    ("psnr", "PSNR, дБ"),
    ("ssim", "SSIM"),
    ("hash_pct", "Хеш, %"),
    ("hist", "Гистограммы"),
    ("orb", "ORB, %"),
]


# ---------------------------------------------------------------------------
# Метрики — реализация повторяет comparison/services.py
# ---------------------------------------------------------------------------

def _to_rgb(img: Image.Image) -> Image.Image:
    return img.convert("RGB")


def _resize_to_match(img1: Image.Image, img2: Image.Image):
    if img1.size != img2.size:
        img2 = img2.resize(img1.size, Image.LANCZOS)
    return img1, img2


def _dhash_bits(img: Image.Image) -> np.ndarray:
    """dHash 8x9: 64 бита, сравнение соседних пикселей по строкам."""
    gray = img.convert("L").resize((9, 8), Image.LANCZOS)

    arr = np.asarray(gray, dtype=np.int16)
    return (arr[:, 1:] > arr[:, :-1]).flatten()


def _hist_corr(img1: Image.Image, img2: Image.Image) -> float:
    def hist(img):
        bgr = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
        h = cv2.calcHist([bgr], [0, 1, 2], None, [8, 8, 8],
                         [0, 256, 0, 256, 0, 256])
        cv2.normalize(h, h)
        return h
    score = float(cv2.compareHist(hist(img1), hist(img2), cv2.HISTCMP_CORREL))
    return score if np.isfinite(score) else 0.0


def _orb_pct(img1: Image.Image, img2: Image.Image) -> float:
    g1 = cv2.cvtColor(np.asarray(img1), cv2.COLOR_RGB2GRAY)
    g2 = cv2.cvtColor(np.asarray(img2), cv2.COLOR_RGB2GRAY)
    orb = cv2.ORB_create(nfeatures=500)
    kp1, des1 = orb.detectAndCompute(g1, None)
    kp2, des2 = orb.detectAndCompute(g2, None)
    if des1 is None or des2 is None or not len(kp1) or not len(kp2):
        return 0.0
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    matches = bf.match(des1, des2)
    max_possible = min(len(kp1), len(kp2))
    return round(len(matches) / max_possible * 100, 2) if max_possible else 0.0


def compute_metrics(img1: Image.Image, img2: Image.Image) -> dict:
    img1, img2 = _resize_to_match(_to_rgb(img1), _to_rgb(img2))

    arr1 = np.asarray(img1)
    arr2 = np.asarray(img2)

    mse = float(mean_squared_error(arr1.astype(np.float64),
                                   arr2.astype(np.float64)))
    psnr = (float(peak_signal_noise_ratio(arr1, arr2, data_range=255))
            if mse > 0 else 100.0)
    ssim = float(structural_similarity(arr1, arr2, channel_axis=2))

    dist = int(np.count_nonzero(_dhash_bits(img1) != _dhash_bits(img2)))
    hash_pct = (64 - dist) / 64 * 100

    hist = _hist_corr(img1, img2)
    orb = _orb_pct(img1, img2)

    votes = sum([
        dist <= 10,   # dHash: расстояние Хэмминга не больше 10 бит
        ssim >= 0.75,
        mse <= 500,
        psnr >= 25,
        hist >= 0.7,
        orb >= 10,
    ])

    return {
        "mse": round(mse, 2),
        "psnr": round(psnr, 2),
        "ssim": round(ssim, 4),
        "hash_pct": round(hash_pct, 2),
        "hash_dist": dist,
        "hist": round(hist, 4),
        "orb": orb,
        "similar_count": votes,
        "overall_similar": votes >= 3,
    }


# ---------------------------------------------------------------------------
# Генерация искажённых вариантов
# ---------------------------------------------------------------------------

def make_variant(base: Image.Image, kind: str, level) -> Image.Image:
    if kind == "Шум":
        arr = np.asarray(base).astype(np.float64)
        noise = np.random.normal(0, level, arr.shape)
        return Image.fromarray(np.clip(arr + noise, 0, 255).astype(np.uint8))

    if kind == "Гамма":
        lut = (np.arange(256, dtype=np.float64) / 255.0) ** level * 255.0
        arr = lut[np.clip(np.asarray(base), 0, 255)]
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

    if kind == "Размытие":
        return base.filter(ImageFilter.GaussianBlur(level))

    if kind == "Резкость":
        return base.filter(ImageFilter.UnsharpMask(radius=2, percent=level,
                                                   threshold=3))

    if kind == "Масштаб":
        w, h = base.size
        return base.resize((max(1, int(w * level)), max(1, int(h * level))),
                           Image.LANCZOS)

    if kind == "JPEG":
        buf = io.BytesIO()
        base.save(buf, format="JPEG", quality=level)
        buf.seek(0)
        return Image.open(buf).convert("RGB")

    raise ValueError(f"Неизвестный тип искажения: {kind}")


# ---------------------------------------------------------------------------
# Графики
# ---------------------------------------------------------------------------

def build_plot(rows: list[dict], kind: str) -> bytes:
    sub = [r for r in rows if r["искажение"] == kind]
    levels = [r["уровень"] for r in sub]

    fig, axes = plt.subplots(2, 3, figsize=(15, 9))
    fig.suptitle(f"Метрики схожести: {kind.lower()}", fontsize=16)

    for ax, (key, label) in zip(axes.flat, METRIC_LABELS):
        vals = [r[key] for r in sub]
        if key == "psnr":
            vals = [min(v, 100) for v in vals]
        ax.plot(levels, vals, marker="o")
        ax.set_title(label)
        ax.set_xlabel("Уровень искажения")
        ax.grid(True, alpha=0.4)

    fig.tight_layout(rect=(0, 0, 1, 0.96))
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110)
    plt.close(fig)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Основной прогон
# ---------------------------------------------------------------------------

def run_test(base_img: Image.Image, save_variants: bool = False,
             out_dir: str = ".") -> dict:
    """Прогоняет изображение через все искажения, возвращает таблицу и графики.

    save_variants=False — ничего не пишет на диск (режим веб-страницы).
    """
    base = _to_rgb(base_img)

    if save_variants:
        os.makedirs(os.path.join(out_dir, "testset"), exist_ok=True)

    rows: list[dict] = []
    for kind, levels in DISTORTIONS.items():
        for level in levels:
            variant = make_variant(base, kind, level)
            row = {"искажение": kind, "уровень": level}
            row.update(compute_metrics(base, variant))
            rows.append(row)
            if save_variants:
                variant.save(os.path.join(out_dir, "testset",
                                          f"{kind}_{level}.png"))

    plots = {kind: build_plot(rows, kind) for kind in DISTORTIONS}
    return {"table": rows, "plots": plots}


def _print_summary(rows: list[dict]) -> None:
    failed = [r for r in rows if not r["overall_similar"]]
    print(f"Всего вариантов: {len(rows)}")
    if failed:
        print("Варианты, где система НЕ считает изображения похожими (<3 метрик из 6):")
        for r in failed:
            print(f"  {r['искажение']} {r['уровень']}: голосов {r['similar_count']}/6")
    else:
        print("Все варианты признаны похожими с оригиналом.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Тест метрик схожести изображений")
    parser.add_argument("image", help="путь к базовому изображению")
    parser.add_argument("--out", default=".", help="каталог для результатов")
    args = parser.parse_args()

    img = Image.open(args.image)
    data = run_test(img, save_variants=True, out_dir=args.out)

    results_dir = os.path.join(args.out, "results")
    os.makedirs(results_dir, exist_ok=True)

    csv_path = os.path.join(results_dir, "metrics.csv")
    fields = ["искажение", "уровень", "mse", "psnr", "ssim", "hash_pct",
              "hash_dist", "hist", "orb", "similar_count", "overall_similar"]
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter=";")
        writer.writeheader()
        writer.writerows(data["table"])
    print(f"Таблица метрик: {csv_path}")

    for kind, png in data["plots"].items():
        with open(os.path.join(results_dir, f"plot_{kind}.png"), "wb") as f:
            f.write(png)
    print(f"Графики сохранены в {results_dir}/")

    _print_summary(data["table"])


if __name__ == "__main__":
    main()
