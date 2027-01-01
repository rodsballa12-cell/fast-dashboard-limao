"""Posta nos comentários as respostas escritas pelo Mestre (RESPOSTAS_PARA_O_ROBO.md). Rodrigo, 01/01/2027: "Sim", testando uma antes.

python respostas_mestre.py                       ensaio: só mostra o que postaria
python respostas_mestre.py --item 3 --executar   posta só o item 3 (o teste)
python respostas_mestre.py --executar            posta os pendentes; só funciona com MESTRE_LIGADO.txt na pasta
Trava: o comentário tem de ser achado na Meta, com o mesmo texto e sem resposta nossa. Cada item é tentado uma vez só.
"""
import argparse, datetime, json, os, re, sys, time
import requests
import responder_comentarios as r

ARQ = r.PASTA + 'RESPOSTAS_PARA_O_ROBO.md'
LIGADO = r.PASTA + 'MESTRE_LIGADO.txt'
ITEM = re.compile(r'^### (\d+)\. (.+)$', re.M)


def le(md):
    """Itens ainda sem STATUS na seção 'Aguardando postagem'."""
    if '\n## Aguardando postagem' not in md:
        return []
    sec = re.split(r'\n## ', md.split('\n## Aguardando postagem', 1)[1])[0]
    partes, itens = ITEM.split(sec), []
    for n, titulo, corpo in zip(partes[1::3], partes[2::3], partes[3::3]):
        if re.search(r'^STATUS:', corpo, re.M):
            continue
        citado = re.search(r'^Coment[^"\n]*"([^"]+)"', corpo, re.M)
        post = re.search(r'^Post: (\S+)', corpo, re.M)
        texto = re.search(r'^TEXTO: ([^\n]+)(?:\n(?:VALE ATÉ:[^\n]*)?)*\Z', corpo, re.M)  # texto de duas linhas não casa: nunca sai cortado
        ate = re.search(r'^VALE ATÉ: (\d\d)/(\d\d)/(\d{4})', corpo, re.M)
        itens.append(dict(n=int(n), loja='SPA' if 'Spa' in titulo else 'ESCOVA' if 'Escova' in titulo else None,
                          rede='Facebook' if 'Facebook' in titulo else 'Instagram' if 'Instagram' in titulo else None,
                          citado=citado and citado[1], post=post and post[1], texto=texto and texto[1].strip(),
                          ate=ate and '-'.join(ate.groups()[::-1])))
    return itens


def acha(item, comentarios):
    """O comentário do item, ou (None, motivo)."""
    if not all(item[k] for k in ('loja', 'rede', 'citado', 'post', 'texto')):
        return None, 'item incompleto no arquivo'
    igual = lambda s: ' '.join(r.sem_acento(s).lower().split())
    cid = re.search(r'comment_id=(\d+)', item['post'])
    curto = re.search(r'/(?:p|reel|tv)/([^/?]+)', item['post'])
    if not cid and not curto:
        return None, 'endereço do comentário não reconhecido'
    no_post = lambda c: c['id'].split('_')[-1] == cid[1] if cid else '/%s/' % curto[1] in c['link'] + '/'
    bons = [c for c in comentarios if c['rede'] == item['rede'] and igual(c['texto']) == igual(item['citado']) and no_post(c)]
    if len(bons) != 1:
        return None, 'achei %d comentários com esse texto nesse post' % len(bons)
    if bons[0]['respondido']:
        return None, 'já tem resposta nossa'
    if r.regra_fixa(bons[0]['texto']) in ('reclamacao', 'ameaca'):
        return None, 'reclamação ou ameaça: só com o OK do Rodrigo'
    return bons[0], ''


def marca(n, status):
    """Relê o arquivo e grava o STATUS logo abaixo do TEXTO do item n (o Mestre também escreve nele)."""
    md = open(ARQ, encoding='utf-8').read()
    novo, k = re.subn(r'(^### %d\. (?:(?!^### ).)+?^TEXTO: [^\n]+)' % n, lambda m: m[1] + '\nSTATUS: ' + status, md, count=1, flags=re.M | re.S)
    if k:
        open(ARQ, 'w', encoding='utf-8', newline='\n').write(novo)
    else:
        r.log('AVISO mestre: não marquei o item %d no arquivo' % n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--executar', action='store_true')
    ap.add_argument('--item', type=int)
    a = ap.parse_args()
    if a.executar and not a.item and not os.path.exists(LIGADO):
        return
    if os.path.exists(r.PAUSA):
        return r.log('Mestre: pausado (PAUSAR_COMENTARIOS.txt).')
    agora = datetime.datetime.now(r.BRT)
    fechado = agora.strftime('%Y-%m-%d') in r.DIAS_FORA or not r.ABRE <= agora.time() <= r.FECHA
    if a.executar and fechado:
        return print('Loja fechada ou fora das 8h30 às 21h30: nada postado.')
    itens = [i for i in le(open(ARQ, encoding='utf-8').read()) if a.item in (None, i['n'])]
    if not itens:
        return print('Nenhum item pendente.')
    r.p.carrega_env()
    sistema = os.environ.get('META_PUBLISH_TOKEN') or sys.exit('NÃO VEJO a chave META_PUBLISH_TOKEN')
    token, lidos, erro = {}, {}, False
    try:
        for loja in {i['loja'] for i in itens if i['loja']}:
            token[loja] = r.api(r.p.CONTAS[loja]['page'], sistema, fields='access_token')['access_token']
            lidos[loja] = r.coleta(loja, token[loja])
    except (RuntimeError, requests.RequestException) as e:  # o erro de rede traz a URL com a chave: só o tipo vai ao log
        r.log('FALHA mestre, leitura: %s' % (e if isinstance(e, RuntimeError) else type(e).__name__))
        sys.exit(1)
    for i in itens:
        c, motivo = acha(i, lidos.get(i['loja'], []))
        est = json.load(open(r.ESTADO, encoding='utf-8'))
        if c and est['vistos'].get(c['id'], {}).get('tentou'):
            c, motivo = None, 'já tentei uma vez; conferir na tela'
        if c and i['ate'] and agora.strftime('%Y-%m-%d') > i['ate']:
            c, motivo = None, 'texto vencido'
        if not c:
            r.log('Mestre item %d NÃO postado: %s' % (i['n'], motivo))
            if a.executar:
                marca(i['n'], 'NÃO POSTADO em %s: %s' % (agora.strftime('%d/%m %H:%M'), motivo))
            continue
        if not a.executar:
            print('ENSAIO item %d %s %s "%s" -> %s' % (i['n'], i['loja'], i['rede'], c['texto'][:60], i['texto']))
            continue
        est['vistos'].setdefault(c['id'], {}).update(tentou=agora.strftime('%Y-%m-%d'))
        r.p.grava_json(r.ESTADO, est, ensure_ascii=False)
        try:
            novo = r.api(c['id'] + ('/comments' if i['rede'] == 'Facebook' else '/replies'), token[i['loja']], 'post', message=i['texto'])['id']
        except (RuntimeError, requests.RequestException, KeyError) as e:
            erro = True
            r.log('FALHA mestre item %d: %s' % (i['n'], str(e)[:160] if isinstance(e, RuntimeError) else type(e).__name__))
            marca(i['n'], 'NÃO CONFIRMADO em %s; conferir na tela antes de postar de novo' % agora.strftime('%d/%m %H:%M'))
            continue
        est['vistos'][c['id']].update(enviado_em=agora.isoformat(timespec='minutes'), resposta_id=novo, loja=i['loja'])
        r.p.grava_json(r.ESTADO, est, ensure_ascii=False)
        marca(i['n'], 'POSTADO em %s' % agora.strftime('%d/%m/%Y %H:%M'))
        with open(r.REGISTRO, 'a', encoding='utf-8') as f:
            f.write('| %s | %s | %s | "%s", comentário "%s" (texto do Mestre) | %s |\n' % (agora.strftime('%d/%m/%Y %H:%M'), r.LOJA[i['loja']]['nome'].split()[-1],
                    i['rede'], c['post'].replace('|', '/'), c['texto'][:80].replace('\n', ' ').replace('|', '/'), i['texto']))
        r.log('Mestre item %d POSTADO (%s %s)' % (i['n'], i['loja'], i['rede']))
        time.sleep(20)
    sys.exit(1 if erro else 0)


if __name__ == '__main__':
    main()
