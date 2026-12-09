-- Tabela de licenças para assinatura mensal
create table if not exists public.licencas (
    id uuid primary key default gen_random_uuid(),
    chave_licenca text not null unique,
    cliente_nome text,
    hwid text,
    ativo boolean not null default true,
    data_validade date not null,
    criado_em timestamptz not null default now(),
    ultimo_acesso_em timestamptz
);

-- Índice para acelerar buscas por chave
create index if not exists idx_licencas_chave on public.licencas (chave_licenca);

-- Segurança: habilita RLS e não cria políticas para a role 'anon'.
-- Assim ninguém consegue listar ou alterar licenças diretamente pela API REST pública.
-- Apenas a Edge Function (usando service_role) acessa esta tabela.
alter table public.licencas enable row level security;

-- Exemplo de inserção de uma licença de teste (válida por 30 dias, sem HWID vinculado):
-- insert into public.licencas (chave_licenca, cliente_nome, ativo, data_validade)
-- values ('FGTS-2026-TESTE-0001', 'Cliente Exemplo', true, (current_date + interval '30 days')::date);
