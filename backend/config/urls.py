from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path

from apps.questionnaire.views import ScaleListCreateView


def health(request):
    """Health check simples, sem tocar no banco. Usado por Docker/monitoramento."""
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health, name="health"),
    path("api/accounts/", include("apps.accounts.urls")),
    path("api/studies/", include("apps.studies.urls")),
    path("api/scales/", ScaleListCreateView.as_view(), name="scales"),
    path(
        "api/studies/<uuid:study_id>/questionnaire/",
        include("apps.questionnaire.urls"),
    ),
    path(
        "api/studies/<uuid:study_id>/collection/",
        include("apps.collection.urls"),
    ),
    path(
        "api/studies/<uuid:study_id>/",
        include("apps.analytics.urls"),
    ),
]
