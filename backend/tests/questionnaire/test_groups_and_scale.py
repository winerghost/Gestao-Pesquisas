import pytest
from django.core.exceptions import ValidationError

from apps.accounts.models import Membership
from apps.questionnaire import services
from apps.questionnaire.models import Option, Question, QuestionGroup

pytestmark = pytest.mark.django_db


def test_column_widths_must_sum_to_100(organization, make_study, make_question_group):
    study = make_study(organization)
    group = make_question_group(study, kind=QuestionGroup.Kind.MATRIX)

    with pytest.raises(ValidationError):
        services.set_column_widths(group, {"a": 40, "b": 40})

    services.set_column_widths(group, {"a": 60, "b": 40})
    group.refresh_from_db()
    assert group.column_widths == {"a": 60, "b": 40}


def test_column_widths_endpoint_rejects_wrong_sum(
    authenticate, organization, make_study, make_user_with_membership, make_question_group
):
    study = make_study(organization)
    group = make_question_group(study, kind=QuestionGroup.Kind.MATRIX)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    url = f"/api/studies/{study.id}/questionnaire/question-groups/{group.id}/"
    response = client.patch(url, {"column_widths": {"a": 30, "b": 30}}, format="json")
    assert response.status_code == 400


def test_table_subquestion_copies_existing_options(organization, make_study, make_question_group):
    study = make_study(organization)
    group = make_question_group(study, kind=QuestionGroup.Kind.TABLE)
    first = services.create_table_subquestion(group, title="Linha 1", question_type=Question.Type.CLOSED)
    Option.objects.create(question=first, label="Ótimo", order=0)
    Option.objects.create(question=first, label="Ruim", order=1)

    second = services.create_table_subquestion(group, title="Linha 2")

    assert second.question_type == Question.Type.CLOSED
    assert {o.label for o in second.options.all()} == {"Ótimo", "Ruim"}
    # opções são cópias independentes, não compartilhadas (Response referencia Question)
    assert set(second.options.values_list("id", flat=True)).isdisjoint(
        set(first.options.values_list("id", flat=True))
    )


def test_apply_scale_materializes_options(
    authenticate, organization, make_study, make_user_with_membership, make_question, make_scale
):
    study = make_study(organization)
    question = make_question(study, question_type=Question.Type.SCALE)
    scale = make_scale(organization, options=[("Discordo totalmente", 1), ("Concordo totalmente", 5)])
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    url = f"/api/studies/{study.id}/questionnaire/questions/{question.id}/apply-scale/"
    response = client.post(url, {"scale_id": str(scale.id)}, format="json")

    assert response.status_code == 200
    question.refresh_from_db()
    assert question.scale_id == scale.id
    options = list(question.options.order_by("order"))
    assert [o.label for o in options] == ["Discordo totalmente", "Concordo totalmente"]
    assert [o.score for o in options] == [1, 5]


def test_apply_scale_from_other_organization_is_rejected(
    authenticate, organization, other_organization, make_study, make_user_with_membership, make_question, make_scale
):
    study = make_study(organization)
    question = make_question(study, question_type=Question.Type.SCALE)
    foreign_scale = make_scale(other_organization)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    url = f"/api/studies/{study.id}/questionnaire/questions/{question.id}/apply-scale/"
    response = client.post(url, {"scale_id": str(foreign_scale.id)}, format="json")
    assert response.status_code == 404
