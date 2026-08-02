"""
Endpoint de gráfico (ver CLAUDE.md > "Contrato do endpoint de gráfico" e
roadmap passo 9). Lê de Aggregate — nunca recalcula estatística na request
para um corte já materializado. Na primeira vez que um corte específico
(cut_question + cut_value) é pedido, calcula e persiste (upsert) uma única
vez; chamadas seguintes para o mesmo corte já leem do banco.

decisões tomadas ao implementar (ver conversa que definiu o contrato):
- `cut_value` é um query param novo, separado de `cut` (que carrega só o
  short_name da pergunta de corte).
- `metric` é um query param novo (default "frequency"); só faz diferença
  em pergunta ranked de múltipla escolha, que tem duas linhas de Aggregate
  para o mesmo base/cut.
"""
from apps.questionnaire.models import Question

from ..models import Aggregate
from .aggregator import refresh_question_aggregates


def get_or_create_aggregate(question, *, base, metric, cut_question=None, cut_value=None):
    lookup = {"question": question, "base": base, "metric": metric}
    if cut_question is not None:
        lookup["cut_question"] = cut_question
        lookup["cut_value"] = cut_value
    else:
        lookup["cut_question__isnull"] = True

    aggregate = Aggregate.objects.filter(**lookup).first()
    if aggregate is not None:
        return aggregate

    # Corte (ou base) ainda não materializado — calcula e persiste agora,
    # uma única vez. refresh_question_aggregates sempre computa as duas
    # bases de uma vez, então essa chamada já deixa "total" e "validos"
    # prontos para a próxima request, não só a base pedida agora.
    results = refresh_question_aggregates(question, cut_question=cut_question, cut_value=cut_value)
    return next((r for r in results if r.base == base and r.metric == metric), None)


def _serialize_group(group):
    if group is None:
        return None
    return {"id": str(group.id), "kind": group.kind, "label": group.label}


def _sort_data(question, data, sort):
    if sort == "frequency_desc":
        return sorted(data, key=lambda item: float(item["percentage"]), reverse=True)
    if sort == "manual":
        order_by_option_id = {str(option.id): option.order for option in question.options.all()}
        return sorted(data, key=lambda item: order_by_option_id.get(item.get("option_id"), 0))
    # "alphabetical" — já é como o aggregator persiste, mas reordena aqui
    # também para deixar explícito e não depender de ordem de persistência.
    return sorted(data, key=lambda item: item["label"])


def build_footnote(question, aggregate):
    base_label = "total da amostra" if aggregate.base == Aggregate.Base.TOTAL else "votos válidos"
    parts = [
        f"Base: {base_label}.",
        "Percentuais arredondados; a soma pode não fechar 100%.",
    ]
    if question.multiple:
        parts.append(
            "Pergunta de múltipla escolha: percentual calculado sobre o número de "
            "respondentes, a soma pode ultrapassar 100%."
        )
    if aggregate.skipped_count:
        parts.append(
            f"{aggregate.skipped_count} entrevistado(s) não viram esta pergunta por lógica de salto."
        )
    if aggregate.recoded:
        parts.append("Modalidades agrupadas por recodificação no módulo de tratamento de dados.")
    if aggregate.low_representativeness:
        parts.append("Baixa representatividade: amostra abaixo do mínimo configurado para este recorte.")
    return " ".join(parts)


def build_chart_payload(question, aggregate, *, sort):
    return {
        "question_id": question.id,
        "short_name": question.short_name,
        "question_text": question.title,
        "question_type": question.question_type,
        "source_question_kind": (
            "open_coded" if question.question_type == Question.Type.TEXT_CODE else "closed"
        ),
        "group": _serialize_group(question.group),
        "chart_types": ["bar", "pie"],
        "default_chart": question.default_chart_type,
        "orientation": "horizontal",
        "base": aggregate.base,
        "sort": sort,
        "decimal_places": 1,
        "number_format": "pt-BR",
        "total_label": "TOTAL OBS.",
        "multiple": question.multiple,
        "ranked": question.ranked,
        "metric": aggregate.metric,
        "sample_size": aggregate.sample_size,
        "skipped_count": aggregate.skipped_count,
        "margin_of_error": str(aggregate.margin_of_error) if aggregate.margin_of_error is not None else None,
        "confidence_level": aggregate.confidence_level,
        # Ponderação amostral ainda não existe no schema (ver CLAUDE.md >
        # "Decisões pendentes" > Ponderação amostral) — sempre False por ora.
        "weighted": False,
        "technical_tie": aggregate.technical_tie,
        "low_representativeness": aggregate.low_representativeness,
        "recoded": aggregate.recoded,
        "data": _sort_data(question, aggregate.data, sort),
        "footnote": build_footnote(question, aggregate),
        "source_batch_id": aggregate.source_batch_id,
        "generated_at": aggregate.generated_at,
    }
