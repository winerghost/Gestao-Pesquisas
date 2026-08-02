from django.db import migrations

# Mesma lógica das demais migrations 0002_enable_rls: RLS como defesa em
# profundidade, sem policies — só a role do Django (dona da tabela) lê e
# escreve aqui (ver CLAUDE.md > decisão de arquitetura #6).
TABLES = [
    "collection_import_batch",
    "collection_respondent",
    "collection_response",
]

ENABLE_RLS = "\n".join(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;" for table in TABLES)
DISABLE_RLS = "\n".join(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;" for table in TABLES)


class Migration(migrations.Migration):
    dependencies = [
        ("collection", "0003_import_batch_respondent_response"),
    ]

    operations = [
        migrations.RunSQL(sql=ENABLE_RLS, reverse_sql=DISABLE_RLS),
    ]
