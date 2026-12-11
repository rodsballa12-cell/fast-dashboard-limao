# Prompt da rotina do Google Business — v2 (Escova + Spa)

> **Regra do Rodrigo (02/12/2026): roda SEMPRE nas duas lojas.** O Spa tem
> Google Business ativo desde 15/10/2026, mas a v1 desta rotina só atualizava a
> Escova. A tarefa da nuvem só manda ler e seguir este arquivo — mudança de
> roteiro se faz aqui.

Fonte: Supermetrics MCP (ds_id `GMB`). Se `mcp__Supermetrics_Marketing_Analytics__data_query`
não existir na sessão, pare, não invente número, não commite e diga isso na resposta.

## Unidades

| loja | location_id (ds_accounts) | arquivo |
|---|---|---|
| Escova | `113115220736067782914_6206704805497923944` | `data/midias_sociais.json` |
| Spa | `113115220736067782914_9723941855001102701` | `data/spa/midias_sociais.json` |

(Os mesmos IDs estão em `data/config.json`, campo `google_business_location_id` de cada unidade.)

## Passos — para CADA loja

1. Performance diária 30d:
   `data_query(ds_id="GMB", ds_accounts=[<location_id>], fields=["date","views_total","views_maps","views_search","actions_total","actions_website","actions_phone","actions_driving_directions","actions_messages","views_search_desktop","views_search_mobile","views_maps_desktop","views_maps_mobile"], date_range_type="last_30_days", settings={"report_type":"Performance"})`
   A primeira linha de `data` é o cabeçalho.
2. Avaliações:
   `data_query(ds_id="GMB", ds_accounts=[<location_id>], fields=["total_review_count","total_review_star_rating"], date_range_type="last_30_days", settings={"report_type":"ReviewsTotals"})` → `[count, avg_rating]`.
3. Grave no bloco `google_business` do arquivo da loja (preserve todas as outras chaves do bloco e do arquivo):
   - `serie_diaria_30d`: lista de dicts por dia (`actions_driving_directions` vira `actions_directions`). A chave do dia é **`data`**, nunca `date` (`date` é só o nome do campo na consulta): com `date` o painel inteiro deixava de abrir (11/12/2026);
   - `kpis_30d`: soma de cada métrica + `taxa_conversao_pct = round(actions_total / max(views_total,1) * 100, 2)`;
   - `rating = {"estrelas_media": round(avg,1), "reviews_total": int(count)}`;
   - `location_id` = o da tabela acima; `conectado_em` = hoje em BRT (ISO);
   - `atualizado_em` = agora em BRT (ISO com segundos);
   - `_fonte_refresh = "Claude Code Remote (Routine) + Supermetrics MCP · diário automático"`.
   Salve com `json.dump(indent=2, ensure_ascii=False)`.

**Não mexa no `gerado_em` do topo do arquivo.** Ele é o carimbo dos anúncios da Meta:
o fluxo `midias_refresh.yml` pula a coleta quando as três unidades estão com a data de
hoje. Se o Google carimbar, o painel passa a dizer que os anúncios estão em dia sem estarem.

Se uma loja falhar, grave a outra, commite e diga na resposta qual ficou para trás e por quê.

## Commit

```bash
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add data/midias_sociais.json data/spa/midias_sociais.json
git diff --cached --quiet && echo "sem mudancas" && exit 0
git commit -m "refresh google: $(TZ=America/Sao_Paulo date +'%d/%m %H:%M') BRT (escova + spa)"
git push origin main   # recusado: git pull --rebase origin main e tente de novo; nunca force
```

Mexa só nesses dois arquivos. Tudo certo → encerre sem resumo. Falhou → log do erro e o motivo.
