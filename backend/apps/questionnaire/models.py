import uuid

from django.db import models


class QuestionGroup(models.Model):
    """
    Container de Table ou Matrix (ver CLAUDE.md > "Table e Matrix não são
    tipos de pergunta"). Um Matrix pode agrupar Tables inteiras
    (parent_group aponta para o Matrix) ou perguntas soltas diretamente.
    """

    class Kind(models.TextChoices):
        TABLE = "table", "Table"
        MATRIX = "matrix", "Matrix"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    study = models.ForeignKey(
        "studies.Study", on_delete=models.CASCADE, related_name="question_groups"
    )
    parent_group = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="child_groups"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    label = models.CharField(max_length=255)
    name = models.CharField(max_length=255)
    order = models.PositiveIntegerField(default=0)
    # {"<id do filho>": <percentual>}; soma precisa ser 100 — validado em
    # services.set_column_widths, não aqui (models.py só schema).
    column_widths = models.JSONField(default=dict, blank=True)
    hidden = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "questionnaire_question_group"
        ordering = ["order"]
        indexes = [models.Index(fields=["study", "kind"])]

    def __str__(self):
        return f"{self.label} ({self.kind})"


class Question(models.Model):
    class Type(models.TextChoices):
        CLOSED = "closed", "Fechada"
        SCALE = "scale", "Escala"
        TEXT_CODE = "text_code", "Texto/Código"
        NUMBER = "number", "Numérica"
        DATETIME = "datetime", "Data/Hora"
        DOCUMENT = "document", "Documento"
        ADDRESS_BLOCK = "address_block", "Bloco de endereço"

    class AnswerMode(models.TextChoices):
        RADIO = "radio", "Rádio"
        CHECKBOX = "checkbox", "Checkbox"
        DROPDOWN = "dropdown", "Lista suspensa"
        BUTTONS = "buttons", "Botões"
        SLIDER = "slider", "Slider"
        STARS = "stars", "Estrelas"

    class BaseCalculo(models.TextChoices):
        TOTAL = "total", "Total da amostra"
        VALIDOS = "validos", "Votos válidos"

    class ChartType(models.TextChoices):
        BAR = "bar", "Barra"
        PIE = "pie", "Pizza"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    study = models.ForeignKey("studies.Study", on_delete=models.CASCADE, related_name="questions")
    group = models.ForeignKey(
        QuestionGroup, null=True, blank=True, on_delete=models.CASCADE, related_name="questions"
    )
    title = models.TextField()
    # Em branco até ser definido; só é exigido para publicar (ver
    # services.validate_publishable). Imutável depois de publicado.
    short_name = models.CharField(max_length=64, null=True, blank=True)
    question_type = models.CharField(max_length=20, choices=Type.choices)
    answer_mode = models.CharField(max_length=20, choices=AnswerMode.choices, null=True, blank=True)
    order = models.PositiveIntegerField(default=0)
    hidden = models.BooleanField(default=False)
    required = models.BooleanField(default=True)
    base_calculo = models.CharField(
        max_length=10, choices=BaseCalculo.choices, default=BaseCalculo.TOTAL
    )
    default_chart_type = models.CharField(
        max_length=10, choices=ChartType.choices, default=ChartType.BAR
    )
    is_cut_variable = models.BooleanField(default=False)

    # Fechada: número de respostas possíveis e respostas ordenadas.
    multiple = models.BooleanField(default=False)
    multiple_max = models.PositiveIntegerField(null=True, blank=True)
    ranked = models.BooleanField(default=False)

    scale = models.ForeignKey(
        "Scale", null=True, blank=True, on_delete=models.SET_NULL, related_name="questions"
    )
    code_list = models.ForeignKey(
        "CodeList", null=True, blank=True, on_delete=models.SET_NULL, related_name="questions"
    )

    # Config específica por tipo: limite de caracteres/placeholder (texto),
    # modo+regex+mensagem de erro (código), min/max/decimais/tamanho/unidade
    # (numérica), min/max/formato/calendário (data), extensões/limite/nome
    # de arquivo (documento), rótulos dos 5 campos (bloco de endereço).
    config = models.JSONField(default=dict, blank=True)
    # Renvois (salto condicional) — schema aditivo; motor de avaliação ainda
    # não fechado (ver CLAUDE.md > "Pendências de especificação").
    jump_logic = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "questionnaire_question"
        ordering = ["order"]
        constraints = [
            models.UniqueConstraint(
                fields=["study", "short_name"],
                name="unique_short_name_per_study",
                condition=models.Q(short_name__isnull=False),
            ),
        ]
        indexes = [
            models.Index(fields=["study", "short_name"]),
            models.Index(fields=["study", "hidden"]),
            models.Index(fields=["study", "is_cut_variable"]),
        ]

    def __str__(self):
        return self.short_name or self.title[:40]


class Option(models.Model):
    class Source(models.TextChoices):
        MANUAL = "manual", "Manual"
        SPECIAL_CODE = "special_code", "Código especial"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="options")
    label = models.CharField(max_length=255)
    party = models.CharField(max_length=100, blank=True)
    number = models.CharField(max_length=20, blank=True)
    color = models.CharField(max_length=7, blank=True)
    order = models.PositiveIntegerField(default=0)
    score = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    is_valid_vote = models.BooleanField(default=True)
    other_specify = models.BooleanField(default=False)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "questionnaire_option"
        ordering = ["order"]
        indexes = [models.Index(fields=["question", "is_valid_vote"])]

    def __str__(self):
        return self.label


class Scale(models.Model):
    """Biblioteca de escalas reutilizáveis entre estudos da mesma organização."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "accounts.Organization", on_delete=models.CASCADE, related_name="scales"
    )
    name = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "questionnaire_scale"
        ordering = ["name"]

    def __str__(self):
        return self.name


class ScaleOption(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    scale = models.ForeignKey(Scale, on_delete=models.CASCADE, related_name="options")
    label = models.CharField(max_length=255)
    value = models.DecimalField(max_digits=10, decimal_places=2)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "questionnaire_scale_option"
        ordering = ["order"]

    def __str__(self):
        return f"{self.label} ({self.value})"


DEFAULT_SPECIAL_CODES = [
    "NS/NQR",
    "NS",
    "NQR",
    "Não sabe",
    "Não respondeu",
    "Branco",
    "Nulo",
    "Em branco",
    "Nenhum",
    "Ninguém",
]


class SpecialCode(models.Model):
    """
    Códigos de não resposta configuráveis por Estudo (ver CLAUDE.md >
    "Códigos especiais de não resposta"). O reconhecimento automático na
    importação é do módulo 2 (ainda não implementado); aqui só existe o
    cadastro.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    study = models.ForeignKey(
        "studies.Study", on_delete=models.CASCADE, related_name="special_codes"
    )
    code_text = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "questionnaire_special_code"
        ordering = ["code_text"]
        constraints = [
            models.UniqueConstraint(
                fields=["study", "code_text"], name="unique_special_code_per_study"
            ),
        ]

    def __str__(self):
        return self.code_text


class CodeList(models.Model):
    """
    Lista de códigos para pergunta Texto/Código, vinda de .dic/.txt (ver
    CLAUDE.md > Tipo "Texto / Código"). O parser de importação do arquivo
    ainda não existe — este model guarda apenas o schema e os itens já
    carregados por outro meio.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    study = models.ForeignKey("studies.Study", on_delete=models.CASCADE, related_name="code_lists")
    name = models.CharField(max_length=255)
    source_filename = models.CharField(max_length=255, blank=True)
    # Pergunta cujo valor filtra esta lista em cascata (ex: Município filtrado por Estado).
    prefilter_question = models.ForeignKey(
        "Question",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="filtered_code_lists",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "questionnaire_code_list"

    def __str__(self):
        return self.name


class CodeListItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code_list = models.ForeignKey(CodeList, on_delete=models.CASCADE, related_name="items")
    code = models.CharField(max_length=50)
    display_label = models.CharField(max_length=255)
    # Colunas extras do arquivo original, preservadas sem esquema fixo.
    extra_columns = models.JSONField(default=dict, blank=True)
    # Valor de prefilter_question que libera este item (cascata Estado -> Município).
    parent_value = models.CharField(max_length=100, blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "questionnaire_code_list_item"
        ordering = ["order"]
        indexes = [models.Index(fields=["code_list", "parent_value"])]

    def __str__(self):
        return f"{self.code} — {self.display_label}"


class QuestionnaireVersion(models.Model):
    """
    Snapshot imutável gerado ao publicar (ver CLAUDE.md > "Publicar congela
    a estrutura"). O agregador (passo 8) vai apontar cada Aggregate para a
    versão vigente no momento da resposta.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    study = models.ForeignKey(
        "studies.Study", on_delete=models.CASCADE, related_name="questionnaire_versions"
    )
    version_number = models.PositiveIntegerField()
    snapshot = models.JSONField()
    published_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "questionnaire_version"
        ordering = ["-version_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["study", "version_number"], name="unique_version_number_per_study"
            ),
        ]

    def __str__(self):
        return f"{self.study.name} v{self.version_number}"
