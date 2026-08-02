from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F

from apps.studies.models import Study

from .models import (
    DEFAULT_SPECIAL_CODES,
    Option,
    Question,
    QuestionGroup,
    QuestionnaireVersion,
    SpecialCode,
)


def is_study_published(study):
    return QuestionnaireVersion.objects.filter(study=study).exists()


def _next_order(queryset):
    last = queryset.order_by("-order").first()
    return (last.order + 1) if last else 0


def create_question(study, *, group=None, title, question_type, **fields):
    order = fields.pop("order", None)
    if order is None:
        order = _next_order(Question.objects.filter(study=study, group=group))
    return Question.objects.create(
        study=study, group=group, title=title, question_type=question_type, order=order, **fields
    )


def insert_question_after(reference_question, *, title, question_type, **fields):
    """Inserção posicional: a nova pergunta entra logo depois de reference_question."""
    with transaction.atomic():
        Question.objects.filter(
            study=reference_question.study,
            group=reference_question.group,
            order__gt=reference_question.order,
        ).update(order=F("order") + 1)
        return create_question(
            reference_question.study,
            group=reference_question.group,
            title=title,
            question_type=question_type,
            order=reference_question.order + 1,
            **fields,
        )


def update_question(question, **fields):
    if "short_name" in fields and fields["short_name"] != question.short_name:
        if is_study_published(question.study):
            raise ValidationError("short_name é imutável após a publicação do questionário.")
        new_short_name = fields["short_name"]
        if new_short_name:
            clash = (
                Question.objects.filter(study=question.study, short_name=new_short_name)
                .exclude(pk=question.pk)
                .exists()
            )
            if clash:
                raise ValidationError(
                    f"Já existe uma pergunta com short_name '{new_short_name}' neste estudo."
                )

    for field, value in fields.items():
        setattr(question, field, value)
    question.save()
    return question


def hide_question(question):
    question.hidden = True
    question.save(update_fields=["hidden", "updated_at"])
    return question


def show_question(question):
    question.hidden = False
    question.save(update_fields=["hidden", "updated_at"])
    return question


def delete_question(question):
    # TODO(passo 7): quando Response existir, bloquear a exclusão também se
    # question.responses.exists() — regra vale mesmo com o estudo em rascunho.
    if is_study_published(question.study):
        raise ValidationError(
            "Estudo já publicado: não é possível excluir a pergunta, apenas ocultar."
        )
    question.delete()


def set_column_widths(group, widths):
    total = sum(Decimal(str(v)) for v in widths.values()) if widths else Decimal("0")
    if total != Decimal("100"):
        raise ValidationError(
            f"A soma das larguras de coluna precisa ser exatamente 100% (recebido {total}%)."
        )
    group.column_widths = widths
    group.save(update_fields=["column_widths", "updated_at"])
    return group


def create_table_subquestion(group, *, title, short_name=None, **fields):
    """
    Table agrupa sub-perguntas do mesmo tipo compartilhando as mesmas
    modalidades. Se já existir alguma sub-pergunta com opções, copia o
    conjunto de modalidades para a nova — cada uma com Option própria,
    porque Response sempre referencia Question, nunca o container.
    """
    if group.kind != QuestionGroup.Kind.TABLE:
        raise ValidationError("create_table_subquestion só se aplica a grupos do tipo table.")

    existing = (
        Question.objects.filter(group=group).prefetch_related("options").order_by("order").first()
    )
    fields.setdefault("question_type", existing.question_type if existing else Question.Type.CLOSED)
    order = _next_order(Question.objects.filter(study=group.study, group=group))

    with transaction.atomic():
        sub_question = Question.objects.create(
            study=group.study, group=group, title=title, short_name=short_name, order=order, **fields
        )
        if existing:
            for option in existing.options.all():
                Option.objects.create(
                    question=sub_question,
                    label=option.label,
                    party=option.party,
                    number=option.number,
                    color=option.color,
                    order=option.order,
                    score=option.score,
                    is_valid_vote=option.is_valid_vote,
                )
        return sub_question


def apply_scale(question, scale):
    if question.question_type != Question.Type.SCALE:
        raise ValidationError("apply_scale só se aplica a perguntas do tipo escala.")

    with transaction.atomic():
        question.options.all().delete()
        question.scale = scale
        question.save(update_fields=["scale", "updated_at"])
        for scale_option in scale.options.all():
            Option.objects.create(
                question=question,
                label=scale_option.label,
                score=scale_option.value,
                order=scale_option.order,
            )
    return question


def seed_default_special_codes(study):
    for code_text in DEFAULT_SPECIAL_CODES:
        SpecialCode.objects.get_or_create(study=study, code_text=code_text)
    return SpecialCode.objects.filter(study=study).order_by("code_text")


def validate_publishable(study):
    missing = list(
        Question.objects.filter(
            study=study, hidden=False, short_name__isnull=True
        ).values_list("title", flat=True)
    )
    if missing:
        raise ValidationError(
            "As perguntas visíveis precisam de short_name antes de publicar: " + "; ".join(missing)
        )


def _serialize_snapshot(study):
    groups = [
        {
            "id": str(g["id"]),
            "parent_group_id": str(g["parent_group_id"]) if g["parent_group_id"] else None,
            "kind": g["kind"],
            "label": g["label"],
            "name": g["name"],
            "order": g["order"],
            "column_widths": g["column_widths"],
            "hidden": g["hidden"],
        }
        for g in QuestionGroup.objects.filter(study=study).values(
            "id", "parent_group_id", "kind", "label", "name", "order", "column_widths", "hidden"
        )
    ]

    questions = []
    for question in Question.objects.filter(study=study).prefetch_related("options"):
        questions.append(
            {
                "id": str(question.id),
                "group_id": str(question.group_id) if question.group_id else None,
                "title": question.title,
                "short_name": question.short_name,
                "question_type": question.question_type,
                "answer_mode": question.answer_mode,
                "order": question.order,
                "hidden": question.hidden,
                "required": question.required,
                "base_calculo": question.base_calculo,
                "default_chart_type": question.default_chart_type,
                "is_cut_variable": question.is_cut_variable,
                "multiple": question.multiple,
                "multiple_max": question.multiple_max,
                "ranked": question.ranked,
                "config": question.config,
                "options": [
                    {
                        "id": str(option.id),
                        "label": option.label,
                        "party": option.party,
                        "number": option.number,
                        "color": option.color,
                        "order": option.order,
                        "score": str(option.score) if option.score is not None else None,
                        "is_valid_vote": option.is_valid_vote,
                    }
                    for option in question.options.all()
                ],
            }
        )

    return {"groups": groups, "questions": questions}


def publish_questionnaire(study):
    validate_publishable(study)
    with transaction.atomic():
        last_version = (
            QuestionnaireVersion.objects.filter(study=study).order_by("-version_number").first()
        )
        version_number = (last_version.version_number + 1) if last_version else 1
        version = QuestionnaireVersion.objects.create(
            study=study,
            version_number=version_number,
            snapshot=_serialize_snapshot(study),
        )
        study.status = Study.Status.PUBLISHED
        study.save(update_fields=["status", "updated_at"])
    return version
