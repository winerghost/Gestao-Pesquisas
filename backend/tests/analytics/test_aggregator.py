from decimal import Decimal

import pytest

from apps.analytics.models import Aggregate
from apps.analytics.services.aggregator import compute_question_aggregate, refresh_question_aggregates
from apps.collection.models import ImportBatch, Respondent, Response
from apps.questionnaire.models import Option, Question, QuestionnaireVersion, SpecialCode

pytestmark = pytest.mark.django_db


def _make_respondent(study):
    return Respondent.objects.create(study=study)


def _make_response(respondent, question, raw_value, option=None, numeric_value=None, rank=None):
    return Response.objects.create(
        respondent=respondent,
        study=respondent.study,
        question=question,
        option=option,
        raw_value=raw_value,
        numeric_value=numeric_value,
        rank=rank,
    )


def _data_by_label(data):
    return {item["label"]: item for item in data}


def test_closed_single_frequency_alphabetical_and_blank_lowers_denominator(
    organization, make_study, make_question
):
    study = make_study(organization)
    question = make_question(study, short_name="voto", question_type=Question.Type.CLOSED)
    silva = Option.objects.create(question=question, label="Silva", order=0)
    souza = Option.objects.create(question=question, label="Souza", order=1)

    for _ in range(3):
        _make_response(_make_respondent(study), question, "Silva", option=silva)
    for _ in range(2):
        _make_response(_make_respondent(study), question, "Souza", option=souza)
    # respondente que não respondeu esta pergunta (nenhuma Response) — conta no total, não em nenhuma opção
    _make_respondent(study)

    [result] = compute_question_aggregate(question, base=Aggregate.Base.TOTAL)

    assert result["sample_size"] == 6
    labels = [item["label"] for item in result["data"]]
    assert labels == ["Silva", "Souza"]  # ordenação alfabética
    by_label = _data_by_label(result["data"])
    assert by_label["Silva"]["count"] == 3
    assert by_label["Silva"]["percentage"] == "50.00"
    assert by_label["Souza"]["percentage"] == "33.33"


def test_base_validos_excludes_special_code_option_and_denominator(organization, make_study, make_question):
    study = make_study(organization)
    SpecialCode.objects.create(study=study, code_text="NS/NQR")
    question = make_question(study, short_name="voto", question_type=Question.Type.CLOSED)
    silva = Option.objects.create(question=question, label="Silva", order=0)
    ns_nqr = Option.objects.create(
        question=question, label="NS/NQR", order=1, is_valid_vote=False, source=Option.Source.SPECIAL_CODE
    )

    for _ in range(4):
        _make_response(_make_respondent(study), question, "Silva", option=silva)
    for _ in range(1):
        _make_response(_make_respondent(study), question, "NS/NQR", option=ns_nqr)

    [total_result] = compute_question_aggregate(question, base=Aggregate.Base.TOTAL)
    [validos_result] = compute_question_aggregate(question, base=Aggregate.Base.VALIDOS)

    assert total_result["sample_size"] == 5
    assert {item["label"] for item in total_result["data"]} == {"Silva", "NS/NQR"}

    assert validos_result["sample_size"] == 4
    assert {item["label"] for item in validos_result["data"]} == {"Silva"}
    assert _data_by_label(validos_result["data"])["Silva"]["percentage"] == "100.00"


def test_multiple_choice_percentage_over_respondents_not_marks(organization, make_study, make_question):
    study = make_study(organization)
    question = make_question(
        study, short_name="voto_multipla", question_type=Question.Type.CLOSED, multiple=True
    )
    silva = Option.objects.create(question=question, label="Silva", order=0)
    souza = Option.objects.create(question=question, label="Souza", order=1)
    costa = Option.objects.create(question=question, label="Costa", order=2)

    respondents = [_make_respondent(study) for _ in range(4)]
    # respondente 1 marca Silva e Souza; 2 marca só Silva; 3 e 4 marcam Costa
    _make_response(respondents[0], question, "1", option=silva)
    _make_response(respondents[0], question, "1", option=souza)
    _make_response(respondents[1], question, "1", option=silva)
    _make_response(respondents[2], question, "1", option=costa)
    _make_response(respondents[3], question, "1", option=costa)

    [result] = compute_question_aggregate(question, base=Aggregate.Base.TOTAL)

    assert result["sample_size"] == 4
    by_label = _data_by_label(result["data"])
    assert by_label["Silva"]["count"] == 2
    assert by_label["Silva"]["percentage"] == "50.00"
    assert by_label["Souza"]["percentage"] == "25.00"
    assert by_label["Costa"]["percentage"] == "50.00"
    total_percentage = sum(Decimal(item["percentage"]) for item in result["data"])
    assert total_percentage > Decimal("100.00")  # soma ultrapassa 100% por natureza (regra #10)


def test_importance_score_borda_count_separate_from_frequency(organization, make_study, make_question):
    study = make_study(organization)
    question = make_question(
        study,
        short_name="prioridade",
        question_type=Question.Type.CLOSED,
        multiple=True,
        ranked=True,
    )
    a = Option.objects.create(question=question, label="A", order=0)
    b = Option.objects.create(question=question, label="B", order=1)
    c = Option.objects.create(question=question, label="C", order=2)

    r1 = _make_respondent(study)
    _make_response(r1, question, "1", option=a, rank=1)
    _make_response(r1, question, "1", option=b, rank=2)

    r2 = _make_respondent(study)
    _make_response(r2, question, "1", option=a, rank=2)
    _make_response(r2, question, "1", option=c, rank=1)

    results = compute_question_aggregate(question, base=Aggregate.Base.TOTAL)
    metrics = {result["metric"] for result in results}
    assert metrics == {Aggregate.Metric.FREQUENCY, Aggregate.Metric.IMPORTANCE_SCORE}

    importance = next(r for r in results if r["metric"] == Aggregate.Metric.IMPORTANCE_SCORE)
    by_label = _data_by_label(importance["data"])
    # max_rank = 3 opções; peso = 3 - rank + 1
    assert by_label["A"]["score"] == 5  # (3-1+1) + (3-2+1) = 3 + 2
    assert by_label["B"]["score"] == 2  # (3-2+1)
    assert by_label["C"]["score"] == 3  # (3-1+1)
    assert by_label["A"]["percentage"] == "50.00"

    frequency = next(r for r in results if r["metric"] == Aggregate.Metric.FREQUENCY)
    assert _data_by_label(frequency["data"])["A"]["percentage"] == "100.00"  # 2 de 2 respondentes marcaram A


def test_scale_computes_mean_and_std_dev(organization, make_study, make_question, make_scale):
    study = make_study(organization)
    scale = make_scale(organization, options=[("Discordo", 1), ("Neutro", 2), ("Concordo", 3)])
    question = make_question(study, short_name="satisfacao", question_type=Question.Type.SCALE, scale=scale)

    for value, label in [(1, "Discordo"), (2, "Neutro"), (3, "Concordo"), (3, "Concordo")]:
        _make_response(_make_respondent(study), question, label, numeric_value=value)

    [result] = compute_question_aggregate(question, base=Aggregate.Base.TOTAL)

    assert result["metric"] == Aggregate.Metric.MEAN
    assert result["mean"] == Decimal("2.2500")
    assert result["std_dev"] is not None
    labels = [item["label"] for item in result["data"]]
    assert labels == ["Concordo", "Discordo", "Neutro"]  # alfabética


def test_open_text_groups_by_exact_literal(organization, make_study, make_question):
    study = make_study(organization)
    question = make_question(study, short_name="prioridade_texto", question_type=Question.Type.TEXT_CODE)

    for text in ["Saúde", "Saúde", "saude", "Educação"]:
        _make_response(_make_respondent(study), question, text)

    [result] = compute_question_aggregate(question, base=Aggregate.Base.TOTAL)

    by_label = _data_by_label(result["data"])
    assert by_label["Saúde"]["count"] == 2
    assert by_label["saude"]["count"] == 1  # sem normalização automática (regra #13)
    assert by_label["Educação"]["count"] == 1


def test_margin_of_error_formula_and_technical_tie(organization, make_study, make_question):
    study = make_study(organization)
    study.confidence_level = 95
    study.save(update_fields=["confidence_level"])
    question = make_question(study, short_name="voto", question_type=Question.Type.CLOSED)
    a = Option.objects.create(question=question, label="A", order=0)
    b = Option.objects.create(question=question, label="B", order=1)
    c = Option.objects.create(question=question, label="C", order=2)

    for _ in range(45):
        _make_response(_make_respondent(study), question, "A", option=a)
    for _ in range(40):
        _make_response(_make_respondent(study), question, "B", option=b)
    for _ in range(15):
        _make_response(_make_respondent(study), question, "C", option=c)

    [result] = compute_question_aggregate(question, base=Aggregate.Base.TOTAL)

    assert result["sample_size"] == 100
    assert result["margin_of_error"] == Decimal("9.80")  # 1.96 * 50/sqrt(100)
    assert set(result["technical_tie"]) == {str(a.id), str(b.id)}


def test_low_representativeness_flag(organization, make_study, make_question):
    study = make_study(organization)
    question = make_question(study, short_name="voto", question_type=Question.Type.CLOSED)
    option = Option.objects.create(question=question, label="A", order=0)
    for _ in range(10):
        _make_response(_make_respondent(study), question, "A", option=option)

    [result] = compute_question_aggregate(question, base=Aggregate.Base.TOTAL)
    assert result["low_representativeness"] is True


def test_cut_filters_to_matching_respondents(organization, make_study, make_question):
    study = make_study(organization)
    sexo = make_question(
        study, short_name="sexo", question_type=Question.Type.CLOSED, is_cut_variable=True
    )
    masculino = Option.objects.create(question=sexo, label="Masculino", order=0)
    feminino = Option.objects.create(question=sexo, label="Feminino", order=1)

    voto = make_question(study, short_name="voto", question_type=Question.Type.CLOSED)
    silva = Option.objects.create(question=voto, label="Silva", order=0)

    homem = _make_respondent(study)
    _make_response(homem, sexo, "Masculino", option=masculino)
    _make_response(homem, voto, "Silva", option=silva)

    mulher = _make_respondent(study)
    _make_response(mulher, sexo, "Feminino", option=feminino)
    _make_response(mulher, voto, "Silva", option=silva)

    [result] = compute_question_aggregate(
        voto, base=Aggregate.Base.TOTAL, cut_question=sexo, cut_value="Feminino"
    )
    assert result["sample_size"] == 1
    assert _data_by_label(result["data"])["Silva"]["count"] == 1


def test_number_question_not_implemented_but_does_not_block_others(organization, make_study, make_question):
    study = make_study(organization)
    idade = make_question(study, short_name="idade", question_type=Question.Type.NUMBER)
    voto = make_question(study, short_name="voto", question_type=Question.Type.CLOSED)
    silva = Option.objects.create(question=voto, label="Silva", order=0)
    _make_response(_make_respondent(study), voto, "Silva", option=silva)

    with pytest.raises(NotImplementedError):
        compute_question_aggregate(idade, base=Aggregate.Base.TOTAL)

    from apps.analytics.services.aggregator import refresh_study_aggregates

    refresh_study_aggregates(study)
    assert Aggregate.objects.filter(question=voto).exists()
    assert not Aggregate.objects.filter(question=idade).exists()


def test_refresh_persists_and_is_idempotent_with_traceability(organization, make_study, make_question):
    study = make_study(organization)
    version = QuestionnaireVersion.objects.create(study=study, version_number=1, snapshot={})
    question = make_question(study, short_name="voto", question_type=Question.Type.CLOSED)
    option = Option.objects.create(question=question, label="Silva", order=0)
    _make_response(_make_respondent(study), question, "Silva", option=option)

    batch = ImportBatch.objects.create(study=study, file_name="a.csv", file_hash="x" * 64)

    refresh_question_aggregates(question, batch=batch)
    assert Aggregate.objects.filter(question=question).count() == 2  # total + validos

    aggregate = Aggregate.objects.get(question=question, base=Aggregate.Base.TOTAL)
    assert aggregate.source_batch_id == batch.id
    assert aggregate.questionnaire_version_id == version.id

    refresh_question_aggregates(question, batch=batch)
    assert Aggregate.objects.filter(question=question).count() == 2  # upsert, não duplica
