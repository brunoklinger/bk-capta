# Brief para o Codex — BK Capta

Você está trabalhando no MVP **BK Capta**, um SaaS para empresas de climatização criarem **orçamentos interativos**.

## Regra principal

Não ampliar o escopo sem necessidade. O MVP precisa permitir:

`conta → identidade da empresa → cliente → proposta → link público → visualização → aceite`

## Stack

- Python
- Django
- PostgreSQL em produção
- SQLite permitido no desenvolvimento
- HTML/CSS/JS simples
- Sem SPA nesta fase

## Regras de domínio

- Todo dado privado deve pertencer ao usuário autenticado.
- Nunca permitir que uma empresa acesse clientes/propostas de outra.
- O link público usa `public_token` UUID, nunca ID sequencial.
- Proposta pública pode ser vista sem login.
- Primeira abertura muda status para `VIEWED`, exceto se já estiver ACCEPTED/DECLINED.
- Aceite/recusa são POSTs.
- A identidade visual vem de `CompanyProfile`.
- WhatsApp deve ser normalizado para apenas dígitos antes de construir wa.me.

## Prioridades

1. Segurança de tenancy.
2. Fluxo funcional.
3. Responsividade.
4. Clareza visual.
5. Só então recursos extras.

## Não fazer agora

- Meta/Google APIs
- chatbot IA
- financeiro
- OS
- estoque
- PMOC
- multiempresa por usuário
- permissões sofisticadas
