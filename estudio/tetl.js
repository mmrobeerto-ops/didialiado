/* ====== CONFIGURA AQUÍ (lo usan todas las páginas) ====== */
const CONFIG = {
  whatsapp: "",   // ej. "5216640000000" (52 + 1 + número, sin espacios)
  correo: "",     // ej. "hola@tetl.mx"
  telefono: "",   // ej. "664 000 0000"
  redes: { instagram: "", facebook: "", linkedin: "", github: "" },
  lawn: { url: "" },                         // dirección del sitio de Big's Lawn Service
  repos: { aether: "", tzanix: "" }          // GitHub de aether-core y TZANIX
};
/* ======================================================== */

(function () {
  const $ = (q, el = document) => el.querySelector(q);
  const $$ = (q, el = document) => [...el.querySelectorAll(q)];
  const ext = (a, url) => { a.href = url; a.target = "_blank"; a.rel = "noopener"; };
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

  $$("[data-yr]").forEach(e => e.textContent = new Date().getFullYear());

  // Contacto directo
  const wa = txt => `https://wa.me/${CONFIG.whatsapp}?text=${encodeURIComponent(txt)}`;
  $$("[data-correo]").forEach(a => { if (CONFIG.correo) { a.href = "mailto:" + CONFIG.correo; a.textContent = CONFIG.correo; } else a.remove(); });
  $$("[data-tel]").forEach(a => { if (CONFIG.telefono) { a.href = "tel:+52" + CONFIG.telefono.replace(/\D/g, ""); a.textContent = CONFIG.telefono; } else a.remove(); });
  $$("[data-wa]").forEach(a => { if (CONFIG.whatsapp) ext(a, wa("Hola, quiero hablar de un proyecto con Tetl.")); });
  $$("[data-red]").forEach(a => { const u = CONFIG.redes[a.dataset.red]; if (u) ext(a, u); else a.remove(); });
  $$("[data-repo]").forEach(a => { const u = CONFIG.repos[a.dataset.repo]; if (u) ext(a, u); else a.addEventListener("click", e => e.preventDefault()); });
  $$("[data-redes]").forEach(el => { if (!el.querySelector("a")) el.remove(); });

  // Formulario de 3 campos → WhatsApp (o correo)
  const form = $("#form");
  if (form) form.addEventListener("submit", e => {
    e.preventDefault();
    const f = new FormData(form);
    const msg = `Hola, soy ${f.get("nombre")} de ${f.get("negocio")}. Me interesa: ${f.get("tipo")}.`;
    if (CONFIG.whatsapp) window.open(wa(msg), "_blank", "noopener");
    else if (CONFIG.correo) location.href = `mailto:${CONFIG.correo}?subject=${encodeURIComponent("Proyecto · " + f.get("negocio"))}&body=${encodeURIComponent(msg)}`;
    else $("#note").textContent = "El contacto se activa muy pronto. Gracias por escribir.";
  });

  // Menú
  const btn = $("#burger"), menu = $("#menu");
  const setMenu = o => { menu.classList.toggle("open", o); btn.setAttribute("aria-expanded", o); document.body.style.overflow = o ? "hidden" : ""; };
  if (btn) {
    btn.addEventListener("click", () => setMenu(!menu.classList.contains("open")));
    $$("a", menu).forEach(a => a.addEventListener("click", () => setMenu(false)));
    addEventListener("keydown", e => { if (e.key === "Escape") setMenu(false); });
  }

  // Barra: sombra al bajar y se oculta al bajar rápido
  const nav = $("#nav"); let lastY = 0;
  addEventListener("scroll", () => {
    const y = scrollY;
    nav.classList.toggle("scrolled", y > 8);
    nav.classList.toggle("hide", y > lastY + 4 && y > 500 && !(menu && menu.classList.contains("open")));
    if (y < lastY) nav.classList.remove("hide");
    lastY = y;
  }, { passive: true });

  // Aparición suave
  const io = new IntersectionObserver(es => es.forEach(en => { if (en.isIntersecting) { en.target.classList.add("in"); io.unobserve(en.target); } }), { rootMargin: "0px 0px -6% 0px" });
  $$(".rv").forEach(el => io.observe(el));

  // Acordeón: uno abierto a la vez dentro de cada grupo
  $$("[data-acc]").forEach(g => $$("details", g).forEach(d => d.addEventListener("toggle", () => {
    if (d.open) $$("details", g).forEach(o => { if (o !== d) o.open = false; });
  })));

  // Reel: altura visible para el recorrido animado
  const reel = $("#reel");
  if (reel) {
    const view = $(".view", reel), img = $("img", view);
    const setVh = () => img.style.setProperty("--vh", view.clientHeight + "px");
    addEventListener("resize", setVh); img.complete ? setVh() : img.addEventListener("load", setVh); setVh();
  }

  // Showreel a pantalla completa
  const modal = $("#modal"), vid = $("#vid"), play = $("#play");
  if (modal && play) {
    const open = () => {
      if (!vid.src) {
        const mp4 = !!vid.canPlayType('video/mp4; codecs="avc1.42E01E"');
        vid.src = !mp4 ? "video/tetl-showreel-ligero.webm" : innerWidth < 900 ? "video/tetl-showreel-ligero.mp4" : "video/tetl-showreel.mp4";
      }
      modal.hidden = false; document.body.style.overflow = "hidden";
      vid.currentTime = 0; vid.play().catch(() => {}); $("#close").focus();
    };
    const close = () => { vid.pause(); modal.hidden = true; document.body.style.overflow = ""; play.focus(); };
    play.addEventListener("click", open);
    $("#close").addEventListener("click", close);
    modal.addEventListener("click", e => { if (e.target === modal) close(); });
    vid.addEventListener("ended", close);
    addEventListener("keydown", e => { if (e.key === "Escape" && !modal.hidden) close(); });
  }

  window.TETL = { CONFIG, ext };
})();
