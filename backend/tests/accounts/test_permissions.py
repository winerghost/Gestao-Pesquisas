import pytest

from apps.accounts.models import Membership
from apps.accounts.permissions import get_membership, has_module_access

pytestmark = pytest.mark.django_db


def test_get_membership_returns_none_for_user_without_membership(
    organization, other_organization, make_user_with_membership
):
    user = make_user_with_membership(other_organization, role=Membership.Role.ADMIN)
    assert get_membership(user, organization) is None


def test_get_membership_returns_membership_within_same_organization(
    organization, make_user_with_membership
):
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    membership = get_membership(user, organization)
    assert membership is not None
    assert membership.organization_id == organization.id


@pytest.mark.parametrize(
    "role,module_key,minimum,expected",
    [
        (Membership.Role.ADMIN, "analytics", "full", True),
        (Membership.Role.ANALISTA, "analytics", "full", False),
        (Membership.Role.ANALISTA, "analytics", "write", True),
        (Membership.Role.PESQUISADOR, "data_management", "read", False),
        (Membership.Role.PESQUISADOR, "collection", "write", True),
        (Membership.Role.CLIENTE, "analytics", "read", True),
        (Membership.Role.CLIENTE, "analytics", "write", False),
        (Membership.Role.CLIENTE, "data_management", "read", False),
    ],
)
def test_role_module_matrix(
    organization, make_user_with_membership, role, module_key, minimum, expected
):
    user = make_user_with_membership(organization, role=role)
    assert has_module_access(user, organization, module_key, minimum) is expected


def test_user_from_other_organization_has_no_access(
    organization, other_organization, make_user_with_membership
):
    user = make_user_with_membership(other_organization, role=Membership.Role.ADMIN)
    assert has_module_access(user, organization, "analytics", "read") is False
