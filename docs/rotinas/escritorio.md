# Escritório FAST Limão: registrar as respostas e atualizar a página

**Decisão do Rodrigo, 16/12/2026 ("Aplique tudo").** A página privada
**Escritório FAST Limão** (https://claude.ai/artifact/FoXaRExibbmPuaNZgqsU9a,
id `77deff76-0bf0-47e8-991a-01b9852f446d`) mostra duas coisas:

1. **O que espera o Rodrigo:** os pedidos do Conselho dos últimos 14 dias, com
   status, quantas noites o pedido já voltou, para quem é o recado e o texto
   pronto para ele copiar. Ele responde **Sim** ou **Não** ali, no celular.
2. **O squad, noite a noite:** os sete cargos nos últimos 7 dias: se a ata
   saiu, a que horas, se foi no PC ou na nuvem, a cor da SITUAÇÃO e a
   manchete.

**Nada é enviado a ninguém.** A página só guarda a resposta dele; o recado ele
mesmo copia e manda.

## Quem roda e quando

Qualquer sessão que tenha a ferramenta de banco de Artifact
(`db_list`, `db_write`, `db_write_files`) e acesso de escrita ao repositório.
Hoje é uma tarefa agendada do Claude, duas vezes por dia, fora do horário
comercial (regra de 19/11):

- **23h40**: registra as respostas do dia **antes** da fila do PC (00h40), para
  o Conselho não perguntar de novo o que já foi respondido.
- **07h05**: põe na página os pedidos novos que o Conselho fez na madrugada.

## Passo 1: registrar as respostas

1. `git pull` e leia a coleção `respostas` do banco da página. Cada documento
   tem `id` (o nome do arquivo da decisão em `docs/decisoes/`, sem `.md`),
   `resposta` (`sim` ou `não`), `nota`, `em` e `aplicada`.
2. Junte as que têm `aplicada: false` num arquivo **fora do repositório**
   (exemplo: `/tmp/respostas.json`, uma lista) e rode:

   ```bash
   python3 scripts/escritorio.py aplicar /tmp/respostas.json
   ```

   É a mesma regra do `responder_conselho.py`: grava **APROVADA** ou
   **RECUSADA** no arquivo da decisão, com a nota e a hora em que ele respondeu
   na página. Decisão já respondida não é mexida.
3. `git add docs/decisoes/` (só essa pasta), commit "Conselho: respostas da
   página Escritório" e push.
4. Só **depois do push**, marque cada resposta registrada com
   `aplicada: true` (`update`, com a versão lida no item 1). Se o push falhar,
   não marque: a próxima rodada tenta de novo.

## Passo 2: atualizar a página

```bash
python3 scripts/escritorio.py exportar /tmp/escritorio.json
python3 scripts/escritorio.py lote /tmp/escritorio.json /tmp/escritorio_lote
```

`/tmp/escritorio_lote/lote.json` lista um arquivo por documento (`painel/geral`
e um `decisoes/<id>` por pedido). Leia as versões atuais (`db_list` de
`painel` e de `decisoes`), grave com `db_write_files` (`set`, com `ifVersion`
de quem já existe; até 50 por chamada) e apague (`db_write` `delete`) as
decisões que saíram da janela de 14 dias.

## Regras

- **Nada disso vai para o git.** O repositório é público e os recados citam
  clientes e a equipe pelo nome. O JSON fica em `/tmp` e só entra no banco da
  página, que é privada.
- Nunca grave resposta no lugar dele. Só o que está em `respostas` com o id de
  uma decisão que existe conta.
- Se não tiver a ferramenta do banco da página, diga isso numa linha e pare.
