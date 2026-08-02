from django.db import migrations

# Mesma lógica de apps/accounts/migrations/0002_enable_rls.py e
# apps/studies/migrations/0002_enable_rls.py: RLS como defesa em
# profundidade, sem policies (deny-all para anon/authenticated), porque só
# a role do Django (owner das tabelas) lê e escreve aqui.
TABLES = [
    "questionnaire_question_group",
    "questionnaire_question",
    "questionnaire_option",
    "questionnaire_scale",
    "questionnaire_scale_option",
    "questionnaire_special_code",
    "questionnaire_code_list",
    "questionnaire_code_list_item",
    "questionnaire_version",
]

ENABLE_RLS = "\n".join(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;" for table in TABLES)
DISABLE_RLS = "\n".join(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;" for table in reversed(TABLES))


class Migration(migrations.Migration):
    dependencies = [
        ("questionnaire", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(sql=ENABLE_RLS, reverse_sql=DISABLE_RLS),
    ]
