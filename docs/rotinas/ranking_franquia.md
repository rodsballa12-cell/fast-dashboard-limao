# Rotina semanal · Rankings da franqueadora

Roda toda quarta de madrugada no PC do Rodrigo. Cobre **Escova e Spa** (regra das 3 unidades: o consolidado da aba Rankings mostra as duas marcas lado a lado).

## Onde estão os números
- **Escova:** grupo do WhatsApp **"Avisos Unidades - Regional Érica Damasceno"**. A regional solta a planilha `ranking-lojas-fast-escova-<mes>-<ano> (em andamento).xlsx` (parciais durante o mês e a fechada no começo do mês seguinte).
- **Spa:** grupo do WhatsApp **"Comunicados Franqueados Fast Spa"** (Rodrigo, 15/12/2026). Planilha de ranking do Spa → `--marca spa`. Se o formato for diferente do da Escova e o script recusar, registrar o erro e não digitar número à mão.

## Passos
1. Abrir o WhatsApp Web no navegador conectado à extensão (Chrome hoje; Edge quando estiver conectado). **Só leitura:** nunca escrever em nenhum campo de mensagem, nunca copiar telefone de membro, não abrir outras conversas.
2. Se aparecer "O WhatsApp está aberto em outra janela", **não** clicar em "Usar nesta janela" se outra rotina estiver usando; esperar 10 min e tentar de novo uma vez. Persistindo, registrar a falha.
3. Buscar cada grupo (Escova e Spa) pela caixa de pesquisa e abrir. Achar as planilhas `.xlsx` de ranking postadas desde a última execução (comparar com `enviado` em `data/ranking_franquia.json`).
4. Baixar cada uma (menu da mensagem > Baixar). Cai em `Downloads`.
5. Para cada planilha, na pasta do repositório:
   ```
   git pull --rebase origin main
   python scripts/cofre.py abrir
   python scripts/ranking_franquia.py "<arquivo baixado>" --enviado AAAA-MM-DD --marca escova
   python scripts/cofre.py fechar
   git add data/ranking_franquia.json.enc && git commit -m "ranking: <marca> <mes> enviado <data>" && git push
   ```
   `--enviado` é a data da mensagem no grupo. Rodar de novo a mesma planilha não duplica.
6. Republicar o painel pelo cargo `/publicar` (ele recusa se a auditoria estiver vermelha: nesse caso só registrar).
7. Registrar no `_execucoes.log` do vault: quantas planilhas novas, posições que mais subiram e caíram, ou a falha.

## Nunca
- Inventar posição. Indicador em que a loja não aparece fica `fora` (o script grava `posicao: null`).
- Subir a planilha original no git (tem os números de todas as lojas da rede).
