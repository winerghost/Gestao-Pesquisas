from rest_framework import serializers

from .models import CodeList, Option, Question, QuestionGroup, Scale, ScaleOption, SpecialCode
from .services import is_study_published


class OptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Option
        fields = [
            "id",
            "label",
            "party",
            "number",
            "color",
            "order",
            "score",
            "is_valid_vote",
            "other_specify",
            "source",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "source", "created_at", "updated_at"]


class QuestionGroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuestionGroup
        fields = [
            "id",
            "parent_group",
            "kind",
            "label",
            "name",
            "order",
            "column_widths",
            "hidden",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "hidden", "created_at", "updated_at"]

    def validate(self, attrs):
        study = self.context.get("study")
        parent_group = attrs.get("parent_group", getattr(self.instance, "parent_group", None))
        if parent_group and study and parent_group.study_id != study.id:
            raise serializers.ValidationError(
                {"parent_group": "precisa pertencer ao mesmo estudo."}
            )
        return attrs


class QuestionSerializer(serializers.ModelSerializer):
    options = OptionSerializer(many=True, read_only=True)
    study_id = serializers.UUIDField(source="study.id", read_only=True)

    class Meta:
        model = Question
        fields = [
            "id",
            "study_id",
            "group",
            "title",
            "short_name",
            "question_type",
            "answer_mode",
            "order",
            "hidden",
            "required",
            "base_calculo",
            "default_chart_type",
            "is_cut_variable",
            "multiple",
            "multiple_max",
            "ranked",
            "scale",
            "code_list",
            "config",
            "jump_logic",
            "options",
            "created_at",
            "updated_at",
        ]
        # hidden só muda via /hide/ e /show/ — ver CLAUDE.md > "Ocultar em vez
        # de excluir": a remoção é sempre uma ação explícita, não um PATCH solto.
        read_only_fields = ["id", "study_id", "hidden", "options", "created_at", "updated_at"]

    def validate(self, attrs):
        study = self.context.get("study")

        group = attrs.get("group", getattr(self.instance, "group", None))
        if group and study and group.study_id != study.id:
            raise serializers.ValidationError({"group": "precisa pertencer ao mesmo estudo."})

        scale = attrs.get("scale", getattr(self.instance, "scale", None))
        if scale and study and scale.organization_id != study.organization_id:
            raise serializers.ValidationError(
                {"scale": "precisa pertencer à mesma organização do estudo."}
            )

        code_list = attrs.get("code_list", getattr(self.instance, "code_list", None))
        if code_list and study and code_list.study_id != study.id:
            raise serializers.ValidationError({"code_list": "precisa pertencer ao mesmo estudo."})

        if "short_name" in attrs:
            new_short_name = attrs["short_name"]
            current_short_name = getattr(self.instance, "short_name", None)
            if self.instance and new_short_name != current_short_name and is_study_published(
                self.instance.study
            ):
                raise serializers.ValidationError(
                    {"short_name": "imutável após a publicação do questionário."}
                )
            if new_short_name and study:
                clash = Question.objects.filter(study=study, short_name=new_short_name)
                if self.instance:
                    clash = clash.exclude(pk=self.instance.pk)
                if clash.exists():
                    raise serializers.ValidationError(
                        {"short_name": f"já existe uma pergunta com short_name '{new_short_name}' neste estudo."}
                    )

        return attrs


class ScaleOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ScaleOption
        fields = ["id", "label", "value", "order"]
        read_only_fields = ["id"]


class ScaleSerializer(serializers.ModelSerializer):
    options = ScaleOptionSerializer(many=True, required=False)

    class Meta:
        model = Scale
        fields = ["id", "organization", "name", "options", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def create(self, validated_data):
        options_data = validated_data.pop("options", [])
        scale = Scale.objects.create(**validated_data)
        for idx, option_data in enumerate(options_data):
            option_data.setdefault("order", idx)
            ScaleOption.objects.create(scale=scale, **option_data)
        return scale


class SpecialCodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = SpecialCode
        fields = ["id", "code_text", "created_at"]
        read_only_fields = ["id", "created_at"]


class CodeListSerializer(serializers.ModelSerializer):
    class Meta:
        model = CodeList
        fields = ["id", "name", "source_filename", "prefilter_question", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_prefilter_question(self, value):
        study = self.context.get("study")
        if value and study and value.study_id != study.id:
            raise serializers.ValidationError("precisa pertencer ao mesmo estudo.")
        return value
