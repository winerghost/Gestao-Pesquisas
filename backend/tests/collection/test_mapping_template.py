import pytest

from apps.accounts.models import Membership
from apps.collection.models import ImportMappingTemplate

pytestmark = pytest.mark.django_db


def _url(study):
    return f"/api/studies/{study.id}/collection/import/mapping-template/"


def test_get_returns_empty_mapping_when_nothing_saved(
    authenticate, organization, make_study, make_user_with_membership
):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.get(_url(study))
    assert response.status_code == 200
    assert response.data["mapping"] == {}


def test_put_saves_mapping(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    make_question(study, short_name="voto_presidente")
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.put(
        _url(study), {"mapping": {"Voto Presidente": "voto_presidente"}}, format="json"
    )
    assert response.status_code == 200
    assert response.data["mapping"] == {"Voto Presidente": "voto_presidente"}
    assert ImportMappingTemplate.objects.filter(study=study).count() == 1


def test_put_twice_updates_instead_of_duplicating(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    make_question(study, short_name="voto_presidente")
    make_question(study, short_name="sexo")
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    client.put(_url(study), {"mapping": {"Voto Presidente": "voto_presidente"}}, format="json")
    response = client.put(
        _url(study),
        {"mapping": {"Voto Presidente": "voto_presidente", "Sexo": "sexo"}},
        format="json",
    )

    assert response.status_code == 200
    assert ImportMappingTemplate.objects.filter(study=study).count() == 1
    assert ImportMappingTemplate.objects.get(study=study).mapping == {
        "Voto Presidente": "voto_presidente",
        "Sexo": "sexo",
    }


def test_put_rejects_unknown_short_name(
    authenticate, organization, make_study, make_user_with_membership
):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.put(
        _url(study), {"mapping": {"Coluna X": "nao_existe"}}, format="json"
    )
    assert response.status_code == 400
    assert not ImportMappingTemplate.objects.filter(study=study).exists()


def test_put_allows_null_to_ignore_column(
    authenticate, organization, make_study, make_user_with_membership
):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.put(_url(study), {"mapping": {"Coluna Irrelevante": None}}, format="json")
    assert response.status_code == 200
    assert response.data["mapping"] == {"Coluna Irrelevante": None}


def test_mapping_template_requires_import_access(
    authenticate, organization, make_study, make_user_with_membership
):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.PESQUISADOR)
    client = authenticate(user)

    response = client.put(_url(study), {"mapping": {"a": None}}, format="json")
    assert response.status_code == 403


def test_mapping_template_scoped_to_organization(
    authenticate, organization, other_organization, make_study, make_user_with_membership
):
    other_study = make_study(other_organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    response = client.get(_url(other_study))
    assert response.status_code == 404
