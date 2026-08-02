from django.urls import path

from .views import (
    DryRunView,
    ImportBatchListView,
    ImportBatchRevertView,
    ImportCommitView,
    ImportPreviewView,
    MappingTemplateView,
)

app_name = "collection"

urlpatterns = [
    path("import/preview/", ImportPreviewView.as_view(), name="import-preview"),
    path("import/mapping-template/", MappingTemplateView.as_view(), name="import-mapping-template"),
    path("import/dry-run/", DryRunView.as_view(), name="import-dry-run"),
    path("import/commit/", ImportCommitView.as_view(), name="import-commit"),
    path("import/batches/", ImportBatchListView.as_view(), name="import-batch-list"),
    path(
        "import/batches/<uuid:batch_id>/revert/",
        ImportBatchRevertView.as_view(),
        name="import-batch-revert",
    ),
]
