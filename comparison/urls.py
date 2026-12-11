from django.urls import path

from . import views

app_name = 'comparison'

urlpatterns = [
        path('metrics-test/', views.metrics_test, name='metrics_test'),

    path('', views.index, name='index'),
    path('history/', views.history, name='history'),
]
