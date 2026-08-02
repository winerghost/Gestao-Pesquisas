from rest_framework import serializers

from .models import ImportBatch


class ImportPreviewSerializer(serializers.Serializer):
    filename = serializers.CharField()
    size_bytes = serializers.IntegerField()
    file_hash = serializers.CharField()
    detected_format = serializers.ChoiceField(choices=["csv", "xlsx"])
    detected_encoding = serializers.CharField(allow_null=True)
    detected_separator = serializers.CharField(allow_null=True)
    column_count = serializers.IntegerField()
    columns = serializers.ListField(child=serializers.CharField(allow_blank=True))
    row_count = serializers.IntegerField()
    preview_rows = serializers.ListField(child=serializers.DictField())


class MappingEntryField(serializers.Field):
    """
    Entrada do mapping por coluna: string com o short_name (pergunta de
    valor único), {"short_name", "option_label"} (coluna de indicador
    binário de uma opção de múltipla escolha — ver services/mapping.py) ou
    null para ignorar a coluna.
    """

    def to_internal_value(self, data):
        if data is None:
            return None
        if isinstance(data, str):
            return data
        if isinstance(data, dict):
            short_name = data.get("short_name")
            option_label = data.get("option_label")
            if not short_name or not option_label:
                raise serializers.ValidationError(
                    "entrada de mapeamento por opção precisa de 'short_name' e 'option_label'."
                )
            return {"short_name": short_name, "option_label": option_label}
        raise serializers.ValidationError(
            "entrada de mapeamento precisa ser string, {short_name, option_label} ou null."
        )

    def to_representation(self, value):
        return value


class MappingTemplateSerializer(serializers.Serializer):
    mapping = serializers.DictField(child=MappingEntryField(allow_null=True))


class DryRunErrorSerializer(serializers.Serializer):
    row = serializers.IntegerField()
    column = serializers.CharField()
    reason = serializers.CharField()


class DryRunResultSerializer(serializers.Serializer):
    total_rows = serializers.IntegerField()
    valid_rows = serializers.IntegerField()
    error_count = serializers.IntegerField()
    errors = DryRunErrorSerializer(many=True)
    errors_truncated = serializers.BooleanField()
    mapped_columns = serializers.ListField(child=serializers.CharField())
    unmapped_columns = serializers.ListField(child=serializers.CharField())
    unknown_mapping_columns = serializers.ListField(child=serializers.CharField())
    special_codes_detected = serializers.DictField()


class ImportBatchSerializer(serializers.ModelSerializer):
    questionnaire_version_number = serializers.IntegerField(
        source="questionnaire_version.version_number", read_only=True, allow_null=True, default=None
    )
    imported_by_email = serializers.EmailField(source="imported_by.email", read_only=True, default=None)
    reverted_by_email = serializers.EmailField(source="reverted_by.email", read_only=True, default=None)

    class Meta:
        model = ImportBatch
        fields = [
            "id",
            "file_name",
            "file_hash",
            "status",
            "row_count",
            "valid_row_count",
            "error_count",
            "error_report",
            "questionnaire_version_number",
            "imported_by_email",
            "reverted_at",
            "reverted_by_email",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
