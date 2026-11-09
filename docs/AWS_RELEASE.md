# BK Capta — publicação e operação do piloto na AWS

Estado em 08/11/2026: instância exclusiva `bk-capta` criada no Lightsail, Virginia,
Ubuntu 24.04, 1 GB RAM, 2 vCPUs e 40 GB, plano autorizado de US$ 7/mês antes de
impostos e extras. O responsável confirmou que nunca utilizou o sistema com
clientes reais: a publicação seguirá com base nova, sem importar registros de
teste e sem apagar os volumes antigos. Por sua orientação, o aplicativo permanece
sem envio de e-mail; o suporte atual é pelo WhatsApp. O serviço foi publicado em
https://bkcapta.duckdns.org com HTTPS. Administrador criado pelo responsável;
cliente/proposta/aceite/garantia/QR/manutenção validados com dados sintéticos.
A atualização de primeiro acesso passou pelos 115 testes no CI e a validação no
host terminou com `FINAL_VALIDATION_OK`; banco, mídia e UUIDs foram restaurados em
ambiente separado. O backup diário local e externo está ativo. O bucket de US$ 1/mês
foi autorizado, criado e associado exclusivamente à instância `bk-capta`; envio,
download e restauração isolada foram confirmados em 08/11/2026 às 19h08 de São Paulo.
Mensalidade de R$ 39,90 e suporte pelo WhatsApp (38) 99891-8047 foram definidos.
O produto mensal foi criado na Cakto, mas o checkout acrescenta R$ 0,99 ao comprador.
A decisão sobre o total, a entrega do acesso e as condições de cancelamento continuam
pendentes; este estado não representa liberação de vendas.

## Destino e dados existentes

O pacote `compose.aws.yml` é para um host Linux com Docker Engine e Compose v2,
portas 80/443 livres e domínio próprio apontando ao IP fixo do host. Pode ser
Lightsail ou EC2. A escolha do servidor e custo deve ser confirmada antes de criar
recursos. Não instale este proxy em um host que já usa Nginx/Caddy nas mesmas portas.
Não modifique os serviços KLINGER AI ou KAP Gestão para acomodar este aplicativo.

### Configuração inicial de 1 GB

Gunicorn inicia com um processo e duas threads; `WEB_WORKERS` e `WEB_THREADS`
podem ser definidos em `.env.aws` após medir a capacidade. O PostgreSQL inicia com
64 MB de shared buffers, 20 conexões, 2 MB de work_mem e 32 MB de maintenance_work_mem.
Esses ajustes reduzem o consumo inicial, mas não garantem um número de clientes.
Antes de liberar vendas, medir memória, swap, latência e erros com propostas, QR,
logos e backup concorrente. Verificar ausência de OOM/reinícios e observar créditos
de CPU. Se houver falta de memória ou lentidão persistente, revisar a configuração
e propor aumento de capacidade ao responsável antes de contratar outro plano.

No Railway, o projeto `30ee9295-1c76-4070-9869-1501fba92792` teve o teste gratuito
expirado. O último código publicado foi `387fc4b`. Os volumes do PostgreSQL e das
logos continuavam cadastrados, porém sem serviço ativo. Não há backup do BK Capta
identificado nos arquivos consultados. Código no GitHub não contém esses dados.

Nesta implantação, inicie uma base nova conforme a decisão acima. Se futuramente
forem necessários os registros antigos, recupere um dump do PostgreSQL e a mídia
para análise em ambiente separado antes de decidir como incorporá-los.
Não apague os volumes antigos nem considere uma base vazia uma migração concluída.
Para manter links de propostas, certificados e QR existentes, preserve os UUIDs do
banco e disponibilize o domínio original ou um redirecionamento controlado. Uma
mudança de domínio exige reemissão das etiquetas quando o domínio antigo não puder
redirecionar. Tokens UUID preservados sozinhos não corrigem etiquetas com host antigo.

## Preparação de uma instalação nova

1. Entrar na conta AWS correta, conferir instâncias existentes, capacidade e custo.
2. Usar um host dedicado ou preparar um proxy separado após revisar a infraestrutura.
3. Instalar Docker e Compose pelo repositório oficial Docker. SSH restrito ao operador;
   somente HTTP/HTTPS públicos. PostgreSQL e aplicação não publicam portas externas.
4. Colocar o código privado em `/opt/bkcapta` por acesso GitHub já autorizado ou pacote
   de release. Não colocar credenciais no repositório, na linha de comando ou nos logs.
5. Executar no host, substituindo o domínio pelo endereço aprovado:

```bash
cd /opt/bkcapta
python3 deploy/prepare.py --domain capta.SEUDOMINIO.com
docker compose --env-file .env.aws -f compose.aws.yml config --quiet
docker compose --env-file .env.aws -f compose.aws.yml build
```

O e-mail de suporte é opcional: omita `--support-email` para manter o contato em
branco. Quando um endereço real for aprovado, configure `BKCAPTA_SUPPORT_EMAIL`
em `.env.aws` e recrie somente o serviço web; não execute o preparador novamente.
Os links de e-mail não são exibidos quando o campo está vazio.

O domínio do exemplo deve ser substituído por letras minúsculas. O preparador cria
segredos aleatórios em pasta privada e recusa sobrescrever configuração existente.
Não execute novamente para atualizar a aplicação. Proteja `.env.aws` e
`.deploy-secrets` no backup do servidor; eles não devem ser enviados ao cliente.

### Banco e importação

Inicie primeiro somente o banco:

```bash
docker compose --env-file .env.aws -f compose.aws.yml up -d db
```

Se houver dados antigos, restaure um dump PostgreSQL em um banco vazio no destino
ANTES de iniciar o web, usando `pg_restore --no-owner --no-privileges --exit-on-error`.
Primeiro ensaie em um banco separado e confira usuários, empresas, clientes,
propostas, serviços, manutenções e UUIDs. A imagem PostgreSQL 18 foi escolhida para
compatibilidade com a versão que constava no Railway. Confirme a versão do dump.
Copie a mídia preservando caminhos `logos/...`, permissões do usuário 10001 e hashes.
Não use `--clean` contra um banco que já tenha recebido trabalho novo.

Somente depois da decisão sobre os dados:

```bash
docker compose --env-file .env.aws -f compose.aws.yml up -d
docker compose --env-file .env.aws -f compose.aws.yml ps
```

O web verifica configuração, aplica migrations aditivas e coleta estáticos antes de
iniciar Gunicorn. O proxy emite HTTPS com DNS válido e portas 80/443 acessíveis.
A migration 0008 mantém contas existentes ativas, sem apagar registros. Novos
cadastros aguardam aprovação. Revise o acesso das contas importadas antes de abrir vendas.

## Validação obrigatória no ambiente publicado

- `/health/` retorna 200 e `{"status":"ok"}` (inclui consulta ao banco).
- HTTPS válido, página de login, cadastro e estáticos acessíveis em desktop e celular.
- Novo cadastro fica pendente e não consegue criar dados por URLs/POSTs diretos.
- Operador ativa a conta em `/admin/`, define vencimento e registra as condições acordadas.
- Empresa, logo, cliente, proposta, total, envio manual, visualização e aceite/recusa.
- Garantia, QR, impressão, histórico público e próxima manutenção.
- Segunda conta não acessa dados da primeira.
- Reinício do aplicativo preserva banco e logos; nenhum teste usa dados de clientes reais.
- Vencimento bloqueia o painel sem apagar dados; reativação funciona na mesma sessão.

Crie o administrador com `docker compose --env-file .env.aws -f compose.aws.yml
exec web python manage.py createsuperuser` no terminal privado. Não envie a senha no chat.

## Backup e recuperação

`bash deploy/backup.sh` cria dump consistente, cópia das logos e arquivo privado da
configuração/segredos em `.backups/` com
permissão privada, índice do dump validado, arquivo tar listado e checksums. Não faz
rotação nem remove backups. Execute com o aplicativo disponível. Para uma migração
final com uploads ativos, pause novas escritas antes de capturar banco e mídia juntos.

```bash
sudo install -m 0644 deploy/bkcapta-backup.service /etc/systemd/system/
sudo install -m 0644 deploy/bkcapta-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now bkcapta-backup.timer
```

O timer executa diariamente às 03h de São Paulo (06h UTC), com até cinco minutos de
variação. Só instale após testar o script no host. Confira `systemctl list-timers`
e o resultado da primeira execução. Mantenha cópia criptografada fora do servidor
em destino autorizado e defina retenção conforme volume; backup no mesmo disco não
protege de perda da instância. O envio externo é opcional no pacote e foi habilitado
no host `bk-capta` conforme o registro abaixo.

### Cópia externa ativa e recuperação validada

Em 08/11/2026, após autorização expressa de custo e acesso, foi criado o bucket
Lightsail `bkcapta-backups-brunoklinger-20261108`, em `us-east-1`, no plano de
US$ 1/mês com 5 GB de armazenamento e 25 GB de transferência. A tela confirmou
todos os objetos privados e a associação somente da instância `bk-capta`.
Não foram criadas chaves permanentes, associações com Klinger AI, acesso entre
contas ou distribuição pública. O custo base aprovado da infraestrutura passa
a US$ 8/mês, antes de impostos e excedentes.

Validação concluída em `2026-11-08T22:08:38Z` (19h08 de São Paulo), registrada em
`/var/log/bkcapta-offsite-setup.log`. A dependência `unzip` foi instalada pelo
repositório Ubuntu; AWS CLI 2.39.6 foi instalada pelo instalador oficial, que
confirmou a assinatura GPG do pacote. `.env.backup` foi criada com permissão 0600.
O acesso usa a identidade temporária da associação do Lightsail, cujo ARN inclui
o nome deste bucket e a instância; a identidade STS observada pertence a uma conta
técnica diferente da conta exibida no console. Não comparar cegamente esses IDs
nem criar novas chaves para contornar essa diferença. Conferir no console o bucket,
a conta, o modo privado e a associação exata, além do acesso ao destino esperado.

Resultados observados:

- Banco, mídia, configuração e manifesto enviados com SSE-S3/AES256, baixados e
  conferidos contra os hashes locais. A criptografia foi confirmada por objeto.
- Requisições anônimas aos quatro arquivos de backup retornaram HTTP 403.
- Restauração do dump em banco separado, com contagens de sete tabelas e UUIDs
  públicos de proposta, equipamento e certificado iguais aos dados de origem.
- Arquivos de configuração/segredos restaurados e comparados byte a byte sem
  expor valores. Arquivo sintético de mídia recuperado e comparado; a cópia de
  teste foi removida somente da mídia de produção após a verificação.
- `OFFSITE_DATABASE_MEDIA_CONFIGURATION_AND_TOKENS_RESTORE_OK`,
  `SCHEDULED_BACKUP_SERVICE_VERIFIED` e `OFFSITE_READY` presentes no log.
- A execução manual do serviço usado pelo timer terminou com `Result=success`;
  o timer segue ativo para aproximadamente 03h de São Paulo. `/health/` retornou
  `{"status":"ok"}` após o ensaio.

Referências do ensaio: prefixo `bkcapta/20261108T220804Z.px33U0DG`, diretório privado
`/opt/bkcapta-offsite-restore.dVCrikXF` e banco
`bkcapta_offsite_restore_20261108220825`. O ensaio não substituiu o banco de produção.
Durante esse ensaio, o código web estava no commit
`3799e59c1feba7ba4ca3e2352d377e10e358f2a8`; as ferramentas de backup estão no
commit `e9af526bde323fa7475f4558c74335747c8fa0d3`.

Para configurar uma instalação nova, instalar AWS CLI pelo canal oficial, conferir bucket privado e
associação, e copiar `deploy/backup-offsite.env.example` para `.env.backup` (root,
0600), preenchendo o bucket aprovado. Testar `bash deploy/upload-backup.sh CAMINHO`
com um backup completo. A presença de `.env.backup` integra o envio ao timer já
existente. O script envia banco, mídia e configuração com SSE-S3/AES256, baixa de
volta em pasta privada e compara os hashes com o manifesto local. Só publica o
marcador `OFFSITE_VERIFIED` após a comparação. Confirmar o acesso privado e ensaiar
a restauração da cópia baixada antes de declarar o backup externo concluído.

Não há remoção automática ou rotação. O envio para quando a soma do conteúdo atual
e do novo backup chega a 4,5 GB, para deixar margem no plano de 5 GB; nesse caso o
backup local permanece e a execução sinaliza falha para revisão. Não usar esse
bucket para outros dados nem ativar versionamento sem revisar a contagem de espaço.
Conferir `systemctl status bkcapta-backup.service` e os objetos verificados; monitorar
ocupação e aprovar retenção antes de apagar backups. O custo base não inclui impostos
ou eventual transferência excedente; não implica garantia de ausência de cobranças.

Na recuperação, conferir os hashes antes de extrair a configuração em host dedicado;
preservar permissões privadas e não exibir arquivos de segredos. Restaurar banco e
mídia em ambiente vazio, usando o código da versão de produção correspondente.

Antes de vender, teste uma restauração em ambiente isolado: confira SHA256, restaure
o dump em banco novo, copie mídia em diretório separado, execute migrations/checks
e compare contagens e hashes, incluindo uma proposta e um QR. Não restaure backup
antigo por cima de produção com novos registros. Registre data e resultado do ensaio.

## Atualização e retorno de versão

Faça backup antes de atualizar. Preserve segredos e volumes. Compile e teste a nova
imagem antes de trocar a aplicação. Se houver falha, retorne a imagem anterior sem
reverter o banco automaticamente; migrations desta entrega só adicionam campos.
Nunca execute `docker compose down -v`: isso removeria volumes de dados.

## Contratação e suporte do piloto

Escopo: uma empresa e um responsável por conta; propostas interativas; visualização
e aceite/recusa; garantias/certificados; QR; manutenções; contato manual pelo WhatsApp.
Não inclui gateway, cobrança automática, IA, WhatsApp automático, PMOC ou gestão de equipes.

Decisão do responsável em 08/11/2026: R$ 39,90 por mês, cobrança pela Cakto e
suporte pelo WhatsApp (38) 99891-8047 (`5538998918047`). O e-mail do aplicativo
continua em branco. Ainda precisam ser definidas as condições de cancelamento e
tratamento dos dados; não há teste grátis aprovado.

Preço e WhatsApp publicados no host em `2026-11-08T23:18:11Z` (20h18 de São Paulo),
release `c1ad08b9cf76aeb59983bbad1b19b431809f4e66`. Backup externo realizado antes da
atualização. Os 118 testes passaram localmente, no CI (run 42534166252) e na imagem
do servidor; `/var/log/bkcapta-commercial-release.log` confirmou
`APPROVED_PRICE_AND_SUPPORT_VERIFIED` e `COMMERCIAL_RELEASE_OK`.
O e-mail do aplicativo e o checkout permanecem vazios; timer de backup ativo.

O produto `BK Capta — Plano Mensal` foi criado com sucesso na Cakto em 08/11/2026,
às 21h09 de São Paulo. O responsável confirmou por código o e-mail de suporte
`brunoklingerhub@gmail.com`. BRL, assinatura de R$ 39,90, frequência mensal, renovação
até cancelar, cartão de crédito, Pix Automático e Pix; cartão é o método padrão.
Canal selecionado: área de membros externa. Página de vendas: cadastro do BK Capta.

- Produto: `9bbe7cfd-d764-442b-9223-b11db1563b8b` (ativo).
- Oferta/checkout principal: https://pay.cakto.com.br/32dos9n_1299792
- Checkout Builder: `1299792`.
- Painel: https://app.cakto.com.br/dashboard/products/resume-shell/9bbe7cfd-d764-442b-9223-b11db1563b8b/payment-model

O checkout público foi aberto sem enviar pagamento: mostra R$ 39,90/mês, taxa de
serviço de R$ 0,99 e total R$ 40,89. O editor de checkout não mostra essa taxa em sua
prévia; conferir sempre a página pública. Não foi encontrada opção de remover ou
absorver a taxa nas configurações consultadas. O preço de R$ 39,90 foi preservado
até decisão do responsável sobre a diferença, sem habilitar o botão no aplicativo.

A opção alternativa de link de pagamento exigia declaração de entrega imediata,
que não foi aceita. A ativação do BK Capta continua manual, sem webhook nem integração
de renovação. A seleção de área externa não implementa essa integração. Não anunciar
liberação automática; validar a entrega e as condições comerciais antes de divulgar.

O cadastro, Minha conta e Guia exibem o valor definido; login/cadastro/Guia/Minha conta
oferecem o WhatsApp. `BKCAPTA_CAKTO_CHECKOUT_URL` fica vazio até validar a oferta real
de BK Capta na plataforma. Quando configurado, o link HTTPS de `pay.cakto.com.br`
aparece somente para contas pendentes. Orienta usar o mesmo e-mail e falar com suporte
se já houve pagamento, para evitar outra assinatura. Retornos de checkout e parâmetros
de URL nunca ativam contas. Contas ativas ou suspensas são atendidas pela equipe para
renovação, evitando encaminhar uma assinatura existente para uma nova cobrança.

Rotina do operador: verificar cadastros pendentes diariamente; combinar condições;
confirmar pagamento pelo canal acordado; ativar em `/admin/` e preencher `Acesso até`
(inclusive); orientar pelo Guia. Nunca interpretar aceite da proposta como pagamento.
A ativação e alteração de vencimento ficam restritas ao administrador. A edição da
empresa pelo cliente não aceita esses campos. O histórico de mudanças do admin serve
de registro operacional. Dados não são apagados quando o acesso vence.

O responsável optou por deixar o aplicativo sem e-mail nesta etapa. O pacote não
envia e-mails; os avisos transacionais da Cakto são gerenciados por ela. Recuperação
de senha neste piloto é assistida: verificar a identidade
do responsável por canal já cadastrado antes de qualquer redefinição no painel privado.

## Critério de liberação

Liberar somente após aplicação e banco ativos na AWS, dados conferidos, HTTPS,
fluxo real aprovado, restauração testada, atendimento definido e condições comerciais
definidas. Testes locais ou um servidor apenas criado não significam liberação.
