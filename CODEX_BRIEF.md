# Brief para o Codex — BK Capta

Você está trabalhando no MVP **BK Capta**, um SaaS de propostas comerciais interativas. A aquisição e a comunicação comercial começam por **climatização**, mas o **motor do produto é horizontal**.

## Regra principal

Não ampliar o escopo sem necessidade. O MVP precisa permitir:

`conta → identidade da empresa → cliente → proposta → link público → visualização → aceite`

## Arquitetura de segmento

- Nunca acople regra de negócio nova diretamente a climatização.
- Segmento é **configuração/dado**, não condição do motor.
- Não criar condicionais como `if segmento == "climatizacao"` para controlar o fluxo central.
- O fluxo de proposta deve continuar genérico para qualquer empresa.
- Use `ProposalTemplate` para textos, labels e valores padrão específicos por segmento.
- `CompanyProfile.business_segment` identifica o segmento comercial da empresa sem limitar os valores possíveis.
- `CompanyProfile.proposal_template` escolhe opcionalmente uma apresentação específica.
- Se nenhuma template for selecionada, o sistema usa labels genéricos seguros.
- Climatização é o primeiro template vertical e pode continuar sendo o foco de marketing inicial.
- Novos segmentos devem entrar preferencialmente como novos registros/configurações, sem reconstruir o núcleo.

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
- Primeira abertura muda status para `VIEWED`, exceto se já estiver finalizada.
- Aceite/recusa são POSTs.
- A identidade visual vem de `CompanyProfile`.
- WhatsApp deve ser normalizado para apenas dígitos antes de construir wa.me.
- Cliente selecionado em uma proposta deve pertencer à mesma empresa.
- Estados finais da proposta não podem ser sobrescritos.

## Prioridades

1. Segurança de tenancy.
2. Fluxo funcional.
3. Motor genérico e extensível por configuração.
4. Responsividade.
5. Clareza visual.
6. Só então recursos extras.

## Não fazer agora

- Meta/Google APIs
- chatbot IA
- financeiro
- OS
- estoque
- PMOC
- multiempresa por usuário
- permissões sofisticadas
- campos arbitrários por segmento
- editor visual de templates
