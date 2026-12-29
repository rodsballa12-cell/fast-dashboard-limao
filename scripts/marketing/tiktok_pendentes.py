#!/usr/bin/env python3
"""O que a fila do Instagram tem e o TikTok ainda não recebeu (não publica nada).

  python scripts/marketing/tiktok_pendentes.py                      # posts e reels de hoje e amanhã que faltam
  python scripts/marketing/tiktok_pendentes.py --marcar ID TENTANDO|PROGRAMADO|PULADO "nota"

Marque TENTANDO antes de clicar em Agendar: se a rodada cair no meio, a próxima
confere a lista do TikTok em vez de programar de novo (reel em dobro, 28/12/2026).
"""
import datetime, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import publicador as p

ESTADO = p.MARK + 'TikTok/tiktok_estado.json'
FEITO = ('PROGRAMADO', 'PULADO')
FOLGA_MIN = 30  # o TikTok exige antecedência para programar


def ja_foi(i, feito):
    """Mesma peça já tratada, mesmo que a hora tenha mudado na fila (o id leva a hora). Combo repete toda semana: só vale até 3 dias."""
    if feito.get(i['id'], {}).get('status') in FEITO:
        return True
    for id_, r in feito.items():
        loja, quando, fmt = id_.split('|')[:3]
        perto = abs(datetime.datetime.strptime(quando, '%Y%m%d%H%M') - i['quando']) <= datetime.timedelta(days=3)
        if r['status'] in FEITO and (loja, fmt) == (i['loja'], i['fmt']) and perto and (
                r.get('nome') == i['nome'] or r.get('arquivo') == arquivo(i)):
            return True
    return False


def arquivo(i):
    return os.path.basename((i['arqs'] or [''])[0].replace('\\', '/'))


def separar(itens, feito, agora):
    """Devolve [(item, situacao)]. PERDIDO e SAIU_DA_FILA são só para relatar, nunca para programar."""
    dia0 = datetime.datetime.combine(agora.date(), datetime.time())
    inicio, limite = agora + datetime.timedelta(minutes=FOLGA_MIN), dia0 + datetime.timedelta(days=2)
    auto = [i for i in itens if i['status'] == 'AUTO' and i['fmt'] in ('Feed', 'Reel') and not i['so_facebook']]
    saida = []
    for i in auto:
        if ja_foi(i, feito) or not dia0 - datetime.timedelta(days=2) <= i['quando'] < limite:
            continue
        saida.append((i, 'PERDIDO' if i['quando'] < inicio else feito.get(i['id'], {}).get('status', 'NOVO')))
    ids = {i['id'] for i in auto}
    for id_, r in feito.items():
        if r['status'] == 'PROGRAMADO' and id_ not in ids and datetime.datetime.strptime(id_.split('|')[1], '%Y%m%d%H%M') > agora:
            saida.append((dict(id=id_, nome=r.get('nome')), 'SAIU_DA_FILA'))
    return saida


def demo():
    h = datetime.datetime(2026, 12, 29, 8)

    def it(nome, dia=29, hora=20, **k):
        q = datetime.datetime(2026, 12, dia, hora)
        return dict(dict(id='SPA|%s|Reel|%s' % (q.strftime('%Y%m%d%H%M'), nome), loja='SPA', nome=nome, arqs=[nome + '.mp4'],
                         status='AUTO', fmt='Reel', so_facebook=False, quando=q), **k)
    itens = [it('ok'), it('story', fmt='Story'), it('seg', status='SEGURADO'), it('feito'), it('caiu'), it('mudou', hora=19),
             it('passou', hora=7), it('longe', dia=31), it('semanal')]
    feito = {it('feito')['id']: dict(status='PROGRAMADO'), it('caiu')['id']: dict(status='TENTANDO'),
             it('mudou')['id']: dict(status='PROGRAMADO', nome='mudou'), it('semanal', dia=22)['id']: dict(status='PROGRAMADO', nome='semanal')}
    assert [(i['nome'], s) for i, s in separar(itens, feito, h)] == [
        ('ok', 'NOVO'), ('caiu', 'TENTANDO'), ('passou', 'PERDIDO'), ('semanal', 'NOVO'), ('mudou', 'SAIU_DA_FILA')]


def main():
    demo()
    if not os.path.exists(ESTADO):  # sem o registro, tudo pareceria novo e sairia em dobro
        sys.exit('ERRO: não achei %s. Não programe nada; avise o Rodrigo.' % ESTADO)
    feito = json.load(open(ESTADO, encoding='utf-8'))
    itens = p.carrega_fila(p.FILA)
    if '--marcar' in sys.argv:
        id_, status, nota = (sys.argv[sys.argv.index('--marcar') + 1:] + [''] * 3)[:3]
        i = next((x for x in itens if x['id'] == id_), None)
        if status not in ('TENTANDO',) + FEITO or not i:
            sys.exit('NAO marcado: id fora da fila ou status inválido')
        feito[id_] = dict(status=status, nota=nota, nome=i['nome'], arquivo=arquivo(i), em=datetime.datetime.now().isoformat(timespec='minutes'))
        p.grava_json(ESTADO, feito, ensure_ascii=False, indent=1)
        return print('marcado', id_, status)
    saida = []
    for i, s in separar(itens, feito, datetime.datetime.now()):
        d = dict(id=i['id'], nome=i['nome'], situacao=s)
        if s in ('NOVO', 'TENTANDO'):
            d.update(loja=i['loja'], quando=i['quando'].isoformat(timespec='minutes'), fmt=i['fmt'], legenda=i['legenda'],
                     arquivos=i['arqs'], faltam_arquivos=[a for a in i['arqs'] if not os.path.exists(a)])
        else:
            d['acao'] = 'SO RELATAR, nao programar'
        saida.append(d)
    print(json.dumps(saida, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
