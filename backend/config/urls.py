from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def health(request):
    """Health check simples, sem tocar no banco. Usado por Docker/monitoramento."""
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health, name="health"),
    # Ativar a partir do roadmap passo 3, quando apps/studies/urls.py existir:
    # path("api/studies/", include("apps.studies.urls")),
]
