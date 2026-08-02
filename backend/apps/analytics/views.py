from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Membership
from apps.accounts.permissions import has_module_access
from apps.questionnaire.models import Question
from apps.studies.models import Study

from .models import Aggregate
from .serializers import ChartSerializer
from .services.chart import build_chart_payload, get_or_create_aggregate

VALID_SORTS = {"alphabetical", "frequency_desc", "manual"}


class QuestionChartView(APIView):
    """
    GET /api/studies/{id}/questions/{qid}/chart/ (ver CLAUDE.md > "Contrato
    do endpoint de gráfico"). Query params: base (total|validos, default
    total), metric (frequency|importance_score|mean, default frequency —
    só relevante em pergunta ranked, que tem duas linhas de Aggregate),
    sort (alphabetical|frequency_desc|manual, default alphabetical), cut
    (short_name da pergunta de corte) e cut_value (modalidade do corte,
    obrigatório junto com cut).
    """

    def get(self, request, study_id, question_id):
        org_ids = Membership.objects.filter(user=request.user).values_list("organization_id", flat=True)
        study = get_object_or_404(Study, pk=study_id, organization_id__in=org_ids)
        if not has_module_access(request.user, study.organization, "analytics", "read"):
            raise PermissionDenied("Sem acesso de leitura ao módulo de análise nesta organização.")

        question = get_object_or_404(Question, pk=question_id, study=study)

        base = request.query_params.get("base", Aggregate.Base.TOTAL)
        if base not in Aggregate.Base.values:
            raise DRFValidationError({"base": f"precisa ser um de {list(Aggregate.Base.values)}."})

        metric = request.query_params.get("metric", Aggregate.Metric.FREQUENCY)
        if metric not in Aggregate.Metric.values:
            raise DRFValidationError({"metric": f"precisa ser um de {list(Aggregate.Metric.values)}."})

        sort = request.query_params.get("sort", "alphabetical")
        if sort not in VALID_SORTS:
            raise DRFValidationError({"sort": f"precisa ser um de {sorted(VALID_SORTS)}."})

        cut_question, cut_value = self._resolve_cut(study, request.query_params)

        try:
            aggregate = get_or_create_aggregate(
                question, base=base, metric=metric, cut_question=cut_question, cut_value=cut_value
            )
        except NotImplementedError as exc:
            raise DRFValidationError({"question": str(exc)})

        if aggregate is None:
            raise DRFValidationError(
                {"metric": f"'{metric}' não está disponível para esta pergunta."}
            )

        payload = build_chart_payload(question, aggregate, sort=sort)
        return Response(ChartSerializer(payload).data)

    def _resolve_cut(self, study, query_params):
        cut_short_name = query_params.get("cut")
        if not cut_short_name:
            return None, None

        cut_value = query_params.get("cut_value")
        if not cut_value:
            raise DRFValidationError({"cut_value": "obrigatório quando 'cut' é informado."})

        cut_question = Question.objects.filter(
            study=study, short_name=cut_short_name, is_cut_variable=True
        ).first()
        if cut_question is None:
            raise DRFValidationError(
                {"cut": f"nenhuma pergunta de recorte com short_name '{cut_short_name}' neste estudo."}
            )

        valid_labels = set(cut_question.options.values_list("label", flat=True))
        if cut_value not in valid_labels:
            raise DRFValidationError(
                {"cut_value": f"'{cut_value}' não corresponde a nenhuma modalidade de '{cut_short_name}'."}
            )

        return cut_question, cut_value
