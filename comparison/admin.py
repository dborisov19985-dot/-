from django.contrib import admin

from .models import ComparisonResult


@admin.register(ComparisonResult)
class ComparisonResultAdmin(admin.ModelAdmin):
    list_display = ['__str__', 'is_similar', 'dhash_score', 'ssim_score', 'mse_score', 'created_at']
    list_filter = ['is_similar', 'created_at']
    readonly_fields = ['created_at']
