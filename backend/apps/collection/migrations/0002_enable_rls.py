from django.db import migrations

# Mesma lógica das migrations 0002_enable_rls de accounts/studies/
# questionnaire: RLS como defesa em profundidade, sem policies — só a
# role do Django (dona da tabela) lê e escreve aqui.
ENABLE_RLS = "ALTER TABLE collection_import_mapping_template ENABLE ROW LEVEL SECURITY;"
DISABLE_RLS = "ALTER TABLE collection_import_mapping_template DISABLE ROW LEVEL SECURITY;"


class Migration(migrations.Migration):
    dependencies = [
        ("collection", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(sql=ENABLE_RLS, reverse_sql=DISABLE_RLS),
    ]
