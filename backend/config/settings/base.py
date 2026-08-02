"""
Settings comuns a dev e prod. Nunca importar este módulo diretamente em
DJANGO_SETTINGS_MODULE — usar config.settings.dev ou config.settings.prod.
"""
from pathlib import Path

import environ

# backend/config/settings/base.py -> parents: settings/, config/, backend/
BASE_DIR = Path(__file__).resolve().parent.parent.parent
# Raiz do projeto (um nível acima de backend/), onde vive o .env real.
ROOT_DIR = BASE_DIR.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
)
environ.Env.read_env(str(ROOT_DIR / ".env"))

SECRET_KEY = env("DJANGO_SECRET_KEY", default="inseguro-trocar-antes-de-produção")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Terceiros
    "rest_framework",
    "corsheaders",
    # Apps do projeto
    "apps.accounts",
    "apps.studies",
    "apps.questionnaire",
    "apps.collection",
    "apps.data_management",
    "apps.analytics",
    "apps.reports",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

AUTH_USER_MODEL = "accounts.User"

# Banco: Supabase Postgres via Connection Pooler (porta 6543).
# CONN_MAX_AGE=0 é obrigatório com o pooler (modo transaction), que não
# suporta conexões persistentes do lado do Django.
VALID_DB_SSLMODES = {"require", "verify-ca", "verify-full"}
DB_SSLMODE = env("DB_SSLMODE", default="require")

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("DB_NAME", default="postgres"),
        "USER": env("DB_USER", default="postgres"),
        "PASSWORD": env("DB_PASSWORD", default=""),
        "HOST": env("DB_HOST", default=""),
        "PORT": env("DB_PORT", default="6543"),
        "CONN_MAX_AGE": 0,
        # O pooler do Supabase roda em modo transaction (pgbouncer), que não
        # suporta cursor do lado do servidor — sem isso, queries com
        # .iterator() ou streaming de resultado grande podem falhar ou
        # devolver dado inconsistente (ver CLAUDE.md > "Ambiente de banco").
        "DISABLE_SERVER_SIDE_CURSORS": True,
        "OPTIONS": {
            "sslmode": DB_SSLMODE,
        },
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.accounts.authentication.SupabaseJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        # Escopos aplicados explicitamente nas views de upload, exportação,
        # coleta pública e login quando esses módulos forem implementados.
        "upload": "20/hour",
        "export": "30/hour",
        "public-collection": "60/minute",
        "login": "10/minute",
    },
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}

# Supabase
SUPABASE_URL = env("SUPABASE_URL", default="")
SUPABASE_ANON_KEY = env("SUPABASE_ANON_KEY", default="")
SUPABASE_SERVICE_ROLE_KEY = env("SUPABASE_SERVICE_ROLE_KEY", default="")
# Decisão pendente (CLAUDE.md > Decisões pendentes): HS256 simétrico vs
# JWKS assimétrico. apps/accounts/authentication.py hoje assume HS256.
SUPABASE_JWT_SECRET = env("SUPABASE_JWT_SECRET", default="")
# Formato: https://<project-ref>.supabase.co/auth/v1 — claim "iss" do JWT
# do Supabase Auth, validado em apps/accounts/authentication.py.
SUPABASE_JWT_ISSUER = env("SUPABASE_JWT_ISSUER", default="")

# Celery + Redis
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/0")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://localhost:6379/0")
CELERY_TIMEZONE = TIME_ZONE
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TASK_TRACK_STARTED = True

# CORS — em produção é obrigatório vir explícito do .env (ver prod.py).
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])

# E-mail (convite de usuário, notificação de coleta, etc.)
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
DEFAULT_FROM_EMAIL = env("EMAIL_FROM", default=EMAIL_HOST_USER)

# Upload de documentos: limite de 10 MB por arquivo (ver CLAUDE.md > Tipo
# "Documento"). Ajustar client_max_body_size do Nginx do mesmo tamanho.
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

# Importação de microdado (CSV/XLSX) — arquivo bem maior que um anexo de
# Documento, por isso tem limite próprio (ver CLAUDE.md > Módulo 2 >
# "Importação de arquivo").
IMPORT_MAX_FILE_SIZE_MB = env.int("IMPORT_MAX_FILE_SIZE_MB", default=50)
IMPORT_MAX_COLUMNS = env.int("IMPORT_MAX_COLUMNS", default=500)

# Recorte com n abaixo disso exibe aviso de baixa representatividade (ver
# CLAUDE.md > "Regras estatísticas obrigatórias" #5, padrão 30).
ANALYTICS_MIN_REPRESENTATIVE_SAMPLE = env.int("ANALYTICS_MIN_REPRESENTATIVE_SAMPLE", default=30)
