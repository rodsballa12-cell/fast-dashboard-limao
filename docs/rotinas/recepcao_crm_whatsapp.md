# Conferência diária do CRM das recepções (WhatsApp, Escova e Spa)

**Decisão do Rodrigo, 05/12/2026.** Tudo o que a página da recepção manda
fazer é rotina da recepção de cada loja: parabéns de aniversário, pós-venda,
pacote acabando, clientes sumidas, retoque e conversas para resolver. Quem
confere **se foi feito e com que qualidade** é o **agente de atendimento que já
lê as conversas todo dia** (tarefa do PC "Atendimento · DMs das duas lojas", 3h).
O resultado serve para o Rodrigo **cobrar cada recepção** pelo que fez e pelo que
deixou de fazer. Não envolve a Carollina.

Roda **todo dia, nas duas lojas**. Só **lê**: nunca responde, nunca manda nada a
cliente.

## Passo 1: quem estava em cada lista

No PC, depois de `git pull` e `python scripts/cofre.py abrir`:

```
python scripts/conferir_recepcao.py
```

Mostra, por loja e por grupo, as clientes que a página mandou contatar, com
telefone e **a janela em que a mensagem conta**:

| Grupo | Quem | A mensagem conta se saiu |
|---|---|---|
| `aniv` | aniversário ontem | de 7 dias antes até 1 dia depois |
| `pos` | atendida ontem (pós-venda) | até 2 dias depois |
| `renovar` | pacote com 1 sessão ou menos | nos últimos 14 dias |
| `poucos` | pacote com 2 sessões | nos últimos 14 dias |
| `resg` | sumida há 30+ dias (as 20 primeiras da fila) | nos últimos 7 dias |
| `ret15` · `retatr` · `retpkg` | retoque (só Escova) | nos últimos 10 a 14 dias |
| `conv` | conversa para resolver | até 1 dia depois |

Grupo marcado **SEM DADO** não é zero: falta o arquivo ou a senha da recepção.
Diga isso no relatório.

## Passo 2: procurar a mensagem no WhatsApp da loja certa

Para cada cliente, abra a conversa **no WhatsApp da loja dela** e procure mensagem
**da loja** dentro da janela.

- **Feito:** guarde data, hora e o texto.
- **Não feito:** nenhuma mensagem da loja na janela.
- **Sem telefone ou sem WhatsApp:** marque assim. Não conta contra a recepção.
- **Já resolvido de outro jeito** (a cliente veio, marcou ou já falou com a loja
  por outro canal): marque assim. Não conta contra.

## Passo 3: nota de qualidade (0 a 10) de cada mensagem

**Base, para todos os grupos (6 pontos):**

| Critério | Pontos |
|---|---|
| Saiu **dentro da janela** | 2 |
| Chama a cliente **pelo nome** | 1 |
| **Loja certa** (Escova fala de escova, Spa de Spa, nada de outra unidade da rede) | 1 |
| Tom da casa: curto, caloroso, sem erro de português, sem texto genérico de corrente | 2 |

**Do grupo (4 pontos):**

| Grupo | O que a mensagem precisa ter |
|---|---|
| `aniv` | o presente de aniversário e quando vale (2) · "sem hora marcada, é só chegar" (2) |
| `pos` | pergunta como ela ficou (2) · a 2ª, só se a 1ª foi bem respondida, pede a avaliação no Google com o link (2) |
| `renovar` · `poucos` | diz quantas sessões faltam (2) · oferece a renovação ou um combo (2) |
| `resg` | mostra que sentiu falta, sem cobrança (2) · dá um motivo para voltar (2) |
| `ret15` · `retatr` | lembra do retoque pelo tempo certo (2) · convida a vir (2) |
| `retpkg` | oferece o pacote de 4 retoques e 2 hidratações (2) · explica a vantagem (2) |
| `conv` | resolve o que a cliente pediu (3) · fecha com próximo passo (1) |

Os textos-padrão estão na página da recepção (botões de WhatsApp). Mensagem que
segue o padrão e sai na janela tira 10.

Anote também se a cliente **respondeu** e se **marcou ou veio** depois (Trinks).
É isso que mostra se o CRM dá resultado.

## Passo 4: gravar

**Com nomes**, no OneDrive (fora do repositório), um bloco por dia, últimos 30 dias:

`...\Claude\Marketing\Atendimento_DMs\Funil\recepcao_crm.json`

```json
{"2026-12-04": {"escova": {"aniv": {"lista": 2, "feito": 1, "nao_feito": 1, "sem_whatsapp": 0,
  "ja_resolvido": 0, "nota_media": 8.0, "responderam": 1, "voltaram": 0,
  "casos": [{"cliente": "primeiro nome", "status": "feito", "quando": "04/12 10:12",
             "nota": 8, "falta": "não citou o presente", "respondeu": true}]},
  "pos": {...}, "renovar": {...}, "resg": {...}}, "spa": {...}}}
```

**Só números** (mesmo formato, **sem** `casos`) em `data/recepcao_crm.json` no
repositório, e envie com `git add data/recepcao_crm.json` (só esse arquivo). As
sessões da nuvem e o Conselho leem daí.

## Passo 5: o placar no relatório do dia

Uma linha por loja, todos os grupos, e uma linha de cobrança:

```
📋 CRM ontem · Escova: aniv 1/2 (8) · pós 5/7 (7) · pacote 2/4 (6) · sumidas 3/20 (9) · retoque 1/6 (7) → 12/39 (31%), nota 7,4
📋 CRM ontem · Spa: aniv 0/1 · pós 2/3 (8) · pacote 1/1 (9) · sumidas 0/20 → 3/25 (12%), nota 8,5
👉 Cobrar: Escova, pacotes acabando sem oferta de renovação; Spa, nenhuma sumida chamada em 7 dias.
```

Em destaque: grupo com **3 dias seguidos abaixo de 50%** ou com **nota média
abaixo de 6**. O agente de Relacionamento leva ao Conselho.

## Passo 6: comentários e mensagens das redes (junto, no mesmo placar)

O agente de atendimento também responde as redes, pelo Business Suite de cada
loja. No mesmo relatório, uma linha por loja:

```
💬 Redes ontem · Escova: comentários 7 respondidos / 2 para o Rodrigo (o mais antigo há 3 dias) · Direct+Messenger 15 lidas, 5 esperando · resposta de story 1
💬 Redes ontem · Spa: ...
```

- **Comentários** de Reels, Feed e anúncios, no Instagram e no Facebook:
  respondidos, pendentes em `COMENTARIOS_PARA_VOCE.md` e a idade do mais antigo.
- **Resposta a story** chega como mensagem no Direct: conte junto das mensagens.
- **Reclamação pública sem resposta** entra sempre em destaque, com a data.
- Lead de mensagem **sem resposta há mais de 24 h**: destaque, com quantas horas.
- Se a rodada não rodou (PC desligado, Chrome sem login na Meta, permissão da
  página perdida), diga isso na primeira linha.
