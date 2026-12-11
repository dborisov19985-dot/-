from PIL import Image

from django.shortcuts import render

from .forms import ImageUploadForm
from .models import ComparisonResult
from .services import run_all_comparisons


def index(request):
    if request.method == 'POST':
        form = ImageUploadForm(request.POST, request.FILES)
        if form.is_valid():
            img1_file = form.cleaned_data['image1']
            img2_file = form.cleaned_data['image2']

            pil_img1 = Image.open(img1_file)
            pil_img2 = Image.open(img2_file)

            report = run_all_comparisons(pil_img1, pil_img2)

            # Reset file pointers for Django to save
            img1_file.seek(0)
            img2_file.seek(0)

            result = ComparisonResult.objects.create(
                image1=img1_file,
                image2=img2_file,
                dhash_score=report.methods[0].score,
                ssim_score=report.methods[1].score,
                mse_score=report.methods[2].score,
                psnr_score=report.methods[3].score,
                histogram_score=report.methods[4].score,
                orb_score=report.methods[5].score,
                is_similar=report.overall_similar,
            )

            return render(request, 'comparison/results.html', {
                'result': result,
                'report': report,
            })
    else:
        form = ImageUploadForm()

    return render(request, 'comparison/index.html', {'form': form})


def history(request):
    results = ComparisonResult.objects.all()[:20]
    return render(request, 'comparison/history.html', {'results': results})
# === Режим тестирования метрик ===
import base64

import test_metrics


def metrics_test(request):
    if request.method == "POST" and request.FILES.get("image"):
        try:
            img = Image.open(request.FILES["image"])
            img.load()
        except Exception:
            return render(request, "comparison/test_metrics.html",
                          {"error": "Не удалось открыть изображение. Пришлите файл в формате JPG или PNG."})
        data = test_metrics.run_test(img, save_variants=False)
        plots = {name: "data:image/png;base64," + base64.b64encode(png).decode("ascii")
                 for name, png in data["plots"].items()}
        return render(request, "comparison/test_metrics.html",
                      {"rows": data["table"], "plots": plots})
    return render(request, "comparison/test_metrics.html")
