"""
Validação linha a linha em dry-run (ver CLAUDE.md > Módulo 2, passo 6 do
pipeline): mapeia cada coluna do arquivo para o short_name de uma Question
(ou, no caso de múltipla escolha, para uma Option específica dela — ver
services/mapping.py), reconhece códigos especiais e reporta, por linha e
coluna, todo valor fora do domínio esperado. Stateless — nada é persistido
(isso é o passo 7, em services/persistence.py, que reaproveita as funções
deste módulo para não duplicar regra de validação).

"Coluna com tipos heterogêneos" e "duplicatas" são inconsistências do
Módulo 3 (ver CLAUDE.md > Módulo 3 > "Detecção de inconsistências"), não
deste dry-run: aqui só o que já é conhecível pergunta a pergunta (controle
declarado, obrigatoriedade, domínio de modalidade) vira erro duro que
impede a linha de virar Response futuramente (ver "Regras estatísticas
obrigatórias" #2 — registro inválido nunca entra no agregado).
"""
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError

from apps.questionnaire.models import Question, SpecialCode

from . import importer as importer_services
from .mapping import get_mapping_template, normalize_mapping_entries

MAX_ERRORS_REPORTED = 500

# Múltipla escolha em colunas separadas por opção (uma coluna por candidato):
# a célula é um indicador binário de marcação, não a modalidade em si.
MARKED_VALUES = {"1", "x"}
UNMARKED_VALUES = {"0", ""}


def _resolve_questions(study, short_names):
    questions = Question.objects.filter(study=study, short_name__in=short_names).prefetch_related(
        "options"
    )
    return {question.short_name: question for question in questions}


def _validate_value_for_question(question, value):
    if question.question_type == Question.Type.CLOSED and not question.multiple:
        option_labels = {option.label for option in question.options.all()}
        if option_labels and value not in option_labels:
            return "resposta fora do domínio da pergunta (não corresponde a nenhuma modalidade)"
        return None

    if question.question_type == Question.Type.NUMBER:
        try:
            number = Decimal(value.replace(",", "."))
        except (InvalidOperation, ValueError):
            return "valor não é numérico"
        config = question.config or {}
        minimum = config.get("min")
        maximum = config.get("max")
        if minimum is not None and number < Decimal(str(minimum)):
            return f"valor abaixo do mínimo configurado ({minimum})"
        if maximum is not None and number > Decimal(str(maximum)):
            return f"valor acima do máximo configurado ({maximum})"
        return None

    # Escala, texto/código, data/hora, documento e bloco de endereço:
    # validação de formato mais específica por tipo ainda não fechada (ver
    # CLAUDE.md > "Pendências de especificação" — aba Controls). Por
    # enquanto só obrigatoriedade é checada para esses tipos.
    return None


def _parse_marked(value):
    """Indicador binário de seleção; None quando o valor não é reconhecido."""
    normalized = value.strip().lower()
    if normalized in MARKED_VALUES:
        return True
    if normalized in UNMARKED_VALUES:
        return False
    return None


def _evaluate_option_group(question, columns, record):
    """
    columns: [(coluna_do_arquivo, option_label), ...] de uma mesma pergunta
    de múltipla escolha. Retorna (marked_labels, errors), onde errors é uma
    lista de (coluna, motivo) — o row_number é adicionado pelo chamador.
    """
    marked_labels = []
    errors = []

    for column, option_label in columns:
        value = (record.get(column) or "").strip()
        marked = _parse_marked(value)
        if marked is None:
            errors.append((column, "indicador de seleção não reconhecido (use 1, 0, X ou vazio)"))
            continue
        if marked:
            marked_labels.append(option_label)

    if errors:
        return marked_labels, errors

    if not marked_labels and question.required:
        errors.append(
            (columns[0][0], "pergunta de múltipla escolha obrigatória sem nenhuma opção marcada")
        )
    if question.multiple_max and len(marked_labels) > question.multiple_max:
        errors.append(
            (
                columns[0][0],
                f"número de opções marcadas ({len(marked_labels)}) acima do máximo "
                f"permitido ({question.multiple_max})",
            )
        )

    return marked_labels, errors


def run_dry_run(study, uploaded_file, mapping=None):
    if mapping is None:
        mapping = get_mapping_template(study)
    if not mapping:
        raise ValidationError("Nenhum mapeamento de colunas informado nem salvo para este estudo.")

    ext = importer_services.validate_extension(uploaded_file.name)
    importer_services.validate_size(uploaded_file)
    importer_services.validate_real_format(uploaded_file, ext)

    stream = importer_services.open_parsed_stream(uploaded_file, ext)

    single_entries, option_entries = normalize_mapping_entries(mapping)

    mapped_file_columns = set(single_entries) | set(option_entries)
    unmapped_columns = [column for column in stream.columns if column not in mapped_file_columns]
    unknown_mapping_columns = [column for column in mapping if column not in stream.columns]

    mapped_single_columns = {
        column: short_name for column, short_name in single_entries.items() if column in stream.columns
    }
    mapped_option_columns = {
        column: binding for column, binding in option_entries.items() if column in stream.columns
    }

    options_by_question = defaultdict(list)
    for column, (short_name, option_label) in mapped_option_columns.items():
        options_by_question[short_name].append((column, option_label))

    all_short_names = set(mapped_single_columns.values()) | set(options_by_question)
    questions_by_short_name = _resolve_questions(study, all_short_names)
    special_codes = set(SpecialCode.objects.filter(study=study).values_list("code_text", flat=True))

    errors = []
    special_code_hits = {}
    valid_row_count = 0
    total_rows = 0

    for row_number, record in stream.rows:
        total_rows += 1
        row_has_error = False

        for column, short_name in mapped_single_columns.items():
            question = questions_by_short_name.get(short_name)
            if question is None:
                continue  # short_name não existe mais — já reportado em unknown_mapping_columns

            value = (record.get(column) or "").strip()

            if value in special_codes:
                special_code_hits.setdefault(column, {}).setdefault(value, 0)
                special_code_hits[column][value] += 1
                continue

            if not value:
                if question.required:
                    errors.append(
                        {
                            "row": row_number,
                            "column": column,
                            "reason": "resposta obrigatória em branco",
                        }
                    )
                    row_has_error = True
                continue

            reason = _validate_value_for_question(question, value)
            if reason:
                errors.append({"row": row_number, "column": column, "reason": reason})
                row_has_error = True

        for short_name, columns in options_by_question.items():
            question = questions_by_short_name.get(short_name)
            if question is None:
                continue

            _marked_labels, group_errors = _evaluate_option_group(question, columns, record)
            for column, reason in group_errors:
                errors.append({"row": row_number, "column": column, "reason": reason})
                row_has_error = True

        if not row_has_error:
            valid_row_count += 1

    return {
        "total_rows": total_rows,
        "valid_rows": valid_row_count,
        "error_count": len(errors),
        "errors": errors[:MAX_ERRORS_REPORTED],
        "errors_truncated": len(errors) > MAX_ERRORS_REPORTED,
        "mapped_columns": list(mapped_single_columns.keys()) + list(mapped_option_columns.keys()),
        "unmapped_columns": unmapped_columns,
        "unknown_mapping_columns": unknown_mapping_columns,
        "special_codes_detected": special_code_hits,
    }
