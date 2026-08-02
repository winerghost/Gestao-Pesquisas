import pytest

from apps.accounts.models import Membership
from apps.questionnaire.models import DEFAULT_SPECIAL_CODES, SpecialCode

pytestmark = pytest.mark.django_db


def test_seed_default_special_codes_creates_expected_list(
    authenticate, organization, make_study, make_user_with_membership
):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.post(f"/api/studies/{study.id}/questionnaire/special-codes/seed-defaults/")
    assert response.status_code == 201
    codes = set(SpecialCode.objects.filter(study=study).values_list("code_text", flat=True))
    assert codes == set(DEFAULT_SPECIAL_CODES)


def test_seeding_twice_does_not_duplicate(
    authenticate, organization, make_study, make_user_with_membership
):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    client.post(f"/api/studies/{study.id}/questionnaire/special-codes/seed-defaults/")
    client.post(f"/api/studies/{study.id}/questionnaire/special-codes/seed-defaults/")

    assert SpecialCode.objects.filter(study=study).count() == len(DEFAULT_SPECIAL_CODES)


def test_special_code_editable_per_study(
    authenticate, organization, make_study, make_user_with_membership
):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.post(
        f"/api/studies/{study.id}/questionnaire/special-codes/", {"code_text": "S/R"}, format="json"
    )
    assert response.status_code == 201
    assert SpecialCode.objects.filter(study=study, code_text="S/R").exists()
