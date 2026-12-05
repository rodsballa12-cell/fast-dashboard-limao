# Conferência diária do parabéns de aniversário (WhatsApp das duas lojas)

**Decisão do Rodrigo, 05/12/2026.** O parabéns é rotina da recepção da Escova e
do Spa. Quem confere se saiu, e com que qualidade, é o **agente de atendimento
que já lê as conversas todo dia** (tarefa do PC "Atendimento · DMs das duas
lojas", 3h). Não envolve a Carollina e não pede nada ao Rodrigo.

Roda **todo dia, nas duas lojas**. Só **lê**: nunca responde, nunca manda
mensagem a cliente.

## Passo 1: quem fez aniversário ontem

No PC, com o cofre aberto:

```
python scripts/conferir_aniversarios.py --nomes
```

Mostra, por loja, os aniversariantes de ontem com o telefone. Para outro dia:
`--nomes AAAA-MM-DD`.

## Passo 2: procurar a mensagem no WhatsApp da loja certa

Para cada aniversariante, abra a conversa dela **no WhatsApp da loja dela**
(Escova ou Spa) e procure mensagem **da loja** entre 7 dias antes e o dia
seguinte ao aniversário.

- **Enviada:** guarde a data, a hora e o texto.
- **Não enviada:** não há mensagem da loja no período.
- **Sem telefone ou sem WhatsApp:** marque assim. Não é falha da recepção.

## Passo 3: dar nota à mensagem (0 a 10)

| Critério | Pontos |
|---|---|
| Saiu **no dia** (ou na véspera, como "está chegando") | 3 |
| Chama a cliente **pelo nome** | 1 |
| Fala do **presente de aniversário** (o brinde da loja) e de quando vale | 2 |
| Diz como usar: **sem hora marcada, é só chegar** | 1 |
| **Loja certa**: Escova fala de escova, Spa fala de Spa. Nada de outra unidade da rede | 1 |
| Tom da casa: curto, caloroso, sem erro de português, sem texto genérico de corrente | 2 |

O texto padrão está na página da recepção. Mensagem que segue o padrão e sai no
dia tira 10.

Anote também se a cliente **respondeu** e se **marcou ou veio** depois (Trinks).
É o que mostra se o parabéns dá resultado.

## Passo 4: gravar

No OneDrive, fora do repositório, porque tem nome de cliente:

`...\Claude\Marketing\Atendimento_DMs\Funil\aniversarios_whatsapp.json`

Acrescente um bloco por dia e mantenha os últimos 30 dias:

```json
{"2026-12-04": {
  "escova": {"aniversariantes": 2, "enviadas": 1, "nao_enviadas": 1, "sem_whatsapp": 0,
             "nota_media": 8.0, "responderam": 1, "voltaram": 0,
             "casos": [{"cliente": "primeiro nome", "status": "enviada", "quando": "04/12 10:12",
                        "nota": 8, "falta": "não citou o presente", "respondeu": true}]},
  "spa": {...}}}
```

Também grave **só os números** (sem nome) em `data/aniversarios_whatsapp.json`
no repositório e envie (`git add` só desse arquivo). Isso deixa o resultado
visível para as sessões da nuvem.

## Passo 5: uma linha no relatório do dia

`🎂 Parabéns ontem · Escova 1/2 enviadas (nota 8) · Spa 0/1 (não enviada)`

Se uma loja ficar **3 dias seguidos** com aniversariante sem mensagem, ou com
nota média abaixo de 6, diga isso em destaque. O agente de Relacionamento leva
ao Conselho.
