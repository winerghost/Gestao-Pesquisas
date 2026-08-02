import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from django.conf import settings

from apps.accounts.models import User

pytestmark = pytest.mark.django_db


def test_valid_token_creates_user_on_first_request(api_client, make_token):
    user_id = uuid.uuid4()
    token = make_token(sub=user_id, email="nova@example.com")

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = api_client.get("/api/accounts/me/")

    assert response.status_code == 200
    assert response.data["email"] == "nova@example.com"
    assert User.objects.filter(id=user_id).exists()


def test_second_request_reuses_same_local_user(api_client, make_token):
    user_id = uuid.uuid4()
    token = make_token(sub=user_id, email="repete@example.com")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    api_client.get("/api/accounts/me/")
    api_client.get("/api/accounts/me/")

    assert User.objects.filter(id=user_id).count() == 1


def test_email_change_in_token_syncs_local_user(api_client, make_token):
    user_id = uuid.uuid4()
    token_old = make_token(sub=user_id, email="antigo@example.com")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_old}")
    api_client.get("/api/accounts/me/")

    token_new = make_token(sub=user_id, email="novo@example.com")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_new}")
    response = api_client.get("/api/accounts/me/")

    assert response.data["email"] == "novo@example.com"
    assert User.objects.get(id=user_id).email == "novo@example.com"


def test_expired_token_is_rejected(api_client, make_token):
    token = make_token(
        sub=uuid.uuid4(), email="x@example.com", exp_delta=timedelta(seconds=-10)
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = api_client.get("/api/accounts/me/")
    assert response.status_code == 401


def test_token_without_sub_is_rejected(api_client):
    payload = {
        "email": "sem-sub@example.com",
        "aud": "authenticated",
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
    }
    token = jwt.encode(payload, settings.SUPABASE_JWT_SECRET, algorithm="HS256")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = api_client.get("/api/accounts/me/")
    assert response.status_code == 401


def test_wrong_secret_is_rejected(api_client):
    payload = {
        "sub": str(uuid.uuid4()),
        "email": "x@example.com",
        "aud": "authenticated",
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
    }
    token = jwt.encode(payload, "chave-errada", algorithm="HS256")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = api_client.get("/api/accounts/me/")
    assert response.status_code == 401


def test_missing_token_is_unauthorized(api_client):
    response = api_client.get("/api/accounts/me/")
    assert response.status_code == 401


def test_missing_audience_is_rejected(api_client):
    payload = {
        "sub": str(uuid.uuid4()),
        "email": "x@example.com",
        "iss": settings.SUPABASE_JWT_ISSUER,
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
    }
    token = jwt.encode(payload, settings.SUPABASE_JWT_SECRET, algorithm="HS256")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = api_client.get("/api/accounts/me/")
    assert response.status_code == 401


def test_wrong_audience_is_rejected(api_client, make_token):
    token = make_token(sub=uuid.uuid4(), email="x@example.com", aud="anon")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = api_client.get("/api/accounts/me/")
    assert response.status_code == 401


def test_missing_issuer_is_rejected(api_client):
    payload = {
        "sub": str(uuid.uuid4()),
        "email": "x@example.com",
        "aud": "authenticated",
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
    }
    token = jwt.encode(payload, settings.SUPABASE_JWT_SECRET, algorithm="HS256")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = api_client.get("/api/accounts/me/")
    assert response.status_code == 401


def test_issuer_from_another_project_is_rejected(api_client, make_token):
    token = make_token(
        sub=uuid.uuid4(),
        email="x@example.com",
        iss="https://outro-projeto.supabase.co/auth/v1",
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = api_client.get("/api/accounts/me/")
    assert response.status_code == 401
