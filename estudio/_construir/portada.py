import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from partials import head, nav, footer, MARK, WORD, B

css = '''<style>
/* Portada */
.hero{padding:clamp(72px,11vw,168px) 0 clamp(48px,6vw,88px)}
.hero h1{max-width:13ch}
.hero-row{display:flex;justify-content:space-between;align-items:end;gap:32px;flex-wrap:wrap;margin-top:clamp(32px,4vw,56px)}
.hero-row p{font-size:clamp(17px,1.4vw,20px);color:var(--ink-2);max-width:42ch}

/* Reel a todo lo ancho */
.reel{position:relative;background:#FF5F14;aspect-ratio:16/8;overflow:hidden;display:grid;place-items:center}
.reel .browser{width:min(74%,1100px);height:84%;align-self:end;border-radius:14px 14px 0 0;display:flex;flex-direction:column}
.reel .browser .bar{flex:none}
.reel .view{position:relative;flex:1;overflow:hidden}
.reel .view img{width:100%;animation:reel 48s ease-in-out infinite alternate}
@keyframes reel{0%,5%{transform:translateY(0)}95%,100%{transform:translateY(calc(-100% + var(--vh,600px)))}}
.play{position:absolute;left:50%;top:50%;width:96px;height:96px;margin:-48px 0 0 -48px;border-radius:50%;border:0;background:rgba(20,20,20,.88);cursor:pointer;display:grid;place-items:center;transition:transform .5s var(--ease),background .4s var(--ease);z-index:3}
.play:hover{transform:scale(1.08);background:var(--ink)}
.play::before{content:"";width:0;height:0;border-left:22px solid #F4F1EA;border-top:13px solid transparent;border-bottom:13px solid transparent;margin-left:6px}
.play span{position:absolute;top:calc(100% + 12px);left:50%;transform:translateX(-50%);color:#F4F1EA;background:rgba(20,20,20,.88);padding:6px 14px;border-radius:999px;font-size:13px;letter-spacing:.08em;text-transform:uppercase;white-space:nowrap}
.modal{position:fixed;inset:0;z-index:100;background:#0B0B0A;display:grid;place-items:center;padding:72px 0}
.modal[hidden]{display:none}
.modal video{width:min(100%,calc((100vh - 144px) * 16 / 9));aspect-ratio:16/9;background:#000;display:block}
.close{position:absolute;top:18px;right:18px;width:48px;height:48px;border:0;background:none;cursor:pointer}
.close::before,.close::after{content:"";position:absolute;left:12px;right:12px;top:23px;height:2px;background:#fff;transform:rotate(45deg)}
.close::after{transform:rotate(-45deg)}
.reel-cap{display:flex;justify-content:space-between;gap:16px;padding-top:16px;font-size:15px;color:var(--ink-2)}
.reel-cap b{color:var(--ink);font-weight:500}
.live{display:inline-flex;align-items:center;gap:8px}
.live::before{content:"";width:7px;height:7px;border-radius:50%;background:#1DB954;box-shadow:0 0 0 3px rgba(29,185,84,.18)}

/* Intro gris */
.intro{}
.intro .wrap{display:grid;grid-template-columns:1.1fr 1fr;gap:clamp(32px,6vw,96px);align-items:start}
.intro h2{max-width:16ch}
.intro p{font-size:clamp(18px,1.5vw,21px);color:var(--ink);max-width:44ch;margin-bottom:36px}

/* Servicios + clientes */
.svc{display:grid;grid-template-columns:1.1fr 1fr;gap:clamp(32px,6vw,96px)}
.clients{display:grid;grid-template-columns:repeat(3,1fr);align-content:start;border-top:1px solid var(--line)}
.client{aspect-ratio:3/2;display:grid;place-items:center;text-align:center;padding:16px;border-bottom:1px solid var(--line);color:var(--ink-3);font-weight:600;letter-spacing:-.02em;font-size:clamp(16px,1.4vw,20px);line-height:1.1;transition:color .4s var(--ease)}
.client+.client{border-left:1px solid var(--line)}
.client:hover{color:var(--ink)}
.client small{display:block;font-weight:400;font-size:13px;letter-spacing:0;margin-top:6px}
.pillar{display:flex;justify-content:space-between;gap:16px;font-size:13px;letter-spacing:.12em;text-transform:uppercase;color:var(--accent);padding:32px 0 6px;border-bottom:1px solid var(--line)}
.pillar:first-child{padding-top:0}
.pillar span{color:var(--ink-3);letter-spacing:.08em}
.client.logo-c img{width:62%;max-height:58%;object-fit:contain;opacity:.55;transition:opacity .4s var(--ease)}
.client.logo-c:hover img{opacity:1}
.client.you{color:var(--ink-2);font-weight:500}
.client.you:hover{color:var(--copper-2)}
.clients-cap{grid-column:1/-1;padding-top:20px}

/* Casos a todo lo ancho */
.case{margin-bottom:clamp(72px,9vw,140px)}
.case .stage{aspect-ratio:16/8}
.case .stage img{transition:transform 1.4s var(--ease)}
.case:hover .stage .browser img{transform:scale(1.02)}
.case-info{display:grid;grid-template-columns:1.1fr 1fr;gap:24px;padding-top:24px;align-items:start}
.case-info h3{font-size:clamp(28px,3vw,44px);font-weight:500;letter-spacing:-.04em;line-height:1.05}
.case-info p{font-size:clamp(17px,1.4vw,20px);margin-bottom:6px}
.case-info .tags{color:var(--ink-2);font-size:16px;margin-bottom:18px}
.bg-orange{background:#FF5F14}
.bg-green{background:#133A25}
.duo{display:flex;gap:clamp(16px,3vw,48px);align-items:center;justify-content:center;width:100%;height:100%;padding:6% 0}
.duo .phone.solo{width:min(26%,280px)}
.duo .phone.solo:last-child{transform:translateY(8%)}
.pending{color:#fff;text-align:center}
.pending b{display:block;font-size:clamp(32px,5vw,72px);font-weight:600;letter-spacing:-.05em;line-height:1}
.pending small{display:block;margin-top:14px;font-size:14px;opacity:.7}

/* Banda TZANIX */
.band{background:var(--surface);color:var(--ink)}
.band .wrap{display:grid;grid-template-columns:1.1fr 1fr;gap:clamp(32px,6vw,96px)}
.band .label{color:var(--copper)}
.arch-wrap{grid-column:1/-1;margin-top:clamp(40px,5vw,72px);border-top:1px solid #33363D;padding-top:28px}
.arch{display:block;width:100%;height:auto;margin-top:24px}
.arch .n{fill:#121417;stroke:#33363D;stroke-width:1.5}
.arch .n.acc{stroke:var(--accent)}
.arch .t{fill:var(--ink);font:600 19px var(--sans);text-anchor:middle;letter-spacing:-.02em}
.arch .s{fill:var(--ink-2);font:400 13px var(--sans);text-anchor:middle}
.arch .tiny{font-size:12px}.arch .bad-t{fill:var(--accent)}
.arch .ln{stroke:#3A3E46;stroke-width:2;fill:none}.arch .dash{stroke-dasharray:4 5}
.arch .ok{fill:var(--ink)}.arch .bad{fill:var(--accent)}
.arch-v{display:none;max-width:340px;margin-inline:auto}
.live-metrics{grid-column:1/-1;margin-top:40px}
.lm-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;margin-top:16px}
.lm-grid b{display:block;font-size:clamp(34px,4vw,56px);font-weight:500;letter-spacing:-.045em;line-height:1}
.lm-grid span{color:var(--ink-2);font-size:14px}
.tz-logo{width:clamp(180px,18vw,260px);height:auto}
.band h2{margin-top:16px;max-width:14ch}
.band p{color:var(--ink-2);margin-top:24px;max-width:44ch;font-size:clamp(17px,1.4vw,19px)}
.band .more{color:var(--ink);margin-top:32px}
.specs{list-style:none;align-self:end}
.specs li{display:flex;justify-content:space-between;gap:24px;padding:18px 0;border-top:1px solid #33363D;font-size:17px}
.specs li span{color:var(--ink-2);text-align:right}

/* Proceso */
.steps{display:grid;grid-template-columns:repeat(4,1fr)}
.step{padding:28px 28px 0 0;border-top:1px solid var(--ink)}
.step+.step{padding-left:28px}
.step .n{font-size:14px;color:var(--ink-2);font-variant-numeric:tabular-nums}
.step h3{font-size:22px;font-weight:500;letter-spacing:-.025em;margin:44px 0 10px}
.step p{color:var(--ink-2);font-size:16px}

/* Nosotros */
.about{display:grid;grid-template-columns:1.1fr 1fr;gap:clamp(32px,6vw,96px)}
.about .story{font-size:clamp(24px,2.6vw,38px);letter-spacing:-.035em;line-height:1.2}
.about .story b{font-weight:600}
.about .sub{color:var(--ink-2);margin-top:24px;max-width:48ch}
.tools{border-top:1px solid var(--line);align-self:start}
.tools a{display:flex;justify-content:space-between;align-items:baseline;gap:16px;padding:22px 0;border-bottom:1px solid var(--line);transition:padding .5s var(--ease)}
.tools a:hover{padding-left:10px}
.tools b{font-weight:500;font-size:22px;letter-spacing:-.025em}
.tools span{color:var(--ink-2);font-size:15px;text-align:right}
.principles{display:grid;grid-template-columns:repeat(3,1fr);gap:clamp(16px,2vw,28px);margin-top:clamp(56px,7vw,96px)}
.principle{background:var(--surface);border-radius:4px;padding:clamp(24px,3vw,40px);min-height:240px;display:flex;flex-direction:column;justify-content:space-between}
.principle svg{width:28px;height:28px;color:var(--copper-2)}
.principle h3{font-size:clamp(22px,2vw,28px);font-weight:500;letter-spacing:-.03em;margin-top:48px}
.principle p{color:var(--ink-2);font-size:16px;margin-top:6px}

.stone{background:#EFEBE0;border-radius:4px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:28px;padding:clamp(40px,6vw,88px) 24px;align-self:stretch}

.stone figcaption{text-align:center}
.symbol{display:grid;grid-template-columns:1fr 1.1fr;gap:clamp(32px,6vw,96px);align-items:center}
.symbol .stone{min-height:clamp(380px,42vw,620px)}
.meaning{list-style:none;margin-top:clamp(32px,4vw,56px);border-top:1px solid var(--line)}
.meaning li{display:grid;grid-template-columns:56px 1fr;gap:16px;padding:26px 0;border-bottom:1px solid var(--line)}
.meaning .n{font-size:14px;color:var(--copper-2);padding-top:6px;font-variant-numeric:tabular-nums}
.meaning h3{font-size:clamp(21px,1.9vw,26px);font-weight:500;letter-spacing:-.03em;margin-bottom:6px}
.meaning p{color:var(--ink-2);max-width:48ch}

.demo{display:grid;grid-template-columns:1fr 1fr;gap:clamp(32px,6vw,96px);align-items:center}
.demo-p{color:var(--ink-2);margin-top:20px;max-width:44ch;font-size:clamp(17px,1.4vw,19px)}
.chips{display:flex;gap:10px;flex-wrap:wrap;margin-top:28px}
.chip{border:0;cursor:pointer;font:inherit;font-size:15px;padding:10px 18px;border-radius:999px;background:var(--surface);color:var(--ink);box-shadow:inset 0 0 0 1px var(--line);transition:background .3s,box-shadow .3s}
.chip[aria-selected="true"]{background:var(--ink);color:var(--bg)}
.demo-note{color:var(--ink-3);font-size:13px;margin-top:20px;max-width:46ch}
.phone-chat{background:#0B141A;border-radius:28px;overflow:hidden;box-shadow:0 0 0 1px var(--line),0 30px 70px -40px rgba(0,0,0,.8);display:flex;flex-direction:column;height:min(620px,80vh);max-width:440px;width:100%;justify-self:center}
.pc-head{display:flex;align-items:center;gap:12px;padding:16px 18px;background:#1F2C33}
.pc-head i{width:40px;height:40px;border-radius:50%;background:var(--accent);color:var(--accent-ink);display:grid;place-items:center;font-style:normal;font-weight:700}
.pc-head b{font-weight:600;font-size:16px}.pc-head small{display:flex;align-items:center;gap:6px;color:#8696A0;font-size:13px}
.pc-head .dot{width:7px;height:7px;border-radius:50%;background:#25D366}
.pc-body{flex:1;overflow-y:auto;padding:18px 14px;display:flex;flex-direction:column;gap:8px;background:#0B141A}
.bub{max-width:82%;padding:9px 12px;border-radius:12px;font-size:15px;line-height:1.4;animation:pop .35s var(--ease)}
.bub.in{background:#202C33;color:#E9EDEF;align-self:flex-start;border-top-left-radius:4px}
.bub.out{background:#005C4B;color:#E9EDEF;align-self:flex-end;border-top-right-radius:4px}
.typing{display:inline-flex;gap:4px;align-items:center}.typing i{width:6px;height:6px;border-radius:50%;background:#8696A0;animation:tp 1s infinite}
.typing i:nth-child(2){animation-delay:.15s}.typing i:nth-child(3){animation-delay:.3s}
@keyframes tp{50%{opacity:.3;transform:translateY(-2px)}}@keyframes pop{from{opacity:0;transform:translateY(6px)}}
.pc-sugs{display:flex;flex-direction:column;gap:8px;padding:12px 14px 16px;background:#0B141A;border-top:1px solid #1F2C33}
.sug{border:0;cursor:pointer;text-align:left;font:inherit;font-size:14px;padding:10px 14px;border-radius:12px;background:transparent;color:#53BDEB;box-shadow:inset 0 0 0 1px #2A3942;transition:background .25s}
.sug:hover{background:#111B21}.sug:disabled{opacity:.4;cursor:default}
.pc-input[hidden]{display:none}
.pc-input{display:flex;gap:8px;padding:10px 12px;background:#1F2C33}
.pc-input input{flex:1;min-width:0;border:0;border-radius:999px;padding:0 16px;height:44px;background:#2A3942;color:#E9EDEF;font:inherit;outline:none}
.pc-input .pill{height:44px;width:44px;padding:0}
/* Preguntas */
.faq{display:grid;grid-template-columns:1.1fr 1fr;gap:clamp(32px,6vw,96px)}
.faq .acc{border-top:1px solid var(--line)}

/* Contacto */
.contact-grid{display:grid;grid-template-columns:1.1fr 1fr;gap:clamp(32px,6vw,96px);margin-top:clamp(36px,4vw,56px)}
.wa-btn{margin-top:28px;align-self:start}
.field{border-bottom:1px solid var(--line);transition:border-color .3s var(--ease)}
.field:focus-within{border-color:var(--ink)}
.field label{display:block;font-size:14px;color:var(--ink-2);padding-top:18px}
.field input,.field select{width:100%;border:0;outline:none;background:none;font:inherit;font-size:20px;padding:6px 0 14px;color:var(--ink);border-radius:0;-webkit-appearance:none;appearance:none}
.form-foot{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-top:28px;flex-wrap:wrap}
.form-foot small{color:var(--ink-2);font-size:14px}

@media (max-width:960px){
  .reel{aspect-ratio:4/5}
  .reel .browser{width:min(72%,340px);height:90%;border-radius:30px 30px 0 0;box-shadow:0 0 0 7px #0A0A0A,0 40px 80px -20px rgba(0,0,0,.5)}
  .reel .browser .bar{display:none}
  .play{width:76px;height:76px;margin:-38px 0 0 -38px}
  .intro .wrap,.svc,.band .wrap,.about,.faq,.contact-grid,.case-info,.symbol,.demo{grid-template-columns:1fr}
  .symbol .stone{min-height:0}
  .meaning li{grid-template-columns:40px 1fr}
  .case .stage{aspect-ratio:4/5}
  .case .stage .browser{transform:translateY(-14%)}
  .duo .phone.solo{width:42%}
  .arch-h{display:none}.arch-v{display:block}
  .lm-grid{grid-template-columns:1fr;gap:16px}
  .steps{grid-template-columns:1fr 1fr;row-gap:44px}
  .step:nth-child(3){padding-left:0}
  .principles{grid-template-columns:1fr}.principle{min-height:0}
  .case-wrap{padding:0}
  .case-info{padding-left:var(--gutter);padding-right:var(--gutter)}
}
@media (max-width:560px){
  .reel-cap{flex-direction:column;gap:2px;padding-left:var(--gutter);padding-right:var(--gutter)}
  .reel-wrap{padding:0}
  .steps{grid-template-columns:1fr}
  .step,.step+.step{padding-left:0;padding-right:0}
  .step h3{margin-top:20px}
  .specs li,.tools a{flex-direction:column;gap:2px}.specs li span,.tools span{text-align:left}
  .clients{grid-template-columns:1fr 1fr}
  .client.logo-c img{width:62%;max-height:58%;object-fit:contain;opacity:.55;transition:opacity .4s var(--ease)}
.client.logo-c:hover img{opacity:1}
.client.you{grid-column:1/-1;aspect-ratio:auto;padding:28px;border-left:0}
}
</style>
'''

body = f'''
<main id="top">

<section class="hero">
  <div class="wrap">
    <p class="tagline rv">Estudio de productos digitales e IA</p>
    <h1 class="rv" style="margin-top:24px">Creamos plataformas web ultrarrápidas y blindadas.</h1>
    <div class="hero-row rv">
      <p>Páginas web, servidores, agentes de IA y campañas con IA, todo en un solo lugar y protegido 24/7 por TZANIX. Desde Tijuana.</p>
      <a href="#trabajo" class="more"><span>Ver nuestro trabajo</span><i>→</i></a>
    </div>
  </div>
</section>

<figure class="wrap reel-wrap rv">
  <div class="reel" id="reel">
    <a class="browser" href="https://didialiadotijuana.com" target="_blank" rel="noopener" aria-label="Abrir didialiadotijuana.com">
      <div class="bar"><i></i><i></i><i></i></div>
      <div class="view"><picture><source media="(max-width:960px)" srcset="img/aliado-reel-movil.webp" width="600" height="8000"><img src="img/aliado-reel.webp" alt="Recorrido por la página de Aliado Zona Este" width="960" height="4800" fetchpriority="high"></picture></div>
    </a>
    <button class="play" id="play" type="button" aria-label="Ver showreel de Tetl"><span>Showreel</span></button>
  </div>
  <figcaption class="reel-cap"><span><b>Aliado Zona Este</b> · didialiadotijuana.com</span><span class="live">En vivo</span></figcaption>
</figure>
<div class="modal" id="modal" role="dialog" aria-modal="true" aria-label="Showreel de Tetl" hidden>
  <button class="close" id="close" type="button" aria-label="Cerrar"></button>
  <video id="vid" controls playsinline preload="none" poster="video/tetl-showreel-poster.webp"></video>
</div>

<section class="sec" id="servicios">
  <div class="wrap svc">
    <div class="rv">
      <span class="label">Servicios</span>
      <div class="acc" data-acc style="margin-top:20px">
        <p class="pillar">01 · Infraestructura y Web <span>La base</span></p>
        <details><summary>Diseño y desarrollo web <span class="chev"></span></summary><div class="body">Páginas y tiendas en línea a la medida, pensadas primero para el celular, que abren al instante y llevan al cliente directo a contactarte.<ul><li>Sitios corporativos</li><li>Tiendas en línea</li><li>UI/UX</li><li>Migraciones</li></ul></div></details>
        <details><summary>Renta y cuidado de servidores <span class="chev"></span></summary><div class="body">Tu sitio corre en nuestros servidores con aether-core, o cuidamos el que ya tienes: monitoreo de TZANIX 24/7, actualizaciones, respaldos y HTTPS.<ul><li>Renta de servidores</li><li>Mantenimiento</li><li>Seguridad 24/7</li><li>Respaldos</li></ul></div></details>
        <p class="pillar">02 · Inteligencia Artificial <span>La innovación</span></p>
        <details><summary>Agentes de IA <span class="chev"></span></summary><div class="body">Asistentes que atienden a tus clientes por WhatsApp día y noche, responden dudas, registran prospectos y pasan a una persona cuando hace falta.<ul><li>Atención 24/7</li><li>Seguimiento de ventas</li><li>WhatsApp</li></ul></div></details>
        <details><summary>Automatización y paneles <span class="chev"></span></summary><div class="body">Paneles, cuentas de usuario y lectores de reportes para que tu equipo deje de trabajar con mensajes sueltos y hojas de cálculo.<ul><li>Paneles internos</li><li>Reportes automáticos</li><li>Integraciones</li></ul></div></details>
        <p class="pillar">03 · Crecimiento y Publicidad <span>El alcance</span></p>
        <details><summary>Campañas publicitarias con IA <span class="chev"></span></summary><div class="body">Estrategia, anuncios y análisis apoyados en IA para llegar a la gente correcta y saber qué funciona.<ul><li>Estrategia</li><li>Segmentación</li><li>Creación de anuncios</li><li>Análisis de resultados</li></ul></div></details>
        <details><summary>Diseño y marca <span class="chev"></span></summary><div class="body">Te ayudamos con la imagen: logo, colores, piezas para redes y todo lo que tu marca necesita para verse profesional.<ul><li>Identidad visual</li><li>Piezas para redes</li><li>Presentaciones</li></ul></div></details>
      </div>
    </div>
    <div class="clients rv" aria-label="Clientes">
      <a class="client logo-c" href="casos/aliado-zona-este.html"><img src="img/clientes/aliado-crema.png" alt="Aliado Zona Este" width="675" height="545" loading="lazy"></a>
      <a class="client logo-c" href="casos/bigs-lawn-service.html"><img src="img/clientes/bigs-crema.png" alt="Big's Lawn Service" width="682" height="494" loading="lazy"></a>
      <a class="client you" href="#contacto">Tu negocio<small>Hablemos →</small></a>
      <div class="clients-cap"><a href="#trabajo" class="more dim"><span>Ver todos los proyectos</span><i>→</i></a></div>
    </div>
  </div>
</section>


<section class="sec" id="demo">
  <div class="wrap demo">
    <div class="rv">
      <span class="label">Prueba un agente de IA</span>
      <h2 style="margin-top:16px;max-width:13ch">Atiende a tus clientes mientras duermes.</h2>
      <p class="demo-p">Elige un negocio y toca una pregunta. Así responde un agente de Tetl Digital por WhatsApp: con información de tu negocio, a cualquier hora, y pasando a una persona cuando hace falta.</p>
      <div class="chips" id="demo-chips" role="tablist" aria-label="Negocio de ejemplo"></div>
      <p class="demo-note">Demostración guiada con un negocio de ejemplo. Un agente real se entrena con la información de tu negocio.</p>
    </div>
    <div class="phone-chat rv" aria-live="polite">
      <div class="pc-head"><i id="demo-av">T</i><div><b id="demo-name">Taller Ruiz</b><small><span class="dot"></span>Agente de IA · en línea</small></div></div>
      <div class="pc-body" id="demo-body"></div>
      <div class="pc-sugs" id="demo-sugs"></div>
      <form class="pc-input" id="demo-form" hidden><input id="demo-in" placeholder="Escribe tu pregunta" autocomplete="off" maxlength="300"><button class="pill" type="submit" aria-label="Enviar">→</button></form>
    </div>
  </div>
  <script type="application/json" id="demo-data">@@DEMO@@</script>
</section>

<section class="intro sec light">
  <div class="wrap">
    <h2 class="rv">Hacemos crecer negocios con páginas que trabajan.</h2>
    <div class="rv">
      <p>Un estudio especializado que diseña, programa y blinda cada proyecto de principio a fin. Trato directo con quien construye tu plataforma: sin intermediarios, sin plantillas y sin dejarte solo después del lanzamiento.</p>
      <a href="#servicios" class="more"><span>Vea nuestros servicios</span><i>→</i></a>
    </div>
  </div>
</section>

<section class="sec" id="trabajo">
  <div class="wrap sec-head rv"><h2>Trabajo</h2><span class="label">Proyectos en vivo</span></div>

  <article class="wrap case-wrap case">
    <a class="stage bg-orange rv" href="casos/aliado-zona-este.html" aria-label="Estudio de caso: Aliado Zona Este">
      <div class="browser"><div class="bar"><i></i><i></i><i></i></div><img src="img/aliado-desktop.webp" alt="Aliado Zona Este en computadora" width="1440" height="900" loading="lazy"></div>
      <div class="phone"><img src="img/aliado-movil.webp" alt="Aliado Zona Este en celular" width="780" height="1688" loading="lazy"></div>
    </a>
    <div class="case-info rv">
      <h3>Aliado Zona Este</h3>
      <div>
        <p>Registro y seguimiento de conductores para un aliado autorizado de DiDi en Tijuana.</p>
        <div class="tags">Sitio web · Agente de IA · Panel · Desarrollo</div>
        <div class="facts"><div><b>6</b><span>herramientas del agente Zoe</span></div><div><b>24/7</b><span>atención por WhatsApp</span></div><div><b>25</b><span>pruebas automáticas</span></div><div><b>0</b><span>documentos pedidos por chat</span></div></div>
        <a class="more" href="casos/aliado-zona-este.html"><span>Ver estudio de caso</span><i>→</i></a>
      </div>
    </div>
  </article>

  <article class="wrap case-wrap case">
    <a class="stage bg-green rv" href="casos/bigs-lawn-service.html" aria-label="Estudio de caso: Big's Lawn Service">
      <div class="duo">
        <div class="phone solo scroller"><div class="screen"><img src="img/bigs/movil-largo.webp" alt="Sitio de Big's Lawn Service en celular" width="600" height="2384" loading="lazy"></div></div>
        <div class="phone solo"><img src="img/bigs/estimador.webp" alt="Estimador de precio de Big's Lawn Service" width="780" height="1688" loading="lazy"></div>
      </div>
    </a>
    <div class="case-info rv">
      <h3>Big's Lawn Service</h3>
      <div>
        <p>Sitio bilingüe con estimador de precio y reserva en línea para jardinería en Salem, Oregon.</p>
        <div class="tags">Sitio web · Estimador de precios · Bilingüe · Diseño móvil</div>
        <div class="facts"><div><b>4</b><span>preguntas para un precio</span></div><div><b>2</b><span>idiomas, un solo sitio</span></div><div><b>4</b><span>formas de contacto en un toque</span></div></div>
        <a class="more" href="casos/bigs-lawn-service.html"><span>Ver estudio de caso</span><i>→</i></a>
      </div>
    </div>
  </article>
</section>

<section class="band sec">
  <div class="wrap">
    <div class="rv">
      <img class="tz-logo" src="marca/tzanix/tzanix-logo-crema.png" alt="TZANIX" width="1044" height="493" loading="lazy">
      <span class="label" style="display:block;margin-top:40px">Infraestructura y Defensa</span>
      <h2>Protegemos cada sitio que entregamos.</h2>
      <p>Tu página no vive en un hosting compartido con miles de desconocidos. Corre en nuestros servidores y TZANIX vigila el tráfico día y noche para frenar ataques antes de que lleguen.</p>
      <a href="#" data-repo="tzanix" class="more"><span>Conoce TZANIX</span><i>→</i></a>
    </div>
    <ul class="specs rv">
      <li>Servidores propios<span>aether-core</span></li>
      <li>Protección activa<span>24/7</span></li>
      <li>Certificado HTTPS<span>Siempre renovado</span></li>
      <li>Respaldos<span>Incluidos</span></li>
      <li>Soporte<span>Por WhatsApp</span></li>
    </ul>
    <figure class="arch-wrap rv">
      <figcaption class="label">Cómo viaja cada visita</figcaption>
      <svg class="arch arch-h" viewBox="-14 0 1028 250" role="img" aria-label="Diagrama: cada visita pasa por TZANIX antes de llegar al servidor aether-core y a tu sitio; los ataques se bloquean en TZANIX"><path id="ah1" class="ln" d="M175 95 H265"/><path id="ah2" class="ln" d="M455 95 H545"/><path id="ah3" class="ln" d="M735 95 H825"/><path class="ln dash" d="M640 143 V190"/><g transform="translate(85 95)"><rect x="-90.0" y="-48.0" width="180" height="96" rx="14" class="n"/><text y="-6" class="t">Visitante</text><text y="18" class="s">Celular o computadora</text></g><g transform="translate(360 95)"><rect x="-95.0" y="-48.0" width="190" height="96" rx="14" class="n acc"/><text y="-6" class="t">TZANIX</text><text y="18" class="s">Filtra ataques · 24/7</text></g><g transform="translate(640 95)"><rect x="-95.0" y="-48.0" width="190" height="96" rx="14" class="n"/><text y="-6" class="t">aether-core</text><text y="18" class="s">Servidor propio · HTTPS</text></g><g transform="translate(915 95)"><rect x="-85.0" y="-48.0" width="170" height="96" rx="14" class="n"/><text y="-6" class="t">Tu sitio</text><text y="18" class="s">Rápido y en línea</text></g><g transform="translate(640 215)"><rect x="-80" y="-22" width="160" height="44" rx="12" class="n"/><text y="6" class="s">Respaldos</text></g><circle r="5" class="ok"><animateMotion dur="2.4s" repeatCount="indefinite" path="M175 95 H825"/></circle><circle r="5" class="ok"><animateMotion dur="2.4s" begin="1.2s" repeatCount="indefinite" path="M175 95 H825"/></circle><circle r="5" class="bad"><animateMotion dur="1.8s" begin=".6s" repeatCount="indefinite" path="M175 95 H262"/><animate attributeName="opacity" values="1;1;0" keyTimes="0;.8;1" dur="1.8s" begin=".6s" repeatCount="indefinite"/></circle><text x="220" y="70" class="s tiny">tráfico</text><text x="360" y="168" class="s tiny bad-t">ataques bloqueados aquí</text></svg>
      <svg class="arch arch-v" viewBox="0 0 340 600" role="img" aria-label="Diagrama: cada visita pasa por TZANIX antes de llegar al servidor aether-core y a tu sitio"><path class="ln" d="M170 92 V150"/><path class="ln" d="M170 246 V300"/><path class="ln" d="M170 396 V450"/><g transform="translate(170 50)"><rect x="-130.0" y="-42.0" width="260" height="84" rx="14" class="n"/><text y="-6" class="t">Visitante</text><text y="18" class="s">Celular o computadora</text></g><g transform="translate(170 198)"><rect x="-130.0" y="-48.0" width="260" height="96" rx="14" class="n acc"/><text y="-6" class="t">TZANIX</text><text y="18" class="s">Filtra ataques · 24/7</text></g><g transform="translate(170 348)"><rect x="-130.0" y="-48.0" width="260" height="96" rx="14" class="n"/><text y="-6" class="t">aether-core</text><text y="18" class="s">Servidor propio · HTTPS</text></g><g transform="translate(170 500)"><rect x="-130.0" y="-48.0" width="260" height="96" rx="14" class="n"/><text y="-6" class="t">Tu sitio</text><text y="18" class="s">Rápido y en línea</text></g><circle r="5" class="ok"><animateMotion dur="2.6s" repeatCount="indefinite" path="M170 92 V452"/></circle><circle r="5" class="bad"><animateMotion dur="1.6s" begin=".5s" repeatCount="indefinite" path="M170 92 V148"/><animate attributeName="opacity" values="1;1;0" keyTimes="0;.8;1" dur="1.6s" begin=".5s" repeatCount="indefinite"/></circle></svg>
    </figure>
    <div class="live-metrics rv" id="metrics" hidden>
      <span class="label">Esta página, medida ahora en tu navegador</span>
      <div class="lm-grid">
        <div><b id="m-load">–</b><span>Carga completa</span></div>
        <div><b id="m-ttfb">–</b><span>Respuesta del servidor</span></div>
        <div><b id="m-kb">–</b><span>Datos transferidos</span></div>
      </div>
    </div>
  </div>
</section>

<section class="sec" id="proceso">
  <div class="wrap">
    <div class="sec-head rv"><h2>Proceso</h2><span class="label">De la idea a en línea</span></div>
    <div class="steps rv">
      <div class="step"><span class="n">01</span><h3>Plática</h3><p>Entendemos tu negocio, a quién le vendes y qué debe lograr la página.</p></div>
      <div class="step"><span class="n">02</span><h3>Diseño</h3><p>Te mostramos cómo se verá en celular y computadora antes de programar.</p></div>
      <div class="step"><span class="n">03</span><h3>Desarrollo</h3><p>La construimos a la medida sobre aether-core y la conectamos a TZANIX.</p></div>
      <div class="step"><span class="n">04</span><h3>Lanzamiento</h3><p>Publicamos con tu dominio y nos quedamos cuidándola contigo.</p></div>
    </div>
  </div>
</section>

<section class="sec" id="nosotros" style="padding-top:0">
  <div class="wrap">
    <div class="sec-head rv"><h2>Nosotros</h2><span class="label">Tetl · piedra</span></div>
    <div class="about">
      <div class="rv">
        <p class="story"><b>Tetl</b> significa piedra en náhuatl. Durante siglos, lo que tenía que durar se tallaba en piedra. Hoy lo construimos en la web.</p>
        <p class="sub">Hacemos nuestras propias herramientas porque una página rápida y segura no se logra con plantillas, sino tallando cada detalle y controlando toda la infraestructura.</p>
      </div>
      <div class="tools rv">
        <a href="#" data-repo="aether"><b>aether-core</b><span>Núcleo de servidores</span></a>
        <a href="#" data-repo="tzanix"><b>TZANIX</b><span>Seguridad y monitoreo 24/7</span></a>
      </div>
    </div>
    <div class="principles">
      <div class="principle rv"><svg viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="M5 23 L19 9 M17 5 L23 11 L19 15 L13 9 Z"/></svg><div><h3>Tallado a mano</h3><p>Sin plantillas. Cada página se diseña y se programa para un solo negocio.</p></div></div>
      <div class="principle rv"><svg viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="M4 22 H24 M7 22 V12 M14 22 V12 M21 22 V12 M4 12 L14 5 L24 12 Z"/></svg><div><h3>Hecho para durar</h3><p>Código limpio y ligero que no se rompe con cada actualización.</p></div></div>
      <div class="principle rv"><svg viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="M14 3 L23 7 V13 C23 19 19 23 14 25 C9 23 5 19 5 13 V7 Z M10 14 L13 17 L18 11"/></svg><div><h3>Blindado</h3><p>TZANIX vigila cada sitio desde el primer día, no como un extra.</p></div></div>
    </div>
  </div>
</section>

<section class="sec light" id="simbolo">
  <div class="wrap symbol">
    <figure class="stone rv" id="stone"><div class="tilt"><div class="obj" id="stone-obj"><img src="img/tetl-piedra.webp" alt="Símbolo de Tetl: bloque de piedra negra tallada con incrustaciones de cobre" width="310" height="340" loading="lazy"><i class="sheen"></i></div></div><figcaption class="tagline">Hecho para competir en el mundo · Est. México</figcaption></figure>
    <div>
      <span class="label rv">El símbolo</span>
      <h2 class="rv" style="margin-top:16px;max-width:14ch">Un monolito, no un molde.</h2>
      <ol class="meaning">
        <li class="rv"><span class="n">01</span><div><h3>Piedra tallada</h3><p>Un bloque sólido, como obsidiana esculpida. Donde el barro se deforma, la piedra permanece: estabilidad, permanencia y precisión.</p></div></li>
        <li class="rv"><span class="n">02</span><div><h3>Arquitectura modular</h3><p>Las interfaces se construyen con retículas, sistemas y componentes. El cubo es eso: un producto digital armado pieza por pieza.</p></div></li>
        <li class="rv"><span class="n">03</span><div><h3>La T y la luz de la IA</h3><p>Los cortes de la cara frontal dibujan una T oculta. El cobre es el núcleo tecnológico: la inteligencia artificial dando forma a la piedra.</p></div></li>
      </ol>
    </div>
  </div>
</section>

<section class="sec">
  <div class="wrap faq">
    <h2 class="rv">Preguntas frecuentes</h2>
    <div class="acc small rv" data-acc>
      <details><summary>¿Cuánto cuesta trabajar con Tetl Digital? <span class="chev"></span></summary><div class="body">Depende de lo que necesites: no cuesta lo mismo una página de presentación que una plataforma con cuentas y agente de IA. Nos cuentas tu proyecto y te mandamos una cotización clara, sin letras chiquitas.</div></details>
      <details><summary>¿Qué incluye? <span class="chev"></span></summary><div class="body">Diseño, programación, dominio configurado, certificado HTTPS, hosting en nuestros servidores y la protección de TZANIX. No tienes que contratar nada por separado.</div></details>
      <details><summary>¿Cuánto tarda? <span class="chev"></span></summary><div class="body">Te damos una fecha de entrega al cotizar, según el alcance. Durante el desarrollo ves avances reales, no solo promesas.</div></details>
      <details><summary>¿Puedo cambiar textos y fotos después? <span class="chev"></span></summary><div class="body">Sí. Nos mandas el cambio por WhatsApp y lo hacemos, o te dejamos un panel para que tú lo edites.</div></details>
      <details><summary>Ya tengo página, ¿la pueden mejorar? <span class="chev"></span></summary><div class="body">La revisamos, te decimos qué la está frenando y la rehacemos o la pasamos a nuestra infraestructura sin que pierdas tu dominio.</div></details>
      <details><summary>¿Puedo contratar solo el servidor o el mantenimiento? <span class="chev"></span></summary><div class="body">Sí. Rentamos servidores para tu sitio o cuidamos el que ya tienes, con monitoreo de TZANIX, actualizaciones y respaldos.</div></details>
      <details><summary>¿Trabajan con clientes en Estados Unidos? <span class="chev"></span></summary><div class="body">Sí. Big's Lawn Service está en Oregon. Trabajamos a distancia por videollamada y WhatsApp, en español o inglés.</div></details>
      <details><summary>¿Hacen bots y sistemas, no solo páginas? <span class="chev"></span></summary><div class="body">Sí. Como en Aliado Zona Este: agentes de IA para WhatsApp, paneles internos y lectores de reportes conectados a tu página.</div></details>
    </div>
  </div>
</section>

<section class="foot-cta" id="contacto">
  <div class="wrap">
    <h2 class="rv">Hablemos</h2>
    <div class="contact-grid">
      <div class="rv" style="display:flex;flex-direction:column">
        <p class="lead">Cuéntanos de tu negocio y te respondemos el mismo día.</p>
        <div class="direct"><a data-correo href="#"></a><a data-tel href="#"></a></div>
        <a class="pill wa-btn" data-wa href="#form">Escríbenos por WhatsApp</a>
      </div>
      <form id="form" class="rv">
        <div class="field"><label for="f-nombre">Nombre</label><input id="f-nombre" name="nombre" required autocomplete="name"></div>
        <div class="field"><label for="f-negocio">Negocio</label><input id="f-negocio" name="negocio" required autocomplete="organization"></div>
        <div class="field"><label for="f-tipo">Qué necesitas</label>
          <select id="f-tipo" name="tipo"><option>Página web nueva</option><option>Rehacer mi página</option><option>Renta o cuidado de servidor</option><option>Agente de IA</option><option>Campaña publicitaria con IA</option><option>Diseño y marca</option><option>Varias cosas</option></select>
        </div>
        <div class="form-foot"><small id="note">Sin compromiso.</small><button class="pill" type="submit">Enviar</button></div>
      </form>
    </div>
  </div>
</section>
</main>
'''

lawn_js = '''</body>
</html>
'''

html = head("Tetl Digital · Páginas web, servidores e IA",
            "Tetl Digital: diseño y desarrollo web, renta y cuidado de servidores, agentes de IA y campañas publicitarias con IA. Desde Tijuana, protegido 24/7 por TZANIX.",
            "", css + '<link rel="preload" as="image" href="img/aliado-reel.webp" type="image/webp" media="(min-width:961px)">\n<link rel="preload" as="image" href="img/aliado-reel-movil.webp" type="image/webp" media="(max-width:960px)">\n') + nav("", True) + body + footer("", True) + lawn_js
html = html.replace('@@DEMO@@', open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'demo.json')).read())
open(B + 'index.html', 'w').write(html)
print(len(html))
