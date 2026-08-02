import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.accounts.models import Membership
from apps.collection.models import ImportBatch, Respondent, Response
from apps.questionnaire.models import Option, Question, QuestionnaireVersion, SpecialCode

pytestmark = pytest.mark.django_db


def _csv_file(content, filename="dados.csv"):
    return SimpleUploadedFile(filename, content.encode("utf-8"), content_type="text/csv")


def _commit_url(study):
    return f"/api/studies/{study.id}/collection/import/commit/"


def _batches_url(study):
    return f"/api/studies/{study.id}/collection/import/batches/"


def _revert_url(study, batch):
    return f"/api/studies/{study.id}/collection/import/batches/{batch.id}/revert/"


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


def test_commit_persists_only_valid_rows(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    sexo, idade = _setup_questions(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.post(
        _commit_url(study),
        {"file": _csv_file(CONTENT), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )

    assert response.status_code == 201
    data = response.data
    assert data["status"] == "concluido"
    assert data["row_count"] == 7
    assert data["valid_row_count"] == 3
    assert data["error_count"] == 4

    batch = ImportBatch.objects.get(pk=data["id"])
    assert Respondent.objects.filter(import_batch=batch).count() == 3
    # 3 respondentes validos * 2 perguntas mapeadas = 6 Response
    assert Response.objects.filter(respondent__import_batch=batch).count() == 6


def test_commit_autocreates_special_code_option(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    sexo, idade = _setup_questions(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    client.post(
        _commit_url(study),
        {"file": _csv_file(CONTENT), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )

    # NS/NQR aparece na coluna Idade, mas Idade e NUMBER (sem Option) - o
    # que a regra de "opcao automatica" cobre e Sexo (CLOSED). Para
    # exercitar o caminho de auto-criacao, usamos NS/NQR na propria coluna
    # fechada.
    content = "Sexo,Idade\nNS/NQR,30\n"
    response = client.post(
        _commit_url(study),
        {"file": _csv_file(content, filename="outro.csv"), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    assert response.status_code == 201

    special_option = Option.objects.get(question=sexo, label="NS/NQR")
    assert special_option.is_valid_vote is False
    assert special_option.source == Option.Source.SPECIAL_CODE

    resp = Response.objects.get(question=sexo, raw_value="NS/NQR")
    assert resp.option_id == special_option.id


def test_commit_blocks_duplicate_file_hash(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_questions(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    first = client.post(
        _commit_url(study),
        {"file": _csv_file(CONTENT), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    assert first.status_code == 201

    second = client.post(
        _commit_url(study),
        {"file": _csv_file(CONTENT), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    assert second.status_code == 400
    assert ImportBatch.objects.filter(study=study).count() == 1


def test_revert_removes_respondents_and_frees_hash(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_questions(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    commit_response = client.post(
        _commit_url(study),
        {"file": _csv_file(CONTENT), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    batch = ImportBatch.objects.get(pk=commit_response.data["id"])
    assert Respondent.objects.filter(import_batch=batch).exists()

    revert_response = client.post(_revert_url(study, batch))
    assert revert_response.status_code == 200
    assert revert_response.data["status"] == "revertido"

    batch.refresh_from_db()
    assert batch.status == ImportBatch.Status.REVERTED
    assert batch.reverted_at is not None
    assert not Respondent.objects.filter(import_batch=batch).exists()
    assert not Response.objects.filter(respondent__import_batch=batch).exists()

    # hash liberado: reimportar sem force agora funciona
    reimport = client.post(
        _commit_url(study),
        {"file": _csv_file(CONTENT), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    assert reimport.status_code == 201


def test_revert_twice_fails(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_questions(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    commit_response = client.post(
        _commit_url(study),
        {"file": _csv_file(CONTENT), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    batch = ImportBatch.objects.get(pk=commit_response.data["id"])

    client.post(_revert_url(study, batch))
    second = client.post(_revert_url(study, batch))
    assert second.status_code == 400


def test_revert_does_not_affect_other_batches(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_questions(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    first = client.post(
        _commit_url(study),
        {"file": _csv_file(CONTENT, filename="lote1.csv"), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    second_content = "Sexo,Idade\nMasculino,40\n"
    second = client.post(
        _commit_url(study),
        {"file": _csv_file(second_content, filename="lote2.csv"), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )

    first_batch = ImportBatch.objects.get(pk=first.data["id"])
    second_batch = ImportBatch.objects.get(pk=second.data["id"])

    client.post(_revert_url(study, first_batch))

    second_batch.refresh_from_db()
    assert second_batch.status == ImportBatch.Status.COMPLETED
    assert Respondent.objects.filter(import_batch=second_batch).count() == 1


def test_commit_links_questionnaire_version_for_traceability(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_questions(study, make_question)
    QuestionnaireVersion.objects.create(study=study, version_number=1, snapshot={})
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.post(
        _commit_url(study),
        {"file": _csv_file(CONTENT), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    assert response.data["questionnaire_version_number"] == 1


def test_commit_requires_import_access(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_questions(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.PESQUISADOR)
    client = authenticate(user)

    response = client.post(
        _commit_url(study),
        {"file": _csv_file(CONTENT), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    assert response.status_code == 403


def test_commit_scoped_to_organization(
    authenticate, organization, other_organization, make_study, make_user_with_membership
):
    other_study = make_study(other_organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    response = client.post(
        _commit_url(other_study),
        {"file": _csv_file(CONTENT), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )
    assert response.status_code == 404


def test_batch_list_returns_history(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    _setup_questions(study, make_question)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    client.post(
        _commit_url(study),
        {"file": _csv_file(CONTENT), "mapping": json.dumps(MAPPING)},
        format="multipart",
    )

    response = client.get(_batches_url(study))
    assert response.status_code == 200
    assert len(response.data) == 1
    assert response.data[0]["imported_by_email"] == user.email
