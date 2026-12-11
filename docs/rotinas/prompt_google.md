# Prompt da rotina do Google Business — v3 (Escova + Spa)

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
3. Junte as duas respostas num arquivo temporário por loja (fora do repositório), com o
   campo `data` de cada resposta **sem alterar nada**, cabeçalho incluído:
   `{"location_id": "<o da tabela acima>", "performance": [[cabeçalho],[linha]...], "reviews": [[cabeçalho],[total, media]]}`
4. Grave com o script, uma vez por loja (é ele que sabe em que arquivo salvar):

   ```bash
   python3 scripts/refresh_google.py --unidade escova --de-arquivo /tmp/google_escova.json
   python3 scripts/refresh_google.py --unidade spa --de-arquivo /tmp/google_spa.json
   ```

**Não grave o JSON à mão nem escreva script avulso** (11/12/2026). O script corta os dias
que o Google ainda não fechou, acumula o histórico (`serie_hist`, `reviews_hist`) e grava
`dados_ate`. Feito à mão, o histórico ficava dias para trás, dia sem dado entrava como zero
e, com a chave `date` no lugar de `data`, o painel inteiro deixava de abrir.

**Não mexa no `gerado_em` do topo do arquivo** (o script já não mexe). Ele é o carimbo dos anúncios da Meta:
o fluxo `midias_refresh.yml` pula a coleta quando as três unidades estão com a data de
hoje. Se o Google carimbar, o painel passa a dizer que os anúncios estão em dia sem estarem.

O script para sem gravar se a conta for de outra loja, se faltar bloco ou se as colunas vierem diferentes.
Nesse caso refaça a consulta; não ajuste o cabeçalho para passar.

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
