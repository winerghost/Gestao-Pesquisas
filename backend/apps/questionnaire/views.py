from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import generics
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Membership
from apps.accounts.permissions import has_module_access
from apps.studies.models import Study

from . import services
from .models import CodeList, Option, Question, QuestionGroup, Scale, SpecialCode
from .serializers import (
    CodeListSerializer,
    OptionSerializer,
    QuestionGroupSerializer,
    QuestionSerializer,
    ScaleSerializer,
    SpecialCodeSerializer,
)


def _raise_as_drf(exc):
    if hasattr(exc, "message_dict"):
        raise DRFValidationError(exc.message_dict)
    raise DRFValidationError(getattr(exc, "messages", [str(exc)]))


class QuestionnaireStudyMixin:
    """Resolve e autoriza o Study a partir de study_id na URL, sob o módulo questionnaire."""

    def get_study(self, minimum=None):
        minimum = minimum or ("read" if self.request.method in SAFE_METHODS else "write")
        org_ids = Membership.objects.filter(user=self.request.user).values_list(
            "organization_id", flat=True
        )
        study = get_object_or_404(Study, pk=self.kwargs["study_id"], organization_id__in=org_ids)
        if not has_module_access(self.request.user, study.organization, "questionnaire", minimum):
            raise PermissionDenied("Sem acesso ao módulo de questionário nesta organização.")
        return study

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["study"] = self.get_study()
        return context


class QuestionGroupListCreateView(QuestionnaireStudyMixin, generics.ListCreateAPIView):
    serializer_class = QuestionGroupSerializer

    def get_queryset(self):
        return QuestionGroup.objects.filter(study=self.get_study()).order_by("order")

    def perform_create(self, serializer):
        study = self.get_study(minimum="write")
        serializer.save(study=study)


class QuestionGroupDetailView(QuestionnaireStudyMixin, generics.RetrieveUpdateAPIView):
    serializer_class = QuestionGroupSerializer

    def get_queryset(self):
        return QuestionGroup.objects.filter(study=self.get_study())

    def perform_update(self, serializer):
        self.get_study(minimum="write")
        widths = serializer.validated_data.pop("column_widths", None)
        if widths is not None:
            try:
                services.set_column_widths(serializer.instance, widths)
            except DjangoValidationError as exc:
                _raise_as_drf(exc)
        serializer.save()


class QuestionListCreateView(QuestionnaireStudyMixin, generics.ListCreateAPIView):
    serializer_class = QuestionSerializer

    def get_queryset(self):
        return (
            Question.objects.filter(study=self.get_study())
            .select_related("group", "scale", "code_list")
            .prefetch_related("options")
        )

    def perform_create(self, serializer):
        study = self.get_study(minimum="write")
        serializer.save(study=study)


class QuestionDetailView(QuestionnaireStudyMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = QuestionSerializer

    def get_queryset(self):
        return Question.objects.filter(study=self.get_study()).prefetch_related("options")

    def perform_update(self, serializer):
        self.get_study(minimum="write")
        try:
            services.update_question(serializer.instance, **serializer.validated_data)
        except DjangoValidationError as exc:
            _raise_as_drf(exc)

    def perform_destroy(self, instance):
        self.get_study(minimum="write")
        try:
            services.delete_question(instance)
        except DjangoValidationError as exc:
            _raise_as_drf(exc)


class HideQuestionView(QuestionnaireStudyMixin, APIView):
    def post(self, request, study_id, pk):
        study = self.get_study(minimum="write")
        question = get_object_or_404(Question, pk=pk, study=study)
        services.hide_question(question)
        return Response(QuestionSerializer(question, context={"study": study}).data)


class ShowQuestionView(QuestionnaireStudyMixin, APIView):
    def post(self, request, study_id, pk):
        study = self.get_study(minimum="write")
        question = get_object_or_404(Question, pk=pk, study=study)
        services.show_question(question)
        return Response(QuestionSerializer(question, context={"study": study}).data)


class ApplyScaleView(QuestionnaireStudyMixin, APIView):
    def post(self, request, study_id, pk):
        study = self.get_study(minimum="write")
        question = get_object_or_404(Question, pk=pk, study=study)
        scale = get_object_or_404(
            Scale, pk=request.data.get("scale_id"), organization=study.organization
        )
        try:
            services.apply_scale(question, scale)
        except DjangoValidationError as exc:
            _raise_as_drf(exc)
        return Response(QuestionSerializer(question, context={"study": study}).data)


class OptionListCreateView(QuestionnaireStudyMixin, generics.ListCreateAPIView):
    serializer_class = OptionSerializer

    def get_question(self):
        return get_object_or_404(Question, pk=self.kwargs["question_id"], study=self.get_study())

    def get_queryset(self):
        return Option.objects.filter(question=self.get_question()).order_by("order")

    def perform_create(self, serializer):
        self.get_study(minimum="write")
        serializer.save(question=self.get_question())


class OptionDetailView(QuestionnaireStudyMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = OptionSerializer

    def get_queryset(self):
        study = self.get_study()
        question = get_object_or_404(Question, pk=self.kwargs["question_id"], study=study)
        return Option.objects.filter(question=question)

    def perform_update(self, serializer):
        self.get_study(minimum="write")
        serializer.save()

    def perform_destroy(self, instance):
        study = self.get_study(minimum="write")
        if services.is_study_published(study):
            raise DRFValidationError(
                "Estudo já publicado: não é possível excluir a opção, apenas ocultar a pergunta."
            )
        instance.delete()


class SpecialCodeListCreateView(QuestionnaireStudyMixin, generics.ListCreateAPIView):
    serializer_class = SpecialCodeSerializer

    def get_queryset(self):
        return SpecialCode.objects.filter(study=self.get_study()).order_by("code_text")

    def perform_create(self, serializer):
        study = self.get_study(minimum="write")
        serializer.save(study=study)


class SeedSpecialCodesView(QuestionnaireStudyMixin, APIView):
    """POST — popula os códigos especiais padrão (NS/NQR etc.) para o Estudo."""

    def post(self, request, study_id):
        study = self.get_study(minimum="write")
        codes = services.seed_default_special_codes(study)
        return Response(SpecialCodeSerializer(codes, many=True).data, status=201)


class CodeListListCreateView(QuestionnaireStudyMixin, generics.ListCreateAPIView):
    serializer_class = CodeListSerializer

    def get_queryset(self):
        return CodeList.objects.filter(study=self.get_study())

    def perform_create(self, serializer):
        study = self.get_study(minimum="write")
        serializer.save(study=study)


class PublishQuestionnaireView(QuestionnaireStudyMixin, APIView):
    def post(self, request, study_id):
        study = self.get_study(minimum="write")
        try:
            version = services.publish_questionnaire(study)
        except DjangoValidationError as exc:
            _raise_as_drf(exc)
        return Response(
            {"version_number": version.version_number, "published_at": version.published_at},
            status=201,
        )


class ScaleListCreateView(generics.ListCreateAPIView):
    """GET/POST /api/scales/ — biblioteca de escalas, reutilizável entre estudos da organização."""

    serializer_class = ScaleSerializer

    def get_queryset(self):
        org_ids = Membership.objects.filter(user=self.request.user).values_list(
            "organization_id", flat=True
        )
        return Scale.objects.filter(organization_id__in=org_ids).prefetch_related("options")

    def perform_create(self, serializer):
        organization = serializer.validated_data["organization"]
        if not has_module_access(self.request.user, organization, "questionnaire", "write"):
            raise PermissionDenied(
                "Sem acesso de escrita ao módulo de questionário nesta organização."
            )
        serializer.save()
