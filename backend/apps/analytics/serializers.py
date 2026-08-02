from rest_framework import serializers


class ChartGroupSerializer(serializers.Serializer):
    id = serializers.CharField()
    kind = serializers.CharField()
    label = serializers.CharField()


class ChartDataItemSerializer(serializers.Serializer):
    option_id = serializers.CharField(allow_null=True)
    label = serializers.CharField()
    party = serializers.CharField(allow_blank=True)
    number = serializers.CharField(allow_blank=True)
    count = serializers.IntegerField()
    percentage = serializers.CharField()
    score = serializers.CharField(allow_null=True)
    color = serializers.CharField(allow_blank=True)
    is_valid_vote = serializers.BooleanField()


class ChartSerializer(serializers.Serializer):
    """Payload de GET .../questions/{qid}/chart/ (ver CLAUDE.md > "Contrato do endpoint de gráfico")."""

    question_id = serializers.UUIDField()
    short_name = serializers.CharField(allow_null=True)
    question_text = serializers.CharField()
    question_type = serializers.CharField()
    source_question_kind = serializers.ChoiceField(choices=["closed", "open_coded"])
    group = ChartGroupSerializer(allow_null=True)
    chart_types = serializers.ListField(child=serializers.CharField())
    default_chart = serializers.CharField()
    orientation = serializers.ChoiceField(choices=["horizontal", "vertical"])
    base = serializers.ChoiceField(choices=["total", "validos"])
    sort = serializers.ChoiceField(choices=["alphabetical", "frequency_desc", "manual"])
    decimal_places = serializers.IntegerField()
    number_format = serializers.CharField()
    total_label = serializers.CharField()
    multiple = serializers.BooleanField()
    ranked = serializers.BooleanField()
    metric = serializers.ChoiceField(choices=["frequency", "importance_score", "mean"])
    sample_size = serializers.IntegerField()
    skipped_count = serializers.IntegerField()
    margin_of_error = serializers.CharField(allow_null=True)
    confidence_level = serializers.IntegerField(allow_null=True)
    weighted = serializers.BooleanField()
    technical_tie = serializers.ListField(child=serializers.CharField())
    low_representativeness = serializers.BooleanField()
    recoded = serializers.BooleanField()
    data = ChartDataItemSerializer(many=True)
    footnote = serializers.CharField()
    source_batch_id = serializers.UUIDField(allow_null=True)
    generated_at = serializers.DateTimeField()
