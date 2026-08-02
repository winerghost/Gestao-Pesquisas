import os

from celery import Celery

# Settings de dev por padrão; produção sobrescreve via variável de ambiente
# DJANGO_SETTINGS_MODULE=config.settings.prod no docker-compose.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("cbp_sistema")

# Lê CELERY_* de settings.py (namespace evita conflito com outras configs).
app.config_from_object("django.conf:settings", namespace="CELERY")

# Descobre tasks.py em cada app instalado (apps.collection.tasks, etc.).
app.autodiscover_tasks()
