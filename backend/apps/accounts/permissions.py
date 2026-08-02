"""
Matriz de papéis por módulo (ver CLAUDE.md > "Papéis e permissões") e
infraestrutura de permissão por objeto sobre ela.

Os models de negócio (Study, Question, Response, View...) ainda não
existem — entram a partir do roadmap passo 3 em diante. Este módulo já
fixa a matriz e a checagem de acesso; cada app futuro só precisa apontar
`module_key` e o nível mínimo exigido na sua view.

Todo has_object_permission aqui assume que o objeto tem (ou é) uma
Organization, e nunca confia em id de URL sem checar Membership —
prevenção de BOLA/IDOR (ver CLAUDE.md > "Boas práticas obrigatórias").
"""

from rest_framework import permissions

from .models import Membership

# Nível de acesso por módulo e papel, direto da tabela de "Papéis e
# permissões" do CLAUDE.md. "none" bloqueia; os demais valores são
# comparados por ordem (ver _LEVEL_ORDER), não por igualdade de string.
#
# "collection" cobre o que a tabela chama de "coletar"/"ver progresso":
# ações de campo (responder, ver progresso da coleta). "collection_import"
# é um recorte mais estrito dentro do mesmo módulo 2, para a ação
# "importar" — a tabela lista "importar" só para analista (e "total" para
# admin), e "coletar" só para pesquisador; são capacidades diferentes, não
# dois pontos da mesma escala, por isso viraram chaves separadas.
ROLE_MODULE_ACCESS = {
    Membership.Role.ADMIN: {
        "questionnaire": "full",
        "collection": "full",
        "collection_import": "full",
        "data_management": "full",
        "analytics": "full",
    },
    Membership.Role.ANALISTA: {
        "questionnaire": "write",
        "collection": "write",
        "collection_import": "write",
        "data_management": "write",
        "analytics": "write",
    },
    Membership.Role.PESQUISADOR: {
        "questionnaire": "read",
        "collection": "write",
        "collection_import": "none",
        "data_management": "none",
        "analytics": "none",
    },
    Membership.Role.CLIENTE: {
        "questionnaire": "read",
        "collection": "read",
        "collection_import": "none",
        "data_management": "none",
        "analytics": "read",
    },
}

_LEVEL_ORDER = {"none": 0, "read": 1, "write": 2, "full": 3}


def get_membership(user, organization):
    """Retorna a Membership do usuário na organização, ou None."""
    if not user or not getattr(user, "is_authenticated", False) or organization is None:
        return None
    return (
        Membership.objects.filter(user=user, organization=organization)
        .select_related("organization")
        .first()
    )


def has_module_access(user, organization, module_key, minimum="read"):
    """Verifica se o usuário tem, no mínimo, `minimum` de acesso no módulo."""
    membership = get_membership(user, organization)
    if membership is None:
        return False
    level = ROLE_MODULE_ACCESS.get(membership.role, {}).get(module_key, "none")
    return _LEVEL_ORDER.get(level, 0) >= _LEVEL_ORDER.get(minimum, 0)


class IsOrganizationMember(permissions.BasePermission):
    """
    Permissão base: exige Membership do usuário na organização do objeto.
    Usar diretamente quando o módulo não tem distinção de nível (ex: leitura
    do próprio perfil), ou como base para HasModuleAccess.
    """

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        organization = getattr(obj, "organization", obj)
        return get_membership(request.user, organization) is not None


class HasModuleAccess(IsOrganizationMember):
    """
    Permissão parametrizada por módulo e nível mínimo.

    Uso na view:
        permission_classes = [HasModuleAccess.for_module("analytics", "write")]

    Ou declarando atributos na própria view (mais legível quando a view já
    tem várias permission_classes):
        module_key = "analytics"
        minimum_level = "write"
        permission_classes = [HasModuleAccess]
    """

    module_key = None
    minimum_level = "read"

    def has_object_permission(self, request, view, obj):
        organization = getattr(obj, "organization", obj)
        module_key = getattr(view, "module_key", self.module_key)
        minimum_level = getattr(view, "minimum_level", self.minimum_level)
        if module_key is None:
            raise ValueError("HasModuleAccess exige module_key definido na view ou via for_module().")
        return has_module_access(request.user, organization, module_key, minimum_level)

    @classmethod
    def for_module(cls, module_key, minimum_level="read"):
        return type(
            f"HasModuleAccess_{module_key}_{minimum_level}",
            (cls,),
            {"module_key": module_key, "minimum_level": minimum_level},
        )
