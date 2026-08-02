"""
Settings usados apenas por pytest-django. Banco Postgres local isolado
(docker-compose.test.yml), nunca o Supabase de desenvolvimento.
"""
from .base import *  # noqa: F401,F403

DEBUG = False

DATABASES = {
    "default": env.db(
        "DATABASE_URL_TEST",
        default="postgresql://postgres:postgres@localhost:5433/cbp_test",
    ),
}
DATABASES["default"]["CONN_MAX_AGE"] = 0

# Segredo fixo e conhecido nos testes — nunca o segredo real do Supabase,
# para a suíte não depender de nada fora do repositório (ver CLAUDE.md >
# "Testes de backend rodam offline").
SUPABASE_JWT_SECRET = "test-secret-nao-usar-em-producao"
SUPABASE_JWT_ISSUER = "https://test-project.supabase.co/auth/v1"

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# Hash mais barato acelera a suíte; nunca usar fora de testes.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
