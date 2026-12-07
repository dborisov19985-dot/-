from django.db import models


class ComparisonResult(models.Model):
    image1 = models.ImageField('Изображение 1', upload_to='uploads/')
    image2 = models.ImageField('Изображение 2', upload_to='uploads/')

    dhash_score = models.IntegerField('dHash расстояние', default=0)
    ssim_score = models.FloatField('SSIM', default=0)
    mse_score = models.FloatField('MSE', default=0)
    psnr_score = models.FloatField('PSNR', null=True, blank=True)
    histogram_score = models.FloatField('Корреляция гистограмм', default=0)
    orb_score = models.FloatField('ORB совпадения, %', default=0)

    is_similar = models.BooleanField('Схожи', default=False)
    created_at = models.DateTimeField('Дата сравнения', auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Результат сравнения'
        verbose_name_plural = 'Результаты сравнений'

    def __str__(self):
        verdict = 'Схожи' if self.is_similar else 'Различаются'
        return f'Сравнение #{self.pk} — {verdict}'
