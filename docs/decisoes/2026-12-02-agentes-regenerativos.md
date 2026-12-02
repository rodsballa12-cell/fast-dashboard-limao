# Os agentes do Conselho passam a aprender com o resultado

**Data:** 2026-12-02 · **Pedido do Rodrigo:** "quero que todos os agentes do conselho sejam IA regenerativa" (escolheu as quatro opções) · **Revisar em:** 2026-12-16

## O que muda

| Hábito | Como funciona |
|---|---|
| Aprender com o resultado | O pedido da madrugada passa a cada cargo os seus 3 últimos pareceres. O campo `ONTEM EU DISSE` diz o que foi recomendado, se aconteceu e o que o número mostrou depois. O Conselho resume isso em `📈 O QUE APRENDEMOS`. |
| Corrigir a própria ficha | O campo `AJUSTE NA FICHA` traz a frase atual e a proposta. O Conselho junta tudo em `🧬 FICHAS A AJUSTAR`. A mudança só vale depois do "F1 sim" do Rodrigo. |
| Consertar sozinho | O `rodar_agente.ps1` repete uma vez o parecer que volta vazio ou fora do formato. Limite de cota e chave recusada não repetem. |
| Gerar ações | O campo `AÇÃO PRONTA` traz o rascunho do próximo passo. Nada é enviado nem executado sem o "aprovado". |

O Conselho da fila também passa a ler os seis pareceres já escritos, em vez de refazer cada rotina: é menos cota e é a mesma leitura.

## Como saber se deu certo (até 16/12)

- `ONTEM EU DISSE` aparece nas atas, com número e não com "segue pendente".
- O mesmo pedido não sai três noites seguidas com o mesmo texto e sem dono.
- Pelo menos um `AJUSTE NA FICHA` foi proposto, respondido e aplicado.
