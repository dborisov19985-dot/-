
# -*- coding: utf-8 -*-
"""
test_metrics.py — генератор тестовых наборов и построитель графиков метрик схожести.

Запуск:
    python test_metrics.py "путь/к/базовой_картинке.jpg"

Что делает:
    1. Создаёт папку testset/ с искажёнными вариантами базового изображения
       (шум, гамма-коррекция, размытие, резкость, масштаб, JPEG-сжатие)
       с фиксированными уровнями в именах файлов.
    2. Сравнивает каждый вариант с базовым изображением по метрикам
       MSE, PSNR, SSIM и перцептуальному хешу.
    3. Сохраняет таблицу results/metrics.csv и графики results/plot_*.png.

Зависимости: numpy, pillow, scipy, matplotlib
    uv add numpy pillow scipy matplotlib
"""

import csv
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter
from scipy.fftpack import dct
from scipy.ndimage import gaussian_filter
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ----------------------- НАСТРОЙКА УРОВНЕЙ ИСКАЖЕНИЙ -----------------------
# Меняйте списки — скрипт сам подхватит новые уровни, файлы и точки графиков.

NOISE_LEVELS   = [5.0, 10.0, 15.0, 20.0, 25.0]   # сигма гауссова шума
GAMMA_VALUES   = [0.5, 0.8, 1.0, 1.5, 2.0]       # коэффициент гаммы
BLUR_SIGMAS    = [1.0, 2.0, 3.0, 5.0]            # радиус размытия
SHARP_AMOUNTS  = [50, 100, 150, 200]             # процент повышения резкости
SCALE_FACTORS  = [0.5, 0.8, 1.2, 1.5, 2.0]       # масштаб (с возвратом к исходному размеру)
JPEG_QUALITIES = [10, 30, 50, 70, 90]            # качество JPEG

MAX_SIZE = 512  # базовая сторона изображения для ускорения расчётов

# ---------------------------------------------------------------------------


# ============================ МЕТРИКИ ============================

def mse(img1: np.ndarray, img2: np.ndarray) -> float:
    return float(np.mean((img1.astype(np.float64) - img2.astype(np.float64)) ** 2))


def psnr(img1: np.ndarray, img2: np.ndarray) -> float:
    m = mse(img1, img2)
    if m == 0:
        return float("inf")
    return 10.0 * math.log10(255.0 ** 2 / m)


def _to_gray(img: np.ndarray) -> np.ndarray:
    return np.dot(img[..., :3], [0.299, 0.587, 0.114])


def ssim(img1: np.ndarray, img2: np.ndarray) -> float:
    """SSIM по яркостному каналу (гауссово окно 11x11, сигма 1.5)."""
    a = _to_gray(img1).astype(np.float64)
    b = _to_gray(img2).astype(np.float64)
    C1, C2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu_a = gaussian_filter(a, 1.5)
    mu_b = gaussian_filter(b, 1.5)
    mu_a2, mu_b2, mu_ab = mu_a ** 2, mu_b ** 2, mu_a * mu_b
    s_a = gaussian_filter(a * a, 1.5) - mu_a2
    s_b = gaussian_filter(b * b, 1.5) - mu_b2
    s_ab = gaussian_filter(a * b, 1.5) - mu_ab
    num = (2 * mu_ab + C1) * (2 * s_ab + C2)
    den = (mu_a2 + mu_b2 + C1) * (s_a + s_b + C2)
    return float(np.mean(num / den))


def phash(img: Image.Image) -> np.ndarray:
    """64-битный перцептуальный хеш (DCT 32x32 -> топ-8x8 низких частот)."""
    small = img.convert("L").resize((32, 32), Image.LANCZOS)
    arr = np.asarray(small, dtype=np.float64)
    d = dct(dct(arr, axis=0, norm="ortho"), axis=1, norm="ortho")
    low = d[:8, :8].flatten()
    med = np.median(low[1:])
    return low > med


def phash_similarity(img1: Image.Image, img2: Image.Image) -> float:
    h1, h2 = phash(img1), phash(img2)
    dist = int(np.count_nonzero(h1 != h2))
    return 100.0 * (64 - dist) / 64


def metrics(img1: Image.Image, img2: Image.Image) -> dict:
    a1 = np.asarray(img1.convert("RGB"), dtype=np.float64)
    a2 = np.asarray(img2.convert("RGB"), dtype=np.float64)
    result = {
        "MSE":  round(mse(a1, a2), 4),
        "PSNR": round(psnr(a1, a2), 4),
        "SSIM": round(ssim(a1, a2), 4),
        "Хеш, %": round(phash_similarity(img1, img2), 2),
        # ... ваши метрики (скопируйте функции из comparison/views.py
        # в начало файла и добавьте строки вида):
        # "KSIM":  round(ksim(img1, img2), 4),
        # "CSSIM": round(cssim(img1, img2), 4),
    }
    return result


# ======================== ГЕНЕРАЦИЯ ИСКАЖЕНИЙ ========================

def prepare_base(path: Path) -> Image.Image:
    img = Image.open(path).convert("RGB")
    w, h = img.size
    if max(w, h) > MAX_SIZE:
        k = MAX_SIZE / max(w, h)
        img = img.resize((round(w * k), round(h * k)), Image.LANCZOS)
    return img


def apply_noise(img: Image.Image, sigma: float) -> Image.Image:
    arr = np.asarray(img).astype(np.float64)
    rng = np.random.default_rng(42)
    noisy = arr + rng.normal(0.0, sigma, arr.shape)
    return Image.fromarray(np.clip(noisy, 0, 255).astype(np.uint8))


def apply_gamma(img: Image.Image, gamma: float) -> Image.Image:
    lut = [min(255, int((i / 255.0) ** (1.0 / gamma) * 255 + 0.5)) for i in range(256)]
    return img.point(lut * 3)


def apply_blur(img: Image.Image, radius: float) -> Image.Image:
    return img.filter(ImageFilter.GaussianBlur(radius))


def apply_sharpen(img: Image.Image, percent: int) -> Image.Image:
    return ImageEnhance.Sharpness(img).enhance(1.0 + percent / 100.0)


def apply_scale(img: Image.Image, factor: float) -> Image.Image:
    w, h = img.size
    small = img.resize((max(1, round(w * factor)), max(1, round(h * factor))), Image.LANCZOS)
    return small.resize((w, h), Image.LANCZOS)  # возврат к исходному размеру для попиксельных метрик


def apply_jpeg(img: Image.Image, quality: int, out_dir: Path, name: str) -> Image.Image:
    p = out_dir / f"{name}.jpg"
    img.save(p, "JPEG", quality=quality)
    return Image.open(p).convert("RGB")


GENERATORS = [
    ("шум",      NOISE_LEVELS,   lambda im, v: apply_noise(im, v),              lambda v: f"noise_{v:g}".replace(".", "_"), False),
    ("гамма",    GAMMA_VALUES,   lambda im, v: apply_gamma(im, v),              lambda v: f"gamma_{v:g}".replace(".", "_"), False),
    ("размытие", BLUR_SIGMAS,    lambda im, v: apply_blur(im, v),               lambda v: f"blur_{v:g}".replace(".", "_"), False),
    ("резкость", SHARP_AMOUNTS,  lambda im, v: apply_sharpen(im, v),            lambda v: f"sharp_{v}", False),
    ("масштаб",  SCALE_FACTORS,  lambda im, v: apply_scale(im, v),              lambda v: f"scale_{v:g}".replace(".", "_"), False),
    ("jpeg",     JPEG_QUALITIES, None,                                          lambda v: f"jpeg_{v}", True),
]


# ============================ ГРАФИКИ ============================

def plot_group(title: str, rows: list, out_path: Path) -> None:
    keys = ["MSE", "PSNR", "SSIM", "Хеш, %"]
    fig, axes = plt.subplots(2, 2, figsize=(9, 6.5))
    fig.suptitle(f"Метрики схожести: {title}")
    for ax, key in zip(axes.flat, keys):
        xs = [r["уровень"] for r in rows]
        ys = [r[key] for r in rows]
        ax.plot(xs, ys, marker="o")
        ax.set_title(key)
        ax.set_xlabel("Уровень искажения")
        ax.grid(True, alpha=0.4)
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


# ============================== MAIN ==============================

def main() -> None:
    if len(sys.argv) < 2:
        print("Использование: python test_metrics.py <путь к базовому изображению>")
        sys.exit(1)

    src = Path(sys.argv[1])
    if not src.is_file():
        print(f"Файл не найден: {src}")
        sys.exit(1)

    base_dir = Path(__file__).resolve().parent
    test_dir = base_dir / "testset"
    res_dir = base_dir / "results"
    test_dir.mkdir(exist_ok=True)
    res_dir.mkdir(exist_ok=True)

    base = prepare_base(src)
    base.save(test_dir / "base.png")

    rows = []
    total = 0
    for title, levels, gen, name_of, is_jpeg in GENERATORS:
        group_rows = []
        for v in levels:
            name = name_of(v)
            if is_jpeg:
                variant = apply_jpeg(base, int(v), test_dir, name)
            else:
                variant = gen(base, v)
                variant.save(test_dir / f"{name}.png")
            m = metrics(base, variant)
            row = {"тип": title, "уровень": v, "файл": name}
            row.update(m)
            rows.append(row)
            group_rows.append(row)
            total += 1
        plot_group(title, group_rows, res_dir / f"plot_{title}.png")

    keys = ["тип", "уровень", "файл"] + list(rows[0].keys())[3:]
    with open(res_dir / "metrics.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=keys, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)

    print(f"Сохранено {total} вариантов в {test_dir}")
    print(f"Таблица метрик: {res_dir / 'metrics.csv'}")
    print(f"Графики: {res_dir}")


if __name__ == "__main__":
    main()
