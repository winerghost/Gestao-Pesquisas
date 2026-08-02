import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from django.conf import settings
from rest_framework.test import APIClient

from apps.accounts.models import Membership, Organization, User
from apps.questionnaire.models import Question, QuestionGroup, Scale, ScaleOption
from apps.studies.models import Study


@pytest.fixture
def api_client():
    return APIClient()


def _make_token(sub, email, exp_delta=timedelta(hours=1), **extra_claims):
    payload = {
        "sub": str(sub),
        "email": email,
        "aud": "authenticated",
        "iss": settings.SUPABASE_JWT_ISSUER,
        "exp": datetime.now(timezone.utc) + exp_delta,
        **extra_claims,
    }
    return jwt.encode(payload, settings.SUPABASE_JWT_SECRET, algorithm="HS256")


@pytest.fixture
def make_token():
    """Emite um JWT no formato do Supabase, assinado com o segredo de teste."""
    return _make_token


@pytest.fixture
def organization(db):
    return Organization.objects.create(name="Instituto Alfa")


@pytest.fixture
def other_organization(db):
    return Organization.objects.create(name="Instituto Beta")


@pytest.fixture
def make_user_with_membership(db):
    def _make(organization, role=Membership.Role.ANALISTA, email=None):
        user_id = uuid.uuid4()
        email = email or f"{user_id}@example.com"
        user = User.objects.create(id=user_id, email=email)
        Membership.objects.create(user=user, organization=organization, role=role)
        return user

    return _make


@pytest.fixture
def make_study(db):
    def _make(organization, name="Estudo de teste", status=Study.Status.DRAFT, **kwargs):
        return Study.objects.create(organization=organization, name=name, status=status, **kwargs)

    return _make


@pytest.fixture
def authenticate(api_client, make_token):
    def _authenticate(user):
        token = make_token(sub=user.id, email=user.email)
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return api_client

    return _authenticate


@pytest.fixture
def make_question(db):
    def _make(study, group=None, title="Pergunta de teste", question_type=Question.Type.CLOSED, **kwargs):
        return Question.objects.create(
            study=study, group=group, title=title, question_type=question_type, **kwargs
        )

    return _make


@pytest.fixture
def make_question_group(db):
    def _make(study, kind=QuestionGroup.Kind.TABLE, label="Grupo de teste", name="grupo_teste", **kwargs):
        return QuestionGroup.objects.create(study=study, kind=kind, label=label, name=name, **kwargs)

    return _make


@pytest.fixture
def make_scale(db):
    def _make(organization, name="Escala de teste", options=None):
        scale = Scale.objects.create(organization=organization, name=name)
        for idx, (label, value) in enumerate(options or [("Discordo", 1), ("Concordo", 2)]):
            ScaleOption.objects.create(scale=scale, label=label, value=value, order=idx)
        return scale

    return _make
