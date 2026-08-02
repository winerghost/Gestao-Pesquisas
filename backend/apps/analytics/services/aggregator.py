"""
Contagem, percentual e demais estatísticas por Question (ver CLAUDE.md >
apps/analytics > "services/aggregator.py" e roadmap passo 8). Opera
diretamente sobre Response (ver apps/collection/models.py) — nunca em loop
Python sobre milhares de linhas (ver "Boas práticas obrigatórias"): tudo
aqui usa annotate/Count/Avg/StdDev no banco.

compute_question_aggregate() é uma função pura (não toca o banco de
escrita) que devolve uma lista de dicts prontos para virar Aggregate — uma
pergunta ranked gera dois (frequência + escore de importância, nunca
combinados na mesma linha, ver regra #11). refresh_question_aggregates() e
refresh_study_aggregates() persistem (upsert) esses dicts.

Fora do escopo deste passo (ver CLAUDE.md > "Decisões pendentes" e
"Pendências de especificação"):
- Question.Type.NUMBER, DATETIME, DOCUMENT e ADDRESS_BLOCK: nenhuma regra
  de agregação foi especificada para eles ainda — compute_question_aggregate
  levanta NotImplementedError.
- Cruzamento (cut_question/cut_value): a função aceita os parâmetros e o
  schema do Aggregate já comporta, mas refresh_study_aggregates() só
  materializa o agregado sem corte — o endpoint de gráfico (roadmap passo 9)
  é quem deve chamar compute_question_aggregate()/refresh_question_aggregates()
  com corte específico sob demanda, para não precisar materializar every
  combinação de pergunta x recorte antecipadamente.
- Ponderação amostral: Respondent não tem campo de peso ainda (decisão
  pendente no MVP) — sample_size e contagens são sempre brutos.
"""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.db.models import Avg, Count, Q, StdDev

from apps.collection.models import Respondent, Response
from apps.questionnaire.models import Question, QuestionnaireVersion, SpecialCode

from ..models import Aggregate

Z_BY_CONFIDENCE_LEVEL = {90: Decimal("1.645"), 95: Decimal("1.96"), 99: Decimal("2.576")}
DEFAULT_CONFIDENCE_LEVEL = 95


def _confidence_and_z(study):
    confidence_level = study.confidence_level or DEFAULT_CONFIDENCE_LEVEL
    z = Z_BY_CONFIDENCE_LEVEL.get(confidence_level, Z_BY_CONFIDENCE_LEVEL[DEFAULT_CONFIDENCE_LEVEL])
    return confidence_level, z


def _margin_of_error(z, n):
    """MOE conservador (p=0.5, pior caso) em pontos percentuais — convenção padrão de pesquisa eleitoral."""
    if not n:
        return None
    return (z * (Decimal(50) / Decimal(n).sqrt())).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _percentage(count, denominator):
    if not denominator:
        return Decimal("0.00")
    return (Decimal(count) * 100 / Decimal(denominator)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _to_decimal(value, places="0.0001"):
    if value is None:
        return None
    return Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP)


def _study_respondents(study, cut_question=None, cut_value=None):
    queryset = Respondent.objects.filter(study=study)
    if cut_question is not None:
        queryset = queryset.filter(responses__question=cut_question, responses__option__label=cut_value)
    return queryset


def _exclude_invalid(responses_qs, special_codes):
    """
    Base "votos válidos": exclui Option com is_valid_vote=False (fechadas) e,
    para os demais tipos (sem Option), respostas cujo raw_value bate com a
    tabela de códigos especiais do estudo (ver regra #14).
    """
    return responses_qs.exclude(
        Q(option__is_valid_vote=False) | Q(option__isnull=True, raw_value__in=special_codes)
    )


def _distinct_respondent_count(question, responses_qs):
    if question.question_type == Question.Type.CLOSED and question.multiple:
        return responses_qs.values("respondent_id").distinct().count()
    return responses_qs.count()


def _aggregate_closed(question, responses_qs, sample_size, base):
    """
    Serve fechada de valor único e múltipla escolha: em ambas, count por
    Option já reflete o número de respondentes (a constraint de unicidade
    em Response impede mais de uma linha por (respondent, question, option)
    — ver regra #10, múltipla soma sobre respondentes, não marcações).
    """
    counts = {
        row["option_id"]: row["count"]
        for row in responses_qs.values("option_id").annotate(count=Count("id"))
    }
    options = list(question.options.all())
    if base == Aggregate.Base.VALIDOS:
        options = [option for option in options if option.is_valid_vote]
    options.sort(key=lambda option: option.label)  # ordenação alfabética padrão (regra #15)

    return [
        {
            "option_id": str(option.id),
            "label": option.label,
            "party": option.party,
            "number": option.number,
            "count": counts.get(option.id, 0),
            "percentage": str(_percentage(counts.get(option.id, 0), sample_size)),
            "score": str(option.score) if option.score is not None else None,
            "color": option.color,
            "is_valid_vote": option.is_valid_vote,
        }
        for option in options
    ]


def _aggregate_importance_score(question, responses_qs):
    """
    Escore de importância via Borda count (ver regra #11): peso = M - rank
    + 1, M = número de opções da pergunta, somado por opção entre quem a
    marcou com rank preenchido. Percentage aqui é % dos pontos distribuídos,
    não % de respondentes — nunca confundir com a frequência de citação
    (linha separada, metric=frequency).
    """
    max_rank = question.options.count()
    weights_by_option = defaultdict(int)
    for row in responses_qs.exclude(rank__isnull=True).values("option_id", "rank"):
        weights_by_option[row["option_id"]] += max(max_rank - row["rank"] + 1, 0)

    total_weight = sum(weights_by_option.values())
    options = sorted(question.options.all(), key=lambda option: option.label)

    return [
        {
            "option_id": str(option.id),
            "label": option.label,
            "party": option.party,
            "number": option.number,
            "score": weights_by_option.get(option.id, 0),
            "percentage": (
                str(_percentage(weights_by_option.get(option.id, 0), total_weight)) if total_weight else "0.00"
            ),
            "color": option.color,
            "is_valid_vote": option.is_valid_vote,
        }
        for option in options
    ]


def _frequency_table(responses_qs, sample_size):
    """Agrupa por raw_value exato (ver regra #13 — sem normalização automática)."""
    counts = {
        row["raw_value"]: row["count"]
        for row in responses_qs.values("raw_value").annotate(count=Count("id"))
    }
    # Mesmo formato de item de _aggregate_closed (option_id/party/number/score/
    # color/is_valid_vote nulos ou neutros aqui, porque texto livre e escala
    # agrupam por raw_value, não por Option) — permite o endpoint de gráfico
    # (passo 9) serializar `data` de forma uniforme entre os question_type.
    return [
        {
            "option_id": None,
            "label": label,
            "party": "",
            "number": "",
            "count": count,
            "percentage": str(_percentage(count, sample_size)),
            "score": None,
            "color": "",
            "is_valid_vote": True,
        }
        for label, count in sorted(counts.items())
    ]


def _aggregate_scale(responses_qs, sample_size):
    stats = responses_qs.aggregate(avg=Avg("numeric_value"), stddev=StdDev("numeric_value"))
    data = _frequency_table(responses_qs, sample_size)
    return data, _to_decimal(stats["avg"]), _to_decimal(stats["stddev"])


def _technical_tie(data, moe):
    """Toda opção dentro da margem de erro da líder — vazio se ninguém desafia a líder (regra #4)."""
    if moe is None:
        return []
    candidates = [
        (item["option_id"], Decimal(item["percentage"]))
        for item in data
        if item.get("option_id") is not None
    ]
    if not candidates:
        return []
    top_percentage = max(percentage for _option_id, percentage in candidates)
    tied = [option_id for option_id, percentage in candidates if top_percentage - percentage <= moe]
    return tied if len(tied) > 1 else []


def compute_question_aggregate(question, base=Aggregate.Base.TOTAL, cut_question=None, cut_value=None):
    """
    Função pura: não escreve no banco. Retorna uma lista de dicts prontos
    para Aggregate.objects.update_or_create (um item, exceto pergunta
    ranked de múltipla escolha, que retorna dois — frequência e escore).
    """
    study = question.study
    special_codes = set(SpecialCode.objects.filter(study=study).values_list("code_text", flat=True))
    confidence_level, z = _confidence_and_z(study)

    respondents_qs = _study_respondents(study, cut_question, cut_value)
    total_in_segment = respondents_qs.count()

    responses_qs = Response.objects.filter(question=question, respondent__in=respondents_qs)
    if base == Aggregate.Base.VALIDOS:
        responses_qs = _exclude_invalid(responses_qs, special_codes)

    sample_size = (
        total_in_segment
        if base == Aggregate.Base.TOTAL
        else _distinct_respondent_count(question, responses_qs)
    )
    moe = _margin_of_error(z, sample_size)
    min_representative = getattr(settings, "ANALYTICS_MIN_REPRESENTATIVE_SAMPLE", 30)

    common = {
        "question": question,
        "base": base,
        "cut_question": cut_question,
        "cut_value": cut_value or "",
        "sample_size": sample_size,
        "skipped_count": 0,  # motor de lógica de salto ainda não existe (ver "Pendências de especificação")
        "margin_of_error": moe,
        "confidence_level": confidence_level,
        "low_representativeness": sample_size < min_representative,
        "recoded": False,
    }

    if question.question_type == Question.Type.CLOSED:
        data = _aggregate_closed(question, responses_qs, sample_size, base)
        results = [
            {
                **common,
                "metric": Aggregate.Metric.FREQUENCY,
                "data": data,
                "technical_tie": _technical_tie(data, moe),
                "mean": None,
                "std_dev": None,
            }
        ]
        if question.multiple and question.ranked:
            importance_data = _aggregate_importance_score(question, responses_qs)
            results.append(
                {
                    **common,
                    "metric": Aggregate.Metric.IMPORTANCE_SCORE,
                    "data": importance_data,
                    "technical_tie": [],
                    "mean": None,
                    "std_dev": None,
                }
            )
        return results

    if question.question_type == Question.Type.SCALE:
        data, mean, std_dev = _aggregate_scale(responses_qs, sample_size)
        return [
            {
                **common,
                "metric": Aggregate.Metric.MEAN,
                "data": data,
                "technical_tie": [],
                "mean": mean,
                "std_dev": std_dev,
            }
        ]

    if question.question_type == Question.Type.TEXT_CODE:
        data = _frequency_table(responses_qs, sample_size)
        return [
            {
                **common,
                "metric": Aggregate.Metric.FREQUENCY,
                "data": data,
                "technical_tie": [],
                "mean": None,
                "std_dev": None,
            }
        ]

    raise NotImplementedError(
        f"Aggregator ainda não cobre question_type={question.question_type!r} "
        "(fora do escopo deste passo — ver services/aggregator.py)."
    )


def refresh_question_aggregates(question, *, cut_question=None, cut_value=None, batch=None):
    """Persiste (upsert) os agregados de uma Question para as duas bases, sem corte por padrão."""
    study = question.study
    questionnaire_version = (
        QuestionnaireVersion.objects.filter(study=study).order_by("-version_number").first()
    )

    persisted = []
    for base in (Aggregate.Base.TOTAL, Aggregate.Base.VALIDOS):
        for result in compute_question_aggregate(
            question, base=base, cut_question=cut_question, cut_value=cut_value
        ):
            aggregate, _created = Aggregate.objects.update_or_create(
                question=result["question"],
                base=result["base"],
                cut_question=result["cut_question"],
                cut_value=result["cut_value"],
                metric=result["metric"],
                defaults={
                    "study": study,
                    "sample_size": result["sample_size"],
                    "skipped_count": result["skipped_count"],
                    "margin_of_error": result["margin_of_error"],
                    "confidence_level": result["confidence_level"],
                    "technical_tie": result["technical_tie"],
                    "low_representativeness": result["low_representativeness"],
                    "recoded": result["recoded"],
                    "mean": result["mean"],
                    "std_dev": result["std_dev"],
                    "data": result["data"],
                    "source_batch": batch,
                    "questionnaire_version": questionnaire_version,
                },
            )
            persisted.append(aggregate)
    return persisted


def refresh_study_aggregates(study, batch=None):
    """
    Recalcula o agregado sem corte de toda pergunta visível do Estudo (ver
    roadmap passo 8). Chamado por apps/collection/tasks.py após persistir ou
    reverter um lote (ver CLAUDE.md > Módulo 2 > pipeline, "Agregação
    assíncrona via Celery").
    """
    persisted = []
    for question in Question.objects.filter(study=study, hidden=False):
        try:
            persisted.extend(refresh_question_aggregates(question, batch=batch))
        except NotImplementedError:
            # Tipo ainda não coberto pelo aggregator (ver docstring do
            # módulo) — não pode travar o refresh das demais perguntas do
            # Estudo por causa de uma pergunta de tipo fora de escopo.
            continue
    return persisted
