# Briefing · Conexão do WhatsApp das duas lojas

**Dezembro de 2026.** Versão em texto do documento oficial
`briefing-conexao-whatsapp.pdf` (padrão premium, pele consolidada), para as sessões lerem sem
abrir o PDF. O PDF é o que vai para o parceiro; o HTML (`briefing-conexao-whatsapp.html`) é a
fonte — para mudar o documento, mexa no HTML e rode:

```bash
node docs/marketing/modelos/premium/render.js \
  docs/whatsapp/briefing-conexao-whatsapp.html \
  docs/whatsapp/briefing-conexao-whatsapp.pdf \
  /tmp/previas
```

**Executa a decisão de 17/11/2026**
([`docs/decisoes/2026-11-17-whatsapp-api-coexistencia-numeros-das-lojas.md`](../decisoes/2026-11-17-whatsapp-api-coexistencia-numeros-das-lojas.md)).
Não reabre o caminho: API oficial por coexistência, nos números atuais, via parceiro oficial da Meta.

## O que o documento pede

Conectar os dois números à API oficial **sem tirar nenhum deles do celular da loja**. Hoje o
WhatsApp das duas lojas só existe no aplicativo WhatsApp Business; a API não está conectada em
nenhum dos dois.

| Loja | WhatsApp | Endereço |
|---|---|---|
| Fast Escova Limão | +55 11 96612-9197 | Av. Dep. Emílio Carlos, 358 · Limão, São Paulo |
| Fast Spa Limão | +55 11 99024-3927 | Av. Dep. Emílio Carlos, 362 · Limão, São Paulo |

Requisitos da coexistência: o número continua no aplicativo; só parceiro oficial que opere
coexistência; o celular de cada loja presente na conexão (leitura do código), uma sessão por loja;
cartão para o faturamento da Meta. **Cadastro direto pelo developers.facebook.com está descartado** —
por ali o número sai do aplicativo.

## Situação de cada loja

- **Escova** — Rodrigo é administrador único dos dois portfólios. Falta decidir qual abriga o
  WhatsApp. A Página do Facebook ainda não está ligada ao número.
- **Spa** — no portfólio Fast Spa 2026 o Rodrigo consta como funcionário, não administrador. Sem
  resolver isso (ou escolher outro portfólio), a conexão da Spa não começa. A Página também não está
  ligada ao número.

Acesso: token de **usuário do sistema** com `whatsapp_business_management` e
`whatsapp_business_messaging`. O token atual é de usuário comum — expira e não tem essas permissões.
Nenhuma credencial entra neste documento nem em qualquer conversa.

## Critérios inegociáveis para o parceiro

1. Aceita e sabe operar coexistência.
2. Dá acesso à API, não só à caixa de entrada dele.
3. Repassa o custo da Meta sem margem sobre as mensagens.
4. Fatura em reais.

A proposta precisa responder: mensalidade própria e fidelidade; prazo de implantação por número;
suporte (canal, horário, português); e o que acontece com o número e o histórico se o contrato
terminar. Custo da Meta e mensalidade **sempre separados**, senão a comparação não é justa.

## Custo da Meta (tabela oficial vigente desde 01/10/2026)

| Categoria | Para que serve | Custo por mensagem |
|---|---|---|
| Marketing | Promoção, reativação, aniversário, convite | R$ 0,3217 |
| Utilidade | Confirmação, lembrete, aviso ligado a um pedido da cliente | R$ 0,035 |
| Autenticação | Código de acesso | R$ 0,035 |
| Atendimento | Resposta dentro da janela | 1.000 grátis/mês **por número**; depois R$ 0,035 |

A Meta não cobra mensalidade pela API, e mensagem que a cliente envia nunca é cobrada. A franquia de
atendimento renova todo mês e não acumula — Escova e Spa têm 1.000 cada uma. Duas janelas reduzem
custo: **24 horas** de atendimento a partir da última mensagem da cliente, e **72 horas grátis**
quando a cliente chega por anúncio de "clique para o WhatsApp" e a loja responde em até 24 horas
(dentro dela tudo é grátis, marketing incluído).

Exemplo: reativar 500 clientes com uma mensagem de marketing cada = 500 × R$ 0,3217 = **R$ 160,85**
de custo Meta, fora a mensalidade do parceiro.

## Etapas (cada uma trava na anterior)

1. Escolha do parceiro pelos quatro critérios.
2. Decisões internas: portfólio da Escova e administrador do portfólio da Spa.
3. Conta de WhatsApp Business + token de usuário do sistema (trava em 1, 2 e cartão definido).
4. Ligar cada Página ao seu número.
5. Conectar cada número, com o celular da loja presente — uma sessão por loja.
6. Testar envio e recebimento nos dois números, uma mensagem de cada categoria.
7. Só depois, ligar as rotinas: fila de atendimento, aniversário, reativação, avaliação no Google.

## Decisões pendentes (todas do Rodrigo)

| Decisão | O que ela destrava |
|---|---|
| Qual parceiro contratar | O início de todo o processo |
| Qual portfólio da Escova abriga o WhatsApp | A criação da conta da Escova |
| Como fica o administrador do portfólio da Spa | A criação da conta da Spa |
| Qual cartão responde pelo faturamento da Meta | O envio de mensagens cobradas |
| Quais modelos de mensagem serão aprovados | Aniversário, reativação, avaliação pós-visita |
| Qual loja conecta primeiro | A ordem das sessões de conexão |

## Encaminhamento

Nada foi enviado a ninguém. Com a aprovação do Rodrigo, o passo seguinte é pedir as propostas aos
parceiros candidatos já com os critérios e as perguntas deste briefing, para que cheguem comparáveis.

## Atenção para quem for executar

`docs/aniversarios-meta-setup.md` é de setembro e manda **deslogar o número do aplicativo** para
migrar para a Cloud API. Aquele caminho foi **descartado em 17/11**: seguir aquele passo tira o
WhatsApp do celular da loja e derruba o atendimento da recepção.
