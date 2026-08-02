import warnings

from .base import *  # noqa: F401,F403

DEBUG = True

# Facilita rodar localmente sem precisar declarar host/origem no .env.
if not ALLOWED_HOSTS:
    ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

# Sem trava em dev (ao contrário de prod.py) — só avisa, porque é comum
# testar contra um Postgres local sem SSL configurado.
if DB_SSLMODE not in VALID_DB_SSLMODES:
    warnings.warn(
        f"DB_SSLMODE={DB_SSLMODE!r} fora de {sorted(VALID_DB_SSLMODES)} — "
        "ok em dev local, nunca use isso em produção.",
        stacklevel=2,
    )

CORS_ALLOW_ALL_ORIGINS = True

# Em dev, e-mail vai para o console em vez de disparar de verdade,
# a menos que EMAIL_BACKEND seja sobrescrito explicitamente no .env.
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
