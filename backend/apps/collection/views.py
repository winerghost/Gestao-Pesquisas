import json

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Membership
from apps.accounts.permissions import has_module_access
from apps.studies.models import Study

from .models import ImportBatch
from .serializers import (
    DryRunResultSerializer,
    ImportBatchSerializer,
    ImportPreviewSerializer,
    MappingTemplateSerializer,
)
from .services.dry_run import run_dry_run
from .services.importer import build_import_preview
from .services.mapping import get_mapping_template, save_mapping_template
from .services.persistence import persist_import_batch, revert_import_batch
from .tasks import refresh_aggregates_task


def _get_study_for_import(request, study_id, minimum="read"):
    org_ids = Membership.objects.filter(user=request.user).values_list("organization_id", flat=True)
    study = get_object_or_404(Study, pk=study_id, organization_id__in=org_ids)
    if not has_module_access(request.user, study.organization, "collection_import", minimum):
        raise PermissionDenied("Sem acesso de importação ao módulo de coleta nesta organização.")
    return study


def _raise_as_drf(exc):
    raise DRFValidationError(getattr(exc, "messages", [str(exc)]))


class ImportPreviewView(APIView):
    """
    POST /api/studies/{id}/collection/import/preview/ — upload, parse e
    preview de colunas (ver CLAUDE.md > Módulo 2, passos 1 a 4 do
    pipeline). Stateless: nada é persistido; mapeamento (passo 6) e
    persistência do ImportBatch (passo 7) reenviam o arquivo.
    """

    parser_classes = [MultiPartParser]

    def post(self, request, study_id):
        _get_study_for_import(request, study_id, minimum="write")

        uploaded_file = request.FILES.get("file")
        if uploaded_file is None:
            raise DRFValidationError({"file": "arquivo obrigatório."})

        try:
            preview = build_import_preview(uploaded_file)
        except DjangoValidationError as exc:
            _raise_as_drf(exc)

        return Response(ImportPreviewSerializer(preview).data)


class MappingTemplateView(APIView):
    """
    GET/PUT /api/studies/{id}/collection/import/mapping-template/ —
    mapeamento coluna -> short_name reutilizável entre importações (ver
    CLAUDE.md > Módulo 2 > "Requisitos do pipeline").
    """

    def get(self, request, study_id):
        study = _get_study_for_import(request, study_id, minimum="read")
        return Response({"mapping": get_mapping_template(study)})

    def put(self, request, study_id):
        study = _get_study_for_import(request, study_id, minimum="write")
        serializer = MappingTemplateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            template = save_mapping_template(study, serializer.validated_data["mapping"])
        except DjangoValidationError as exc:
            _raise_as_drf(exc)

        return Response({"mapping": template.mapping})


class DryRunView(APIView):
    """
    POST /api/studies/{id}/collection/import/dry-run/ — validação linha a
    linha (ver CLAUDE.md > Módulo 2, passo 6 do pipeline). Aceita `mapping`
    (JSON, coluna -> short_name) no corpo; se omitido, usa o template
    salvo do Estudo. Stateless: nada é persistido.
    """

    parser_classes = [MultiPartParser]

    def post(self, request, study_id):
        study = _get_study_for_import(request, study_id, minimum="write")

        uploaded_file = request.FILES.get("file")
        if uploaded_file is None:
            raise DRFValidationError({"file": "arquivo obrigatório."})

        mapping = None
        raw_mapping = request.data.get("mapping")
        if raw_mapping:
            try:
                mapping = json.loads(raw_mapping)
            except (TypeError, ValueError):
                raise DRFValidationError({"mapping": "precisa ser um JSON válido."})

        try:
            result = run_dry_run(study, uploaded_file, mapping=mapping)
        except DjangoValidationError as exc:
            _raise_as_drf(exc)

        return Response(DryRunResultSerializer(result).data)


class ImportCommitView(APIView):
    """
    POST /api/studies/{id}/collection/import/commit/ — persiste o
    ImportBatch, Respondent e Response (ver CLAUDE.md > Módulo 2, passo 7 do
    pipeline). Aceita o mesmo `mapping` do dry-run. Arquivo com hash já
    importado (e ainda não revertido) é rejeitado — ver services/persistence.py.
    """

    parser_classes = [MultiPartParser]

    def post(self, request, study_id):
        study = _get_study_for_import(request, study_id, minimum="write")

        uploaded_file = request.FILES.get("file")
        if uploaded_file is None:
            raise DRFValidationError({"file": "arquivo obrigatório."})

        mapping = None
        raw_mapping = request.data.get("mapping")
        if raw_mapping:
            try:
                mapping = json.loads(raw_mapping)
            except (TypeError, ValueError):
                raise DRFValidationError({"mapping": "precisa ser um JSON válido."})

        try:
            batch = persist_import_batch(study, uploaded_file, mapping=mapping, user=request.user)
        except DjangoValidationError as exc:
            _raise_as_drf(exc)

        refresh_aggregates_task.delay(str(study.id), str(batch.id))

        return Response(ImportBatchSerializer(batch).data, status=201)


class ImportBatchListView(APIView):
    """GET /api/studies/{id}/collection/import/batches/ — histórico de lotes do Estudo."""

    def get(self, request, study_id):
        study = _get_study_for_import(request, study_id, minimum="read")
        batches = ImportBatch.objects.filter(study=study).select_related(
            "questionnaire_version", "imported_by", "reverted_by"
        )
        return Response(ImportBatchSerializer(batches, many=True).data)


class ImportBatchRevertView(APIView):
    """
    POST /api/studies/{id}/collection/import/batches/{batch_id}/revert/ —
    desfaz um lote (ver "Reversível" em "Requisitos do pipeline").
    """

    def post(self, request, study_id, batch_id):
        study = _get_study_for_import(request, study_id, minimum="write")
        batch = get_object_or_404(ImportBatch, pk=batch_id, study=study)

        try:
            batch = revert_import_batch(batch, request.user)
        except DjangoValidationError as exc:
            _raise_as_drf(exc)

        refresh_aggregates_task.delay(str(study.id))

        return Response(ImportBatchSerializer(batch).data)
