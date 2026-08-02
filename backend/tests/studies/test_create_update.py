import pytest

from apps.accounts.models import Membership
from apps.studies.models import Study

pytestmark = pytest.mark.django_db


def _list_url():
    return "/api/studies/"


def _detail_url(study):
    return f"/api/studies/{study.id}/"


@pytest.mark.parametrize(
    "role,expected_status",
    [
        (Membership.Role.ADMIN, 201),
        (Membership.Role.ANALISTA, 201),
        (Membership.Role.PESQUISADOR, 403),
        (Membership.Role.CLIENTE, 403),
    ],
)
def test_create_study_permission_by_role(
    authenticate, organization, make_user_with_membership, role, expected_status
):
    user = make_user_with_membership(organization, role=role)
    client = authenticate(user)

    response = client.post(_list_url(), {"name": "Eleição 2026"}, format="json")
    assert response.status_code == expected_status
    if expected_status == 201:
        assert response.data["name"] == "Eleição 2026"
        study = Study.objects.get(pk=response.data["id"])
        assert study.organization_id == organization.id
        assert study.status == Study.Status.DRAFT


def test_create_study_ignores_organization_in_payload(
    authenticate, organization, other_organization, make_user_with_membership
):
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    response = client.post(
        _list_url(),
        {"name": "Eleição 2026", "organization": str(other_organization.id)},
        format="json",
    )
    assert response.status_code == 201
    study = Study.objects.get(pk=response.data["id"])
    assert study.organization_id == organization.id  # nunca a organização do payload


def test_create_study_fails_without_any_membership(authenticate, make_user_with_membership, organization):
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    Membership.objects.filter(user=user).delete()
    client = authenticate(user)

    response = client.post(_list_url(), {"name": "Eleição 2026"}, format="json")
    assert response.status_code == 400


def test_create_study_fails_with_multiple_memberships(
    authenticate, organization, other_organization, make_user_with_membership
):
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    Membership.objects.create(user=user, organization=other_organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    response = client.post(_list_url(), {"name": "Eleição 2026"}, format="json")
    assert response.status_code == 400


@pytest.mark.parametrize(
    "role,expected_status",
    [
        (Membership.Role.ADMIN, 200),
        (Membership.Role.ANALISTA, 200),
        (Membership.Role.PESQUISADOR, 403),
        (Membership.Role.CLIENTE, 403),
    ],
)
def test_patch_study_permission_by_role(
    authenticate, organization, make_study, make_user_with_membership, role, expected_status
):
    study = make_study(organization, name="Antigo")
    user = make_user_with_membership(organization, role=role)
    client = authenticate(user)

    response = client.patch(_detail_url(study), {"name": "Novo nome"}, format="json")
    assert response.status_code == expected_status
    study.refresh_from_db()
    if expected_status == 200:
        assert study.name == "Novo nome"
    else:
        assert study.name == "Antigo"


def test_patch_study_cannot_change_status(authenticate, organization, make_study, make_user_with_membership):
    study = make_study(organization, status=Study.Status.DRAFT)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    response = client.patch(_detail_url(study), {"status": "published"}, format="json")
    assert response.status_code == 200
    study.refresh_from_db()
    assert study.status == Study.Status.DRAFT  # status é read-only neste endpoint


def test_patch_study_scoped_to_organization(
    authenticate, organization, other_organization, make_study, make_user_with_membership
):
    other_study = make_study(other_organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    response = client.patch(_detail_url(other_study), {"name": "Invasão"}, format="json")
    assert response.status_code == 404
