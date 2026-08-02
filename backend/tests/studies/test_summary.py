import uuid

import pytest

from apps.accounts.models import Membership
from apps.studies.models import Study

pytestmark = pytest.mark.django_db


def _authenticate(api_client, make_token, user):
    token = make_token(sub=user.id, email=user.email)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")


def test_summary_matches_contract_shape(
    api_client, make_token, organization, make_user_with_membership, make_study
):
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    study = make_study(organization)
    _authenticate(api_client, make_token, user)

    response = api_client.get(f"/api/studies/{study.id}/summary/")

    assert response.status_code == 200
    data = response.data
    assert set(data.keys()) == {
        "id",
        "name",
        "status",
        "created_at",
        "updated_at",
        "modules",
        "actions",
    }
    assert len(data["modules"]) == 4

    steps = {m["step"]: m for m in data["modules"]}
    assert steps[1]["key"] == "questionnaire"
    assert steps[1]["metric_label"] == "perguntas"
    assert "hidden_count" in steps[1]
    assert steps[2]["key"] == "collection"
    assert steps[2]["metric_label"] == "respostas"
    assert steps[3]["key"] == "data_management"
    assert steps[3]["metric_label"] == "inconsistências"
    assert steps[4]["key"] == "analysis"
    assert steps[4]["metric_label"] == "visões"

    assert set(data["actions"].keys()) == {"can_test", "can_publish", "can_download"}


def test_summary_404_for_study_of_other_organization(
    api_client, make_token, organization, other_organization, make_user_with_membership, make_study
):
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    study_from_other_org = make_study(other_organization)
    _authenticate(api_client, make_token, user)

    response = api_client.get(f"/api/studies/{study_from_other_org.id}/summary/")
    assert response.status_code == 404


def test_summary_requires_authentication(api_client, organization, make_study):
    study = make_study(organization)
    response = api_client.get(f"/api/studies/{study.id}/summary/")
    assert response.status_code == 401


def test_summary_404_for_nonexistent_study(api_client, make_token, organization, make_user_with_membership):
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    _authenticate(api_client, make_token, user)

    response = api_client.get(f"/api/studies/{uuid.uuid4()}/summary/")
    assert response.status_code == 404


@pytest.mark.parametrize(
    "role,expected",
    [
        (Membership.Role.ADMIN, True),
        (Membership.Role.ANALISTA, True),
        (Membership.Role.PESQUISADOR, False),
        (Membership.Role.CLIENTE, False),
    ],
)
def test_actions_follow_questionnaire_write_access(
    api_client, make_token, organization, make_user_with_membership, make_study, role, expected
):
    user = make_user_with_membership(organization, role=role)
    study = make_study(organization)
    _authenticate(api_client, make_token, user)

    response = api_client.get(f"/api/studies/{study.id}/summary/")

    assert response.data["actions"]["can_test"] is expected
    assert response.data["actions"]["can_publish"] is expected
    assert response.data["actions"]["can_download"] is expected


def test_questionnaire_module_is_always_enabled(
    api_client, make_token, organization, make_user_with_membership, make_study
):
    user = make_user_with_membership(organization, role=Membership.Role.CLIENTE)
    study = make_study(organization, status=Study.Status.DRAFT)
    _authenticate(api_client, make_token, user)

    response = api_client.get(f"/api/studies/{study.id}/summary/")
    modules = {m["step"]: m for m in response.data["modules"]}
    assert modules[1]["enabled"] is True


def test_collection_module_enabled_only_when_study_is_published(
    api_client, make_token, organization, make_user_with_membership, make_study
):
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)

    draft_study = make_study(organization, status=Study.Status.DRAFT)
    _authenticate(api_client, make_token, user)
    response = api_client.get(f"/api/studies/{draft_study.id}/summary/")
    assert response.data["modules"][1]["enabled"] is False

    published_study = make_study(organization, status=Study.Status.PUBLISHED)
    response = api_client.get(f"/api/studies/{published_study.id}/summary/")
    modules = {m["step"]: m for m in response.data["modules"]}
    assert modules[2]["enabled"] is True


def test_data_management_module_has_no_documented_gate_and_stays_enabled(
    api_client, make_token, organization, make_user_with_membership, make_study
):
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    study = make_study(organization, status=Study.Status.DRAFT)
    _authenticate(api_client, make_token, user)

    response = api_client.get(f"/api/studies/{study.id}/summary/")
    modules = {m["step"]: m for m in response.data["modules"]}
    assert modules[3]["enabled"] is True


def test_analysis_module_disabled_until_response_model_exists(
    api_client, make_token, organization, make_user_with_membership, make_study
):
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    study = make_study(organization, status=Study.Status.PUBLISHED)
    _authenticate(api_client, make_token, user)

    response = api_client.get(f"/api/studies/{study.id}/summary/")
    modules = {m["step"]: m for m in response.data["modules"]}
    assert modules[4]["enabled"] is False
