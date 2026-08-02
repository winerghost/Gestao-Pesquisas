from django.urls import path

from .views import QuestionChartView

app_name = "analytics"

urlpatterns = [
    path("questions/<uuid:question_id>/chart/", QuestionChartView.as_view(), name="question-chart"),
]
