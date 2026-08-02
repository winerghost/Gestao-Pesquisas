import pytest

from apps.accounts.models import Membership
from apps.analytics.models import Aggregate
from apps.collection.models import Respondent, Response
from apps.questionnaire.models import Option, Question

pytestmark = pytest.mark.django_db


def _make_respondent(study):
    return Respondent.objects.create(study=study)


def _make_response(respondent, question, raw_value, option=None):
    return Response.objects.create(
        respondent=respondent, study=respondent.study, question=question, option=option, raw_value=raw_value
    )


def _chart_url(study, question):
    return f"/api/studies/{study.id}/questions/{question.id}/chart/"


def _data_by_label(data):
    return {item["label"]: item for item in data}


def test_chart_payload_has_all_contract_fields(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    question = make_question(study, short_name="voto", question_type=Question.Type.CLOSED)
    silva = Option.objects.create(question=question, label="Silva", order=0)
    Option.objects.create(question=question, label="Souza", order=1)

    for _ in range(30):
        _make_response(_make_respondent(study), question, "Silva", option=silva)

    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.get(_chart_url(study, question))
    assert response.status_code == 200
    data = response.data

    assert data["question_id"] == str(question.id)
    assert data["short_name"] == "voto"
    assert data["question_text"] == question.title
    assert data["question_type"] == "closed"
    assert data["source_question_kind"] == "closed"
    assert data["group"] is None
    assert data["chart_types"] == ["bar", "pie"]
    assert data["default_chart"] == "bar"
    assert data["orientation"] == "horizontal"
    assert data["base"] == "total"
    assert data["sort"] == "alphabetical"
    assert data["decimal_places"] == 1
    assert data["number_format"] == "pt-BR"
    assert data["total_label"] == "TOTAL OBS."
    assert data["multiple"] is False
    assert data["ranked"] is False
    assert data["metric"] == "frequency"
    assert data["sample_size"] == 30
    assert data["skipped_count"] == 0
    assert data["margin_of_error"] is not None
    assert data["confidence_level"] == 95
    assert data["weighted"] is False
    assert data["technical_tie"] == []
    assert data["low_representativeness"] is False
    assert data["recoded"] is False
    assert [item["label"] for item in data["data"]] == ["Silva", "Souza"]
    by_label = _data_by_label(data["data"])
    assert by_label["Silva"]["count"] == 30
    assert by_label["Silva"]["percentage"] == "100.00"
    assert "Base: total da amostra." in data["footnote"]
    assert data["source_batch_id"] is None
    assert data["generated_at"] is not None


def test_chart_computes_and_persists_on_first_request(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    question = make_question(study, short_name="voto", question_type=Question.Type.CLOSED)
    Option.objects.create(question=question, label="Silva", order=0)
    _make_response(_make_respondent(study), question, "Silva", option=Option.objects.get(label="Silva"))

    assert not Aggregate.objects.filter(question=question).exists()

    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)
    response = client.get(_chart_url(study, question))

    assert response.status_code == 200
    assert Aggregate.objects.filter(question=question, base=Aggregate.Base.TOTAL).exists()


def test_chart_low_representativeness_flags_and_footnote(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    question = make_question(study, short_name="voto", question_type=Question.Type.CLOSED)
    silva = Option.objects.create(question=question, label="Silva", order=0)
    for _ in range(5):
        _make_response(_make_respondent(study), question, "Silva", option=silva)

    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.get(_chart_url(study, question))
    assert response.status_code == 200
    assert response.data["sample_size"] == 5
    assert response.data["low_representativeness"] is True
    assert "Baixa representatividade" in response.data["footnote"]


def test_chart_with_valid_cut_filters_to_segment(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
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

    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.get(_chart_url(study, voto), {"cut": "sexo", "cut_value": "Feminino"})
    assert response.status_code == 200
    assert response.data["sample_size"] == 1
    assert _data_by_label(response.data["data"])["Silva"]["count"] == 1


def test_chart_with_nonexistent_cut_short_name_is_rejected(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    question = make_question(study, short_name="voto", question_type=Question.Type.CLOSED)
    Option.objects.create(question=question, label="Silva", order=0)

    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.get(_chart_url(study, question), {"cut": "nao_existe", "cut_value": "qualquer"})
    assert response.status_code == 400


def test_chart_with_nonexistent_cut_value_is_rejected(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    sexo = make_question(
        study, short_name="sexo", question_type=Question.Type.CLOSED, is_cut_variable=True
    )
    Option.objects.create(question=sexo, label="Masculino", order=0)
    voto = make_question(study, short_name="voto", question_type=Question.Type.CLOSED)
    Option.objects.create(question=voto, label="Silva", order=0)

    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.get(_chart_url(study, voto), {"cut": "sexo", "cut_value": "Não Binário"})
    assert response.status_code == 400


def test_chart_requires_analytics_access(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    question = make_question(study, short_name="voto", question_type=Question.Type.CLOSED)
    Option.objects.create(question=question, label="Silva", order=0)

    user = make_user_with_membership(organization, role=Membership.Role.PESQUISADOR)
    client = authenticate(user)

    response = client.get(_chart_url(study, question))
    assert response.status_code == 403


def test_chart_scoped_to_organization(
    authenticate, organization, other_organization, make_study, make_user_with_membership, make_question
):
    other_study = make_study(other_organization)
    question = make_question(other_study, short_name="voto", question_type=Question.Type.CLOSED)
    Option.objects.create(question=question, label="Silva", order=0)

    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    # Segue o mesmo padrão de todos os outros endpoints do projeto (ver
    # apps/accounts/permissions.py): 404, não 403, para não confirmar a
    # existência do recurso a quem não tem nenhum vínculo com a organização.
    response = client.get(_chart_url(other_study, question))
    assert response.status_code == 404
