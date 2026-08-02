import pytest

pytestmark = pytest.mark.django_db


def test_list_only_returns_studies_from_users_organizations(
    api_client, make_token, organization, other_organization, make_user_with_membership, make_study
):
    user = make_user_with_membership(organization)
    make_study(organization, name="Estudo da minha organização")
    make_study(other_organization, name="Estudo de outra organização")

    token = make_token(sub=user.id, email=user.email)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = api_client.get("/api/studies/")

    assert response.status_code == 200
    names = {item["name"] for item in response.data["results"]}
    assert names == {"Estudo da minha organização"}


def test_list_empty_when_user_has_no_membership(api_client, make_token, organization, make_study):
    import uuid

    make_study(organization, name="Estudo qualquer")
    token = make_token(sub=uuid.uuid4(), email="sem-membership@example.com")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = api_client.get("/api/studies/")

    assert response.status_code == 200
    assert response.data["results"] == []


def test_list_requires_authentication(api_client):
    response = api_client.get("/api/studies/")
    assert response.status_code == 401
