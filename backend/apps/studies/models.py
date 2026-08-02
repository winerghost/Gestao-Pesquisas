import uuid

from django.db import models


class Study(models.Model):
    """
    Container de uma pesquisa eleitoral (ver CLAUDE.md > "Conceito central:
    o Estudo"). Versão mínima, só com o essencial para existir a tabela —
    lista de estudos, painel dos 4 cards e endpoint de summary entram no
    passo 3 do roadmap. Os demais campos de ficha técnica (ver Módulo 1)
    são aditivos e não exigem migration destrutiva.
    """

    class Status(models.TextChoices):
        DRAFT = "draft", "Rascunho"
        TESTING = "testing", "Em teste"
        PUBLISHED = "published", "Publicado"
        ARCHIVED = "archived", "Arquivado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "accounts.Organization", on_delete=models.PROTECT, related_name="studies"
    )
    name = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)

    # Ficha técnica básica (ver CLAUDE.md > Módulo 1 > "Ficha técnica do estudo")
    contractor = models.CharField("contratante", max_length=255, blank=True)
    city = models.CharField("município", max_length=255, blank=True)
    state = models.CharField("UF", max_length=2, blank=True)
    fieldwork_start = models.DateField("início do período de campo", null=True, blank=True)
    fieldwork_end = models.DateField("fim do período de campo", null=True, blank=True)
    planned_sample_size = models.PositiveIntegerField("amostra planejada", null=True, blank=True)
    margin_of_error = models.DecimalField(
        "margem de erro", max_digits=5, decimal_places=2, null=True, blank=True
    )
    confidence_level = models.PositiveSmallIntegerField("nível de confiança", null=True, blank=True)
    tse_registration = models.CharField("registro no TSE", max_length=100, blank=True)
    wave_number = models.PositiveIntegerField("número da onda", default=1)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "studies_study"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "status"]),
        ]

    def __str__(self):
        return self.name
