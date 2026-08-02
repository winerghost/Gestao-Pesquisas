import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.accounts.models import Membership
from apps.analytics.models import Aggregate
from apps.collection.models import ImportBatch
from apps.questionnaire.models import Option, Question

pytestmark = pytest.mark.django_db


def _csv_file(content, filename="dados.csv"):
    return SimpleUploadedFile(filename, content.encode("utf-8"), content_type="text/csv")


def _commit_url(study):
    return f"/api/studies/{study.id}/collection/import/commit/"


def _revert_url(study, batch):
    return f"/api/studies/{study.id}/collection/import/batches/{batch.id}/revert/"


def test_commit_triggers_aggregate_refresh(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    question = make_question(study, short_name="voto", question_type=Question.Type.CLOSED)
    silva = Option.objects.create(question=question, label="Silva", order=0)
    Option.objects.create(question=question, label="Souza", order=1)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    content = "Voto\nSilva\nSilva\n"
    response = client.post(
        _commit_url(study),
        {"file": _csv_file(content), "mapping": json.dumps({"Voto": "voto"})},
        format="multipart",
    )
    assert response.status_code == 201

    aggregate = Aggregate.objects.get(
        question=question, base=Aggregate.Base.TOTAL, metric=Aggregate.Metric.FREQUENCY
    )
    assert aggregate.sample_size == 2
    silva_item = next(item for item in aggregate.data if item["option_id"] == str(silva.id))
    assert silva_item["count"] == 2
    assert silva_item["percentage"] == "100.00"
    assert aggregate.source_batch_id == ImportBatch.objects.get(study=study).id


def test_revert_triggers_aggregate_refresh_back_to_zero(
    authenticate, organization, make_study, make_user_with_membership, make_question
):
    study = make_study(organization)
    question = make_question(study, short_name="voto", question_type=Question.Type.CLOSED)
    Option.objects.create(question=question, label="Silva", order=0)
    user = make_user_with_membership(organization, role=Membership.Role.ANALISTA)
    client = authenticate(user)

    content = "Voto\nSilva\n"
    commit_response = client.post(
        _commit_url(study),
        {"file": _csv_file(content), "mapping": json.dumps({"Voto": "voto"})},
        format="multipart",
    )
    batch = ImportBatch.objects.get(pk=commit_response.data["id"])

    aggregate = Aggregate.objects.get(question=question, base=Aggregate.Base.TOTAL)
    assert aggregate.sample_size == 1

    client.post(_revert_url(study, batch))

    aggregate.refresh_from_db()
    assert aggregate.sample_size == 0
