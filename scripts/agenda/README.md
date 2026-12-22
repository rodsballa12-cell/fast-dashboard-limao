# Agenda dos cargos — rodando sozinhos

Os cargos não disparam sozinhos: alguém precisa chamar. Esta pasta transforma
isso em tarefa agendada do Windows, usando a assinatura Max que já está logada
no Claude Code do PC. **Não gera custo adicional.**

## Onde o resultado aparece

`Obsidian Vault / Cerebro_Claude / 02-PROJETOS / Franquia_FAST_Limao / 76_Briefings_Agentes / AAAA-MM-DD-<cargo>.md`

_(Path atualizado em 2026-09-19: antes era `Cerebro_Claude/Briefings/` na raiz do vault, movido pra dentro do projeto FAST pra respeitar a Regra Madre do vault — nada na raiz.)_

O da noite — `AAAA-MM-DD-conselho.md` — é o mais importante: é o fechamento do
dia nas quatro janelas (dia, semana, mês, ano), com as decisões que sobraram
para você.

O vault sincroniza pelo OneDrive, então o briefing chega no celular sozinho.
O repositório guarda o que a **empresa** sabe; o vault guarda o que o **dono**
leu — por isso o briefing vai para lá.

## Registrar as tarefas

**Um comando.** PowerShell **como administrador**:

```powershell
powershell -ExecutionPolicy Bypass -File "C:\Users\rods_\dev\fast-dashboard-limao\scripts\agenda\instalar_tarefas.ps1"
```

Ou, mais simples ainda, peça ao Claude Code aberto no projeto:

```
registre as 4 tarefas agendadas rodando scripts/agenda/instalar_tarefas.ps1
```

O instalador confere antes de mexer: se você não estiver como administrador,
ele para e avisa; se o caminho do projeto estiver errado, também. É idempotente
— rodar de novo substitui em vez de duplicar.

Ele usa `Register-ScheduledTask` em vez de `schtasks` por um motivo prático:
só esse caminho expõe **`StartWhenAvailable`**. Com ele, se o computador
estiver desligado na hora, a tarefa roda assim que ligar — em vez de pular o
dia inteiro em silêncio, que é o tipo de falha que ninguém percebe.

Para desfazer tudo:

```powershell
powershell -ExecutionPolicy Bypass -File "...\instalar_tarefas.ps1" -Remover
```

## Conferir e testar

```powershell
schtasks /Query /TN "FAST\*" /FO LIST                 # ver a tarefa
schtasks /Run   /TN "FAST\Rodada da madrugada"      # rodar agora, sem esperar
```

Depois de rodar à mão, abra a pasta `Briefings` — o arquivo do dia deve estar lá.

## Se o computador estiver desligado na hora

A tarefa não roda. Para recuperar a execução perdida ao ligar:

```powershell
schtasks /Change /TN "FAST\Rodada da madrugada" /ENABLE
```

e marque **"Executar assim que possível após perder um início agendado"** nas
propriedades da tarefa (Agendador de Tarefas → a tarefa → Configurações).

## Desligar uma tarefa

```powershell
schtasks /Change /TN "FAST\Marketing sexta" /DISABLE   # pausa
schtasks /Delete /TN "FAST\Marketing sexta" /F         # remove
```

## A rodada da madrugada (desde 18/11/2026)

Uma tarefa só, `FAST\Rodada da madrugada`, às **00h40**, com os sete cargos em
fila: memória → marketing → financeiro → relacionamento → pessoas → operação →
conselho (este por último, lendo os seis que acabaram de sair, e republicando o
painel). Leva de 1 a 2 horas.

**Por que de madrugada.** A assinatura do Claude tem uma cota que vale por 5 horas
e é dividida com todas as outras rotinas do Rodrigo: painel de investimentos
(07h14 e 19h14), cotações de hora em hora no pregão, mídias (08h e 18h), cérebro
(19h), backup (06h). Em 11/11 o conselho das 22h30 caiu no limite aberto às 19h;
em 14/11 três cargos da manhã caíram também. Das 00h40 às ~03h nenhuma outra
rotina roda: a janela fica só para a FAST.

**Que dia cada ata cobre.** Antes do meio-dia o dia de referência é **ontem**, já
fechado, e a ata leva a data dele (`rodar_agente.ps1 -Ontem`, corte às 12h). O Rodrigo acorda com os sete pareceres e o conselho do dia anterior.

**PC desligado.** `WakeToRun` acorda o PC da suspensão; desligado de vez, a fila
roda inteira quando ele ligar, um cargo depois do outro. Para o PC acordar
sozinho, o Windows precisa permitir "temporizadores de ativação" (Opções de
energia → Configurações avançadas → Suspender → Permitir temporizadores de
ativação → Habilitar).

### A trava contra ruído

`/financeiro`, `/pessoas` e `/memoria` dependem de dado que entra à mão e fica
parado por dias. Os três têm instrução explícita na ficha: **dia sem novidade,
uma linha e pronto.**

Isso importa mais do que parece. Entre 24/08 e 04/09 um fluxo criava uma tarefa
de aprovação por dia: 9 criadas, **7 nunca respondidas**. Não falhou por estar
errado — falhou por ser repetitivo. Briefing que repete o mesmo número toda
manhã treina quem lê a não abrir.

## O risco que isso carrega

Entre 24/08 e 04/09 um fluxo criava uma tarefa de aprovação por dia: **9
criadas, 7 nunca respondidas**. Relatório automático que ninguém lê é pior que
nenhum — ensina a ignorar.

**Se em duas semanas você não estiver abrindo os briefings, desligue.** O
problema não terá sido a automação, e sim o ritual que ela tentou substituir.

## O que mais roda junto: Reserva Stone no Excel

Logo depois do `git pull`, toda rodada chama `scripts/stone_reserva_excel.py`.
Ele lê `data/stone_extrato.csv` com o mesmo processador do painel e grava o
**principal aplicado na Reserva Stone** no rodapé da aba `Conta_XP` do Excel —
linha que entra no saldo total da empresa.

- Só abre o Excel quando chegou extrato Stone novo; senão registra "sem novidade".
- Se a planilha estiver aberta, pula e tenta na próxima rodada.
- Grava pelo próprio Excel, nunca pelo openpyxl (que apagaria o valor
  calculado das fórmulas que o `gerar_financeiro.py` lê).
- Falha nunca derruba o cargo: vai para o `_execucoes.log` e a rodada segue.

Para rodar na hora, sem esperar a agenda: `python scripts/stone_reserva_excel.py`.

## E logo depois: dados frescos na DRE e no Fluxo de Caixa

Na sequência roda `scripts/atualiza_painel.py`, com as mesmas travas. Ele leva
para o Excel o que as fontes já sabem hoje, em três frentes:

- **Mês em curso** — receita apurada do Trinks por loja vai para o bloco
  `MÊS EM CURSO` da DRE e para o bloco `DADOS FRESCOS` do Fluxo, junto com a
  projeção de fechamento pelo ritmo dos dias corridos, o que a Stone liquidou
  no mês e o saldo da Stone (conta + Reserva).
- **Fechamento de mês** — quando o mês termina, grava a receita real no P&L
  2026, aponta a DRE do mês para o P&L e marca o status como `REAL (receita)`.
  Os custos continuam vindo das premissas até o extrato da conta XP entrar no
  razão, que é passo manual — por isso o status não é `REAL` puro. A receita
  recebida do Fluxo (out/26 em diante) soma a Stone das duas lojas e só fecha
  quando os dois extratos cobrem o mês inteiro, sem furo no saldo.
  De jan/27 em diante não há P&L: a venda real entra direto na grade da DRE, no
  lugar da fórmula de projeção, quando o Trinks das duas lojas cobre o mês todo.
- **Conferência** — em mês já marcado como real, não reescreve nada: compara e
  avisa a divergência no log. Competência fechada só muda por decisão do Rodrigo.

A receita **nunca** sai do extrato da conta XP: vem do Trinks (cache de
transações do ano, emendado com o fechamento de cada dia). Para ver o que ele
faria sem tocar na planilha: `python scripts/atualiza_painel.py --simular`.

