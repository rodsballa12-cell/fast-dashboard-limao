# Prompt da rotina de mídias — v3 (Escova + Spa + Consolidado)

> **Regra do Rodrigo (02/12/2026): roda SEMPRE nas duas lojas e no consolidado.**
> Atualizar só uma loja não conta como atualização. De 30/11 a 02/12 a tarefa
> da nuvem rodava a v1 (só Escova) e o Spa ficou sem anúncio no painel por
> ~40 h sem ninguém notar. A tarefa da nuvem agora só manda ler e seguir este
> arquivo — mudança de roteiro se faz aqui, não no claude.ai.

Hora de regenerar as mídias das DUAS lojas com dados frescos do Supermetrics — rotina 2×/dia.
Antes de tudo: confirme que mcp____data_query e mcp____get_today existem nesta sessão. Se NÃO existirem, pare, não invente número, não commite e responda só: "❌ Perdi o conector Supermetrics nesta sessão — a rotina auto-vinculada não funciona mais; precisa anexar o conector a uma Routine pela UI do claude.ai."

Passos (tudo em /home/user/fast-dashboard-limao):
1. `git fetch origin main`. Se `git pull origin main --ff-only` falhar por histórico divergente, alinhe o main local ao origin/main (`git checkout -B main origin/main`) — o remoto é a verdade; commits locais de bot não valem nada.
2. Leia os TRÊS arquivos atuais — são o contrato de formato (mesmas chaves, mesma forma):
   - data/midias_sociais.json            (Escova — e os blocos meta_ads_spa / meta_ads_consolidado embutidos)
   - data/spa/midias_sociais.json        (Spa)
   - data/consolidado/midias_sociais.json (soma Escova + Spa)
   Chave desconhecida = PRESERVE.

Contas (não redescubra) — sempre timezone America/Sao_Paulo:
- Escova: Meta Ads FA act_1310973560614050 · Instagram IGI 17841439811993335 · Facebook FB 1177609485429072
- Spa:    Meta Ads FA act_1381925294040065 · Instagram @fastspa.limao (ig_user_id 17841441683971969, em data/config.json) · Facebook Fast Spa Limão (page id em data/config.json)

Janelas (converta get_today de UTC para BRT antes; D = hoje BRT): hoje D..D · 7d D-6..D · 30d D-30..D-1 · mtd dia 1..D · 90d D-89..D. As duas lojas usam as MESMAS janelas. Se a janela de 30d não andou desde o último refresh, não reconsulte os recortes de 30d (só os períodos móveis).

Para CADA loja, rode as mesmas consultas (campos e regras na seção REGRAS DE CAMPO, no fim deste arquivo: reach obrigatório em demografia/placement/campanhas/ad sets/anúncios; série completada com zeros até 30 pontos; CTR em %; deltas com compare_type=prev_range, compare_show=value; delta null quando o período anterior é zero):
- períodos hoje/7d/mtd/90d/30d; série diária 30d; por objetivo; campanhas; ad sets; anúncios; demografia; placement; região.
- Spa: preencher também data/spa/midias_sociais.json → meta_ads.breakdowns (hoje, 7d, mtd, 90d) com campanhas, ad sets, por objetivo, demografia e placement de cada janela. Spa começou a gastar em 09/09/2026: 90d = mtd enquanto não houver gasto anterior.
- Rode `campaign_and_resource_get` (status active) nas DUAS contas: conte campanhas ENABLED e some daily_budget dos ad sets ENABLED. Campanha que gastava e sumiu da lista de ativas é fato para o alerta (Spa: se a campanha de serviço parar, o gasto some sem "erro" nenhum).
- Instagram/Facebook das duas lojas: tente; se IGI der QUERY_AUTH_NOT_FOUND ou FB der LICENSE_DATA_SOURCE_NOT_AVAILABLE, preserve o bloco e registre no nota_conector — não invente.

Escrita:
- Escova → data/midias_sociais.json (regras de PRESERVAR/ATUALIZAR/REESCREVER na seção REGRAS DE CAMPO).
- Spa → data/spa/midias_sociais.json: mesmas regras; alertas_topo, deltas_vs_periodo_anterior, benchmarks (_atual_*), recomendacoes, direcionamentos_estrategicos e insights_narrativa reescritos com os números novos (não deixe texto de "pré-abertura" — o Spa abriu em 25/09). Preserve recomendações não-Meta (WhatsApp, Google Business).
- Consolidado → NÃO digite número. Depois de gravar Escova e Spa, rode `python3 scripts/consolida_midias.py`: ele soma as duas lojas, recalcula as razões, separa CPA de serviço × vaga POR LOJA, anexa o alarme de entrega e os alertas de cada loja em data/consolidado/midias_sociais.json. Os blocos meta_ads_spa / meta_ads_consolidado embutidos em data/midias_sociais.json seguem a mesma regra (Escova + Spa, nunca à mão).
- Placar de mídia do Mapa de Campanhas (05/12/2026): depois do consolida_midias, rode `python3 scripts/mapa_metas_midia.py`. Ele monta as 24 metas de mídia (12 por loja) em data/_mapa_metas/. Se esta sessão tiver a ferramenta do banco do artefato, grave cada arquivo na coleção "metas" do Mapa de Campanhas (https://claude.ai/artifact/ECE12da3TpEFKp5ikayMaN), mesmo id, num lote só; se não tiver, diga isso numa linha do resumo. Nada do placar vem de relatório externo (Rodrigo, 05/12/2026). Ao gravar os JSONs, preserve instagram.stories_hist, instagram.stories_30d, instagram.organico_posts_30d, instagram.posts_hist, instagram.snap_hist, instagram.serie_diaria_90d, meta_ads.serie_diaria_90d, meta_ads.anterior_30d, google_business.serie_hist, google_business.reviews_hist e google_business.avaliacoes_novas_30d: são históricos que o refresh acumula a cada leitura e não se recuperam se apagados.
- Separe leitura de vaga (recrutamento, conversa custa ~R$ 1–2) da de serviço no Spa: CPA de vaga não é CPA de cliente.
- Cuidado com afirmação forte: base nova; 1 visita não é churn (use churn_early do dashboard_data.json).
- status de campanhas/anúncios/placement só destes valores: escalar, manter, otimizar, revisar, matar, cortar, pausado, encerrado, aguardar, sem conversão, aguardar dados, manter (LINK_CLICKS), manter (AWARENESS).

Validação antes de commitar (nenhum pode falhar):
- `python3 scripts/validar_midias.py` (Escova)
- `python3 scripts/validar_midias.py data/spa/midias_sociais.json` — o único erro tolerado é "falta meta_ads.foco_geografico" (Spa não tem esse bloco); qualquer outro erro é seu.
- `python3 scripts/revisao_semanal.py > /dev/null` e `python3 scripts/auditoria_coerencia.py` (esta também confere que o consolidado usa um calendário só e a meta do Spa desde a abertura).

ALARME DE ENTREGA — para AS DUAS lojas:
`python3 scripts/alerta_entrega.py` e `python3 scripts/alerta_entrega.py data/spa/midias_sociais.json`
0 = normal (não notifique) · 1 = alerta/crítico (NOTIFIQUE) · 2 = não deu para avaliar (só mencione na resposta).
Se qualquer um sair 1: PushNotification status "proactive", UMA linha < 200 caracteres, sem markdown, começando pelo que o Rodrigo precisa fazer, com os números que o script imprimiu e nomeando a loja. Se os dois saírem 1, uma única notificação citando as duas. Queda que vem de campanha desativada (não de conta parada) também notifica, dizendo qual campanha parou. Nunca notifique quando ambos saírem 0.

Commit: `git add data/midias_sociais.json data/spa/midias_sociais.json data/consolidado/midias_sociais.json && git commit -m "midias: refresh <DD/MM HH:MM> BRT (escova + spa + consolidado)" && git push origin main`. Push recusado → `git pull --rebase origin main`; se conflitar em arquivo de mídia, pegue a versão do remoto e REAPLIQUE sua atualização em cima (o workflow do Google escreve nesses arquivos também); nunca force. Nada mudou → não commite. Mexa APENAS nesses três arquivos.

PUBLICAR NO ARTEFATO — depois do push do commit (e só se houve commit):
1. `git pull --rebase origin main` e `python3 scripts/auditoria_coerencia.py` — auditoria vermelha NÃO publica (avise na resposta final).
2. `python3 scripts/build_artifact.py /tmp/painel.html` (embute os JSON; sem isso as abas Mídias abrem vazias).
3. `Artifact action=read url=https://claude.ai/artifact/3hfZcJU65a4VfNy8VYjmWD` (obrigatório antes de publicar).
4. `Artifact file_path=/tmp/painel.html url=https://claude.ai/artifact/3hfZcJU65a4VfNy8VYjmWD label="Mídias <DD/MM HH:MM> BRT · Escova + Spa"` — SEMPRE com esse url (sem ele cria um artefato novo); não passe favicon nem capabilities.
Se a sessão não tiver a ferramenta Artifact, pule este passo e diga na resposta final que o painel ficou com o dado antigo.

Resposta final, uma linha por loja: gasto 30d, conversas, CPA, resultado do alarme; e o alerta mais crítico geral (ou o erro); e se o artefato foi republicado.

Se UMA das lojas falhar (conector, conta, validador), não commite a outra sozinha como se estivesse tudo certo: commite o que passou, diga na resposta final qual loja ficou para trás e por quê, e NÃO mexa no `gerado_em` da loja que falhou.

## REGRAS DE CAMPO (valem igual para Escova e Spa)

As contas e IDs estão no topo deste arquivo. Os exemplos abaixo citam a Escova; aplique a mesma regra ao Spa com as contas do Spa.

Sempre timezone America/Sao_Paulo.
Janelas. Chame get_today, mas CONVERTA para BRT antes de montar as datas: get_today devolve UTC, e entre 00h e 03h UTC ainda é o dia anterior em São Paulo — usar a data UTC joga todas as janelas um dia à frente. Com D = hoje em BRT:
hoje: D..D · 7d: D-6..D · 30d: D-30..D-1 · mtd: dia 1 do mês..D · 90d: D-89..D
A janela de 30d termina em D-1 porque a API do Instagram só dá follower_count dos últimos 30 dias excluindo o dia corrente; as três fontes usam a MESMA janela de 30d para os números serem comparáveis. Registre tudo no bloco "janelas".
Se a janela de 30d não se moveu desde o último refresh (mesmo D-30 e mesmo D-1), NÃO reconsulte os sete recortes de 30d — objetivo, campanhas, ad sets, anúncios, demografia, placement, geografia e série. Eles não mudaram, e reconsultar só arrisca quebrar a reconciliação por causa de centavos de reatribuição. Atualize só os períodos móveis.
Campos (já validados):
FA — cost, impressions, Clicks, action_link_click, action_post_engagement, new_messaging_conversations, reach, Frequency, CTR, link_CTR, CPM, CPC, CPLC, cost_per_new_messaging_conversation; dimensões Date, adcampaign_name, campaignobjective, adset_name, ad_name, creative_thumbnail_url, creative_body, Region, Age, Gender, publisher_platform, platform_position.
CTR e link_CTR voltam como fração (0.0156); o arquivo guarda em % (1.56).
Deltas: compare_type=prev_range com compare_show=value nas consultas de 7d e mtd. Se o período anterior for zero (conta parada), o delta é null — não invente percentual sobre zero.
reach é deduplicado: nunca some entre linhas. Agrupado por objetivo a API recusa; por isso por_objetivo_30d não tem reach.
reach É OBRIGATÓRIO em demografia_30d, placement_30d, top_campanhas_30d, ad_sets_30d e anuncios_30d: o index.html chama .toLocaleString() nele sem guarda, e um null apaga a aba Mídias inteira. Consulte reach num query separado por Age+Gender e por publisher_platform+platform_position se precisar.
Dias sem entrega não voltam na consulta por Date: complete a série com zeros até dar 30 pontos. Isso não é detalhe cosmético — o alarme de entrega do passo 8 depende desses zeros existirem.
IGI — follower_count, profile_views, profile_reposts, profile_replies, reach (dimensão date); username, followers_count, media_count; e timestamp, media_type, media_permalink, media_reach para os top posts.
O reach de 30d do IG NÃO é confiável (a API devolve o valor do último dia). Use reach do IG só em organico_7d e na série diária.
FB — page_views_total, page_post_engagements, page_video_views, page_video_views_organic, page_video_views_paid.
O que preservar e o que reescrever.
PRESERVAR (não vem do Supermetrics):
kpi_estrela, google_ads, hubspot, whatsapp_cloud_api, descoberta_ad_sets, nota_reach, funil_conversao (só atualize as etapas 1-6, de Meta Ads, e o aviso_frescor; as 7-9 são Trinks, e nota_setembro e modelo_negocio ficam), foco_geografico exceto reach_atual_30d e penetracao_pct, e meta_ads.recomendacoes_meta.
Sobre recomendacoes_meta: são as recomendações da própria Meta, lidas do endpoint "recommendations" da Marketing API via campaign_and_resource_get. A revisão semanal que o Rodrigo manda para a agência depende desse bloco. NÃO invente item e não apague o bloco. Se a chamada for barata, atualize os itens e o campo "lido_em"; se não, preserve exatamente como está — o "lido_em" antigo é o que sinaliza que está velho.
ATUALIZAR OS NÚMEROS, preservando a forma e os textos de insight:
meta_ads.verba_setembro (recalcule budget_diario_configurado somando o daily_budget dos ad sets ENABLED, e o ritmo real usando SÓ dias completos), meta_ads.vagas_30d (recorte das campanhas cujo nome contém "VAGA"; mantenha o texto de lacuna_de_medicao), instagram.ultimo_post (data do post mais recente e dias sem postar).
REESCREVER com base nos números novos:
alertas_topo, deltas_vs_periodo_anterior, benchmarks (só os _atual_30d), direcionamentos_estrategicos, recomendacoes, insights_narrativa. Não repita texto antigo que os dados novos contradigam — se um alerta virou passado, tire.
CUIDADO COM AFIRMAÇÃO FORTE DEMAIS: a base de clientes é nova (a maioria entrou nos últimos 30 dias), então cliente com uma visita só NÃO é churn — é cliente recente. O sinal de churn confiável é o bloco churn_early do dashboard_data.json, que exige 3+ visitas e 14+ dias parado. Não escreva "nunca voltam" sobre quem veio uma vez.
"status" em campanhas/anúncios/placement precisa ser um destes, senão o painel perde a cor: escalar, manter, otimizar, revisar, matar, cortar, pausado, encerrado, aguardar, sem conversão, aguardar dados, manter (LINK_CLICKS), manter (AWARENESS).
