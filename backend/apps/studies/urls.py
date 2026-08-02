from django.urls import path

from .views import StudyDetailView, StudyListView, StudySummaryView

app_name = "studies"

urlpatterns = [
    path("", StudyListView.as_view(), name="list"),
    path("<uuid:pk>/", StudyDetailView.as_view(), name="detail"),
    path("<uuid:pk>/summary/", StudySummaryView.as_view(), name="summary"),
]
