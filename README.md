# BK Capta — MVP de Orçamentos Interativos

MVP funcional para empresas de climatização criarem propostas comerciais personalizadas, enviarem por link e acompanharem visualização/aceite.

## O que já está incluído

- Cadastro e login
- Perfil da empresa com logo, CNPJ, WhatsApp, endereço e cores
- Cadastro de clientes
- Propostas com itens, instalação, desconto, prazo, garantia e pagamento
- Link público seguro por UUID
- Proposta responsiva com identidade visual da empresa
- Status: Rascunho → Enviada → Visualizada → Aceita/Recusada
- Contador e data da primeira/última visualização
- Botão para enviar a proposta pelo WhatsApp
- Botão "Tenho uma dúvida" no lado do cliente
- Dashboard de propostas
- Duplicar proposta
- Painel administrativo do Django

## Instalação rápida no Windows / VS Code

```powershell
# A partir da pasta bk_capta_mvp, com o venv no workspace BK CAPTA:
python -m venv ..\.venv
..\.venv\Scripts\python.exe -m pip install --upgrade pip
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py check
..\.venv\Scripts\python.exe manage.py runserver
```

Abra:

- Aplicação: http://127.0.0.1:8000/
- Cadastro: http://127.0.0.1:8000/cadastro/

## PostgreSQL

Quando quiser trocar o SQLite local por PostgreSQL, altere no `.env`:

```env
DATABASE_URL=postgresql://usuario:senha@localhost:5432/bkcapta
```

Depois:

```powershell
..\.venv\Scripts\python.exe manage.py migrate
```

## Fluxo principal do MVP

1. Empresa cria a conta.
2. Cadastra logo, cores, CNPJ, WhatsApp e endereço.
3. Cadastra cliente.
4. Cria proposta e adiciona itens.
5. Clica em "Enviar no WhatsApp".
6. Cliente recebe o link.
7. Ao abrir, a proposta muda para **Visualizada**.
8. Cliente aceita ou recusa.
9. Empresa acompanha tudo no painel.

## Escopo congelado para as primeiras 48h

Não implementar agora:

- Meta Ads / Google Ads
- IA atendendo WhatsApp
- OS / PMOC / estoque / financeiro
- Assinatura digital avançada
- Emissão fiscal
- Multiusuário complexo
- Pagamento online

Esses itens entram depois da validação com clientes reais.

## Próximo passo

Veja `ROADMAP_48H.md` e `CODEX_BRIEF.md`.
