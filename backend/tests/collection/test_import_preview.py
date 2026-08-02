import io

import openpyxl
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.accounts.models import Membership

pytestmark = pytest.mark.django_db


def _csv_file(content, encoding="utf-8", filename="dados.csv"):
    return SimpleUploadedFile(filename, content.encode(encoding), content_type="text/csv")


def _xlsx_file(rows, filename="dados.xlsx"):
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return SimpleUploadedFile(
        filename,
        buffer.read(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def _url(study):
    return f"/api/studies/{study.id}/collection/import/preview/"


def test_preview_requires_import_access_for_pesquisador(
    authenticate, organization, make_study, make_user_with_membership
):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.PESQUISADOR)
    client = authenticate(user)

    response = client.post(
        _url(study), {"file": _csv_file("nome,idade\nAna,30\n")}, format="multipart"
    )
    assert response.status_code == 403


def test_preview_denied_for_cliente(
    authenticate, organization, make_study, make_user_with_membership
):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.CLIENTE)
    client = authenticate(user)

    response = client.post(
        _url(study), {"file": _csv_file("nome,idade\nAna,30\n")}, format="multipart"
    )
    assert response.status_code == 403


def test_preview_allowed_for_analista(authenticate, organization, make_study, make_user_with_membership):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.post(
        _url(study), {"file": _csv_file("nome,idade\nAna,30\nBruno,25\n")}, format="multipart"
    )
    assert response.status_code == 200
    assert response.data["columns"] == ["nome", "idade"]
    assert response.data["row_count"] == 2
    assert response.data["detected_format"] == "csv"
    assert response.data["preview_rows"][0] == {"nome": "Ana", "idade": "30"}


def test_preview_scoped_to_organization(
    authenticate, organization, other_organization, make_study, make_user_with_membership
):
    other_study = make_study(other_organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    response = client.post(_url(other_study), {"file": _csv_file("a,b\n1,2\n")}, format="multipart")
    assert response.status_code == 404


def test_rejects_unsupported_extension(
    authenticate, organization, make_study, make_user_with_membership
):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    bad_file = SimpleUploadedFile("dados.txt", b"nome,idade\nAna,30\n", content_type="text/plain")
    response = client.post(_url(study), {"file": bad_file}, format="multipart")
    assert response.status_code == 400


def test_rejects_fake_xlsx_that_is_not_a_zip(
    authenticate, organization, make_study, make_user_with_membership
):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    fake = SimpleUploadedFile(
        "dados.xlsx", b"nao e um zip de verdade", content_type="application/octet-stream"
    )
    response = client.post(_url(study), {"file": fake}, format="multipart")
    assert response.status_code == 400


def test_rejects_csv_with_binary_bytes(
    authenticate, organization, make_study, make_user_with_membership
):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    fake = SimpleUploadedFile("dados.csv", b"nome,idade\n\x00\x01\x02binario", content_type="text/csv")
    response = client.post(_url(study), {"file": fake}, format="multipart")
    assert response.status_code == 400


def test_rejects_file_over_size_limit(
    authenticate, organization, make_study, make_user_with_membership, settings
):
    settings.IMPORT_MAX_FILE_SIZE_MB = 1
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    big_content = "nome,idade\n" + ("Ana,30\n" * 200000)
    response = client.post(_url(study), {"file": _csv_file(big_content)}, format="multipart")
    assert response.status_code == 400


def test_rejects_too_many_columns(
    authenticate, organization, make_study, make_user_with_membership, settings
):
    settings.IMPORT_MAX_COLUMNS = 3
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    content = "a,b,c,d,e\n1,2,3,4,5\n"
    response = client.post(_url(study), {"file": _csv_file(content)}, format="multipart")
    assert response.status_code == 400


def test_rejects_empty_file(authenticate, organization, make_study, make_user_with_membership):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    response = client.post(_url(study), {"file": _csv_file("")}, format="multipart")
    assert response.status_code == 400


def test_detects_semicolon_separator(authenticate, organization, make_study, make_user_with_membership):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    content = "nome;idade;cidade\nAna;30;Recife\nBruno;25;Natal\n"
    response = client.post(_url(study), {"file": _csv_file(content)}, format="multipart")
    assert response.status_code == 200
    assert response.data["detected_separator"] == ";"
    assert response.data["columns"] == ["nome", "idade", "cidade"]


def test_detects_latin1_encoding(authenticate, organization, make_study, make_user_with_membership):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    content = "nome,cidade\nJoão,São Paulo\n"
    response = client.post(
        _url(study), {"file": _csv_file(content, encoding="latin-1")}, format="multipart"
    )
    assert response.status_code == 200
    assert response.data["preview_rows"][0]["nome"] == "João"


def test_xlsx_preview(authenticate, organization, make_study, make_user_with_membership):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    rows = [("nome", "idade"), ("Ana", 30), ("Bruno", 25)]
    response = client.post(_url(study), {"file": _xlsx_file(rows)}, format="multipart")

    assert response.status_code == 200
    assert response.data["detected_format"] == "xlsx"
    assert response.data["columns"] == ["nome", "idade"]
    assert response.data["row_count"] == 2
    assert response.data["preview_rows"][0]["nome"] == "Ana"


def test_hash_is_stable_for_same_content(
    authenticate, organization, make_study, make_user_with_membership
):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    content = "nome,idade\nAna,30\n"
    first = client.post(_url(study), {"file": _csv_file(content)}, format="multipart")
    second = client.post(_url(study), {"file": _csv_file(content)}, format="multipart")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.data["file_hash"] == second.data["file_hash"]


def test_rejects_missing_file(authenticate, organization, make_study, make_user_with_membership):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    response = client.post(_url(study), {}, format="multipart")
    assert response.status_code == 400
