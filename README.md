# BK Capta — MVP de propostas comerciais

Para o piloto com ativação manual e implantação AWS, veja [AWS_RELEASE.md](docs/AWS_RELEASE.md).
Cadastros em produção aguardam contratação e ativação pelo administrador. Não há cobrança automática.

Aplicação Django para empresas de climatização criarem propostas com identidade visual própria e acompanharem o fluxo de envio, visualização e aceite/recusa. O escopo permanece no MVP: conta, empresa, cliente, proposta e link público. Sem pagamentos, IA ou integrações Meta/Google.

## Execução local (Windows / PowerShell)

A partir de `bk_capta_mvp`, com o ambiente virtual no workspace `BK CAPTA`:

```powershell
python -m venv ..\.venv
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py collectstatic --noinput
..\.venv\Scripts\python.exe manage.py check
..\.venv\Scripts\python.exe manage.py runserver
```

Abra http://127.0.0.1:8000/ ou cadastre uma conta em `/cadastro/`. SQLite é suficiente localmente. Em Linux/macOS, crie/ative um venv e substitua o caminho do executável por `python`.

`BKCAPTA_DEBUG` mantém a precedência do Bloco 1 sobre `DEBUG`. Use ambos como `True` localmente e **ambos como `False` em produção**. Variáveis do processo têm precedência sobre o arquivo `.env`; nenhum `.env` real deve ser versionado.

## Demo comercial

```powershell
..\.venv\Scripts\python.exe manage.py seed_demo
```

O comando funciona somente com `DEBUG=True`. Cria a conta `bkcapta_demo`, a empresa fictícia Clima Demo, um cliente e três propostas com itens: instalação (rascunho), manutenção (enviada) e higienização (aceita). Os contatos usam domínios `.invalid` e telefone fictício; não envie mensagens reais a partir da demo.

A **senha aleatória é exibida somente na primeira execução**. Guarde-a localmente e faça login em `/entrar/`. Não há senha fixa no código. Se precisar de uma nova senha:

```powershell
..\.venv\Scripts\python.exe manage.py changepassword bkcapta_demo
```

Executar `seed_demo` novamente não duplica registros, itens ou eventos e não reinicia senha, decisões, títulos editados ou validade. As propostas novas valem por 14 dias. Para reiniciar toda a apresentação, use um banco local vazio e separado, sem apagar dados de trabalho. O comando recusa tomar posse de uma conta existente que não seja da demo.

Roteiro de apresentação:

1. Entre como `bkcapta_demo` e abra o dashboard e a identidade da empresa.
2. Abra a proposta de manutenção, copie seu link público e abra-o em janela anônima. A visualização aparece no painel; aberturas repetidas aumentam o contador sem duplicar o evento no histórico.
3. Aceite a manutenção e recuse a instalação em outra janela anônima. Confirme no dashboard os estados e o histórico.
4. Para demonstrar a criação, cadastre uma nova conta, salve a empresa, cadastre um cliente e crie uma proposta com item. Abra o link público e confirme uma decisão. O botão WhatsApp apenas abre `wa.me`; não é preciso enviar uma mensagem para validar o fluxo.

Sem logo, a proposta usa o monograma da empresa e preserva o layout.

## Testes e verificações

```powershell
..\.venv\Scripts\python.exe manage.py test
..\.venv\Scripts\python.exe manage.py check
..\.venv\Scripts\python.exe manage.py check --deploy
..\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
```

A suite inclui o fluxo HTTP completo, com CSRF ativo: cadastro → logout/login → empresa → cliente → proposta com item → envio → link público → visualização → aceite ou recusa → dashboard. Inclui smoke tests das rotas e da demo, idempotência, expiração, concorrência, isolamento entre empresas, health check, uploads e validação das configurações de produção. Os testes usam banco separado e diretório temporário para uploads.

No ambiente local HTTP, `check --deploy` deve avisar sobre `security.W004` (HSTS desligado), `W008` (sem redirecionamento HTTPS), `W012` (cookie de sessão sem Secure), `W016` (cookie CSRF sem Secure) e `W018` (DEBUG ligado). Uma chave local curta também gera `W009`. Esses avisos são esperados para desenvolvimento e não devem ser silenciados nem transportados para produção.

## Configuração de produção

Use `.env.production.example` como referência para as variáveis da plataforma. O template tem `SECRET_KEY` e `DATABASE_URL` vazios de propósito: substitua-os por valores privados no ambiente do deploy, nunca no Git. O template não é carregado automaticamente.

Com `DEBUG=False`, a aplicação exige:

- `SECRET_KEY`: valor aleatório próprio, com pelo menos 50 caracteres; sem o prefixo `django-insecure-`. Gere com `python -c "import secrets; print(secrets.token_urlsafe(64))"` e armazene no gerenciador de segredos da hospedagem.
- `ALLOWED_HOSTS`: hosts públicos explícitos, separados por vírgula, sem esquema ou caminho; sem curingas.
- `CSRF_TRUSTED_ORIGINS`: origens HTTPS explícitas, separadas por vírgula, sem caminho ou barra final, por exemplo `https://bkcapta.example.com`.
- `DATABASE_URL`: URL PostgreSQL fornecida pela hospedagem. Use as opções SSL exigidas pelo provedor, como `?sslmode=require`, e proteja credenciais e acesso ao banco.
- `MEDIA_ROOT`: caminho absoluto em volume persistente, separado de `STATIC_ROOT`.

Em produção, os cookies de sessão/CSRF usam Secure e o aplicativo redireciona HTTP para HTTPS. O proxy deve remover `X-Forwarded-Proto` enviado pelo cliente e definir esse cabeçalho de acordo com a conexão real. Não exponha o Gunicorn diretamente à internet nem aceite cabeçalhos de proxy de origem não confiável.

HSTS começa com 3.600 segundos. `SECURE_HSTS_INCLUDE_SUBDOMAINS=False` e `SECURE_HSTS_PRELOAD=False` são escolhas conservadoras para o primeiro deploy: `check --deploy` gera **W005 e W021**, que estão revisados. Não habilite cobertura de subdomínios ou preload apenas para remover avisos; confirme antes HTTPS para todos os subdomínios e a intenção de participar da lista de preload. Nenhum aviso é silenciado no código.

A configuração foi verificada com variáveis de produção e uma URL PostgreSQL fictícia, sem conectar a um servidor externo. Esse check valida a configuração; a conexão real e o health check precisam ser confirmados no ambiente de hospedagem.

## Checklist do primeiro deploy

1. Configure `DEBUG=False` e `BKCAPTA_DEBUG=False`, chave forte, hosts, origens HTTPS e PostgreSQL. Não execute a demo em produção.
2. Provisione o banco e backups; configure um volume persistente para `MEDIA_ROOT` e seu backup.
3. Instale `requirements.txt` no ambiente Linux da hospedagem e execute `python manage.py migrate`.
4. Execute `python manage.py collectstatic --noinput`. WhiteNoise serve os estáticos versionados/comprimidos; não serve uploads de usuários.
5. Execute `python manage.py check` e `python manage.py check --deploy --fail-level ERROR` com as variáveis reais. Revise W005/W021 conforme a política de HTTPS do domínio; outros avisos devem ser resolvidos antes de publicar.
6. Inicie `gunicorn bkcapta.wsgi:application --bind 0.0.0.0:8000` atrás de proxy HTTPS. Gunicorn é para o deploy Linux; use `runserver` somente localmente.
7. A aplicação serve somente as logos atualmente cadastradas em `/media/logos/<arquivo>`, com validação do formato da imagem e `nosniff`. Mantenha `MEDIA_ROOT` no volume persistente. Outros arquivos de mídia não são publicados. Teste upload, acesso ao arquivo e permanência após reiniciar/reimplantar.
8. Configure a sonda de saúde em `/health/` com um Host presente em `ALLOWED_HOSTS`. A rota aceita GET/HEAD sem login e faz `SELECT 1`: responde `200 {"status":"ok"}` ou `503 {"status":"unavailable"}`, sem dados da conexão. Apenas essa rota é dispensada do redirecionamento HTTPS para sondas internas; mantenha validação de Host.
9. Confirme cadastro/login, criação de cliente/proposta, acesso público, decisão e dashboard sobre HTTPS. Teste a proposta com e sem logo.
10. Revise `git status` e os arquivos rastreados: apenas `.env.example` e `.env.production.example` podem entrar no Git; banco, `.env`, logos reais e senhas ficam fora.

## Logos e uploads

O formulário mantém a validação de imagem do Django/Pillow e rejeita logos acima de 2 MB. Configure também o limite do corpo da requisição no proxy considerando o overhead do formulário multipart. PNG/JPEG são adequados; arquivos que não sejam imagens válidas são rejeitados. Sem logo ou após limpar o campo, o link público continua funcionando com o monograma.

Localmente, Django serve `/media/` com DEBUG ligado. Em produção, a rota pública restrita de logos lê as imagens cadastradas do volume persistente; WhiteNoise continua sendo somente para estáticos. Ao substituir ou limpar uma imagem, Django não apaga automaticamente o arquivo anterior: considere a retenção desses arquivos no backup e na manutenção do volume, sem adicionar integrações de armazenamento neste MVP.

Para as regras de domínio e o escopo inicial, veja `CODEX_BRIEF.md` e `ROADMAP_48H.md`.

Referências de revisão: [checklist oficial do Django](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/) e [WhiteNoise com Django](https://whitenoise.readthedocs.io/en/stable/django.html).
