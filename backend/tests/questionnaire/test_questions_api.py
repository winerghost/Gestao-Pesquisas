import pytest

from apps.accounts.models import Membership
from apps.questionnaire.models import Question

pytestmark = pytest.mark.django_db


def _questions_url(study):
    return f"/api/studies/{study.id}/questionnaire/questions/"


def test_create_question_requires_write_access(
    authenticate, organization, make_study, make_user_with_membership
):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.PESQUISADOR)
    client = authenticate(user)

    response = client.post(
        _questions_url(study), {"title": "Em quem vai votar?", "question_type": Question.Type.CLOSED}
    )
    assert response.status_code == 403


def test_create_question_succeeds_for_analista(
    authenticate, organization, make_study, make_user_with_membership
):
    study = make_study(organization)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.post(
        _questions_url(study), {"title": "Em quem vai votar?", "question_type": Question.Type.CLOSED}
    )
    assert response.status_code == 201
    assert response.data["title"] == "Em quem vai votar?"
    assert response.data["hidden"] is False


def test_list_questions_scoped_to_study(
    authenticate, organization, other_organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    other_study = make_study(other_organization)
    make_question(study, title="Da minha organização")
    make_question(other_study, title="De outra organização")

    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    response = client.get(_questions_url(study))
    assert response.status_code == 200
    titles = {q["title"] for q in response.data["results"]}
    assert titles == {"Da minha organização"}


def test_list_questions_for_study_of_other_organization_returns_404(
    authenticate, organization, other_organization, make_study, make_user_with_membership
):
    other_study = make_study(other_organization)
    user = make_user_with_membership(organization, role=Membership.Role.ADMIN)
    client = authenticate(user)

    response = client.get(_questions_url(other_study))
    assert response.status_code == 404


def test_title_is_always_editable(authenticate, organization, make_study, make_user_with_membership, make_question):
    study = make_study(organization)
    question = make_question(study, title="Título original")
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.patch(
        f"{_questions_url(study)}{question.id}/", {"title": "Título editado"}, format="json"
    )
    assert response.status_code == 200
    assert response.data["title"] == "Título editado"


def test_hidden_field_is_not_writable_via_patch(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    question = make_question(study)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.patch(f"{_questions_url(study)}{question.id}/", {"hidden": True}, format="json")
    assert response.status_code == 200
    question.refresh_from_db()
    assert question.hidden is False


def test_hide_and_show_endpoints(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    question = make_question(study)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.post(f"{_questions_url(study)}{question.id}/hide/")
    assert response.status_code == 200
    assert response.data["hidden"] is True
    question.refresh_from_db()
    assert question.hidden is True

    response = client.post(f"{_questions_url(study)}{question.id}/show/")
    assert response.status_code == 200
    assert response.data["hidden"] is False


def test_delete_question_allowed_before_publish(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    question = make_question(study)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.delete(f"{_questions_url(study)}{question.id}/")
    assert response.status_code == 204
    assert not Question.objects.filter(pk=question.id).exists()


def test_delete_question_blocked_after_publish(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    question = make_question(study, short_name="q1")
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    publish_response = client.post(f"/api/studies/{study.id}/questionnaire/publish/")
    assert publish_response.status_code == 201

    response = client.delete(f"{_questions_url(study)}{question.id}/")
    assert response.status_code == 400
    assert Question.objects.filter(pk=question.id).exists()


def test_question_group_must_belong_to_same_study(
    authenticate, organization, other_organization, make_study, make_user_with_membership, make_question_group
):
    study = make_study(organization)
    other_study = make_study(other_organization)
    foreign_group = make_question_group(other_study)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    response = client.post(
        _questions_url(study),
        {
            "title": "Pergunta com grupo de outro estudo",
            "question_type": Question.Type.CLOSED,
            "group": str(foreign_group.id),
        },
    )
    assert response.status_code == 400
    assert "group" in response.data
