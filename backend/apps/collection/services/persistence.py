"""
Persistência do ImportBatch, Respondent e Response (ver CLAUDE.md > Módulo 2,
passo 7 do pipeline) e reversão de lote.

Reaproveita o parser e as mesmas checagens de domínio do dry-run (passo 6):
uma linha só vira Respondent/Response se passar exatamente pela mesma
validação já exposta em services/dry_run.py. Linha com erro nunca entra no
banco (ver CLAUDE.md > "Regras estatísticas obrigatórias" #2) — fica só no
error_report do lote.

Múltipla escolha chega em colunas separadas por opção (uma coluna por
candidato, indicador binário 1/0 na célula — ver services/mapping.py e
services/dry_run.py). Cada opção marcada vira uma Response própria, com
raw_value preservando o indicador literal da célula e option já resolvido
pelo mapeamento (não precisa de auto-criação de Option aqui: a validação do
mapeamento em services/mapping.py já garante que option_label existe).

Fora do escopo deste passo (ver CLAUDE.md > "Decisões pendentes"):
- Respostas ordenadas (rank de importância dentro da múltipla): `Response.rank`
  fica sempre nulo por este pipeline.
"""
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.questionnaire.models import Option, Question, QuestionnaireVersion, SpecialCode

from . import importer as importer_services
from .dry_run import _evaluate_option_group, _resolve_questions, _validate_value_for_question
from .mapping import get_mapping_template, normalize_mapping_entries
from ..models import ImportBatch, Respondent, Response

MAX_ERRORS_STORED = 500


def _resolve_numeric_value(question, value):
    if question.question_type == Question.Type.NUMBER:
        try:
            return Decimal(value.replace(",", "."))
        except InvalidOperation:
            return None
    if question.question_type == Question.Type.SCALE and question.scale_id:
        scale_option = next((so for so in question.scale.options.all() if so.label == value), None)
        return scale_option.value if scale_option else None
    return None


@transaction.atomic
def persist_import_batch(study, uploaded_file, *, mapping=None, user=None):
    if mapping is None:
        mapping = get_mapping_template(study)
    if not mapping:
        raise ValidationError("Nenhum mapeamento de colunas informado nem salvo para este estudo.")

    ext = importer_services.validate_extension(uploaded_file.name)
    importer_services.validate_size(uploaded_file)
    importer_services.validate_real_format(uploaded_file, ext)

    file_hash = importer_services.compute_file_hash(uploaded_file)

    # Checagem amigável antes de bater no banco; unique_active_file_hash_per_study
    # (ver models.py) é quem garante a regra de fato sob concorrência. Único
    # jeito de reimportar o mesmo arquivo é revertendo o lote anterior antes
    # (ver revert_import_batch) — não existe bypass "force".
    duplicate = (
        ImportBatch.objects.filter(study=study, file_hash=file_hash)
        .exclude(status=ImportBatch.Status.REVERTED)
        .exists()
    )
    if duplicate:
        raise ValidationError(
            "Este arquivo já foi importado para este estudo. Reverta o lote "
            "anterior antes de reimportar o mesmo conteúdo."
        )

    stream = importer_services.open_parsed_stream(uploaded_file, ext)

    single_entries, option_entries = normalize_mapping_entries(mapping)
    mapped_single_columns = {
        column: short_name for column, short_name in single_entries.items() if column in stream.columns
    }
    mapped_option_columns = {
        column: binding for column, binding in option_entries.items() if column in stream.columns
    }

    options_by_question = {}
    for column, (short_name, option_label) in mapped_option_columns.items():
        options_by_question.setdefault(short_name, []).append((column, option_label))

    all_short_names = set(mapped_single_columns.values()) | set(options_by_question)
    questions_by_short_name = _resolve_questions(study, all_short_names)
    option_by_question_and_label = {
        (question.short_name, option.label): option
        for question in questions_by_short_name.values()
        for option in question.options.all()
    }
    special_codes = set(SpecialCode.objects.filter(study=study).values_list("code_text", flat=True))
    questionnaire_version = (
        QuestionnaireVersion.objects.filter(study=study).order_by("-version_number").first()
    )

    batch = ImportBatch.objects.create(
        study=study,
        questionnaire_version=questionnaire_version,
        imported_by=user if user and getattr(user, "is_authenticated", False) else None,
        file_name=uploaded_file.name,
        file_hash=file_hash,
        mapping=mapping,
        status=ImportBatch.Status.PROCESSING,
    )

    errors = []
    row_count = 0
    respondents_to_create = []
    # Paralela a respondents_to_create: lista de "answers" por linha válida,
    # cada item (question, raw_value, option_or_None), para montar as
    # Response depois do bulk_create dos Respondent (precisamos do id
    # gerado antes de criar as Response, que referenciam respondent_id).
    pending_answers = []

    for row_number, record in stream.rows:
        row_count += 1
        row_errors = []
        row_answers = []

        for column, short_name in mapped_single_columns.items():
            question = questions_by_short_name.get(short_name)
            if question is None:
                continue

            value = (record.get(column) or "").strip()

            if not value:
                if question.required:
                    row_errors.append(
                        {"row": row_number, "column": column, "reason": "resposta obrigatória em branco"}
                    )
                continue

            if value not in special_codes:
                reason = _validate_value_for_question(question, value)
                if reason:
                    row_errors.append({"row": row_number, "column": column, "reason": reason})
                    continue

            row_answers.append((question, value, None))

        for short_name, columns in options_by_question.items():
            question = questions_by_short_name.get(short_name)
            if question is None:
                continue

            marked_labels, group_errors = _evaluate_option_group(question, columns, record)
            if group_errors:
                for column, reason in group_errors:
                    row_errors.append({"row": row_number, "column": column, "reason": reason})
                continue

            for column, option_label in columns:
                if option_label not in marked_labels:
                    continue
                value = (record.get(column) or "").strip()
                option = option_by_question_and_label.get((short_name, option_label))
                row_answers.append((question, value, option))

        if row_errors:
            errors.extend(row_errors)
            continue

        respondents_to_create.append(
            Respondent(study=study, import_batch=batch, source_row_number=row_number)
        )
        pending_answers.append(row_answers)

    Respondent.objects.bulk_create(respondents_to_create)

    responses_to_create = []
    for respondent, row_answers in zip(respondents_to_create, pending_answers):
        for question, value, option in row_answers:
            if option is None and question.question_type == Question.Type.CLOSED and not question.multiple:
                option = option_by_question_and_label.get((question.short_name, value))
                if option is None and value in special_codes:
                    option = _get_or_create_special_option(question, value, option_by_question_and_label)

            responses_to_create.append(
                Response(
                    respondent=respondent,
                    study=study,
                    question=question,
                    option=option,
                    raw_value=value,
                    numeric_value=_resolve_numeric_value(question, value) if option is None else None,
                )
            )

    Response.objects.bulk_create(responses_to_create)

    batch.row_count = row_count
    batch.valid_row_count = len(respondents_to_create)
    batch.error_count = len(errors)
    batch.error_report = errors[:MAX_ERRORS_STORED]
    batch.status = ImportBatch.Status.COMPLETED
    batch.save(
        update_fields=["row_count", "valid_row_count", "error_count", "error_report", "status", "updated_at"]
    )

    return batch


def _get_or_create_special_option(question, value, option_by_question_and_label):
    """
    Auto-cria a Option de código especial na primeira ocorrência, para
    perguntas fechadas de valor único (ver CLAUDE.md > "Códigos especiais de
    não resposta": "ao importar, o valor que casar com essa tabela gera
    automaticamente uma opção com is_valid_vote falso"). Colunas de múltipla
    escolha por opção não passam por aqui — lá a Option já precisa existir,
    validada em services/mapping.py.
    """
    cache_key = (question.short_name, value)
    cached = option_by_question_and_label.get(cache_key)
    if cached is not None:
        return cached

    next_order = max((o.order for o in question.options.all()), default=-1) + 1
    option = Option.objects.create(
        question=question,
        label=value,
        is_valid_vote=False,
        source=Option.Source.SPECIAL_CODE,
        order=next_order,
    )
    option_by_question_and_label[cache_key] = option
    return option


@transaction.atomic
def revert_import_batch(batch, user=None):
    """
    Desfaz um lote: remove seus Respondent (e, em cascata, as Response),
    marca o lote como revertido e libera o file_hash para reimportação (ver
    "Requisitos do pipeline" > "Reversível: desfazer um ImportBatch não
    afeta outros lotes"). Diferente do descarte do módulo 3 — lá o registro
    permanece no banco (ver regra #8); aqui o lote inteiro deixa de existir
    como dado, só o registro de auditoria do ImportBatch fica.
    """
    if batch.status == ImportBatch.Status.REVERTED:
        raise ValidationError("Este lote já foi revertido.")

    batch.respondents.all().delete()
    batch.status = ImportBatch.Status.REVERTED
    batch.reverted_at = timezone.now()
    batch.reverted_by = user if user and getattr(user, "is_authenticated", False) else None
    batch.save(update_fields=["status", "reverted_at", "reverted_by", "updated_at"])
    return batch
