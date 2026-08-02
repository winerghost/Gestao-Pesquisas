from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403

DEBUG = False

# Nunca subir produção com host/origem vazios — falha cedo em vez de expor
# um Django com ALLOWED_HOSTS aberto ou CORS liberado por acidente.
if not ALLOWED_HOSTS:
    raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS precisa estar definido em produção.")
if not CORS_ALLOWED_ORIGINS:
    raise ImproperlyConfigured("CORS_ALLOWED_ORIGINS precisa estar definido em produção.")
if SECRET_KEY == "inseguro-trocar-antes-de-produção":
    raise ImproperlyConfigured("DJANGO_SECRET_KEY precisa estar definido em produção.")

EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"

SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True

# Atrás de Nginx/Cloudflare (ver CLAUDE.md > Produção).
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
