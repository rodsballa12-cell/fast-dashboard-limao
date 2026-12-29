"""Autoteste do convite de collab no feed (nada vai à Meta): python -X utf8 scripts/marketing/test_collab_feed.py"""
import publicador as p


def roda(colab, recusa=False):
    ch = []

    def falso(url, dados=None, *a, **k):
        ch.append((url, dados))
        if recusa and 'collaborators' in (dados or {}):
            raise RuntimeError('recusado')
        return {'id': str(len(ch))}
    p.http, p.token_pagina, p.url_publica, p.time.sleep = falso, (lambda l: 't'), (lambda a: 'https://x/' + a), (lambda s: None)
    p.pub_instagram(dict(loja='ESCOVA', fmt='Feed', nome='n', legenda='l', arqs=['a.jpg', 'b.jpg'], colab=colab))
    return ch


pais = lambda ch: [d for u, d in ch if d.get('media_type') == 'CAROUSEL']
c = pais(roda(['fastspa.limao'])); assert len(c) == 1 and c[0]['collaborators'] == '["fastspa.limao"]'
c = pais(roda(None)); assert len(c) == 1 and 'collaborators' not in c[0]
ch = roda(['fastspa.limao'], recusa=True); assert len(pais(ch)) == 2 and 'collaborators' not in pais(ch)[1]
assert sum(u.endswith('/media_publish') for u, d in ch) == 1  # recusado não publica em dobro
print('ok')
