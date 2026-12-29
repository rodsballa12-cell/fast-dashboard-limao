# Rotina diária · Rankings da franqueadora

Roda todo dia de madrugada (4h40) no PC do Rodrigo; até 29/12/2026 era só às quartas. Cobre **Escova e Spa** (regra das 3 unidades: o consolidado da aba Rankings mostra as duas marcas lado a lado).

## Onde estão os números
- **Escova:** grupo do WhatsApp **"Avisos Unidades - Regional Érica Damasceno"**. A regional solta a planilha `ranking-lojas-fast-escova-<mes>-<ano> (em andamento).xlsx` (parciais durante o mês e a fechada no começo do mês seguinte).
- **Spa:** grupo do WhatsApp **"Comunicados Franqueados Fast Spa"** (Rodrigo, 15/12/2026). Planilha de ranking do Spa → `--marca spa`. Se o formato for diferente do da Escova e o script recusar, registrar o erro e não digitar número à mão.

## Passos
1. Abrir o WhatsApp Web no navegador conectado à extensão (Chrome hoje; Edge quando estiver conectado). **Só leitura:** nunca escrever em nenhum campo de mensagem, nunca copiar telefone de membro, não abrir outras conversas.
2. Se aparecer "O WhatsApp está aberto em outra janela", **não** clicar em "Usar nesta janela" se outra rotina estiver usando; esperar 10 min e tentar de novo uma vez. Persistindo, registrar a falha.
3. Buscar cada grupo (Escova e Spa) pela caixa de pesquisa e abrir. Achar as planilhas `.xlsx` de ranking postadas desde a última execução (comparar com `enviado` em `data/ranking_franquia.json`).
4. Baixar cada uma. **Dois cliques** no botão "Baixar" do arquivo: o primeiro carrega o arquivo na página, o segundo salva em `Downloads` (aprendido em 15/12). Faça um arquivo por vez com chamadas curtas; laço longo em aba de fundo é estrangulado pelo navegador e não baixa nada. Se o WhatsApp disser "Documento indisponível", registrar e seguir.
5. Para cada planilha, na pasta do repositório:
   ```
   git pull --rebase origin main
   python scripts/cofre.py abrir
   python scripts/ranking_franquia.py "<arquivo baixado>" --enviado AAAA-MM-DD --marca escova
   python scripts/cofre.py fechar
   git add data/ranking_franquia.json.enc && git commit -m "ranking: <marca> <mes> enviado <data>" && git push
   ```
   `--enviado` é a data da mensagem no grupo. Se não der para ler a data da mensagem, use a data em que a franquia gerou a planilha (propriedade "criado" do arquivo, `openpyxl` → `wb.properties.created`). Rodar de novo a mesma planilha não duplica.
   Guarde **todas** as planilhas (parciais e fechadas): o painel mostra só o fechado dos meses passados e os parciais do mês corrente (decisão do Rodrigo, 15/12/2026). O fechado do mês anterior sai no começo do mês: não deixe de pegar.
6. Republicar o painel pelo cargo `/publicar` (ele recusa se a auditoria estiver vermelha: nesse caso só registrar).
7. Registrar no `_execucoes.log` do vault: quantas planilhas novas, posições que mais subiram e caíram, ou a falha.

## O que já está guardado (15/12/2026)
- Spa: de set/2026 (abertura) a dez/2026, completo.
- Escova: de ago/2026 a dez/2026. Julho não precisa (Rodrigo, 15/12). Setembro tem só parciais: se o fechado de setembro aparecer, guardar.

## Benchmarks (23/12/2026)
O script também guarda, em cada retrato, a loja de referência (Escova: **Freguesia do Ó**; Spa: **Higienópolis**, que abriu na mesma semana) e a mediana da **turma** de lojas que entraram na rede logo depois de nós e, na Escova, das unidades da **Zona Norte** (`regiao`, tabela lado a lado no painel). A lista fica em `config.json > ranking_benchmarks`. Se a auditoria avisar que uma loja da turma ou a referência sumiu da planilha, conferir se mudou de nome e ajustar a lista (nunca inventar). Para acompanhar outra unidade, acrescentar o nome exatamente como está na planilha.

## Nunca
- Inventar posição. Indicador em que a loja não aparece fica `fora` (o script grava `posicao: null`).
- Subir a planilha original no git (tem os números de todas as lojas da rede).
