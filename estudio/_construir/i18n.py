import os
"""Genera estudio/en/* a partir de las páginas en español y llena el selector ES/EN."""
import os, re, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from en_tr import EN

B = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '')
S = os.path.dirname(os.path.abspath(__file__))
PAGES = ['index.html', 'casos/aliado-zona-este.html', 'casos/bigs-lawn-service.html']
DEMO_EN = json.load(open(S + '/demo_en.json'))
missing = set()

def norm(t): return ' '.join(t.split())

def tr(t):
    n = norm(t)
    if not re.search('[A-Za-zÁÉÍÓÚáéíóúñÑ]', n): return t
    if n in EN:
        lead = t[:len(t) - len(t.lstrip())]; trail = t[len(t.rstrip()):]
        return lead + EN[n] + trail
    missing.add(n); return t

def rel_prefix(path):  # "../" por cada carpeta de profundidad
    return '../' * path.count('/')

def alt_links(path):
    up = rel_prefix(path)
    es_from_es = os.path.basename(path)
    return {
        'es': dict(ALT=up + 'en/' + path, ALTLANG='en', ALTLABEL='EN', ALTNAME='English'),
        'en': dict(ALT='../' + up + path, ALTLANG='es', ALTLABEL='ES', ALTNAME='Español'),
        'hreflang_es': f'<link rel="alternate" hreflang="es" href="{os.path.basename(path)}">\n<link rel="alternate" hreflang="en" href="{up}en/{path}">',
        'hreflang_en': f'<link rel="alternate" hreflang="en" href="{os.path.basename(path)}">\n<link rel="alternate" hreflang="es" href="../{up}{path}">',
    }

def fill(html, d, hl):
    for k, v in d.items(): html = html.replace('@@' + k + '@@', v)
    return html.replace('@@HREFLANG@@', hl)

def to_en(html):
    # 1) proteger scripts y estilos
    keep = []
    def stash(m): keep.append(m.group(0)); return f'\x00{len(keep)-1}\x00'
    html = re.sub(r'<script\b[^>]*>.*?</script>|<style\b[^>]*>.*?</style>', stash, html, flags=re.S)
    # 2) texto entre etiquetas
    html = re.sub(r'>([^<>\x00]+)<', lambda m: '>' + tr(m.group(1)) + '<', html)
    # 3) atributos traducibles
    html = re.sub(r'\b(alt|aria-label|placeholder|title)="([^"]*)"', lambda m: f'{m.group(1)}="{tr(m.group(2))}"', html)
    html = re.sub(r'(<meta (?:name="description"|property="og:(?:title|description)") content=")([^"]*)"', lambda m: m.group(1) + tr(m.group(2)) + '"', html)
    # 4) restaurar scripts; la demo del agente va en inglés
    def unstash(m):
        blk = keep[int(m.group(1))]
        if 'id="demo-data"' in blk:
            blk = re.sub(r'(<script type="application/json" id="demo-data">).*?(</script>)', lambda x: x.group(1) + json.dumps(DEMO_EN, ensure_ascii=False) + x.group(2), blk, flags=re.S)
        return blk
    html = re.sub(r'\x00(\d+)\x00', unstash, html)
    html = html.replace('<html lang="es-MX">', '<html lang="en">').replace('content="es_MX"', 'content="en_US"')
    return html

def shift_paths(html):
    """Las páginas en inglés viven un nivel más abajo: los recursos suben un nivel; los enlaces .html se quedan dentro de /en/."""
    def fix(m):
        attr, q, url = m.group(1), m.group(2), m.group(3)
        if re.match(r'^(https?:|#|mailto:|tel:|data:|/|@@)', url) or not url: return m.group(0)
        if attr == 'href' and re.search(r'\.html(#.*)?$', url): return m.group(0)
        return f'{attr}={q}../{url}{q}'
    html = re.sub(r'\b(src|href|poster|srcset)=(["\'])([^"\']*)\2', fix, html)
    html = re.sub(r'(<meta property="og:image" content=")(?!https?:)([^"]*)"', r'\1../\2"', html)
    return html

for path in PAGES:
    es = open(B + path).read()
    if '@@ALT@@' not in es:
        print('aviso: sin marcadores en', path); continue
    L = alt_links(path)
    en = shift_paths(to_en(es))
    en = fill(en, L['en'], L['hreflang_en'])
    es = fill(es, L['es'], L['hreflang_es'])
    open(B + path, 'w').write(es)
    os.makedirs(os.path.dirname(B + 'en/' + path), exist_ok=True)
    open(B + 'en/' + path, 'w').write(en)
    print('ok', path, '->', 'en/' + path)

ignore = {'TZANIX', 'aether-core', 'WhatsApp', 'Instagram', 'Facebook', 'LinkedIn', 'GitHub', 'Showreel', 'UI/UX', 'Tetl', 'T', 'Z', 'Zoe', 'ES · EN',
          'Aliado Zona Este', "Big's Lawn Service", "Big's Lawn Service LLC", '· didialiadotijuana.com', 'didialiadotijuana.com ↗',
          'Cocina Norte', 'Verde Jardines', 'Tijuana, Baja California', '@@ALTLABEL@@', '@@ALTNAME@@'}
left = sorted(m for m in missing if m not in ignore)
print('sin traducir:', len(left)); [print('  -', m) for m in left]
