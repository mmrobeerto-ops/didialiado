import os
import re
B = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '')
import json
_b = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'brand2.json')))
WORD = _b['WORD']
def mark_paths(bk='currentColor', cu=None):
    return f'<path fill="{bk}" fill-rule="evenodd" d="{_b['MARK']}"/>'
MARK = mark_paths()

def head(title, desc, root, extra=""):
    return f'''<!DOCTYPE html>
<html lang="es-MX">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<meta name="description" content="{desc}">
<meta name="theme-color" content="#0E0F11">
<link rel="icon" href="{root}marca/tetl-app.svg" type="image/svg+xml">
<link rel="icon" href="{root}marca/favicon.ico" sizes="32x32">
<link rel="apple-touch-icon" href="{root}marca/apple-touch-icon.png">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:type" content="website">
<meta property="og:image" content="{root}marca/og.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:locale" content="es_MX">
<meta name="twitter:card" content="summary_large_image">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{root}tetl.css">
@@HREFLANG@@
{extra}</head>
<body>
'''

def nav(root, home):
    h = "" if home else root + "index.html"
    logo = f'<svg viewBox="0 0 {_b["LW"]:g} {_b["MH"]:g}" aria-hidden="true"><g class="m">{MARK}</g><path fill="currentColor" fill-rule="evenodd" transform="translate({_b["MW"]+_b["GAP"]:g} {_b["WY"]})" d="{WORD}"/></svg>'
    links = [("Trabajo", "#trabajo"), ("Servicios", "#servicios"), ("Proceso", "#proceso"), ("Nosotros", "#nosotros")]
    li = "".join(f'<li><a href="{h}{u}">{t}</a></li>' for t, u in links)
    ml = "".join(f'<a href="{h}{u}">{t}</a>' for t, u in links + [("Contacto", "#contacto")])
    return f'''<header class="nav" id="nav">
  <div class="wrap">
    <a href="{h or '#top'}" class="logo" aria-label="Tetl, inicio">{logo}</a>
    <div class="nav-r">
      <ul>{li}</ul>
      <a class="lang-sw" href="@@ALT@@" hreflang="@@ALTLANG@@" lang="@@ALTLANG@@" aria-label="@@ALTNAME@@">@@ALTLABEL@@</a>
      <a href="{h}#contacto" class="pill"><span class="lg">Cotizar proyecto</span><span class="sm">Cotizar</span></a>
      <button class="burger" id="burger" aria-label="Menú" aria-expanded="false" aria-controls="menu"><span></span><span></span></button>
    </div>
  </div>
</header>
<div class="menu" id="menu">
  <nav aria-label="Menú">{ml}</nav>
  <div class="menu-foot"><a data-correo href="#"></a><a data-tel href="#"></a><span>Tijuana, B.C., México</span></div>
</div>
'''

def footer(root, home):
    h = "" if home else root + "index.html"
    return f'''<footer>
  <div class="wrap">
    <div class="foot-grid">
      <div><h4>Estudio</h4><a href="{h}#trabajo">Trabajo</a><a href="{h}#servicios">Servicios</a><a href="{h}#proceso">Proceso</a><a href="{h}#nosotros">Nosotros</a></div>
      <div><h4>Contacto</h4><a data-correo href="#"></a><a data-tel href="#"></a><a href="{h}#contacto">Escríbenos</a></div>
      <div><h4>Ubicación</h4><address>Tijuana, Baja California<br>México</address></div>
      <div data-redes><h4>Redes</h4><a data-red="instagram" href="#">Instagram</a><a data-red="facebook" href="#">Facebook</a><a data-red="linkedin" href="#">LinkedIn</a><a data-red="github" href="#">GitHub</a></div>
    </div>
    <svg class="big" viewBox="0 0 {_b["WW"]:g} {_b["WH"]:g}" aria-hidden="true"><path fill="currentColor" fill-rule="evenodd" d="{WORD}"/></svg>
    <div class="legal"><span>© <span data-yr></span> Tetl Digital · Estudio de productos digitales e IA</span><span class="tagline">Hecho para competir en el mundo · Est. México</span></div>
  </div>
</footer>
<script src="{root}tetl.js"></script>
'''
