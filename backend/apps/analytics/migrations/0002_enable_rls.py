from django.db import migrations

# Mesma lógica das demais migrations 0002_enable_rls: RLS como defesa em
# profundidade, sem policies — só a role do Django (dona da tabela) lê e
# escreve aqui (ver CLAUDE.md > decisão de arquitetura #6).
ENABLE_RLS = "ALTER TABLE analytics_aggregate ENABLE ROW LEVEL SECURITY;"
DISABLE_RLS = "ALTER TABLE analytics_aggregate DISABLE ROW LEVEL SECURITY;"


class Migration(migrations.Migration):
    dependencies = [
        ("analytics", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(sql=ENABLE_RLS, reverse_sql=DISABLE_RLS),
    ]
