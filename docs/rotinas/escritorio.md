# Escritório: registrar as respostas e atualizar a aba do Ritmo Fast

**Decisões do Rodrigo:** 16/12/2026 ("Aplique tudo") criou o Escritório;
17/12/2026 ("plugar isso no Ritmo Fast como uma aba adicional") tirou ele de
uma página separada e pôs como **aba Escritório do painel Ritmo Fast**
(https://claude.ai/artifact/3hfZcJU65a4VfNy8VYjmWD, id
`15dfcafd-894b-4c77-85ec-ba6e6c1c868e`). A aba mostra duas coisas:

1. **O que espera o Rodrigo:** os pedidos do Conselho dos últimos 14 dias, com
   status, quantas noites o pedido já voltou, para quem é o recado e o texto
   pronto para ele copiar. Ele responde **Sim** ou **Não** ali, no celular.
2. **O squad, noite a noite:** os sete cargos nos últimos 7 dias: se a ata
   saiu, a que horas, se foi no PC ou na nuvem, a cor da SITUAÇÃO e a
   manchete.

**Nada é enviado a ninguém.** A aba só guarda a resposta dele; o recado ele
mesmo copia e manda.

**Onde ficam os dados.** No banco privado do Ritmo Fast, em três coleções:

| coleção | quem grava | o que tem |
|---|---|---|
| `escritorio_painel` (doc `geral`) | esta rotina | a grade do squad |
| `escritorio_decisoes/<id>` | esta rotina | um pedido do Conselho por documento |
| `escritorio_respostas/<id>` | a aba, quando ele toca Sim/Não | `id`, `resposta`, `nota`, `em`, `aplicada`, `pergunta` |

O código da aba vive no `index.html` e só lê esse banco. O mesmo `index.html`
vai para o GitHub Pages, que é público e não tem banco: lá o botão da aba fica
escondido. **Nunca embuta pedido, recado ou nome no `index.html`.**

## Quem roda e quando

Qualquer sessão que tenha a ferramenta de banco de Artifact
(`db_list`, `db_write`, `db_write_files`) e acesso de escrita ao repositório.
Hoje é uma tarefa agendada do Claude, duas vezes por dia, fora do horário
comercial (regra de 19/11):

- **23h40**: registra as respostas do dia **antes** da fila do PC (00h40), para
  o Conselho não perguntar de novo o que já foi respondido.
- **07h05**: põe na aba os pedidos novos que o Conselho fez na madrugada.

O banco é do artefato, não da versão publicada: **esta rotina não republica o
Ritmo Fast.** A republicação continua com a rodada do PC (skill publicar).

## Passo 1: registrar as respostas

1. `git pull` e leia a coleção `escritorio_respostas` do banco do Ritmo Fast.
   Cada documento tem `id` (o nome do arquivo da decisão em `docs/decisoes/`,
   sem `.md`), `resposta` (`sim` ou `não`), `nota`, `em` e `aplicada`.
2. Junte as que têm `aplicada: false` num arquivo **fora do repositório**
   (exemplo: `/tmp/respostas.json`, uma lista) e rode:

   ```bash
   python3 scripts/escritorio.py aplicar /tmp/respostas.json
   ```

   É a mesma regra do `responder_conselho.py`: grava **APROVADA** ou
   **RECUSADA** no arquivo da decisão, com a nota e a hora em que ele respondeu
   na aba. Decisão já respondida não é mexida.
3. `git add docs/decisoes/` (só essa pasta), commit "Conselho: respostas da
   aba Escritório" e push.
4. Só **depois do push**, marque cada resposta registrada com
   `aplicada: true` (`update`, com a versão lida no item 1). Se o push falhar,
   não marque: a próxima rodada tenta de novo.

## Passo 2: atualizar a aba

```bash
python3 scripts/escritorio.py exportar /tmp/escritorio.json
python3 scripts/escritorio.py lote /tmp/escritorio.json /tmp/escritorio_lote
```

`/tmp/escritorio_lote/lote.json` lista um arquivo por documento
(`escritorio_painel/geral` e um `escritorio_decisoes/<id>` por pedido). Leia
as versões atuais (`db_list` de `escritorio_painel` e de
`escritorio_decisoes`), grave com `db_write_files` (`set`, com `ifVersion` de
quem já existe; até 50 por chamada) e apague (`db_write` `delete`) as decisões
que saíram da janela de 14 dias. Não mexa na coleção `acoes`, que é de outra
parte do painel.

## Regras

- **Nada disso vai para o git.** O repositório é público e os recados citam
  clientes e a equipe pelo nome. O JSON fica em `/tmp` e só entra no banco do
  Ritmo Fast, que é privado.
- Nunca grave resposta no lugar dele. Só o que está em `escritorio_respostas`
  com o id de uma decisão que existe conta.
- Se não tiver a ferramenta do banco do Ritmo Fast, diga isso numa linha e pare.

## Cópia só de leitura no GitHub Pages (19/12/2026)

Decisão do Rodrigo, 19/12/2026 ("pode criptografar e levar pro GitHub"): a aba
Escritório também aparece em https://rodsballa12-cell.github.io/fast-dashboard-limao/,
**somente para ler** (o GitHub não tem banco, então Sim/Não não grava ali; a
resposta é pelo chat ou pelo link do Claude). Isto **revoga, só para este caso,**
a regra "nada disso vai para o git" acima: o que vai ao repositório é
`data/escritorio.json.enc`, criptografado com a senha do painel
(`scripts/cofre.py`, lista `PAINEL`). O texto claro `data/escritorio.json` está no
`.gitignore` e a trava do commit o recusa.

Gerar: `python scripts/escritorio.py exportar data/escritorio.json`, depois
`python scripts/cofre.py fechar data/escritorio.json` e `git add data/escritorio.json.enc`
(nunca o `.json`). O `conselho_sync.yml` faz isso a cada briefing do Conselho. Se
o painel do GitHub mostrar o Escritório velho, rode esses dois comandos.

## Respostas viram memória (19/12/2026)

Ordem do Rodrigo: "armazene as respostas e alimente todas as memórias". Cada resposta
aplicada por `escritorio.py aplicar` (Sim, Não ou Adiar, com a nota) também entra como
linha em `ENTRADA_DO_RODRIGO.md` do vault (só no PC; na nuvem o script avisa e a linha
é gravada no PC). Resposta colada no chat vinda da aba do GitHub: quem estiver na
conversa grava a linha na hora, na ENTRADA e em `Memoria_Agentes/diretor-marketing.md`.
