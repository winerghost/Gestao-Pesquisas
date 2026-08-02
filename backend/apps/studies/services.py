from apps.accounts.permissions import has_module_access

from .models import Study


def build_study_summary(study, user):
    """
    Monta o payload de GET /api/studies/{id}/summary/ (ver CLAUDE.md >
    "Contrato do endpoint de resumo do Estudo").

    Os módulos 1 (Questionário) e 3 (Gestão de Dados) e a contagem de
    perguntas/respostas/inconsistências/visões dependem de models que
    ainda não existem (Question no passo 4, Response no passo 7,
    inconsistência no passo 10, View no passo 9). Até lá, os `metric`
    ficam em 0 e o `enabled` reflete só o que já é conhecível pelo Study
    hoje. Cada TODO abaixo indica exatamente o que precisa trocar quando
    o model correspondente existir.
    """
    can_edit_questionnaire = has_module_access(user, study.organization, "questionnaire", "write")

    modules = [
        {
            "step": 1,
            "key": "questionnaire",
            "label": "Questionário",
            # TODO(passo 4): Question.objects.filter(study=study, hidden=False).count()
            "metric": 0,
            "metric_label": "perguntas",
            # TODO(passo 4): Question.objects.filter(study=study, hidden=True).count()
            "hidden_count": 0,
            "enabled": True,
        },
        {
            "step": 2,
            "key": "collection",
            "label": "Distribuição e Coleta",
            # TODO(passo 7): Response.objects.filter(study=study).count()
            "metric": 0,
            "metric_label": "respostas",
            # Módulo 2 fica desabilitado até o questionário ser publicado.
            # Proxy atual: Study.status == PUBLISHED. Trocar para checar a
            # existência de QuestionnaireVersion publicada quando ela existir.
            "enabled": study.status == Study.Status.PUBLISHED,
        },
        {
            "step": 3,
            "key": "data_management",
            "label": "Gestão de Dados",
            # TODO(passo 10): contagem de inconsistências pendentes
            "metric": 0,
            "metric_label": "inconsistências",
            # CLAUDE.md só documenta gate explícito para os módulos 2 e 4;
            # módulo 3 não tem condição declarada, então fica sempre habilitado.
            "enabled": True,
        },
        {
            "step": 4,
            "key": "analysis",
            "label": "Análise de Resultados",
            # TODO(passo 9): View.objects.filter(study=study).count()
            "metric": 0,
            "metric_label": "visões",
            # Módulo 4 fica desabilitado enquanto não houver respostas.
            # TODO(passo 7): trocar para Response.objects.filter(study=study).exists()
            "enabled": False,
        },
    ]

    actions = {
        "can_test": can_edit_questionnaire,
        "can_publish": can_edit_questionnaire,
        "can_download": can_edit_questionnaire,
    }

    return {
        "id": study.id,
        "name": study.name,
        "status": study.status,
        "created_at": study.created_at,
        "updated_at": study.updated_at,
        "modules": modules,
        "actions": actions,
    }
