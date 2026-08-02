from django.db import migrations

# Mesma lógica de apps/accounts/migrations/0002_enable_rls.py: RLS como
# defesa em profundidade, sem policies (deny-all para anon/authenticated),
# porque só a role do Django (owner da tabela) lê e escreve aqui.
ENABLE_RLS = "ALTER TABLE studies_study ENABLE ROW LEVEL SECURITY;"
DISABLE_RLS = "ALTER TABLE studies_study DISABLE ROW LEVEL SECURITY;"


class Migration(migrations.Migration):
    dependencies = [
        ("studies", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(sql=ENABLE_RLS, reverse_sql=DISABLE_RLS),
    ]
