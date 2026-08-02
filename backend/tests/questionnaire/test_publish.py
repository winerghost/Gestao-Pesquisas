import pytest

from apps.accounts.models import Membership
from apps.questionnaire.models import QuestionnaireVersion
from apps.studies.models import Study

pytestmark = pytest.mark.django_db


def _publish_url(study):
    return f"/api/studies/{study.id}/questionnaire/publish/"


def test_publish_blocks_when_visible_question_missing_short_name(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    make_question(study, title="Pergunta sem short_name")
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.post(_publish_url(study))
    assert response.status_code == 400
    assert not QuestionnaireVersion.objects.filter(study=study).exists()


def test_publish_ignores_hidden_questions_missing_short_name(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    make_question(study, title="Visível", short_name="q1")
    make_question(study, title="Oculta sem short_name", hidden=True)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.post(_publish_url(study))
    assert response.status_code == 201


def test_publish_creates_version_and_marks_study_published(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    make_question(study, short_name="q1")
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    response = client.post(_publish_url(study))
    assert response.status_code == 201
    assert response.data["version_number"] == 1

    study.refresh_from_db()
    assert study.status == Study.Status.PUBLISHED

    version = QuestionnaireVersion.objects.get(study=study, version_number=1)
    assert version.snapshot["questions"][0]["short_name"] == "q1"


def test_publishing_twice_increments_version_number(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    make_question(study, short_name="q1")
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    first = client.post(_publish_url(study))
    second = client.post(_publish_url(study))

    assert first.data["version_number"] == 1
    assert second.data["version_number"] == 2
    assert QuestionnaireVersion.objects.filter(study=study).count() == 2


def test_publish_requires_write_access(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    make_question(study, short_name="q1")
    user = make_user_with_membership(organization, role=Membership.Role.CLIENTE)
    client = authenticate(user)

    response = client.post(_publish_url(study))
    assert response.status_code == 403
