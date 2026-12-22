#!/usr/bin/env python3
"""Baja los niveles de los ríos que publica la DMH (meteorologia.gov.py) y los guarda en niveles.json.

Lo corre GitHub Actions varias veces por día (.github/workflows/niveles.yml). La página lee
niveles.json al abrir. Si la DMH no responde o cambia el formato, el script termina con error y
no toca el archivo anterior.
Uso: python3 scripts/niveles_dmh.py [salida.json]
"""
import html, json, re, sys, time, urllib.request
from datetime import datetime, timezone

BASE = 'https://www.meteorologia.gov.py/nivel-rio/'
# Estaciones de las que además se guarda la serie de los últimos 15 días (las que muestra la página).
SERIE = ['2000086033', '2000086010', '2000086088', '2000086134', '2000086184', '2000086183',
         '2000086218', '2000086211', '2000086254', '2000086255', '2000086252', '2000086248',
         '2000086297', '2000086261', '2000086067']


def get(url, intentos=3, espera=40):
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'crecidas-paraguay (GitHub Actions)'})
            with urllib.request.urlopen(req, timeout=espera) as r:
                return r.read().decode('utf-8', 'replace')
        except Exception as e:  # noqa: BLE001
            if i == intentos - 1:
                raise
            print('reintento', url, e, file=sys.stderr)
            time.sleep(10 * (i + 1))


def txt(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()


def fecha(s):  # 20-12-2026 -> 2026-12-20
    d, m, y = s.strip().split('-')
    return f'{y}-{m}-{d}'


def metros(s):  # '8.26 m' / '-1.61m' -> 8.26
    m = re.search(r'-?\d+(?:\.\d+)?', s)
    return float(m.group()) if m else None


def tabla():
    s = get(BASE + 'indexconvencional.php')
    out = {}
    for fila in re.findall(r'<tr.*?</tr>', s, flags=re.S):
        cod = re.search(r'vermas_convencional\.php\?code=(\d+)', fila)
        celdas = [txt(c) for c in re.findall(r'<td[^>]*>(.*?)</td>', fila, flags=re.S)]
        if not cod or len(celdas) < 6:
            continue
        mn, mx = celdas[4].split('-->'), celdas[5].split('-->')
        dv = re.search(r'-?\d+', celdas[3])
        out[cod.group(1)] = {
            'n': celdas[0], 'f': fecha(celdas[1]), 'v': metros(celdas[2]),
            'dv': int(dv.group()) / 100 if dv else None,
            'min': metros(mn[0]), 'fmin': fecha(mn[1]) if len(mn) > 1 else None,
            'max': metros(mx[0]), 'fmax': fecha(mx[1]) if len(mx) > 1 else None,
        }
    return out


def serie(cod):
    s = get(BASE + 'vermas_convencional.php?code=' + cod, intentos=1, espera=20)
    t = txt(re.sub(r'<script.*?</script>|<style.*?</style>', '', s, flags=re.S))
    return [[fecha(f), float(v)] for f, v in re.findall(r'(\d\d-\d\d-\d{4}) (-?\d+(?:\.\d+)?)\s?m\b', t)][:15]


def main():
    dest = sys.argv[1] if len(sys.argv) > 1 else 'niveles.json'
    est = tabla()
    if len(est) < 15 or '2000086218' not in est or est['2000086218']['v'] is None:
        sys.exit(f'Formato inesperado de la DMH: {len(est)} estaciones')
    try:
        prev = json.load(open(dest, encoding='utf-8'))
    except Exception:  # noqa: BLE001
        prev = {}
    # las series son un extra: con poco tiempo total, y si no llegan se deja la anterior
    fin = time.time() + 240
    for cod in SERIE:
        if cod not in est:
            continue
        h = None
        if time.time() < fin:
            try:
                h = serie(cod)
            except Exception as e:  # noqa: BLE001
                print('sin serie', cod, e, file=sys.stderr)
        if not h:
            h = prev.get('estaciones', {}).get(cod, {}).get('h')
        if h:
            est[cod]['h'] = h
    if prev.get('estaciones') == est:
        print('Sin cambios en los niveles')
        return
    data = {'actualizado': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),
            'fuente': 'Dirección de Meteorología e Hidrología (DMH), ' + BASE + 'indexconvencional.php',
            'estaciones': est}
    with open(dest, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
        f.write('\n')
    print('Guardado', dest, len(est), 'estaciones; Asunción', est['2000086218']['v'], est['2000086218']['f'])


if __name__ == '__main__':
    main()
