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
- **Resposta a cliente no WhatsApp e no Direct é do Mestre** (o outro assistente;
  decisão do Rodrigo de 11/12/2026). Você não rascunha resposta. Lead sem resposta
  no WhatsApp vira pendência "para o Mestre": a mensagem da cliente, transcrita,
  vai só no resumo do dia em `Atendimento_DMs\Resumo_diario\` (OneDrive). No
  briefing e em qualquer arquivo do repositório, só a contagem e a idade.
- Se a rodada não rodou (PC desligado, Chrome sem login na Meta, permissão da
  página perdida), diga isso na primeira linha.

## Passo 7: conversas que chegaram por anúncio (Marketing, 05/12/2026)

**Decisão do Rodrigo, 05/12/2026 ("2 sim").** A Meta não entrega o telefone de
quem conversou pelo anúncio, então o placar de mídia não sabia quantas conversas
viravam cliente. Quem vê o telefone é você, que já lê o WhatsApp das duas lojas.
A recepção **não ganha trabalho novo**.

1. No WhatsApp **de cada loja**, ache as conversas **novas do dia anterior que
   chegaram por anúncio**. Elas têm pelo menos um destes sinais:
   - o cartão do anúncio no topo da conversa ("Respondendo a um anúncio" ou a
     imagem do anúncio);
   - a primeira mensagem é o texto pronto do botão do anúncio (por exemplo,
     "Olá! Tenho interesse e queria mais informações, por favor.").
   Conversa que começou por indicação, Instagram orgânico ou cliente antiga
   puxando assunto **não entra**.
2. Anote cada uma, sem apagar as dos dias anteriores (mantenha 60 dias), em
   `...\Claude\Marketing\Atendimento_DMs\Funil\conversas_anuncio.json` (OneDrive,
   fora do repositório):

   ```json
   {"lido_ate": "2026-12-05T03:00",
    "escova": [{"telefone": "11 9xxxx-xxxx", "data": "2026-12-04", "campanha": "PLASTICA"}],
    "spa":    [{"telefone": "...", "data": "...", "campanha": "MIOFACIAL"}]}
   ```

   `campanha` é o nome que aparece no cartão do anúncio. Se não der para saber,
   deixe vazio; não adivinhe.
3. Depois de `git pull` e `python scripts/cofre.py abrir`:

   ```
   python scripts/conversa_virou_cliente.py
   ```

   O script cruza o telefone com as vendas do Trinks de cada loja (conta quem
   comprou até 30 dias depois da conversa) e grava **só números** em
   `data/conversa_cliente.json`. Envie com `git add data/conversa_cliente.json`
   (só esse arquivo). O Mapa de Campanhas lê daí o indicador "Conversa que
   virou cliente".
4. No relatório do dia, uma linha por loja:

   ```
   🎯 Anúncio → cliente · Escova: 4 conversas ontem · 30 dias: 12 de 60 viraram cliente (20%), 9 novas, 25 ainda no prazo
   ```

Telefone **nunca** vai para o repositório nem para o relatório. A auditoria
avisa se `data/conversa_cliente.json` ficar mais de 2 dias parado.

## Passo 8: conversa de anúncio sem resposta (aviso da noite, 16/12/2026)

**Decisão do Rodrigo, 16/12/2026 ("Pode seguir o padrão").** Ele quis manter a
regra de 19/11 (nada da nuvem em horário comercial) em vez de ter um agente
respondendo o dia todo. Em troca, a rodada da noite avisa toda conversa que
chegou por anúncio e **ficou sem resposta da loja**. Você continua sem
responder cliente: só conta.

1. Para cada conversa de anúncio do Passo 7 (as de ontem e as de antes que
   ainda estão abertas), veja se **a loja respondeu**. Conta como respondida
   qualquer mensagem da loja depois da primeira mensagem da cliente. Resposta
   automática de boas-vindas do WhatsApp Business **não conta**.
2. No mesmo arquivo do OneDrive, acrescente em cada conversa
   `"respondida": true/false` e `"espera_h"`: horas entre a primeira mensagem
   da cliente e a primeira resposta da loja, ou até a sua leitura, se ninguém
   respondeu.
3. Em `data/recepcao_crm.json` (só números), no dia e na loja, um bloco
   `anuncio`:

   ```json
   "anuncio": {"conversas": 4, "sem_resposta": 1, "mais_antiga_h": 19, "resposta_mediana_h": 2.5}
   ```

   `sem_resposta` conta as conversas abertas que ainda esperam a loja, de
   qualquer dia. Se não deu para ler o WhatsApp da loja, grave
   `"anuncio": null`: isso é "sem dado", nunca "zero".
4. No relatório do dia, uma linha por loja:

   ```
   ⏰ Anúncio sem resposta · Escova: 1 de 4 conversas de ontem esperando (a mais antiga há 19 h) · resposta mediana 2,5 h
   ```

   O Relacionamento leva ao parecer; na 2ª noite seguida com conversa de
   anúncio esperando mais de 12 h na mesma loja, vira cobrança para a recepção
   daquela loja.
