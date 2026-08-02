import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.accounts.models import Membership
from apps.collection.models import Response
from apps.questionnaire.models import Option, Question

pytestmark = pytest.mark.django_db


def _csv_file(content, filename="dados.csv"):
    return SimpleUploadedFile(filename, content.encode("utf-8"), content_type="text/csv")


def _dry_run_url(study):
    return f"/api/studies/{study.id}/collection/import/dry-run/"


def _commit_url(study):
    return f"/api/studies/{study.id}/collection/import/commit/"


def _mapping_url(study):
    return f"/api/studies/{study.id}/collection/import/mapping-template/"


def _setup_multiple_question(study, make_question, required=True, multiple_max=None):
    question = make_question(
        study,
        title="Em quem você votaria?",
        short_name="voto_multipla",
        question_type=Question.Type.CLOSED,
        required=required,
        multiple=True,
        multiple_max=multiple_max,
    )
    silva = Option.objects.create(question=question, label="Silva", order=0)
    souza = Option.objects.create(question=question, label="Souza", order=1)
    costa = Option.objects.create(question=question, label="Costa", order=2)
    return question, silva, souza, costa


MAPPING = {
    "Candidato_Silva": {"short_name": "voto_multipla", "option_label": "Silva"},
    "Candidato_Souza": {"short_name": "voto_multipla", "option_label": "Souza"},
    "Candidato_Costa": {"short_name": "voto_multipla", "option_label": "Costa"},
}


def test_mapping_template_accepts_option_binding(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_multiple_question(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.put(_mapping_url(study), {"mapping": MAPPING}, format="json")
    assert response.status_code == 200
    assert response.data["mapping"] == MAPPING


def test_mapping_rejects_option_label_not_in_question(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_multiple_question(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    bad_mapping = {"Candidato_X": {"short_name": "voto_multipla", "option_label": "Não Existe"}}
    response = client.put(_mapping_url(study), {"mapping": bad_mapping}, format="json")
    assert response.status_code == 400


def test_mapping_rejects_option_binding_on_non_multiple_question(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    single = make_question(
        study, title="Sexo", short_name="sexo", question_type=Question.Type.CLOSED, multiple=False
    )
    Option.objects.create(question=single, label="Masculino", order=0)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    bad_mapping = {"Col": {"short_name": "sexo", "option_label": "Masculino"}}
    response = client.put(_mapping_url(study), {"mapping": bad_mapping}, format="json")
    assert response.status_code == 400


def test_dry_run_accepts_binary_indicator_and_counts_valid_row(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_multiple_question(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    content = (
        "Candidato_Silva,Candidato_Souza,Candidato_Costa\n"
        "1,0,X\n"
        "0,0,0\n"
    )
    response = client.post(
        _dry_run_url(study),
        {"file": _csv_file(content), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    assert response.status_code == 200
    data = response.data
    assert data["total_rows"] == 2
    # linha 2 (todas 0) falha por "obrigatória sem nenhuma opção marcada"
    assert data["valid_rows"] == 1
    assert data["error_count"] == 1
    assert "obrigatória" in data["errors"][0]["reason"]


def test_dry_run_rejects_unrecognized_indicator(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_multiple_question(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    content = "Candidato_Silva,Candidato_Souza,Candidato_Costa\nSim,0,0\n"
    response = client.post(
        _dry_run_url(study),
        {"file": _csv_file(content), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    assert response.status_code == 200
    assert response.data["error_count"] == 1
    assert "não reconhecido" in response.data["errors"][0]["reason"]


def test_dry_run_enforces_multiple_max(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_multiple_question(study, make_question, multiple_max=1)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    content = "Candidato_Silva,Candidato_Souza,Candidato_Costa\n1,1,0\n"
    response = client.post(
        _dry_run_url(study),
        {"file": _csv_file(content), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    assert response.status_code == 200
    assert response.data["error_count"] == 1
    assert "máximo" in response.data["errors"][0]["reason"]


def test_commit_creates_one_response_per_marked_option(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    question, silva, souza, costa = _setup_multiple_question(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    content = "Candidato_Silva,Candidato_Souza,Candidato_Costa\n1,0,X\n"
    response = client.post(
        _commit_url(study),
        {"file": _csv_file(content), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    assert response.status_code == 201
    assert response.data["valid_row_count"] == 1

    responses = Response.objects.filter(question=question)
    assert responses.count() == 2
    marked_option_ids = set(responses.values_list("option_id", flat=True))
    assert marked_option_ids == {silva.id, costa.id}


def test_commit_skips_row_when_multiple_choice_required_and_nothing_marked(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_multiple_question(study, make_question, required=True)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    content = "Candidato_Silva,Candidato_Souza,Candidato_Costa\n0,0,0\n"
    response = client.post(
        _commit_url(study),
        {"file": _csv_file(content), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    assert response.status_code == 201
    assert response.data["row_count"] == 1
    assert response.data["valid_row_count"] == 0
    assert response.data["error_count"] == 1
