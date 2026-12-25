# Inventário das automações da FAST Limão · 01/11/2026

Onde cada rotina roda, do que depende e o que acontece quando ela para.
Atualize esta tabela sempre que criar, mudar ou desligar uma rotina.

## Nuvem do GitHub: roda com o PC ligado ou não

| Rotina | Arquivo | Quando (BRT) | Faz o quê |
|---|---|---|---|
| Refresh do painel | `refresh.yml` | 03h, 06h, 07h e de hora em hora das 10h à 21h. **Até 31/12/2026: modo economia**, cerca de 5 rodadas por dia (mínimo de 3h30 entre elas, vale também para disparo manual); volta sozinho em 01/01 | Trinks das duas lojas → dashboard, saúde e decisões abertas |
| Mídias | `midias_refresh.yml` | 07h, 09h e 11h | Meta Ads, Instagram e Facebook das duas lojas; Google Business via Supermetrics |
| Trinks scrape | `trinks_scrape.yml` | 06h, 12h, 18h e 23h | relatório de movimentações financeiras |
| WhatsApp automático | `campanhas_wa.yml` | 10h | aniversário e reativação (fila) |
| **Cargos na nuvem** | `cargos_nuvem.yml` | **religado em 19/11, só de madrugada**: 1ª tentativa 04h07 memória, 04h27 marketing, 04h47 financeiro, 05h07 relacionamento, 05h27 pessoas, 05h47 operação, 06h07 conselho; 2ª tentativa dos mesmos cargos das 06h37 às 07h37 (minutos quebrados: em 20/11 nenhuma rodada em horário redondo disparou) | **reserva do PC**: cada cargo só trabalha se o parecer do dia anterior ainda não existir (se o PC fez, termina em segundos, sem gastar cota). Execução atrasada para depois das 08h é pulada. Ata em `docs/atas/` com a data de ontem; o conselho vira issue (e-mail e celular) **16/12/2026:** de 08 a 16/12 o agendador do GitHub chegou 12 a 20 h atrasado e só 6 de ~100 execuções caíram na janela; quem garante a reserva agora é a tarefa agendada do Claude das 04h10, que dispara o workflow à mão só para os cargos que faltam (`docs/rotinas/reserva_madrugada.md`) |
| A empresa se reuniu ontem? | `auditoria_agenda.yml` | 09h20 e 10h20 | confere se as atas do dia anterior existem |
| Watchdog | `watchdog.yml` | 09h e 15h | abre issue quando o pipeline local trava |
| Conselho Sync | `conselho_sync.yml` | quando `Briefings/*-conselho.md` chega na main | aplica as decisões aprovadas no painel |
| HubSpot sync | `hubspot_sync.yml` | desativado desde 14/09 | — |
| Sob demanda | `aniversarios`, `aniversarios_dispatch` (por comentário), `stone_entrada`, `historico_cliente`, `fechamento_dia`, `cofre_checar`, `audit_consolidado`, `meta_probe`, `trinks_probe` | manual | — |
| Deploy do site | `pages-build-deployment` (do GitHub) | a cada commit na main | publica o painel no GitHub Pages; falhou por timeout em 19/11 12:03 e 12:33, reexecutado e passou |

## Conferido em 19/11/2026 (só GitHub)

- **Refresh do painel**: os quatro passos opcionais (densidade, preço, WhatsApp das profissionais e quinzena)
  não usam mais `|| true`. Se falharem a rodada continua verde, mas o carimbo de saúde lista quais
  falharam (`passos opcionais com erro: ...`). Antes o erro de `dotenv` no WhatsApp das profissionais
  passou semanas sem aparecer.
- **Mídias**: a coleta grava antes da auditoria. Em 13 a 17/11 a rodada ficou vermelha só por causa da
  auditoria de coerência (4 divergências); o dado de mídia chegou e o carimbo registra "nao e midia".
- **Instagram**: a métrica `profile_activity` retorna HTTP 400 (a Meta não a aceita mais). O erro agora
  aparece inteiro no log, com a lista de métricas válidas, para escolher a substituta. Até lá o campo vale 0.
- **Cargos na nuvem**: token renovado e testado em 19/11 (o conselho saiu e passou no formato). Religados
  de madrugada, como reserva do PC (ver a tabela acima). O conferidor de ata só trata "401" como erro
  de acesso em texto curto: um parecer bom com "401" no meio era marcado como falha. As issues antigas
  "Cargo sem parecer" (#67 a #74) foram fechadas.

## Rotina do claude.ai (sem PC, sem chave)

"Piores campanhas da semana" (sextas, 08h33 BRT, criada em 05/12/2026 a pedido do Rodrigo): o Marketing
ranqueia as 2 piores campanhas de conversa de cada loja e escreve o recado para a Beleza Boost.
Roteiro em `docs/rotinas/piores_campanhas_sexta.md`; ata em `docs/atas/AAAA-MM-DD-piores-campanhas.md`.

"Conselho FAST Limão · noite" (22h17): **pausada em 18/11/2026**. Repetia o conselho do PC
sem o cofre e gastava a mesma cota. Para religar: pedir numa sessão "religue o conselho do claude.ai".

## Resumo do conselho no celular (claude.ai, desde 02/12/2026)

"Resumo do conselho FAST · 7h": todo dia às 06h52, sessão nova que só lê
`docs/atas/<ontem>-conselho.md` no GitHub e manda as 3 decisões como notificação.
Se a ata não existir, avisa que o conselho não saiu. Gasto pequeno: uma leitura.

## Quem gasta a cota do Claude, hora a hora (18/11/2026)

A assinatura tem uma cota que vale por 5 horas e outra por semana, **divididas por tudo abaixo**
e pelas conversas do Rodrigo. Quando uma acaba, quem roda depois fica sem resposta.

| Hora (BRT) | Rotina | Peso |
|---|---|---|
| **00h40 → ~03h** | **FAST: os sete cargos em fila, conselho por último** | alto |
| **04h00 → 06h25** | **FAST na nuvem (reserva)**: só roda o cargo que o PC não entregou; se tudo saiu, não gasta nada | zero a alto |
| 06h00 | backup do espólio (navegador) | baixo |
| 07h00 | Google Business (Supermetrics) | baixo |
| 07h14 e 19h14 (dias úteis) | painel patrimonial, rodada da manhã e do fechamento | alto |
| 07h23 (quarta) | post do LinkedIn | médio |
| 08h00 e 18h00 | mídias sociais (Supermetrics) | médio |
| 10h07 a 18h07 e 10h37 a 17h37 (dias úteis) | cotações do pregão (+ notícias no :07) | médio, somado |
| 19h00 | rotina diária do cérebro (Obsidian) | alto |

De 00h40 às 06h30 só a FAST roda (PC primeiro, nuvem de reserva). **Nada da nuvem roda em horário comercial** (regra de 19/11).

## PC do Rodrigo: só roda se o PC estiver ligado

Uma tarefa no Agendador do Windows, `FAST\Rodada da madrugada` (`scripts/agenda/instalar_tarefas.ps1`),
às **00h40**, com os sete cargos **em fila** (memória, marketing, financeiro, relacionamento,
pessoas, operação, conselho + publicar o painel). Antes do meio-dia o dia de referência é
**ontem**: a ata leva a data do dia fechado. Até 18/11 eram sete tarefas de dia (07h30 a 11h30
e conselho 22h30), e caíam no limite de cota das outras rotinas. Cada cargo da fila chama `rodar_agente.ps1`, que faz:

1. `git pull` e **abre o cofre** com o dado novo (desde 13/11; antes lia a última cópia aberta à mão);
2. **o que só o PC alcança**: reserva Stone no Excel, Stone do Spa no razão, dados frescos
   no Excel, DRE → `financeiro.json`, comissões Trinks × Pix, leitura do SULTS;
3. **se a nuvem já gravou o parecer do dia**: só copia a ata para o Obsidian e termina;
4. senão, roda o cargo no próprio PC (fallback), confere o formato e grava a ata no vault
   e em `docs/atas/`.

## O que só existe no PC (e por isso continua lá)

Excel da Siibello (DRE), vault do Obsidian, SULTS (franqueadora), OneDrive (logos, contratos).

## Segredos de que a nuvem precisa

| Segredo | Para quê | Situação |
|---|---|---|
| `FAST_COFRE_CHAVE`, `FAST_PAINEL_SENHA` | abrir o cofre | já existem |
| `TRINKS_*`, `META_*`, `SUPERMETRICS_*` | refresh e mídias | já existem |
| **`CLAUDE_CODE_OAUTH_TOKEN`** | rodar os cargos com a assinatura Max, sem custo extra | **falta criar**: no PC, `claude setup-token` e colar em Settings → Secrets → Actions do repositório |

## Linha do tempo da falha que motivou a mudança (23 a 31/10/2026)

| Período | O que os cargos responderam | Causa |
|---|---|---|
| até 22/10 | "Credit balance is too low" | crédito acabou |
| 23/10 manhã | último parecer de verdade | — |
| 23/10 22h30 a 30/10 | "o comando /conselho não existe nesta sessão" | o claude do PC parou de reconhecer o atalho `/cargo` (provável atualização); de 29/10 em diante somou-se o `Start-Job` rodando fora da pasta |
| 30/10 tarde em diante | nenhuma ata | PC desligado ou script parado — a confirmar no `_execucoes.log` |

Nas quatro vezes o alarme existia e não tocou, porque procurava a frase do erro anterior.
A partir de agora vale o **formato do parecer** (`scripts/agenda/gravar_ata.py`).
