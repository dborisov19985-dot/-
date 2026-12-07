"""Unit tests for comparison services."""

from django.test import TestCase
from PIL import Image

from comparison.services import (
    ComparisonReport,
    compare_dhash,
    compare_histogram,
    compare_mse,
    compare_orb,
    compare_psnr,
    compare_ssim,
    run_all_comparisons,
)


def _make_solid_image(color, size=(100, 100)):
    """Create a solid-color PIL Image."""
    return Image.new('RGB', size, color)


def _make_gradient_image(size=(100, 100)):
    """Create an image with a horizontal gradient."""
    import numpy as np
    arr = np.zeros((size[1], size[0], 3), dtype=np.uint8)
    for x in range(size[0]):
        val = int(255 * x / size[0])
        arr[:, x, :] = val
    return Image.fromarray(arr)


class TestDHash(TestCase):
    def test_identical_images(self):
        img = _make_solid_image((128, 128, 128))
        result = compare_dhash(img, img)
        self.assertEqual(result.score, 0)
        self.assertTrue(result.is_similar)

    def test_different_images(self):
        img1 = _make_solid_image((0, 0, 0))
        img2 = _make_gradient_image()
        result = compare_dhash(img1, img2)
        self.assertIsInstance(result.score, int)

    def test_different_sizes(self):
        img1 = _make_solid_image((100, 100, 100), size=(200, 200))
        img2 = _make_solid_image((100, 100, 100), size=(50, 50))
        result = compare_dhash(img1, img2)
        self.assertEqual(result.score, 0)
        self.assertTrue(result.is_similar)


class TestSSIM(TestCase):
    def test_identical_images(self):
        img = _make_gradient_image()
        result = compare_ssim(img, img)
        self.assertAlmostEqual(result.score, 1.0, places=2)
        self.assertTrue(result.is_similar)

    def test_different_images(self):
        img1 = _make_solid_image((255, 0, 0))
        img2 = _make_solid_image((0, 0, 255))
        result = compare_ssim(img1, img2)
        self.assertLess(result.score, 0.75)

    def test_different_sizes(self):
        img1 = _make_gradient_image(size=(200, 200))
        img2 = _make_gradient_image(size=(100, 100))
        result = compare_ssim(img1, img2)
        self.assertIsNotNone(result.score)


class TestMSE(TestCase):
    def test_identical_images(self):
        img = _make_gradient_image()
        result = compare_mse(img, img)
        self.assertEqual(result.score, 0.0)
        self.assertTrue(result.is_similar)

    def test_different_images(self):
        img1 = _make_solid_image((0, 0, 0))
        img2 = _make_solid_image((255, 255, 255))
        result = compare_mse(img1, img2)
        self.assertGreater(result.score, 500)
        self.assertFalse(result.is_similar)


class TestPSNR(TestCase):
    def test_identical_images(self):
        img = _make_gradient_image()
        result = compare_psnr(img, img)
        self.assertIsNone(result.score)
        self.assertTrue(result.is_similar)

    def test_different_images(self):
        img1 = _make_solid_image((0, 0, 0))
        img2 = _make_solid_image((255, 255, 255))
        result = compare_psnr(img1, img2)
        self.assertIsNotNone(result.score)
        self.assertFalse(result.is_similar)


class TestHistogram(TestCase):
    def test_identical_images(self):
        img = _make_gradient_image()
        result = compare_histogram(img, img)
        self.assertAlmostEqual(result.score, 1.0, places=2)
        self.assertTrue(result.is_similar)

    def test_different_images(self):
        img1 = _make_solid_image((255, 0, 0))
        img2 = _make_solid_image((0, 255, 0))
        result = compare_histogram(img1, img2)
        self.assertLess(result.score, 0.7)


class TestORB(TestCase):
    def test_featureless_images(self):
        img = _make_solid_image((128, 128, 128))
        result = compare_orb(img, img)
        self.assertEqual(result.score, 0.0)
        self.assertFalse(result.is_similar)

    def test_identical_textured_images(self):
        img = _make_gradient_image(size=(200, 200))
        result = compare_orb(img, img)
        self.assertIsInstance(result.score, float)


class TestRunAllComparisons(TestCase):
    def test_returns_report(self):
        img = _make_gradient_image()
        report = run_all_comparisons(img, img)
        self.assertIsInstance(report, ComparisonReport)
        self.assertEqual(report.total_count, 6)
        self.assertEqual(len(report.methods), 6)

    def test_identical_images_are_similar(self):
        img = _make_gradient_image()
        report = run_all_comparisons(img, img)
        self.assertTrue(report.overall_similar)

    def test_very_different_images(self):
        img1 = _make_solid_image((255, 0, 0))
        img2 = _make_solid_image((0, 255, 0))
        report = run_all_comparisons(img1, img2)
        self.assertFalse(report.overall_similar)
