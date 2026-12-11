# -*- coding: utf-8 -*-
"""
test_metrics.py — тестовый прогон метрик схожести изображений для ВКР.

Генерирует набор искажённых вариантов базового изображения
(шум, гамма-коррекция, размытие, резкость, масштаб, JPEG-сжатие),
считает все метрики из comparison/services.py (dHash, SSIM, MSE, PSNR,
гистограммы, ORB), сохраняет таблицу results/metrics.csv
и графики results/plot_<тип>.png.

Запуск:
    uv run python test_metrics.py "путь/к/картинке.png"

Зависимости: pillow, numpy, opencv-python, scikit-image, matplotlib.
(dHash реализован напрямую, библиотека imagehash не требуется.)
"""

import csv
import io
import os
import sys

import cv2
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image, ImageEnhance, ImageFilter
from skimage.metrics import (mean_squared_error, peak_signal_noise_ratio,
                             structural_similarity)

# ---------------------------------------------------------------------------
# Настройки: уровни искажений (можно расширять)
# ---------------------------------------------------------------------------

LEVELS = {
    'шум':      [5, 10, 15, 20, 25],        # std гауссова шума
    'гамма':    [0.5, 0.7, 1.3, 1.6, 2.0],  # коэффициент гаммы
    'размытие': [0.5, 1, 2, 3, 5],          # радиус GaussianBlur
    'резкость': [50, 100, 150, 200],        # коэффициент ImageEnhance.Sharpness
    'масштаб':  [0.5, 0.75, 1.25, 1.5, 2.0],# множитель размера
    'jpeg':     [10, 30, 50, 70, 90],       # качество JPEG
}

TESTSET_DIR = 'testset'
RESULTS_DIR = 'results'

# ---------------------------------------------------------------------------
# Вспомогательные функции (из comparison/services.py)
# ---------------------------------------------------------------------------

def _pil_to_cv2(img):
    return cv2.cvtColor(np.array(img.convert('RGB')), cv2.COLOR_RGB2BGR)


def _resize_to_match(img1, img2):
    img1, img2 = img1.convert('RGB'), img2.convert('RGB')
    if img1.size != img2.size:
        img2 = img2.resize(img1.size, Image.LANCZOS)
    return img1, img2


# ---------------------------------------------------------------------------
# Метрики (перенесены из comparison/services.py)
# ---------------------------------------------------------------------------

def dhash_bits(img, hash_size=8):
    """Биты dHash: сравнение соседних пикселей по горизонтали
    (та же схема, что в библиотеке imagehash)."""
    g = img.convert('L').resize((hash_size + 1, hash_size), Image.LANCZOS)
    arr = np.array(g, dtype=np.int16)
    return (arr[:, 1:] > arr[:, :-1]).flatten()


def metric_hash(img1, img2):
    """Перцептивное хеширование (dHash).
    Возвращает (схожесть в %, расстояние Хэмминга в битах)."""
    b1, b2 = dhash_bits(img1), dhash_bits(img2)
    distance = int(np.count_nonzero(b1 != b2))
    percent = (64 - distance) / 64 * 100
    return round(percent, 2), distance


def metric_ssim(img1, img2):
    img1, img2 = _resize_to_match(img1, img2)
    return round(float(structural_similarity(
        np.array(img1), np.array(img2), channel_axis=2)), 4)


def metric_mse(img1, img2):
    img1, img2 = _resize_to_match(img1, img2)
    return round(float(mean_squared_error(
        np.array(img1, dtype=np.float64),
        np.array(img2, dtype=np.float64))), 2)


def metric_psnr(img1, img2):
    img1, img2 = _resize_to_match(img1, img2)
    mse_val = float(mean_squared_error(
        np.array(img1, dtype=np.float64),
        np.array(img2, dtype=np.float64)))
    if mse_val == 0:
        return None
    return round(float(peak_signal_noise_ratio(
        np.array(img1), np.array(img2), data_range=255)), 2)


def metric_histogram(img1, img2):
    h1 = cv2.calcHist([_pil_to_cv2(img1)], [0, 1, 2], None,
                      [8, 8, 8], [0, 256, 0, 256, 0, 256])
    h2 = cv2.calcHist([_pil_to_cv2(img2)], [0, 1, 2], None,
                      [8, 8, 8], [0, 256, 0, 256, 0, 256])
    cv2.normalize(h1, h1)
    cv2.normalize(h2, h2)
    return round(float(cv2.compareHist(h1, h2, cv2.HISTCMP_CORREL)), 4)


def metric_orb(img1, img2):
    """Процент совпавших ключевых точек ORB
    (та же логика, что в compare_orb из services.py)."""
    g1 = cv2.cvtColor(_pil_to_cv2(img1), cv2.COLOR_BGR2GRAY)
    g2 = cv2.cvtColor(_pil_to_cv2(img2), cv2.COLOR_BGR2GRAY)

    orb = cv2.ORB_create(nfeatures=500)
    kp1, des1 = orb.detectAndCompute(g1, None)
    kp2, des2 = orb.detectAndCompute(g2, None)

    if des1 is None or des2 is None or len(kp1) == 0 or len(kp2) == 0:
        return 0.0

    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    matches = bf.match(des1, des2)
    max_possible = min(len(kp1), len(kp2))
    return round(len(matches) / max_possible * 100, 2) if max_possible else 0.0


# Пороги "похожести" — как в приложении
THRESHOLDS = {
    'hash_percent': lambda p, d: d <= 10,   # расстояние Хэмминга <= 10 бит
    'ssim': lambda s, d=None: s >= 0.75,
    'mse':  lambda m, d=None: m <= 500,
    'psnr': lambda p, d=None: p >= 25,
    'hist': lambda h, d=None: h >= 0.7,
    'orb':  lambda o, d=None: o >= 10,
}


def compute_all(base, variant):
    """Все 6 метрик между базой и вариантом."""
    b, v = _resize_to_match(base, variant)
    hash_pct, hash_bits = metric_hash(b, v)
    ssim = metric_ssim(b, v)
    mse = metric_mse(b, v)
    psnr = metric_psnr(b, v)
    hist = metric_histogram(b, v)
    orb = metric_orb(b, v)

    flags = [
        THRESHOLDS['hash_percent'](hash_pct, hash_bits),
        THRESHOLDS['ssim'](ssim),
        THRESHOLDS['mse'](mse),
        THRESHOLDS['psnr'](psnr) if psnr is not None else True,
        THRESHOLDS['hist'](hist),
        THRESHOLDS['orb'](orb),
    ]
    return {
        'hash_percent': hash_pct, 'hash_bits': hash_bits,
        'ssim': ssim, 'mse': mse, 'psnr': psnr,
        'hist': hist, 'orb': orb,
        'similar_count': sum(flags),
        'total': len(flags),
        'overall_similar': sum(flags) >= 3,
    }


# ---------------------------------------------------------------------------
# Генерация искажений
# ---------------------------------------------------------------------------

def distort_noise(img, std):
    arr = np.array(img.convert('RGB'), dtype=np.float64)
    noise = np.random.normal(0, std, arr.shape)
    arr = np.clip(arr + noise, 0, 255).astype(np.uint8)
    return Image.fromarray(arr)


def distort_gamma(img, gamma):
    lut = [min(255, int((i / 255.0) ** (1.0 / gamma) * 255)) for i in range(256)]
    return img.convert('RGB').point(lut * 3)


def distort_blur(img, radius):
    return img.convert('RGB').filter(ImageFilter.GaussianBlur(radius))


def distort_sharpness(img, factor):
    return ImageEnhance.Sharpness(img.convert('RGB')).enhance(factor)


def distort_scale(img, factor):
    w, h = img.size
    scaled = img.convert('RGB').resize(
        (max(1, int(w * factor)), max(1, int(h * factor))), Image.LANCZOS)
    return scaled.resize((w, h), Image.LANCZOS)  # возвращаем к исходному размеру


def distort_jpeg(img, quality):
    buf = io.BytesIO()
    img.convert('RGB').save(buf, format='JPEG', quality=quality)
    buf.seek(0)
    return Image.open(buf)


DISTORTIONS = {
    'шум':      distort_noise,
    'гамма':    distort_gamma,
    'размытие': distort_blur,
    'резкость': distort_sharpness,
    'масштаб':  distort_scale,
    'jpeg':     distort_jpeg,
}


def slug(level):
    return str(level).replace('.', '_')


# ---------------------------------------------------------------------------
# Графики
# ---------------------------------------------------------------------------

PLOTS = [
    ('mse', 'MSE', ''),
    ('psnr', 'PSNR', 'дБ'),
    ('ssim', 'SSIM', ''),
    ('hash_percent', 'Хеш, %', ''),
    ('hist', 'Гистограммы', ''),
    ('orb', 'ORB, %', ''),
]


def plot_for_type(dtype, rows):
    levels = [r['уровень'] for r in rows]
    fig, axes = plt.subplots(2, 3, figsize=(16, 9))
    fig.suptitle(f'Метрики схожести: {dtype}', fontsize=16)

    for ax, (key, title, unit) in zip(axes.flat, PLOTS):
        values = [r[key] if r[key] is not None else np.nan for r in rows]
        ax.plot(levels, values, marker='o', linewidth=2)
        ax.set_title(title)
        ax.set_xlabel('Уровень искажения')
        if unit:
            ax.set_ylabel(unit)
        ax.grid(True, alpha=0.4)

    fig.tight_layout(rect=[0, 0, 1, 0.96])
    path = os.path.join(RESULTS_DIR, f'plot_{dtype}.png')
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# Основной сценарий
# ---------------------------------------------------------------------------

def main():
    if len(sys.argv) < 2:
        print('Использование: uv run python test_metrics.py "путь/к/картинке"')
        sys.exit(1)

    src = sys.argv[1]
    if not os.path.isfile(src):
        print(f'Файл не найден: {src}')
        sys.exit(1)

    base = Image.open(src)
    base.load()
    print(f'Базовое изображение: {src} ({base.size[0]}x{base.size[1]})')

    os.makedirs(TESTSET_DIR, exist_ok=True)
    os.makedirs(RESULTS_DIR, exist_ok=True)

    rows = []
    for dtype, levels in LEVELS.items():
        for level in levels:
            variant = DISTORTIONS[dtype](base, level)
            fname = f'{dtype}_{slug(level)}.png'
            fpath = os.path.join(TESTSET_DIR, fname)
            variant.save(fpath)

            m = compute_all(base, variant)
            rows.append({
                'тип': dtype, 'уровень': level, 'файл': fname, **m,
            })
            print(f'  {dtype} {level}: SSIM={m["ssim"]}, PSNR={m["psnr"]}, '
                  f'хеш={m["hash_percent"]}%, гист={m["hist"]}, ORB={m["orb"]}%')

    print(f'Сохранено {len(rows)} вариантов в {TESTSET_DIR}/')

    # --- CSV (разделитель ";" и кодировка UTF-8 — Excel открывает без настроек)
    csv_path = os.path.join(RESULTS_DIR, 'metrics.csv')
    fields = ['тип', 'уровень', 'файл', 'mse', 'psnr', 'ssim',
              'hash_percent', 'hash_bits', 'hist', 'orb',
              'similar_count', 'total', 'overall_similar']
    with open(csv_path, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter=';')
        writer.writeheader()
        writer.writerows(rows)
    print(f'Таблица метрик: {csv_path}')

    # --- Графики
    for dtype in LEVELS:
        subset = [r for r in rows if r['тип'] == dtype]
        plot_for_type(dtype, subset)
    print(f'Графики сохранены в {RESULTS_DIR}/')

    # --- Сводка: где метод перестаёт считать изображения похожими
    print('\nСводка (когда метрика перестаёт "узнавать" изображение):')
    for dtype in LEVELS:
        subset = [r for r in rows if r['тип'] == dtype]
        failed = [r for r in subset if not r['overall_similar']]
        if failed:
            lvl = ', '.join(str(r['уровень']) for r in failed)
            print(f'  {dtype}: не похоже на уровнях {lvl}')
        else:
            print(f'  {dtype}: похоже на всех уровнях')


if __name__ == '__main__':
    main()
