import uuid

from django.db import models


class ImportBatch(models.Model):
    """
    Um lote de importação (ver CLAUDE.md > Módulo 2 > "Importação de
    arquivo", passo 7 do pipeline). Cada linha válida do arquivo vira um
    Respondent com seus Response; linha com erro fica só no error_report,
    nunca no banco (ver "Regras estatísticas obrigatórias" #2).

    questionnaire_version dá a rastreabilidade exigida pela regra #6 (todo
    agregado aponta para o lote e a versão do questionário vigentes).
    """

    class Status(models.TextChoices):
        PENDING = "pendente", "Pendente"
        PROCESSING = "processando", "Processando"
        COMPLETED = "concluido", "Concluído"
        FAILED = "falha", "Falha"
        REVERTED = "revertido", "Revertido"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    study = models.ForeignKey(
        "studies.Study", on_delete=models.CASCADE, related_name="import_batches"
    )
    questionnaire_version = models.ForeignKey(
        "questionnaire.QuestionnaireVersion",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="import_batches",
    )
    imported_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="import_batches",
    )
    file_name = models.CharField(max_length=255)
    file_hash = models.CharField(max_length=64)
    # Mapeamento coluna -> short_name efetivamente usado neste lote (snapshot;
    # o template em ImportMappingTemplate pode mudar depois sem afetar o
    # histórico deste lote).
    mapping = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    row_count = models.PositiveIntegerField(default=0)
    valid_row_count = models.PositiveIntegerField(default=0)
    error_count = models.PositiveIntegerField(default=0)
    # Mesmo formato do relatório do dry-run: [{"row", "column", "reason"}, ...],
    # truncado em MAX_ERRORS_STORED.
    error_report = models.JSONField(default=list, blank=True)
    failure_reason = models.TextField(blank=True)
    reverted_at = models.DateTimeField(null=True, blank=True)
    reverted_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reverted_import_batches",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "collection_import_batch"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["study", "file_hash"]),
            models.Index(fields=["study", "status"]),
        ]
        constraints = [
            # Bloqueia reimportação duplicada do mesmo arquivo (ver "Requisitos
            # do pipeline"). Um lote revertido não conta: revertido + force
            # e revertido + reenvio simples devem poder criar lote novo.
            models.UniqueConstraint(
                fields=["study", "file_hash"],
                condition=~models.Q(status="revertido"),
                name="unique_active_file_hash_per_study",
            ),
        ]

    def __str__(self):
        return f"{self.file_name} ({self.status})"


class Respondent(models.Model):
    """
    Uma linha do arquivo de microdado = um entrevistado (ver CLAUDE.md >
    "Granularidade microdado"). import_batch é opcional porque a coleta
    própria (roadmap passo 11) também vai criar Respondent, sem lote de
    importação. study é denormalizado do Study do import_batch/coleta para
    permitir índice composto direto em Response sem join (ver "Boas
    práticas obrigatórias" > índices compostos).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    study = models.ForeignKey("studies.Study", on_delete=models.CASCADE, related_name="respondents")
    import_batch = models.ForeignKey(
        ImportBatch, null=True, blank=True, on_delete=models.CASCADE, related_name="respondents"
    )
    source_row_number = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "collection_respondent"
        indexes = [models.Index(fields=["study", "import_batch"])]

    def __str__(self):
        return f"Respondent {self.id} ({self.study_id})"


class Response(models.Model):
    """
    Uma resposta de um Respondent a uma Question (nunca a um QuestionGroup —
    ver CLAUDE.md > "Table e Matrix não são tipos de pergunta"). raw_value é
    o valor literal do arquivo, nunca sobrescrito (ver "Imutabilidade do
    dado bruto"); option resolve a modalidade quando a pergunta é fechada.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    respondent = models.ForeignKey(Respondent, on_delete=models.CASCADE, related_name="responses")
    study = models.ForeignKey("studies.Study", on_delete=models.CASCADE, related_name="responses")
    question = models.ForeignKey(
        "questionnaire.Question", on_delete=models.PROTECT, related_name="responses"
    )
    option = models.ForeignKey(
        "questionnaire.Option",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="responses",
    )
    raw_value = models.TextField(blank=True)
    # Só preenchido para Question.Type.NUMBER (valor numérico) e
    # Question.Type.SCALE (valor da ScaleOption correspondente à modalidade
    # marcada), habilitando média/desvio padrão sem reparsear texto.
    numeric_value = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    # Ordem de marcação em pergunta de múltipla com respostas ordenadas (ver
    # "Respostas ordenadas"); ainda não preenchido por este pipeline —
    # depende de decisão sobre o layout de múltipla no arquivo (ver
    # CLAUDE.md > "Decisões pendentes").
    rank = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "collection_response"
        indexes = [
            models.Index(fields=["study", "question", "option"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["respondent", "question", "option"],
                condition=models.Q(option__isnull=False),
                name="unique_response_per_option",
            ),
            models.UniqueConstraint(
                fields=["respondent", "question"],
                condition=models.Q(option__isnull=True),
                name="unique_response_null_option",
            ),
        ]

    def __str__(self):
        return f"Response {self.question_id} = {self.raw_value!r}"


class ImportMappingTemplate(models.Model):
    """
    Mapeamento reutilizável de coluna do arquivo -> short_name da pergunta,
    por Estudo (ver CLAUDE.md > Módulo 2 > "Requisitos do pipeline":
    "Mapeamento reutilizável: salvo como template por Estudo, chaveado por
    short_name"). Guarda só a configuração de mapeamento — nenhum dado
    coletado (Response/ImportBatch ainda não existem, chegam no passo 7).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    study = models.OneToOneField(
        "studies.Study", on_delete=models.CASCADE, related_name="import_mapping_template"
    )
    # {"<coluna do arquivo>": "<short_name da pergunta ou null para ignorar>"}
    mapping = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "collection_import_mapping_template"

    def __str__(self):
        return f"Mapeamento de {self.study.name}"
