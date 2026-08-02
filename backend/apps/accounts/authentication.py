import jwt
from django.conf import settings
from rest_framework import authentication, exceptions

from .models import User


class SupabaseJWTAuthentication(authentication.BaseAuthentication):
    """
    Valida o JWT emitido pelo Supabase Auth (header `Authorization: Bearer <token>`)
    e projeta (get_or_create) o usuário correspondente no banco local.

    ATENÇÃO — decisão pendente (ver CLAUDE.md > "Decisões pendentes: Chaves
    do Supabase, HS256 ou JWKS?"): esta implementação assume HS256 simétrico
    com SUPABASE_JWT_SECRET, que é o formato hoje presente no .env do
    projeto. Se o Supabase do projeto migrar para chave assimétrica (JWKS),
    o método `_decode` precisa trocar para verificação por chave pública
    (ex: usando um JWKS client), e o segredo simétrico deixa de ser usado.
    """

    keyword = "Bearer"

    def authenticate(self, request):
        auth_header = authentication.get_authorization_header(request).decode("utf-8")
        if not auth_header or not auth_header.startswith(f"{self.keyword} "):
            return None

        token = auth_header[len(self.keyword) + 1 :].strip()
        if not token:
            return None

        payload = self._decode(token)
        user = self._get_or_create_user(payload)

        if not user.is_active:
            raise exceptions.AuthenticationFailed("Usuário inativo.")

        return (user, token)

    def authenticate_header(self, request):
        return self.keyword

    def _decode(self, token):
        if not settings.SUPABASE_JWT_SECRET:
            raise exceptions.AuthenticationFailed(
                "SUPABASE_JWT_SECRET não configurado no servidor."
            )
        try:
            return jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                audience="authenticated",
                options={"require": ["exp", "sub"]},
            )
        except jwt.ExpiredSignatureError:
            raise exceptions.AuthenticationFailed("Token expirado.")
        except jwt.InvalidTokenError as exc:
            raise exceptions.AuthenticationFailed(f"Token inválido: {exc}")

    def _get_or_create_user(self, payload):
        supabase_id = payload.get("sub")
        email = payload.get("email", "")

        if not supabase_id:
            raise exceptions.AuthenticationFailed("Token sem claim 'sub'.")

        user, created = User.objects.get_or_create(
            id=supabase_id,
            defaults={"email": email},
        )

        # Mantém o e-mail local sincronizado com o Supabase, sem sobrescrever
        # outros campos que só existam localmente (full_name, is_active...).
        if not created and email and user.email != email:
            user.email = email
            user.save(update_fields=["email", "updated_at"])

        return user
