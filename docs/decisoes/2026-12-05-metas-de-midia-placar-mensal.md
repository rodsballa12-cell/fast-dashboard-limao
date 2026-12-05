# Metas de mídia: placar mensal igual para a agência e para o painel

**APROVADA** (Rodrigo, 05/12/2026, "metas sim") · revisar em **2027-01-05**

## Contexto
O relatório de novembro/2026 da Beleza Boost (Escova) e o painel gastaram o mesmo
dinheiro (R$ 2.776 × R$ 2.774) mas contaram conversas diferentes (544 × 299) e
CTRs diferentes (0,62% só link × 1,33% todos os cliques). Sem a mesma régua, o
custo de R$ 5,10 do relatório parecia bom enquanto a conversa de cliente, sem
VAGA, custava R$ 12,90.

## Decisão (doze números, por loja)
- Pago: custo por conversa de cliente sem VAGA (Escova R$ 8, Spa R$ 15, antes R$ 25);
  conversa → cliente no Trinks (medir dezembro, meta depois); CTR de link 0,8%;
  CPM até R$ 13; frequência 30d com alerta a partir de 3.
- Orgânico: 1.000 visualizações médias por Reel; 60 salvamentos + compartilhamentos
  no mês; 100 cliques no perfil vindos dos stories; retenção dos stories ≥ 85%.
- Google: 180 rotas, 45 ligações, 10 avaliações novas por mês (nov: 2).

## Onde está
`data/config.json → metas_marketing`; `scripts/consolida_midias.py` aplica nas duas
lojas e no consolidado; `scripts/auditoria_coerencia.py` acusa se sumirem; ficha do
Marketing, Passo 3.

## Em aberto
- Relatório do Spa de novembro não veio: metas orgânicas e de Google do Spa copiadas
  da Escova até lá.
- Qual campo da Meta a agência usa para "conversa".
- Verba e valor diário continuam da Beleza Boost (F3); estas metas são a régua da auditoria.

## Desfecho
(a Memória preenche na revisão)

## Atualização 05/12/2026 — tudo capturado, nada de relatório externo

Pedido do Rodrigo: "não quero nada baseado em relatórios externos; você captura
tudo e atualiza automaticamente". O placar deixou de usar os números de novembro
da Beleza Boost. Cada meta agora vem de captura automática (6 leituras por dia):

| Meta | De onde vem |
|---|---|
| Visualizações por Reel, salvamentos + compartilhamentos | insights de todos os posts de 30 dias (`instagram.organico_posts_30d`) |
| Cliques no perfil e retenção dos stories | cada story é guardado enquanto está no ar (`instagram.stories_hist` → `stories_30d`) |
| Avaliações novas no Google | total de hoje menos o de 30 dias atrás (`google_business.reviews_hist`) |

Stories e avaliações começam a guardar histórico agora: até completar 30 dias o
número é parcial e o Mapa diz desde quando. "Conversa que virou cliente" segue
sem captura: a Meta não entrega o telefone de quem conversou.

## Relatório completo no Mapa (05/12/2026)

Pedido do Rodrigo: todos os indicadores do modelo da agência, visualmente práticos.
Abaixo do placar, na aba Metas, o Mapa mostra por loja (botão Escova/Spa) seis grupos
de indicadores — perfil do Instagram, postagens, reels, stories, Meta Ads e Google —
com a variação contra os 30 dias anteriores, e as listas de destaque (postagens,
reels, stories, campanhas, anúncios, idade e cidade dos seguidores). O documento é
`{e|s}-relatorio` na coleção "metas" (bloco `_relatorio`), montado por
`scripts/mapa_metas_midia.py`. Comparação: IG perfil e Meta Ads têm os 30 dias
anteriores; postagens, stories e Google ainda não.

## Tendência em cada caixinha (05/12/2026)

Pedido do Rodrigo: cada caixinha mostra se o número está melhorando ou piorando.
Cada indicador ganha as últimas 12 semanas em barrinhas (a mais recente em verde
quando melhorou, vermelho quando piorou, conforme o sentido da meta) e dois selos:
semana contra a anterior e mês (30 dias contra os 30 anteriores). Fontes semanais:
série diária de 90 dias da Meta Ads e do Instagram, histórico acumulado do Google
(`serie_hist`), dos posts (`posts_hist`, com leitura única de 31 a 90 dias), dos
stories (`stories_hist`) e uma fotografia diária dos números que a Meta só entrega
somados (`snap_hist`). Semana que começa antes do primeiro dia guardado fica vazia.

## Conferência item a item com o modelo da agência (05/12/2026)

Rodrigo: "garanta que tenhamos todos". Entraram o que faltava: seguidores por
gênero; visitas ao perfil vindas dos posts; melhor dia e melhor horário para postar
(alcance médio por post, pelos posts guardados); stories com interações, respostas,
compartilhamentos e a navegação completa (avançar, próximo story, voltar, sair);
CPC médio e cliques no link nos anúncios; tabelas de campanhas, conjuntos e anúncios
com todas as colunas do relatório; anúncios por idade; Google separado em computador
e celular (pesquisa e Maps); gráficos dia a dia (cliques e CTR, conversas e
investimento, alcance e seguidores, visualizações e ações do Google).
