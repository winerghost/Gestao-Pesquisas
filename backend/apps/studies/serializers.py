from rest_framework import serializers

from .models import Study


class StudyListSerializer(serializers.ModelSerializer):
    organization_id = serializers.UUIDField(source="organization.id", read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)

    class Meta:
        model = Study
        fields = [
            "id",
            "name",
            "status",
            "organization_id",
            "organization_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class StudyWriteSerializer(serializers.ModelSerializer):
    """
    POST /api/studies/ e PATCH /api/studies/{id}/. `organization` nunca é
    aceito aqui — resolvido a partir do Membership do usuário autenticado
    (ver views.py), nunca lido do payload. `status` também fica de fora:
    a transição para "published" é feita por
    apps.questionnaire.views.PublishQuestionnaireView, que gera a
    QuestionnaireVersion; permitir editar status livremente aqui abriria
    caminho para "publicar" sem passar por essa regra.
    """

    class Meta:
        model = Study
        fields = [
            "id",
            "name",
            "status",
            "contractor",
            "city",
            "state",
            "fieldwork_start",
            "fieldwork_end",
            "planned_sample_size",
            "margin_of_error",
            "confidence_level",
            "tse_registration",
            "wave_number",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "status", "created_at", "updated_at"]


class ModuleSummarySerializer(serializers.Serializer):
    step = serializers.IntegerField()
    key = serializers.ChoiceField(
        choices=["questionnaire", "collection", "data_management", "analysis"]
    )
    label = serializers.CharField()
    metric = serializers.IntegerField()
    metric_label = serializers.ChoiceField(
        choices=["perguntas", "respostas", "inconsistências", "visões"]
    )
    enabled = serializers.BooleanField()
    # Presente apenas no step 1 (ver CLAUDE.md > "Contrato do endpoint de resumo").
    hidden_count = serializers.IntegerField(required=False)


class StudyActionsSerializer(serializers.Serializer):
    can_test = serializers.BooleanField()
    can_publish = serializers.BooleanField()
    can_download = serializers.BooleanField()


class StudySummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    status = serializers.CharField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()
    modules = ModuleSummarySerializer(many=True)
    actions = StudyActionsSerializer()
