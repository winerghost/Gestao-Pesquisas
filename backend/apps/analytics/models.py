import uuid

from django.db import models


class Aggregate(models.Model):
    """
    Materialização de uma estatística por Question (ver CLAUDE.md >
    apps/analytics > "models Aggregate e View"). Recalculada via upsert a
    cada importação ou reversão de lote (ver services/aggregator.py e
    apps/collection/tasks.py), para o endpoint de gráfico (roadmap passo 9)
    não recalcular no banco a cada render (ver "Boas práticas obrigatórias"
    > "usar contador materializado quando o volume crescer").

    Uma pergunta ranked (respostas ordenadas) gera duas linhas para a mesma
    combinação (base, cut): metric=frequency (frequência de citação) e
    metric=importance_score (escore via Borda count) — nunca a mesma linha,
    ver "Regras estatísticas obrigatórias" #11.

    Rastreabilidade obrigatória (regra #6): source_batch e
    questionnaire_version registram de onde veio o dado agregado.
    """

    class Base(models.TextChoices):
        TOTAL = "total", "Total da amostra"
        VALIDOS = "validos", "Votos válidos"

    class Metric(models.TextChoices):
        FREQUENCY = "frequency", "Frequência"
        IMPORTANCE_SCORE = "importance_score", "Escore de importância"
        MEAN = "mean", "Média"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    study = models.ForeignKey("studies.Study", on_delete=models.CASCADE, related_name="aggregates")
    question = models.ForeignKey(
        "questionnaire.Question", on_delete=models.CASCADE, related_name="aggregates"
    )
    base = models.CharField(max_length=10, choices=Base.choices)
    # Cruzamento (ver "Cruzamentos por qualquer variável marcada como
    # is_cut_variable"); nulo = agregado sem corte, sobre toda a amostra
    # (ou segmento definido só por base).
    cut_question = models.ForeignKey(
        "questionnaire.Question",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="cut_aggregates",
    )
    cut_value = models.CharField(max_length=255, blank=True, default="")

    metric = models.CharField(max_length=20, choices=Metric.choices, default=Metric.FREQUENCY)
    sample_size = models.PositiveIntegerField()
    skipped_count = models.PositiveIntegerField(default=0)
    margin_of_error = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    confidence_level = models.PositiveSmallIntegerField(null=True, blank=True)
    technical_tie = models.JSONField(default=list, blank=True)
    low_representativeness = models.BooleanField(default=False)
    recoded = models.BooleanField(default=False)
    # Só preenchidos para metric=mean (Question.Type.SCALE — ver regra #12,
    # média bloqueada para variável nominal).
    mean = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    std_dev = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    # Lista de {"option_id", "label", "party", "number", "count",
    # "percentage" (string decimal), "score", "color", "is_valid_vote"} —
    # option_id nulo para texto livre pós-codificado e para escala (agrupa
    # por raw_value, não por Option).
    data = models.JSONField(default=list, blank=True)

    source_batch = models.ForeignKey(
        "collection.ImportBatch",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="aggregates",
    )
    questionnaire_version = models.ForeignKey(
        "questionnaire.QuestionnaireVersion",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="aggregates",
    )
    generated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "analytics_aggregate"
        indexes = [
            models.Index(fields=["study", "question"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["question", "base", "metric"],
                condition=models.Q(cut_question__isnull=True),
                name="unique_uncut_aggregate_per_question_base_metric",
            ),
            models.UniqueConstraint(
                fields=["question", "base", "cut_question", "cut_value", "metric"],
                condition=models.Q(cut_question__isnull=False),
                name="unique_cut_aggregate_per_question_base_metric",
            ),
        ]

    def __str__(self):
        return f"{self.question_id} ({self.base}/{self.metric})"


class View(models.Model):
    """
    Visão salva (ver CLAUDE.md > Módulo 4 > "Visões salvas (View)"):
    configuração persistida com pergunta, tipo de gráfico, base de cálculo,
    cruzamento e ordenação, para reabrir sem reconfigurar. Não é o que serve
    o endpoint de gráfico (roadmap passo 9) — isso lê de Aggregate a partir
    dos query params da request. View existe para o dashboard do Estudo
    (roadmap passo 12) e para o usuário reabrir uma configuração salva.
    """

    class Sort(models.TextChoices):
        ALPHABETICAL = "alphabetical", "Alfabética"
        FREQUENCY_DESC = "frequency_desc", "Frequência decrescente"
        MANUAL = "manual", "Manual"

    class ChartType(models.TextChoices):
        BAR = "bar", "Barra"
        PIE = "pie", "Pizza"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    study = models.ForeignKey("studies.Study", on_delete=models.CASCADE, related_name="views")
    question = models.ForeignKey(
        "questionnaire.Question", on_delete=models.CASCADE, related_name="views"
    )
    name = models.CharField(max_length=255)
    chart_type = models.CharField(max_length=10, choices=ChartType.choices, default=ChartType.BAR)
    base = models.CharField(max_length=10, choices=Aggregate.Base.choices, default=Aggregate.Base.TOTAL)
    # Cruzamento salvo (ver "Cruzamentos por qualquer variável marcada como is_cut_variable").
    cut_question = models.ForeignKey(
        "questionnaire.Question",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="cut_views",
    )
    cut_value = models.CharField(max_length=255, blank=True, default="")
    sort = models.CharField(max_length=20, choices=Sort.choices, default=Sort.ALPHABETICAL)
    # Filtros adicionais — schema aditivo; nenhuma regra de filtro fechada
    # ainda (ver CLAUDE.md > "Pendências de especificação").
    filters = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="views"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "analytics_view"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["study", "question"])]

    def __str__(self):
        return f"{self.name} ({self.question_id})"
