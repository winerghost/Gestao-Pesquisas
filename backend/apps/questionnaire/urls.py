from django.urls import path

from . import views

app_name = "questionnaire"

urlpatterns = [
    path("question-groups/", views.QuestionGroupListCreateView.as_view(), name="group-list"),
    path("question-groups/<uuid:pk>/", views.QuestionGroupDetailView.as_view(), name="group-detail"),
    path("questions/", views.QuestionListCreateView.as_view(), name="question-list"),
    path("questions/<uuid:pk>/", views.QuestionDetailView.as_view(), name="question-detail"),
    path("questions/<uuid:pk>/hide/", views.HideQuestionView.as_view(), name="question-hide"),
    path("questions/<uuid:pk>/show/", views.ShowQuestionView.as_view(), name="question-show"),
    path(
        "questions/<uuid:pk>/apply-scale/",
        views.ApplyScaleView.as_view(),
        name="question-apply-scale",
    ),
    path(
        "questions/<uuid:question_id>/options/",
        views.OptionListCreateView.as_view(),
        name="option-list",
    ),
    path(
        "questions/<uuid:question_id>/options/<uuid:pk>/",
        views.OptionDetailView.as_view(),
        name="option-detail",
    ),
    path("special-codes/", views.SpecialCodeListCreateView.as_view(), name="special-code-list"),
    path(
        "special-codes/seed-defaults/",
        views.SeedSpecialCodesView.as_view(),
        name="special-code-seed",
    ),
    path("code-lists/", views.CodeListListCreateView.as_view(), name="code-list-list"),
    path("publish/", views.PublishQuestionnaireView.as_view(), name="publish"),
]
