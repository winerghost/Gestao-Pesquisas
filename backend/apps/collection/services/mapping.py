"""
Mapeamento reutilizável de coluna -> pergunta, salvo por Estudo (ver
CLAUDE.md > Módulo 2 > "Requisitos do pipeline").

Duas formas de entrada, por coluna:
- string com o short_name: pergunta de valor único (fechada simples, escala,
  numérica, texto/código, data/hora, documento, bloco de endereço).
- {"short_name": ..., "option_label": ...}: uma das colunas de uma pergunta
  fechada de múltipla escolha, quando o arquivo traz uma coluna indicadora
  por candidato/opção — confirmado que é assim que múltipla escolha chega
  no arquivo real deste projeto (uma coluna por candidato, indicador binário
  1/0 na célula; ver services/dry_run.py e services/persistence.py).
"""
from django.core.exceptions import ValidationError

from apps.questionnaire.models import Question

from ..models import ImportMappingTemplate


def get_mapping_template(study):
    template = ImportMappingTemplate.objects.filter(study=study).first()
    return template.mapping if template else {}


def save_mapping_template(study, mapping):
    _validate_mapping(study, mapping)
    template, _created = ImportMappingTemplate.objects.update_or_create(
        study=study, defaults={"mapping": mapping}
    )
    return template


def normalize_mapping_entries(mapping):
    """
    Separa o mapping bruto salvo/recebido em:
    - single_entries: {coluna: short_name}
    - option_entries: {coluna: (short_name, option_label)}
    Colunas com entrada nula (None) — "ignorar esta coluna" — não entram em
    nenhum dos dois.
    """
    single_entries = {}
    option_entries = {}
    for column, entry in mapping.items():
        if not entry:
            continue
        if isinstance(entry, dict):
            short_name = entry.get("short_name")
            option_label = entry.get("option_label")
            if short_name and option_label:
                option_entries[column] = (short_name, option_label)
        else:
            single_entries[column] = entry
    return single_entries, option_entries


def _validate_mapping(study, mapping):
    single_entries, option_entries = normalize_mapping_entries(mapping)

    short_names = set(single_entries.values()) | {
        short_name for short_name, _option_label in option_entries.values()
    }
    if not short_names:
        return

    questions = {
        question.short_name: question
        for question in Question.objects.filter(
            study=study, short_name__in=short_names
        ).prefetch_related("options")
    }
    unknown = short_names - set(questions)
    if unknown:
        raise ValidationError(
            "short_name(s) sem pergunta correspondente no estudo: " + ", ".join(sorted(unknown))
        )

    seen_bindings = set()
    for column, (short_name, option_label) in option_entries.items():
        question = questions[short_name]
        if not (question.question_type == Question.Type.CLOSED and question.multiple):
            raise ValidationError(
                f"Coluna '{column}': '{short_name}' precisa ser uma pergunta fechada de múltipla "
                "escolha para usar mapeamento por opção (option_label)."
            )
        option_labels = {option.label for option in question.options.all()}
        if option_label not in option_labels:
            raise ValidationError(
                f"Coluna '{column}': opção '{option_label}' não existe na pergunta '{short_name}'."
            )
        binding = (short_name, option_label)
        if binding in seen_bindings:
            raise ValidationError(
                f"Opção '{option_label}' da pergunta '{short_name}' mapeada em mais de uma coluna."
            )
        seen_bindings.add(binding)
