from django.db import migrations

# Mesma lógica das demais migrations *_enable_rls: RLS como defesa em
# profundidade, sem policies — só a role do Django (dona da tabela) lê e
# escreve aqui (ver CLAUDE.md > decisão de arquitetura #6).
ENABLE_RLS = "ALTER TABLE analytics_view ENABLE ROW LEVEL SECURITY;"
DISABLE_RLS = "ALTER TABLE analytics_view DISABLE ROW LEVEL SECURITY;"


class Migration(migrations.Migration):
    dependencies = [
        ("analytics", "0003_view"),
    ]

    operations = [
        migrations.RunSQL(sql=ENABLE_RLS, reverse_sql=DISABLE_RLS),
    ]
