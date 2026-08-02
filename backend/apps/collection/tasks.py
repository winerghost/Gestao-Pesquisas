"""
Tarefas Celery: só chamam services, nunca contêm lógica própria (ver
CLAUDE.md > "Regras de camada").
"""
from celery import shared_task


@shared_task
def refresh_aggregates_task(study_id, batch_id=None):
    """
    Agregação assíncrona pós-importação/reversão (ver CLAUDE.md > Módulo 2 >
    pipeline, "Agregação assíncrona via Celery, alimentando a tabela
    Aggregate"). batch_id ausente após uma reversão — os dados restantes do
    Estudo podem vir de mais de um lote (ou de nenhum).
    """
    from apps.analytics.services.aggregator import refresh_study_aggregates
    from apps.collection.models import ImportBatch
    from apps.studies.models import Study

    study = Study.objects.get(pk=study_id)
    batch = ImportBatch.objects.filter(pk=batch_id).first() if batch_id else None
    refresh_study_aggregates(study, batch=batch)
