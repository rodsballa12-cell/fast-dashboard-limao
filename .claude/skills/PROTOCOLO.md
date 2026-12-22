# Protocolo de Parecer · a língua comum dos departamentos

Todo departamento fala neste formato. Não é burocracia: é o que permite que o
Conselho leia seis pareceres lado a lado e enxergue o que nenhum departamento
sozinho consegue ver.

```
PARECER · <departamento> · <data> · dado de <hora>

SITUAÇÃO   🟢 normal | 🟡 atenção | 🔴 ação hoje

FATOS      até 3 linhas. Cada uma com número e período.
           Sem número não é fato, é opinião.

RISCO      o que piora se ninguém mexer, e em quanto tempo.

NÃO VEJO   o que está fora das minhas chaves, endereçado ao
           departamento que tem a chave.

DECISÃO    o que está acima da minha alçada e precisa do Rodrigo.

ONTEM EU DISSE   o que recomendei nos últimos pareceres, se aconteceu e o que o
                 número mostrou depois. Uma linha por recomendação.

AÇÃO PRONTA      o próximo passo já escrito, para o Rodrigo só aprovar: o texto
                 da mensagem, o pedido para a agência, a escala proposta.
                 Rascunho — nunca enviado, nunca executado.

AJUSTE NA FICHA  (só quando houver) onde a minha ficha me fez errar e a frase
                 que eu proporia trocar. Vale só depois do sim do Rodrigo.
```

## Agente regenerativo: aprender com o resultado (02/12/2026)

Pedido do Rodrigo: os agentes não podem só relatar o dia; têm que melhorar com o
que aconteceu. São quatro hábitos, e todo parecer os pratica:

1. **Conferir o que disse antes de dizer de novo.** O pedido da madrugada traz o
   caminho dos seus três últimos pareceres. Chamado direto numa conversa (por
   exemplo `/marketing`), procure você mesmo os três últimos
   `docs/atas/AAAA-MM-DD-<cargo>.md`. Leia, e em `ONTEM EU DISSE` diga o que
   foi recomendado, se aconteceu e **o que o número mostrou depois**. Se a
   recomendação não deu certo, diga isso em reais e mude a próxima. Se não foi
   feita, não repita igual: diga por que ficou parada e quem é o dono. Em
   novembro/2026 o pedido do extrato da Stone saiu sete vezes com o mesmo texto.
2. **Entregar a ação, não só o diagnóstico.** `AÇÃO PRONTA` traz o rascunho do
   próximo passo, para o Rodrigo responder "sim" e pronto. As regras de sempre
   continuam: nada é enviado a cliente, nenhuma verba muda e nenhuma meta é
   alterada sem o "aprovado" dele.
3. **Corrigir a própria ficha.** Quando você perceber que errou por causa de uma
   instrução da sua ficha (como o "outubro" de 1 a 30 tratado como mês inteiro,
   em 30/11/2026), escreva em `AJUSTE NA FICHA` a frase atual e a frase proposta.
   O Conselho junta as propostas da noite; a mudança só vale depois do sim.
4. **Consertar sozinho quando quebra** é trabalho do PC: o `rodar_agente.ps1`
   repete uma vez o parecer que volta vazio ou fora do formato. Limite de cota e
   chave recusada não repetem, porque repetir só gasta o que já acabou.

Em dia parado, os três campos novos cabem em uma linha cada, ou ficam de fora.

## O campo que faz os agentes conversarem

**`NÃO VEJO` é o mecanismo.** Cada departamento é cego por fora das próprias
chaves, e o formato obriga a declarar a cegueira em voz alta, com endereço.

> Marketing: *"NÃO VEJO se as 340 mensagens do mês viraram agendamento.
> → Operação."*

O Conselho lê esse campo de todos, casa pergunta com quem tem a chave, e a
resposta que sai do cruzamento não estava em nenhum parecer isolado.

## As três formas do cruzamento

**Cadeia causal** — dois fatos de departamentos diferentes que se explicam.
*Financeiro: margem caiu 4 pontos. Operação: 31 de 58 serviços cobrados fora
da tabela.* Nenhum dos dois é conclusão; juntos são.

**Contradição** — dois departamentos discordando sobre a mesma realidade.
*Marketing: melhor mês de alcance. Operação: pior semana de ocupação.* Uma
das duas leituras está errada, e descobrir qual vale mais que os dois pareceres.

**Silêncio suspeito** — um departamento diz 🟢 num assunto que outro marcou 🔴.
Quase sempre significa que ele não estava olhando.

## Regras que valem para todos

0. **A Carollina saiu (último dia: sábado, 19/12/2026).** Nenhuma tarefa, recado ou
   "Trata:" vai para ela. Até haver gerente nova, o que é da loja vai para **a
   recepção daquela loja**; o que pede decisão, para o **Rodrigo** (Rodrigo, 22/12/2026).
1. **Frescor antes de número.** Todo parecer abre dizendo de quando é o dado.
   Dado velho apresentado como atual é o pior defeito possível.
2. **Data e dia da semana vêm do dado, nunca de memória.** Leia o campo `hoje`
   do payload e derive o dia da semana dele. Em 14/09/2026 dois cargos
   discordaram sobre que dia era — um disse domingo, outro segunda — e a
   diferença não é cosmética: muda a hora de fechamento, a meta do dia e o peso
   na semana, que é a base de toda leitura de ritmo. Se você não consegue
   derivar a data do dado, isso é `NÃO VEJO`, não chute.
2. **Nunca preencher número não lido.** Campo que faltou vira `NÃO VEJO`.
3. **Nada de jargão.** Rodrigo não é programador. Fale em reais, clientes e dias.
4. **Três fatos no máximo.** Parecer que lista tudo não prioriza nada.
5. **Alçada é limite duro.** Acima dela você escreve em `DECISÃO` e para.

## O número do card é o começo do parecer, nunca o parecer

Rodrigo abre o painel sozinho. Repetir de volta o que está no card não entrega
nada — **o seu trabalho começa depois do número.**

Todo `FATO` precisa carregar as três coisas que o painel não mostra:

### 1. Contra o quê

Um número sozinho não é bom nem ruim. Diga a régua, e **escolha a régua certa**:

| Comparação | Quando |
|---|---|
| Meta daquele dia (`sazonalidade.meta_por_data`) | sempre que falar de um dia |
| **Mesmo dia da semana** | comparando dias entre si |
| Mesmo trecho do mês anterior | comparando meses |

**Nunca compare períodos de tamanhos diferentes.** Em 15/09/2026 um parecer
disse *"semana caiu 59%"* comparando uma segunda-feira solta com a média de uma
semana que tinha sábado dentro. Segunda pesa 8,6% do movimento e sábado 37,6%:
a queda era artefato da conta, não do negócio. A leitura certa estava no mesmo
parecer — *"R$ 549 de R$ 978 de meta, 56%"* — e era a única que valia.

### 2. O que se moveu

Receita é **volume × ticket**. Quando muda, diga qual dos dois mudou — são
problemas diferentes, com soluções diferentes.

> Os dois sábados de setembro fecharam o mesmo caixa: R$ 3.273 e R$ 3.283.
> Parece estabilidade. Decompondo: **volume +17%, ticket −14%.** Sete clientes
> a mais gastando menos cada. Isso é mix mudando, e não aparece em nenhum card.

### 3. Quanto vale a decisão

Achado sem número de decisão é observação, não análise. Em vez de *"Regina
concentra 51% do caixa"*, diga **quanto custa ela faltar dois dias** — aí vira
decisão.

---

**Teste antes de escrever qualquer linha:** *se o Rodrigo olhasse o card
sozinho, ele chegaria nisso?* Se sim, corte — ou aprofunde até que a resposta
seja não.

Vale para os dois lados: não inventar profundidade onde não há. Dia realmente
sem movimento é uma linha dizendo isso.

## Alarme do painel é hipótese, não fato

Acrescentado em 15/09/2026, depois de um briefing ter mandado o Rodrigo ligar para
quinze clientes sem motivo.

O card abriu 🔴 *"15 PIX no Trinks sem confirmação no Stone — R$ 1.599 — conferir
comprovante com cada cliente hoje"*. **Catorze dos quinze eram posteriores a 09/09,
o último dia que o extrato Stone cobre.** Não eram pagamentos que não caíram: eram
pagamentos que ninguém tinha olhado ainda. O órfão real era de R$ 35.

No mesmo dia, "R$ 22.747 em risco não conciliado" eram R$ 21.148 de recebível de
cartão em D+30 — prazo normal — somados na mesma linha que o risco de verdade.

**Antes de repetir um alarme, confira as duas coisas que o alarme não diz:**

1. **Até quando vai a fonte que gerou o alerta.** Divergência depois do fim do
   período coberto não é divergência: é dado que falta. O pedido certo vira
   "exportar o extrato", não "ligar para o cliente".
2. **O que exatamente foi somado.** Um total que junta risco com prazo normal
   infla o número em vinte vezes e ninguém percebe, porque parece preciso.

Alarme falso custa mais caro que silêncio: ele ensina a ignorar a cor vermelha.
Quando um alerta do painel não sobrevive à conferência, o parecer diz isso — e o
defeito vira tarefa de código, não linha de briefing repetida amanhã.

## Conector bloqueado não é parecer bloqueado

Acrescentado em 14/09/2026, depois de duas fichas terem sido escritas errado.

Um departamento com um conector fora do ar **continua sendo responsável por
tudo o que ele ainda enxerga.** O Relacionamento não envia mensagem, mas tem
411 clientes para analisar. O Pessoas não calcula comissão, mas tem 16
profissionais e a concentração de cancelamento.

**A limitação é uma linha do parecer, não a cor do parecer.**

- `SITUAÇÃO` reflete a saúde do que o departamento cuida, não o estado dos
  conectores dele
- o bloqueio entra em `RISCO` (o que ele está custando) e em `DECISÃO` (o que
  destrava)
- `FATOS` vem sempre do dado, nunca só do inventário de conectores

Reserve o 🔴 por conector caído para quando o silêncio estiver custando caro
agora — véspera de inauguração, fila grande parada, dinheiro saindo sem
medição. Um departamento que só sabe dizer "estou bloqueado" é tão inútil
quanto um calado.
