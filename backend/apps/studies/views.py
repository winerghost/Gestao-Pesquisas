from rest_framework import generics
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Membership
from apps.accounts.permissions import has_module_access

from .models import Study
from .serializers import StudyListSerializer, StudySummarySerializer, StudyWriteSerializer
from .services import build_study_summary


def _organization_ids(user):
    return Membership.objects.filter(user=user).values_list("organization_id", flat=True)


def _resolve_single_organization(user):
    """
    Organização do Study nunca vem do payload (ver CLAUDE.md > decisão de
    arquitetura #1) — é sempre derivada do Membership do usuário
    autenticado. Sem um seletor de organização ativa no sistema hoje, só é
    possível inferir automaticamente quando o usuário pertence a exatamente
    uma organização.
    """
    memberships = Membership.objects.filter(user=user).select_related("organization")
    count = memberships.count()
    if count == 0:
        raise DRFValidationError("Usuário não pertence a nenhuma organização.")
    if count > 1:
        raise DRFValidationError(
            "Usuário pertence a mais de uma organização; não é possível inferir "
            "automaticamente qual delas deve ser dona deste Estudo."
        )
    return memberships.first().organization


class StudyListView(generics.ListCreateAPIView):
    """
    GET /api/studies/ — estudos das organizações do usuário autenticado.
    POST /api/studies/ — cria um Estudo na organização do Membership do
    usuário (nunca aceita organization_id no corpo — ver
    _resolve_single_organization).
    """

    def get_serializer_class(self):
        return StudyWriteSerializer if self.request.method == "POST" else StudyListSerializer

    def get_queryset(self):
        return (
            Study.objects.filter(organization_id__in=_organization_ids(self.request.user))
            .select_related("organization")
            .order_by("-created_at")
        )

    def perform_create(self, serializer):
        organization = _resolve_single_organization(self.request.user)
        if not has_module_access(self.request.user, organization, "questionnaire", "write"):
            raise PermissionDenied("Sem acesso de escrita ao módulo de questionário nesta organização.")
        serializer.save(organization=organization)


class StudyDetailView(generics.RetrieveUpdateAPIView):
    """PATCH/PUT /api/studies/{id}/ — edição da ficha técnica do Estudo."""

    serializer_class = StudyWriteSerializer

    def get_queryset(self):
        return Study.objects.filter(organization_id__in=_organization_ids(self.request.user))

    def perform_update(self, serializer):
        study = serializer.instance
        if not has_module_access(self.request.user, study.organization, "questionnaire", "write"):
            raise PermissionDenied("Sem acesso de escrita ao módulo de questionário nesta organização.")
        serializer.save()


class StudySummaryView(APIView):
    """GET /api/studies/{id}/summary/ (ver CLAUDE.md > "Contrato do endpoint de resumo")."""

    def get(self, request, pk):
        study = generics.get_object_or_404(
            Study, pk=pk, organization_id__in=_organization_ids(request.user)
        )
        data = build_study_summary(study, request.user)
        serializer = StudySummarySerializer(data)
        return Response(serializer.data)
