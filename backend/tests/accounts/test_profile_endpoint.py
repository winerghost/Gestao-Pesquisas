import pytest

from apps.accounts.models import Membership, User

pytestmark = pytest.mark.django_db


def test_me_returns_own_memberships_only(
    api_client, make_token, organization, other_organization, make_user_with_membership
):
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    make_user_with_membership(other_organization, role=Membership.Role.ADMIN)

    token = make_token(sub=user.id, email=user.email)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = api_client.get("/api/accounts/me/")

    assert response.status_code == 200
    org_ids = {m["organization_id"] for m in response.data["memberships"]}
    assert str(organization.id) in org_ids
    assert str(other_organization.id) not in org_ids
    assert len(response.data["memberships"]) == 1


def test_me_reflects_multiple_memberships_across_organizations(
    api_client, make_token, organization, other_organization
):
    user = User.objects.create(email="multi@example.com")
    Membership.objects.create(user=user, organization=organization, role=Membership.Role.ANALISTA)
    Membership.objects.create(
        user=user, organization=other_organization, role=Membership.Role.CLIENTE
    )

    token = make_token(sub=user.id, email=user.email)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = api_client.get("/api/accounts/me/")

    roles = {m["organization_id"]: m["role"] for m in response.data["memberships"]}
    assert roles[str(organization.id)] == Membership.Role.ANALISTA
    assert roles[str(other_organization.id)] == Membership.Role.CLIENTE
