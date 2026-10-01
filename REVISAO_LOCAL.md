# Revisão inicial local

Raiz: `BK CAPTA/bk_capta_mvp`. Ambiente: `BK CAPTA/.venv`.
Execução pelo Python do ambiente, sem ativação do PowerShell.

## Correções

- Configuração de arquivos estáticos migrada de `STATICFILES_STORAGE` para `STORAGES`, utilizada pelo Django instalado.
- Parâmetro `next` no cadastro de clientes validado para impedir redirecionamentos para sites externos.
- `.env` local criado a partir do exemplo, com chave secreta aleatória.
- `BKCAPTA_DEBUG` tem precedência sobre `DEBUG` para evitar a colisão com a variável `DEBUG=release` herdada do Windows.
- Instruções do README ajustadas para executar diretamente o Python do ambiente virtual.

## Verificações automatizadas

`core/tests.py` verifica cadastro com criação de empresa, login/logout, renderização das páginas privadas, proposta pública, exigência de POST e CSRF no aceite, isolamento das rotas privadas entre duas empresas, rejeição de cliente de outra empresa na proposta e redirecionamentos seguros.
Os testes utilizam banco separado do banco local.

Resultado: 5 testes aprovados; `manage.py check` sem erros; dependências verificadas com `pip check` sem conflitos. Migration `core/0001_initial.py` criada e aplicada, junto das migrations de `admin`, `auth`, `contenttypes` e `sessions`. Arquivos estáticos coletados com sucesso.

Servidor iniciado em segundo plano com `runserver 127.0.0.1:8000 --noreload`. PID em `runserver.pid`; logs em `runserver.stdout.log` e `runserver.stderr.log`.
Verificação HTTP: `/` redireciona ao login e retorna 200; `/cadastro/` e `/static/core/app.css` retornam 200. O painel autenticado foi validado nos testes.

## Pontos encontrados para revisão posterior

- `valid_until` é exibido, mas a data não expira a proposta automaticamente; o aceite verifica o status `EXPIRED`, não a data.
- O aceite/recusa repetido pode registrar eventos repetidos. A recusa também permite alterar uma proposta já marcada como `EXPIRED`.
- A numeração por empresa usa `Max + 1`: há restrição de unicidade, mas duas criações concorrentes podem gerar erro de integridade.
- O admin padrão concede acesso conforme permissões Django; não está limitado por empresa. Contas comuns não recebem `is_staff` no cadastro. Não conceder acesso administrativo a clientes sem revisar essas permissões.
- O vínculo entre cliente e empresa da proposta é filtrado nos formulários privados, mas não há validação equivalente no modelo para gravações pelo admin ou scripts.
- O link público por UUID permite acesso a quem possuir o link, conforme o fluxo existente do produto.

Esses pontos foram registrados sem ampliar o escopo do MVP. O ambiente local usa SQLite e `DEBUG=True`; esta configuração não é uma configuração de produção.
