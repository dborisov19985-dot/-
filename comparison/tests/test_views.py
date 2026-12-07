"""Integration tests for comparison views."""

import io

from django.test import TestCase
from PIL import Image


def _create_test_image(color=(128, 128, 128), fmt='PNG'):
    """Create an in-memory image file for upload."""
    img = Image.new('RGB', (100, 100), color)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    buf.seek(0)
    buf.name = f'test.{fmt.lower()}'
    return buf


class TestIndexView(TestCase):
    def test_get_returns_form(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Сравнение изображений')

    def test_post_with_valid_images(self):
        img1 = _create_test_image((255, 0, 0))
        img2 = _create_test_image((255, 0, 0))
        response = self.client.post('/', {'image1': img1, 'image2': img2})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Результаты сравнения')

    def test_post_without_files(self):
        response = self.client.post('/', {})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Сравнение изображений')


class TestHistoryView(TestCase):
    def test_get_empty_history(self):
        response = self.client.get('/history/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Сравнений пока нет')

    def test_history_after_comparison(self):
        img1 = _create_test_image((255, 0, 0))
        img2 = _create_test_image((0, 0, 255))
        self.client.post('/', {'image1': img1, 'image2': img2})

        response = self.client.get('/history/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'История сравнений')
