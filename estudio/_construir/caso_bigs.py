import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from partials import head, nav, footer, B
import caso_aliado as build_case  # reutiliza los estilos del estudio de caso (y reconstruye el de Aliado)

R = "../"
css = build_case.css.replace('</style>', '''
.hero-stage.green{background:#133A25}
.hero-stage .duo{display:flex;gap:clamp(16px,4vw,64px);align-items:center;justify-content:center;width:100%;height:100%}
.hero-stage .duo .phone.solo{width:min(24%,280px)}
.hero-stage .duo .phone.solo:nth-child(2){transform:translateY(10%)}
.f-media.cream{background:#FCFCF6}
.f-media.cream img.logo{width:min(70%,380px);border-radius:0;-webkit-mask-image:radial-gradient(closest-side,#000 70%,transparent 100%);mask-image:radial-gradient(closest-side,#000 70%,transparent 100%)}
.f-media.green{background:#133A25}
.badges{display:flex;gap:8px;flex-wrap:wrap;margin-top:20px}
.badges span{font-size:14px;padding:6px 12px;border-radius:999px;box-shadow:inset 0 0 0 1px var(--line);color:var(--ink)}
.lang{position:absolute;top:18px;right:18px;font-size:13px;font-weight:600;padding:6px 12px;border-radius:8px;background:#fff;color:#133A25;box-shadow:0 0 0 1px rgba(0,0,0,.08)}
@media (max-width:960px){.hero-stage .duo .phone.solo{width:40%}.hero-stage .duo .phone.solo:nth-child(3){display:none}}
</style>''')

body = '''
<main id="top">
<header class="wrap c-head">
  <span class="label rv"><a href="../index.html#trabajo">Trabajo</a> / Estudio de caso</span>
  <h1 class="rv">Big's Lawn Service</h1>
  <p class="lead rv">Un sitio bilingüe que da precio al instante y convierte visitas en reservas para un negocio de jardinería en Oregon.</p>
  <div class="c-meta rv">
    <div><h4>Cliente</h4>Big's Lawn Service LLC<br><span class="dim">Jardinería y paisajismo</span></div>
    <div><h4>Servicios</h4>Sitio web · Estimador de precios<br>Bilingüe · Diseño móvil</div>
    <div><h4>Ubicación</h4>Salem y Keizer, Oregon</div>
    <div><h4>Sitio</h4><a id="bigs-url" href="#" hidden>Visitar ↗</a><span class="dim" id="bigs-nourl">En línea</span></div>
  </div>
  <div class="facts big rv"><div><b>4</b><span>preguntas para un precio</span></div><div><b>2</b><span>idiomas, un solo sitio</span></div><div><b>4</b><span>formas de contacto en un toque</span></div></div>
</header>

<div class="wrap hero-wrap rv">
  <div class="stage hero-stage green">
    <div class="duo">
      <div class="phone solo"><img src="../img/bigs/movil.webp" alt="Portada del sitio de Big's Lawn Service" width="780" height="1688"></div>
      <div class="phone solo scroller"><div class="screen"><img src="../img/bigs/movil-largo.webp" alt="Recorrido por el sitio de Big's Lawn Service" width="600" height="2384"></div></div>
      <div class="phone solo"><img src="../img/bigs/estimador.webp" alt="Estimador de precio" width="780" height="1688"></div>
    </div>
  </div>
</div>

<section class="sec">
  <div class="wrap split">
    <h2 class="rv">El reto</h2>
    <div class="rv">
      <p>Big's Lawn Service cuida el césped, limpia patios y hace paisajismo para casas en Salem y Keizer, Oregon. Sus clientes hablan español e inglés, y casi todos quieren lo mismo antes de llamar: saber cuánto les va a costar.</p>
      <p class="dim">Necesitaban un sitio que diera confianza a primera vista, resolviera el precio sin una llamada y dejara reservar o escribir en un solo toque, en el idioma de cada cliente.</p>
    </div>
  </div>
</section>

<section class="sec" style="padding-top:0">
  <div class="wrap">
    <div class="sec-head rv"><h2>La solución</h2><span class="label">Pensado para el celular</span></div>

    <div class="feature">
      <div class="f-media green stage rv"><div class="phone solo"><img src="../img/bigs/movil.webp" alt="Primera pantalla del sitio" width="780" height="1688" loading="lazy"></div></div>
      <div class="f-text rv">
        <span class="n">01</span>
        <h3>Una primera pantalla que vende</h3>
        <p>En un vistazo dice qué hacen, dónde trabajan y por qué confiar: "Jardines bonitos, paisajes sanos", con el área de servicio arriba.</p>
        <div class="badges"><span>Asegurados</span><span>Cotizaciones gratis</span><span>Precios claros</span></div>
      </div>
    </div>

    <div class="feature rev">
      <div class="f-media soft stage rv"><div class="phone solo"><img src="../img/bigs/estimador.webp" alt="Estimador de precio" width="780" height="1688" loading="lazy"></div></div>
      <div class="f-text rv">
        <span class="n">02</span>
        <h3>Precio estimado al instante</h3>
        <p>El cliente elige el servicio, el tamaño del terreno, cómo está su jardín y cada cuánto lo quiere, y ve un rango de precio por visita. De ahí reserva directo.</p>
        <ul><li>Cuatro preguntas, sin formularios largos</li><li>El precio exacto se confirma antes de empezar</li></ul>
      </div>
    </div>

    <div class="feature">
      <div class="f-media cream stage rv"><img class="logo" src="../img/bigs/logo-color.webp" alt="Logo de Big's Lawn Service" width="1253" height="1252" loading="lazy"><span class="lang">ES · EN</span></div>
      <div class="f-text rv">
        <span class="n">03</span>
        <h3>Un sitio, dos idiomas</h3>
        <p>Un botón cambia todo el sitio entre español e inglés, para atender igual a cada cliente del área.</p>
      </div>
    </div>

    <div class="feature rev" style="margin-bottom:0">
      <div class="f-media green stage rv"><div class="phone solo scroller"><div class="screen"><img src="../img/bigs/movil-largo.webp" alt="Recorrido por el sitio" width="600" height="2384" loading="lazy"></div></div></div>
      <div class="f-text rv">
        <span class="n">04</span>
        <h3>Contacto en un toque</h3>
        <p>Reservar en línea, enviar un mensaje, escribir por WhatsApp o llamar. Una barra fija abajo deja las cuatro opciones siempre a la mano mientras se navega.</p>
        <ul><li>Reserva en línea</li><li>WhatsApp y llamada directa</li><li>Barra de acciones fija en el celular</li></ul>
      </div>
    </div>
  </div>
</section>

<section class="sec outcome light">
  <div class="wrap">
    <h2 class="rv" style="max-width:18ch">Lo que logra el sitio</h2>
    <div class="grid3">
      <div class="rv"><b>Precio antes de llamar</b><p>El cliente llega a la conversación sabiendo cuánto cuesta, y el negocio deja de contestar la misma pregunta todo el día.</p></div>
      <div class="rv"><b>Dos idiomas, un solo sitio</b><p>Atiende a la comunidad hispana y angloparlante sin mantener dos páginas.</p></div>
      <div class="rv"><b>Menos pasos para reservar</b><p>Del precio a la reserva, o a WhatsApp, sin buscar un número ni llenar formularios largos.</p></div>
    </div>
  </div>
</section>

<a class="wrap next" href="aliado-zona-este.html">
  <span class="label">Siguiente proyecto</span>
  <b>Aliado Zona Este <i>→</i></b>
</a>

<section class="foot-cta" id="contacto" style="padding-top:0">
  <div class="wrap">
    <h2 class="rv">¿Tu negocio es el siguiente?</h2>
    <p class="lead rv" style="margin-top:24px">Cuéntanos qué necesitas y te respondemos el mismo día.</p>
    <div class="rv" style="display:flex;gap:12px;flex-wrap:wrap;margin-top:32px"><a class="pill" data-wa href="../index.html#contacto">Escríbenos por WhatsApp</a><a class="pill light" href="../index.html#contacto">Llenar formulario</a></div>
    <div class="direct rv"><a data-correo href="#"></a><a data-tel href="#"></a></div>
  </div>
</section>
</main>
'''

js = '''<script>
(() => { const u = window.TETL.CONFIG.lawn.url; if (!u) return;
  const a = document.getElementById("bigs-url"); window.TETL.ext(a, u); a.textContent = u.replace(/^https?:\\/\\//, "").replace(/\\/$/, "") + " ↗"; a.hidden = false;
  document.getElementById("bigs-nourl").remove(); })();
</script>
'''

html = head("Big's Lawn Service · Estudio de caso · Tetl Digital",
            "Cómo Tetl hizo el sitio bilingüe con estimador de precio y reserva en línea de Big's Lawn Service en Salem, Oregon.",
            R, css) + nav(R, False) + body + footer(R, False) + js + "</body>\n</html>\n"
open(B + 'casos/bigs-lawn-service.html', 'w').write(html)
print(len(html))
