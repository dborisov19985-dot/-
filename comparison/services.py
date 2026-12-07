"""Core image comparison logic — 5 methods, 6 metrics."""

from dataclasses import dataclass, field

import cv2
import imagehash
import numpy as np
from PIL import Image
from skimage.metrics import mean_squared_error, peak_signal_noise_ratio, structural_similarity


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class MethodResult:
    name: str
    score: float | None
    unit: str
    is_similar: bool
    description: str


@dataclass
class ComparisonReport:
    methods: list[MethodResult] = field(default_factory=list)
    overall_similar: bool = False
    similar_count: int = 0
    total_count: int = 0


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _pil_to_cv2(img: Image.Image) -> np.ndarray:
    """Convert PIL Image to OpenCV BGR numpy array."""
    rgb = np.array(img.convert('RGB'))
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def _resize_to_match(img1: Image.Image, img2: Image.Image) -> tuple[Image.Image, Image.Image]:
    """Resize img2 to match img1 dimensions. Both converted to RGB."""
    img1 = img1.convert('RGB')
    img2 = img2.convert('RGB')
    if img1.size != img2.size:
        img2 = img2.resize(img1.size, Image.LANCZOS)
    return img1, img2


# ---------------------------------------------------------------------------
# Method 1: dHash (perceptual hashing)
# ---------------------------------------------------------------------------

def compare_dhash(img1: Image.Image, img2: Image.Image) -> MethodResult:
    """Perceptual hashing comparison using dHash. Returns Hamming distance."""
    hash1 = imagehash.dhash(img1)
    hash2 = imagehash.dhash(img2)
    distance = int(hash1 - hash2)
    return MethodResult(
        name='dHash (перцептивное хеширование)',
        score=distance,
        unit='бит',
        is_similar=distance <= 10,
        description='Расстояние Хэмминга между перцептивными хешами. 0 — идентичны.',
    )


# ---------------------------------------------------------------------------
# Method 2: SSIM
# ---------------------------------------------------------------------------

def compare_ssim(img1: Image.Image, img2: Image.Image) -> MethodResult:
    """Structural Similarity Index."""
    img1, img2 = _resize_to_match(img1, img2)
    arr1 = np.array(img1)
    arr2 = np.array(img2)
    score = structural_similarity(arr1, arr2, channel_axis=2)
    return MethodResult(
        name='SSIM (структурное сходство)',
        score=round(score, 4),
        unit='',
        is_similar=score >= 0.75,
        description='Индекс структурного сходства. 1.0 — идентичны.',
    )


# ---------------------------------------------------------------------------
# Method 3: MSE
# ---------------------------------------------------------------------------

def compare_mse(img1: Image.Image, img2: Image.Image) -> MethodResult:
    """Mean Squared Error between two images."""
    img1, img2 = _resize_to_match(img1, img2)
    arr1 = np.array(img1, dtype=np.float64)
    arr2 = np.array(img2, dtype=np.float64)
    score = float(mean_squared_error(arr1, arr2))
    return MethodResult(
        name='MSE (среднеквадратичная ошибка)',
        score=round(score, 2),
        unit='',
        is_similar=score <= 500,
        description='Среднеквадратичная ошибка. 0 — идентичны.',
    )


# ---------------------------------------------------------------------------
# Method 4: PSNR
# ---------------------------------------------------------------------------

def compare_psnr(img1: Image.Image, img2: Image.Image) -> MethodResult:
    """Peak Signal-to-Noise Ratio."""
    img1, img2 = _resize_to_match(img1, img2)
    arr1 = np.array(img1, dtype=np.float64)
    arr2 = np.array(img2, dtype=np.float64)

    mse_val = float(mean_squared_error(arr1, arr2))
    if mse_val == 0:
        return MethodResult(
            name='PSNR (пиковое отношение сигнал/шум)',
            score=None,
            unit='дБ',
            is_similar=True,
            description='Изображения идентичны (MSE = 0, PSNR = ∞).',
        )

    score = float(peak_signal_noise_ratio(arr1, arr2, data_range=255))
    return MethodResult(
        name='PSNR (пиковое отношение сигнал/шум)',
        score=round(score, 2),
        unit='дБ',
        is_similar=score >= 25,
        description='Пиковое отношение сигнал/шум. Выше — лучше.',
    )


# ---------------------------------------------------------------------------
# Method 5a: Histogram correlation
# ---------------------------------------------------------------------------

def compare_histogram(img1: Image.Image, img2: Image.Image) -> MethodResult:
    """Histogram correlation using OpenCV."""
    cv_img1 = _pil_to_cv2(img1)
    cv_img2 = _pil_to_cv2(img2)

    hist1 = cv2.calcHist([cv_img1], [0, 1, 2], None, [8, 8, 8], [0, 256, 0, 256, 0, 256])
    hist2 = cv2.calcHist([cv_img2], [0, 1, 2], None, [8, 8, 8], [0, 256, 0, 256, 0, 256])

    cv2.normalize(hist1, hist1)
    cv2.normalize(hist2, hist2)

    score = float(cv2.compareHist(hist1, hist2, cv2.HISTCMP_CORREL))
    return MethodResult(
        name='Корреляция гистограмм',
        score=round(score, 4),
        unit='',
        is_similar=score >= 0.7,
        description='Корреляция цветовых гистограмм. 1.0 — идентичны.',
    )


# ---------------------------------------------------------------------------
# Method 5b: ORB feature matching
# ---------------------------------------------------------------------------

def compare_orb(img1: Image.Image, img2: Image.Image) -> MethodResult:
    """ORB feature matching percentage."""
    cv_img1 = cv2.cvtColor(_pil_to_cv2(img1), cv2.COLOR_BGR2GRAY)
    cv_img2 = cv2.cvtColor(_pil_to_cv2(img2), cv2.COLOR_BGR2GRAY)

    orb = cv2.ORB_create(nfeatures=500)
    kp1, des1 = orb.detectAndCompute(cv_img1, None)
    kp2, des2 = orb.detectAndCompute(cv_img2, None)

    if des1 is None or des2 is None or len(kp1) == 0 or len(kp2) == 0:
        return MethodResult(
            name='ORB (сопоставление ключевых точек)',
            score=0.0,
            unit='%',
            is_similar=False,
            description='Не удалось найти ключевые точки.',
        )

    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    matches = bf.match(des1, des2)

    max_possible = min(len(kp1), len(kp2))
    percentage = (len(matches) / max_possible) * 100 if max_possible > 0 else 0
    percentage = round(percentage, 2)

    return MethodResult(
        name='ORB (сопоставление ключевых точек)',
        score=percentage,
        unit='%',
        is_similar=percentage >= 10,
        description='Процент совпавших ключевых точек ORB.',
    )


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

ALL_METHODS = [
    compare_dhash,
    compare_ssim,
    compare_mse,
    compare_psnr,
    compare_histogram,
    compare_orb,
]


def run_all_comparisons(img1: Image.Image, img2: Image.Image) -> ComparisonReport:
    """Run all 6 comparison metrics and produce a report."""
    results = [method(img1, img2) for method in ALL_METHODS]
    similar_count = sum(1 for r in results if r.is_similar)
    return ComparisonReport(
        methods=results,
        overall_similar=similar_count >= 3,
        similar_count=similar_count,
        total_count=len(results),
    )
