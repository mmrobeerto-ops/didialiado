import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from partials import head, nav, footer, B

R = "../"
css = '''<style>
.c-head{padding-top:clamp(64px,9vw,136px);padding-bottom:clamp(40px,5vw,72px)}
.c-head .label a{color:var(--ink-2)}
.c-head h1{margin-top:20px}
.c-head .lead{margin-top:28px;max-width:40ch}
.c-meta{display:grid;grid-template-columns:repeat(4,1fr);gap:24px;margin-top:clamp(40px,5vw,72px);border-top:1px solid var(--line);padding-top:24px;font-size:16px}
.c-meta h4{font-size:14px;font-weight:400;color:var(--ink-2);margin-bottom:6px}
.c-meta a{background:linear-gradient(currentColor,currentColor) 0 100%/100% 1px no-repeat;padding-bottom:2px}
.hero-stage{aspect-ratio:16/8;background:#FF5F14}
.split{display:grid;grid-template-columns:1fr 1.25fr;gap:clamp(32px,6vw,96px)}
.split p{font-size:clamp(18px,1.5vw,21px);line-height:1.55;max-width:52ch}
.split p+p{margin-top:20px}
.split .dim{color:var(--ink-2)}
.feature{display:grid;grid-template-columns:1.2fr 1fr;gap:clamp(28px,5vw,80px);align-items:center;margin-bottom:clamp(72px,9vw,140px)}
.feature.rev .f-media{order:2}
.f-media{aspect-ratio:5/4;border-radius:4px}
.f-media.soft{background:var(--surface)}
.f-media.dark{background:#000}
.f-media.orange{background:#FFE7DA}
.f-media .browser{width:86%}
.f-media .phone.solo{width:min(31%,240px)}
.f-text .n{font-size:14px;color:var(--ink-2)}
.f-text h3{font-size:clamp(26px,2.6vw,40px);font-weight:500;letter-spacing:-.04em;line-height:1.08;margin:14px 0 16px}
.f-text p{color:var(--ink-2);font-size:clamp(16px,1.3vw,18px);max-width:46ch}
.f-text ul{list-style:none;margin-top:22px;border-top:1px solid var(--line)}
.f-text li{padding:12px 0;border-bottom:1px solid var(--line);font-size:16px}
.chat{width:min(78%,360px);background:#ECE5DD;border-radius:22px;padding:18px 14px;display:flex;flex-direction:column;gap:8px;box-shadow:0 30px 70px -30px rgba(0,0,0,.35);font-size:14.5px;line-height:1.4}
.chat .who{display:flex;align-items:center;gap:10px;padding:0 4px 10px;border-bottom:1px solid rgba(0,0,0,.08);margin-bottom:4px}
.chat .who i{width:32px;height:32px;border-radius:50%;background:#0A0A0A;display:grid;place-items:center;color:#fff;font-style:normal;font-size:13px;font-weight:600}
.chat .who b{font-weight:600;font-size:15px}.chat .who small{display:block;color:#667;font-size:12px}
.msg{max-width:84%;padding:8px 11px;border-radius:12px;background:#fff;align-self:flex-start;opacity:0;transform:translateY(6px);transition:opacity .5s var(--ease),transform .5s var(--ease)}
.msg.me{background:#D9FDD3;align-self:flex-end}
.in .msg{opacity:1;transform:none}
.in .msg:nth-child(3){transition-delay:.5s}.in .msg:nth-child(4){transition-delay:1.1s}.in .msg:nth-child(5){transition-delay:1.7s}.in .msg:nth-child(6){transition-delay:2.3s}
.illus{position:absolute;left:16px;bottom:14px;font-size:12px;color:var(--ink-2)}
.stack{display:grid;grid-template-columns:repeat(3,1fr);gap:clamp(16px,2vw,28px)}
.stack div{border-top:1px solid var(--ink);padding-top:22px}
.stack h3{font-size:20px;font-weight:500;letter-spacing:-.02em;margin-bottom:8px}
.stack p{color:var(--ink-2);font-size:16px}
.outcome{}
.outcome .grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:clamp(24px,3vw,48px);margin-top:clamp(36px,5vw,64px)}
.outcome .grid3 b{display:block;font-size:clamp(22px,2vw,28px);font-weight:500;letter-spacing:-.03em;line-height:1.15;margin-bottom:10px}
.outcome .grid3 p{color:var(--ink-2)}
.next{display:block;padding-top:clamp(72px,9vw,140px);padding-bottom:clamp(72px,9vw,140px);border-top:1px solid var(--line)}
.next .label{display:block;margin-bottom:16px}
.next b{font-size:clamp(44px,8vw,128px);font-weight:500;letter-spacing:-.055em;line-height:.95;display:inline-flex;gap:.2em;align-items:baseline}
.next b i{font-style:normal;font-size:.5em;transition:transform .5s var(--ease)}
.next:hover b i{transform:translateX(10px)}
@media (max-width:960px){
  .c-meta{grid-template-columns:1fr 1fr;row-gap:28px}
  .hero-stage{aspect-ratio:4/5}
  .hero-stage .browser{transform:translateY(-14%)}
  .hero-wrap{padding:0}
  .split,.feature,.stack,.outcome .grid3{grid-template-columns:1fr}
  .feature.rev .f-media{order:0}
  .f-media{aspect-ratio:4/5}
  .f-media .phone.solo{width:48%}
}
</style>
'''

body = '''
<main id="top">
<header class="wrap c-head">
  <span class="label rv"><a href="../index.html#trabajo">Trabajo</a> / Estudio de caso</span>
  <h1 class="rv">Aliado Zona Este</h1>
  <p class="lead rv">Un sistema completo para registrar, atender y motivar a conductores de DiDi en Tijuana, Tecate y Rosarito.</p>
  <div class="c-meta rv">
    <div><h4>Cliente</h4>Aliado Zona Este<br><span class="dim">Aliado Autorizado de DiDi</span></div>
    <div><h4>Servicios</h4>Sitio web · Agente de IA<br>Panel · Desarrollo</div>
    <div><h4>Ubicación</h4>Tijuana, Tecate y Rosarito</div>
    <div><h4>Sitio</h4><a href="https://didialiadotijuana.com" target="_blank" rel="noopener">didialiadotijuana.com ↗</a></div>
  </div>
  <div class="facts big rv"><div><b>6</b><span>herramientas del agente Zoe</span></div><div><b>24/7</b><span>atención por WhatsApp</span></div><div><b>25</b><span>pruebas automáticas</span></div><div><b>0</b><span>documentos pedidos por chat</span></div></div>
</header>

<div class="wrap hero-wrap rv">
  <div class="stage hero-stage">
    <div class="browser"><div class="bar"><i></i><i></i><i></i></div><img src="../img/aliado-desktop.webp" alt="Aliado Zona Este en computadora" width="1440" height="900"></div>
    <div class="phone"><img src="../img/aliado-movil.webp" alt="Aliado Zona Este en celular" width="780" height="1688"></div>
  </div>
</div>

<section class="sec">
  <div class="wrap split">
    <h2 class="rv">El reto</h2>
    <div class="rv">
      <p>Aliado Zona Este registra conductores nuevos para DiDi y los acompaña hasta su primer viaje. Todo pasaba por un solo WhatsApp: dudas repetidas a cualquier hora, prospectos que se perdían entre mensajes y un reporte semanal en Excel que había que revisar a mano para saber quién ya manejaba.</p>
      <p class="dim">Necesitaban una página que inspirara confianza en segundos, una forma de atender sin estar pegados al celular y una manera de premiar a los conductores con datos reales.</p>
    </div>
  </div>
</section>

<section class="sec" style="padding-top:0">
  <div class="wrap">
    <div class="sec-head rv"><h2>La solución</h2><span class="label">Cuatro piezas, un solo sistema</span></div>

    <div class="feature">
      <div class="f-media soft stage rv"><div class="phone solo"><img src="../img/aliado/registro-movil.webp" alt="Formulario de registro en celular" width="780" height="1688" loading="lazy"></div></div>
      <div class="f-text rv">
        <span class="n">01</span>
        <h3>Registro guiado en el celular</h3>
        <p>Un formulario corto que avanza por pasos (contacto, documentos, registro, primer viaje, premios) para que el conductor sepa siempre dónde va.</p>
        <ul><li>Nunca pide CURP ni documentos en la página</li><li>Los datos llegan directo a un asesor por WhatsApp</li></ul>
      </div>
    </div>

    <div class="feature rev">
      <div class="f-media orange stage rv">
        <div class="chat" aria-label="Ilustración de una conversación con Zoe">
          <div class="who"><i>Z</i><div><b>Zoe</b><small>Asistente de Aliado Zona Este</small></div></div>
          <div class="msg me">Hola, quiero manejar con DiDi</div>
          <div class="msg">¡Hola! Te ayudo a registrarte gratis. ¿Tienes auto 2008 o más nuevo?</div>
          <div class="msg me">Sí, un 2015</div>
          <div class="msg">Perfecto. Te mando la liga oficial y Jesús te acompaña hasta tu primer viaje.</div>
        </div>
        <span class="illus">Ilustración</span>
      </div>
      <div class="f-text rv">
        <span class="n">02</span>
        <h3>Zoe, agente de IA en WhatsApp</h3>
        <p>Una asistente que contesta dudas de registro, requisitos y promociones a cualquier hora, registra a los interesados y le dice a cada conductor cuántos viajes lleva.</p>
        <ul><li>Pasa la conversación al asesor cuando hace falta</li><li>Se pausa sola cuando el asesor contesta desde su celular</li><li>Nunca pide documentos ni promete ganancias</li></ul>
      </div>
    </div>

    <div class="feature">
      <div class="f-media dark stage rv"><div class="browser"><div class="bar"><i></i><i></i><i></i></div><img src="../img/aliado/premio-desktop.webp" alt="Sección Gran premio del mes" width="1440" height="900" loading="lazy"></div></div>
      <div class="f-text rv">
        <span class="n">03</span>
        <h3>Premios con datos reales</h3>
        <p>Un lector del reporte semanal de DiDi cruza quién ya maneja y cuántos viajes lleva. Con eso se arma el gran premio del mes, las dinámicas y el top de la semana.</p>
        <ul><li>El reporte se importa sin CURP ni datos sensibles</li><li>Cada conductor puede elegir no aparecer en el top</li></ul>
      </div>
    </div>

    <div class="feature rev" style="margin-bottom:0">
      <div class="f-media soft stage rv"><div class="browser"><div class="bar"><i></i><i></i><i></i></div><img src="../img/aliado/equipo-desktop.webp" alt="Muro Nuestro equipo" width="1440" height="900" loading="lazy"></div></div>
      <div class="f-text rv">
        <span class="n">04</span>
        <h3>Comunidad y cuenta personal</h3>
        <p>Un muro donde los conductores suben su foto y comentario, y una sección "Mi cuenta" con sus viajes, premios e insignias.</p>
        <ul><li>Fotos revisadas antes de publicarse</li><li>Contador de visitas propio, sin cookies</li></ul>
      </div>
    </div>
  </div>
</section>

<section class="sec" style="padding-top:0">
  <div class="wrap">
    <div class="sec-head rv"><h2>Cómo está hecho</h2><span class="label">Ligero y a la medida</span></div>
    <div class="stack rv">
      <div><h3>Página de un solo archivo</h3><p>Sin plantillas ni constructores. Abre rápido en celulares de gama media y con datos móviles.</p></div>
      <div><h3>Servidor del agente</h3><p>Python con FastAPI y la IA de Claude, conectado a la API de WhatsApp y a una base de datos propia.</p></div>
      <div><h3>Pruebas automáticas</h3><p>Cada cambio al agente se prueba sin gastar mensajes ni llamadas a la IA.</p></div>
    </div>
  </div>
</section>

<section class="sec outcome light">
  <div class="wrap">
    <h2 class="rv" style="max-width:18ch">Lo que cambió para el negocio</h2>
    <div class="grid3">
      <div class="rv"><b>Atención a cualquier hora</b><p>Las dudas de siempre se resuelven solas y el asesor entra solo cuando aporta.</p></div>
      <div class="rv"><b>Menos trabajo manual</b><p>El reporte semanal ya no se revisa a mano: el sistema cruza quién maneja y cuánto lleva.</p></div>
      <div class="rv"><b>Conductores motivados</b><p>Premios, top semanal y un muro propio convierten el registro en comunidad.</p></div>
    </div>
  </div>
</section>

<a class="wrap next" href="bigs-lawn-service.html">
  <span class="label">Siguiente proyecto</span>
  <b>Big's Lawn Service <i>→</i></b>
</a>

<section class="foot-cta" id="contacto" style="padding-top:0">
  <div class="wrap">
    <h2 class="rv">¿Tu negocio es el siguiente?</h2>
    <p class="lead rv" style="margin-top:24px">Cuéntanos qué necesitas y te respondemos el mismo día.</p>
    <div class="rv" style="display:flex;gap:12px;flex-wrap:wrap;margin-top:32px"><a class="pill" data-wa href="../index.html#contacto">Escríbenos por WhatsApp</a><a class="pill light" style="box-shadow:inset 0 0 0 1px var(--line)" href="../index.html#contacto">Llenar formulario</a></div>
    <div class="direct rv"><a data-correo href="#"></a><a data-tel href="#"></a></div>
  </div>
</section>
</main>
'''

html = head("Aliado Zona Este · Estudio de caso · Tetl Digital",
            "Cómo Tetl construyó el sistema de registro, agente de IA en WhatsApp y premios de Aliado Zona Este en Tijuana.",
            R, css) + nav(R, False) + body + footer(R, False) + "</body>\n</html>\n"
open(B + 'casos/aliado-zona-este.html', 'w').write(html)
print(len(html))
