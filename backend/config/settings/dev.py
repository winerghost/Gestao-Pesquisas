from .base import *  # noqa: F401,F403

DEBUG = True

# Facilita rodar localmente sem precisar declarar host/origem no .env.
if not ALLOWED_HOSTS:
    ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

CORS_ALLOW_ALL_ORIGINS = True

# Em dev, e-mail vai para o console em vez de disparar de verdade,
# a menos que EMAIL_BACKEND seja sobrescrito explicitamente no .env.
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
