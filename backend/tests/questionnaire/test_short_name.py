import pytest

from apps.accounts.models import Membership
from apps.questionnaire.models import Question

pytestmark = pytest.mark.django_db


def _questions_url(study):
    return f"/api/studies/{study.id}/questionnaire/questions/"


def test_multiple_questions_can_have_blank_short_name(organization, make_study, make_question):
    study = make_study(organization)
    make_question(study, title="Pergunta 1")
    make_question(study, title="Pergunta 2")
    assert Question.objects.filter(study=study, short_name__isnull=True).count() == 2


def test_short_name_unique_per_study(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    make_question(study, short_name="voto_presidente")
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.post(
        _questions_url(study),
        {
            "title": "Outra pergunta",
            "question_type": Question.Type.CLOSED,
            "short_name": "voto_presidente",
        },
    )
    assert response.status_code == 400


def test_short_name_is_immutable_after_publish(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    question = make_question(study, short_name="voto_presidente")
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    publish_response = client.post(f"/api/studies/{study.id}/questionnaire/publish/")
    assert publish_response.status_code == 201

    response = client.patch(
        f"{_questions_url(study)}{question.id}/", {"short_name": "outro_nome"}, format="json"
    )
    assert response.status_code == 400
    question.refresh_from_db()
    assert question.short_name == "voto_presidente"


def test_short_name_can_change_before_publish(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    question = make_question(study, short_name="rascunho")
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.patch(
        f"{_questions_url(study)}{question.id}/", {"short_name": "final"}, format="json"
    )
    assert response.status_code == 200
    assert response.data["short_name"] == "final"
