from django.db import migrations

# RLS aqui é defesa em profundidade, não a camada de autorização primária
# (ver CLAUDE.md > "Decisões de arquitetura já fechadas", item 6). Quem lê
# e escreve essas tabelas é sempre a role do Django, dona das tabelas — e
# por isso já fora do alcance de RLS (Postgres não aplica RLS ao owner nem
# a roles com BYPASSRLS, como service_role no Supabase).
#
# Nenhuma policy é criada de propósito: com RLS ativado e zero policies,
# o Postgres nega por padrão qualquer acesso às roles anon/authenticated
# usadas pela Data API do Supabase. Isso é o comportamento desejado, já
# que o frontend nunca acessa essas tabelas direto pelo Supabase.
ENABLE_RLS = """
ALTER TABLE accounts_organization ENABLE ROW LEVEL SECURITY;
ALTER TABLE accounts_user ENABLE ROW LEVEL SECURITY;
ALTER TABLE accounts_membership ENABLE ROW LEVEL SECURITY;
"""

DISABLE_RLS = """
ALTER TABLE accounts_membership DISABLE ROW LEVEL SECURITY;
ALTER TABLE accounts_user DISABLE ROW LEVEL SECURITY;
ALTER TABLE accounts_organization DISABLE ROW LEVEL SECURITY;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(sql=ENABLE_RLS, reverse_sql=DISABLE_RLS),
    ]
