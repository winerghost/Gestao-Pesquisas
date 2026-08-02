from django.db import migrations

# Tabelas do próprio Django (auth, contenttypes, admin, sessions,
# django_migrations) e as M2M que o PermissionsMixin gera automaticamente
# (accounts_user_groups, accounts_user_user_permissions) também ficam no
# schema public exposto do Supabase. Mesma lógica do item 6 do CLAUDE.md e
# das migrations 0002_enable_rls de accounts/studies/questionnaire: RLS
# como defesa em profundidade, sem nenhuma policy — só a role do Django
# (dona das tabelas) as usa, anon/authenticated ficam bloqueados por padrão.
TABLES = [
    "accounts_user_groups",
    "accounts_user_user_permissions",
    "auth_group",
    "auth_group_permissions",
    "auth_permission",
    "django_admin_log",
    "django_content_type",
    "django_migrations",
    "django_session",
]

ENABLE_RLS = "\n".join(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;" for table in TABLES)
DISABLE_RLS = "\n".join(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;" for table in reversed(TABLES))


class Migration(migrations.Migration):
    # Dependências explícitas nas migrations finais de admin/auth/contenttypes/
    # sessions: sem elas, o executor do Django pode aplicar esta migration
    # antes de django_admin_log/auth_*/django_session existirem, porque não
    # há nenhuma dependência implícita entre accounts e esses apps.
    dependencies = [
        ("accounts", "0002_enable_rls"),
        ("admin", "0003_logentry_add_action_flag_choices"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
        ("sessions", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(sql=ENABLE_RLS, reverse_sql=DISABLE_RLS),
    ]
