# Arquitetura de segmentos do BK Capta

## Diretriz

O BK Capta deve vender primeiro para nichos específicos, mas manter um único motor horizontal.

Fluxo central:

`empresa → cliente → proposta → itens → link público → visualização → decisão`

Nenhuma etapa desse fluxo deve depender de climatização, energia solar, móveis, gráfica ou qualquer outro setor.

## Como personalizar por nicho

A personalização deve entrar como dado:

- `CompanyProfile.business_segment`: texto livre com o segmento da empresa.
- `CompanyProfile.proposal_template`: template opcional.
- `ProposalTemplate.labels`: JSON que troca rótulos e microcopy.
- `ProposalTemplate.defaults`: JSON que fornece valores iniciais de campos da proposta.

O motor possui um conjunto de labels genéricos. Um template apenas sobrescreve chaves conhecidas.

Exemplo conceitual:

- Geral: “Item / serviço”, “Serviço adicional”.
- Climatização: “Equipamentos e serviços incluídos”, “Instalação / serviço”.
- Energia solar no futuro: pode usar outros textos sem alterar a lógica de Proposal, Customer, status, aceite ou rastreamento.

## Regra para novas features

Antes de adicionar uma regra específica de setor, perguntar:

1. Isto muda realmente o fluxo central ou é apenas apresentação/configuração?
2. Pode ser representado por template, label, default ou metadado?
3. Um segundo segmento conseguiria usar o recurso sem um novo `if` no núcleo?

Se a resposta indicar configuração, não adicionar condicional setorial ao motor.

## Limite desta fase

A fundação atual suporta labels e defaults por template. Campos estruturados completamente dinâmicos por nicho ainda não fazem parte do MVP e devem ser tratados como uma evolução posterior, sem comprometer o modelo central.
