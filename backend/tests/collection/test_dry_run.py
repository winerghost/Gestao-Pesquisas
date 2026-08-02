import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.accounts.models import Membership
from apps.questionnaire.models import Option, Question, SpecialCode

pytestmark = pytest.mark.django_db


def _csv_file(content, filename="dados.csv"):
    return SimpleUploadedFile(filename, content.encode("utf-8"), content_type="text/csv")


def _url(study):
    return f"/api/studies/{study.id}/collection/import/dry-run/"


def _mapping_url(study):
    return f"/api/studies/{study.id}/collection/import/mapping-template/"


def _setup_questions(study, make_question):
    sexo = make_question(
        study, title="Sexo", short_name="sexo", question_type=Question.Type.CLOSED, required=True
    )
    Option.objects.create(question=sexo, label="Masculino", order=0)
    Option.objects.create(question=sexo, label="Feminino", order=1)

    idade = make_question(
        study,
        title="Idade",
        short_name="idade",
        question_type=Question.Type.NUMBER,
        required=True,
        config={"min": 18, "max": 120},
    )
    SpecialCode.objects.create(study=study, code_text="NS/NQR")
    return sexo, idade


CONTENT = (
    "Sexo,Idade\n"
    "Masculino,30\n"
    "Feminino,25\n"
    "Masculino,NS/NQR\n"
    "Desconhecido,30\n"
    "Masculino,abc\n"
    "Masculino,200\n"
    ",30\n"
)

MAPPING = {"Sexo": "sexo", "Idade": "idade"}


def test_dry_run_with_explicit_mapping(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_questions(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.post(
        _url(study),
        {"file": _csv_file(CONTENT), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )

    assert response.status_code == 200
    data = response.data
    assert data["total_rows"] == 7
    assert data["valid_rows"] == 3
    assert data["error_count"] == 4
    assert data["mapped_columns"] == ["Sexo", "Idade"]
    assert data["unmapped_columns"] == []
    assert data["unknown_mapping_columns"] == []
    assert data["special_codes_detected"] == {"Idade": {"NS/NQR": 1}}

    reasons_by_row = {e["row"]: e["reason"] for e in data["errors"]}
    assert "domínio" in reasons_by_row[5]
    assert "numérico" in reasons_by_row[6]
    assert "máximo" in reasons_by_row[7]
    assert "obrigatória" in reasons_by_row[8]


def test_dry_run_uses_saved_template_when_mapping_omitted(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_questions(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    client.put(_mapping_url(study), {"mapping": MAPPING}, format="json")

    response = client.post(_url(study), {"file": _csv_file(CONTENT)}, format="multipart")
    assert response.status_code == 200
    assert response.data["total_rows"] == 7


def test_dry_run_without_mapping_and_without_template_fails(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_questions(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.post(_url(study), {"file": _csv_file(CONTENT)}, format="multipart")
    assert response.status_code == 400


def test_dry_run_reports_unmapped_and_unknown_columns(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_questions(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    content = "Sexo,Cidade\nMasculino,Recife\n"
    mapping = {"Sexo": "sexo", "Coluna Que Nao Existe No Arquivo": "idade"}

    response = client.post(
        _url(study),
        {"file": _csv_file(content), "mapping": json.dumps(mapping)},
        format="multipart",
    )
    assert response.status_code == 200
    assert response.data["unmapped_columns"] == ["Cidade"]
    assert response.data["unknown_mapping_columns"] == ["Coluna Que Nao Existe No Arquivo"]


def test_dry_run_requires_import_access(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_questions(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.PESQUISADOR)
    client = authenticate(user)

    response = client.post(
        _url(study),
        {"file": _csv_file(CONTENT), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    assert response.status_code == 403


def test_dry_run_scoped_to_organization(
    authenticate, organization, other_organization, make_study, make_user_with_membership
):
    other_study = make_study(other_organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    response = client.post(
        _url(other_study),
        {"file": _csv_file(CONTENT), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    assert response.status_code == 404


def test_dry_run_rejects_invalid_mapping_json(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_questions(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.post(
        _url(study),
        {"file": _csv_file(CONTENT), "mapping": "isso nao e json"},
        format="multipart",
    )
    assert response.status_code == 400
