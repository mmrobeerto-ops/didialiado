/* ====== CONFIGURA AQUÍ (lo usan todas las páginas) ====== */
const CONFIG = {
  whatsapp: "",   // ej. "5216640000000" (52 + 1 + número, sin espacios)
  correo: "",     // ej. "hola@tetl.mx"
  telefono: "",   // ej. "664 000 0000"
  redes: { instagram: "", facebook: "", linkedin: "", github: "" },
  lawn: { url: "" },                         // dirección del sitio de Big's Lawn Service
  repos: { aether: "", tzanix: "" },         // GitHub de aether-core y TZANIX
  agente: { url: "" }                        // opcional: endpoint de un agente real para la demo (POST {negocio, mensaje} → {respuesta})
};
/* ======================================================== */

(function () {
  const EN = (document.documentElement.lang || "").startsWith("en");
  const T = EN ? {
    waHola: "Hi, I'd like to talk about a project with Tetl Digital.",
    waForm: (n, b, t) => `Hi, I'm ${n} from ${b}. I'm interested in: ${t}.`,
    asunto: "Project · ", pronto: "Contact options are coming soon. Thanks for reaching out.",
    hola: n => `Hi! I'm the assistant for ${n}. How can I help?`, sinConexion: "I couldn't reach the agent. Please try again.", cache: "cached"
  } : {
    waHola: "Hola, quiero hablar de un proyecto con Tetl Digital.",
    waForm: (n, b, t) => `Hola, soy ${n} de ${b}. Me interesa: ${t}.`,
    asunto: "Proyecto · ", pronto: "El contacto se activa muy pronto. Gracias por escribir.",
    hola: n => `¡Hola! Soy el asistente de ${n}. ¿En qué te ayudo?`, sinConexion: "No pude conectar con el agente. Intenta de nuevo.", cache: "en caché"
  };
  // carpeta donde vive este script (sirve igual desde /en/ y /casos/)
  const BASE = (document.currentScript && document.currentScript.src || "").replace(/tetl\.js(\?.*)?$/, "");
  const $ = (q, el = document) => el.querySelector(q);
  const $$ = (q, el = document) => [...el.querySelectorAll(q)];
  const ext = (a, url) => { a.href = url; a.target = "_blank"; a.rel = "noopener"; };
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

  $$("[data-yr]").forEach(e => e.textContent = new Date().getFullYear());

  // Contacto directo
  const wa = txt => `https://wa.me/${CONFIG.whatsapp}?text=${encodeURIComponent(txt)}`;
  $$("[data-correo]").forEach(a => { if (CONFIG.correo) { a.href = "mailto:" + CONFIG.correo; a.textContent = CONFIG.correo; } else a.remove(); });
  $$("[data-tel]").forEach(a => { if (CONFIG.telefono) { a.href = "tel:+52" + CONFIG.telefono.replace(/\D/g, ""); a.textContent = CONFIG.telefono; } else a.remove(); });
  $$("[data-wa]").forEach(a => { if (CONFIG.whatsapp) ext(a, wa(T.waHola)); });
  $$("[data-red]").forEach(a => { const u = CONFIG.redes[a.dataset.red]; if (u) ext(a, u); else a.remove(); });
  $$("[data-repo]").forEach(a => { const u = CONFIG.repos[a.dataset.repo]; if (u) ext(a, u); else a.addEventListener("click", e => e.preventDefault()); });
  $$("[data-redes]").forEach(el => { if (!el.querySelector("a")) el.remove(); });

  // Formulario de 3 campos → WhatsApp (o correo)
  const form = $("#form");
  if (form) form.addEventListener("submit", e => {
    e.preventDefault();
    const f = new FormData(form);
    const msg = T.waForm(f.get("nombre"), f.get("negocio"), f.get("tipo"));
    if (CONFIG.whatsapp) window.open(wa(msg), "_blank", "noopener");
    else if (CONFIG.correo) location.href = `mailto:${CONFIG.correo}?subject=${encodeURIComponent(T.asunto + f.get("negocio"))}&body=${encodeURIComponent(msg)}`;
    else $("#note").textContent = T.pronto;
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
        const sfx = EN ? "-en" : "";
        vid.src = BASE + (!mp4 ? `video/tetl-showreel-ligero${sfx}.webm` : innerWidth < 900 ? `video/tetl-showreel-ligero${sfx}.mp4` : `video/tetl-showreel${sfx}.mp4`);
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

  // Demo del agente de IA: guiada con respuestas de ejemplo; libre si CONFIG.agente.url apunta a un agente real
  const demoData = $("#demo-data");
  if (demoData) {
    const D = JSON.parse(demoData.textContent), body = $("#demo-body"), sugs = $("#demo-sugs"), chips = $("#demo-chips");
    const esc = t => t.replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
    let cur = null, busy = false;
    const bubble = (txt, who) => { const b = document.createElement("div"); b.className = "bub " + who; b.innerHTML = esc(txt); body.appendChild(b); body.scrollTop = body.scrollHeight; return b; };
    const reply = async (q, a) => {
      busy = true; $$(".sug", sugs).forEach(s => s.disabled = true);
      bubble(q, "out");
      const t = bubble("", "in"); t.innerHTML = '<span class="typing"><i></i><i></i><i></i></span>';
      let txt = a;
      if (CONFIG.agente && CONFIG.agente.url) {
        try {
          const r = await fetch(CONFIG.agente.url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ negocio: cur, mensaje: q }) });
          txt = (await r.json()).respuesta || a || "…";
        } catch { txt = a || T.sinConexion; }
      } else await new Promise(r => setTimeout(r, reduce ? 0 : 900 + Math.min(a.length * 12, 1400)));
      t.innerHTML = esc(txt); body.scrollTop = body.scrollHeight;
      busy = false; $$(".sug", sugs).forEach(s => s.disabled = !!s.dataset.used);
    };
    const load = k => {
      cur = k; const n = D[k];
      $$(".chip", chips).forEach(c => c.setAttribute("aria-selected", c.dataset.k === k));
      $("#demo-name").textContent = n.nombre; $("#demo-av").textContent = n.nombre[0];
      body.innerHTML = ""; bubble(T.hola(n.nombre), "in");
      sugs.innerHTML = "";
      n.preguntas.forEach(([q, a]) => {
        const b = document.createElement("button"); b.type = "button"; b.className = "sug"; b.textContent = q;
        b.addEventListener("click", () => { if (busy) return; b.dataset.used = 1; reply(q, a); });
        sugs.appendChild(b);
      });
    };
    Object.entries(D).forEach(([k, n]) => {
      const c = document.createElement("button"); c.type = "button"; c.className = "chip"; c.dataset.k = k; c.setAttribute("role", "tab"); c.textContent = n.giro;
      c.addEventListener("click", () => !busy && load(k)); chips.appendChild(c);
    });
    load(Object.keys(D)[0]);
    if (CONFIG.agente && CONFIG.agente.url) {
      const f = $("#demo-form"); f.hidden = false;
      f.addEventListener("submit", e => { e.preventDefault(); const v = $("#demo-in").value.trim(); if (v && !busy) { $("#demo-in").value = ""; reply(v, ""); } });
    }
  }

  // Monolito: se inclina con el cursor; en pantallas táctiles, al hacer scroll
  const stone = $("#stone"), obj = $("#stone-obj");
  if (stone && obj && !reduce) {
    const set = (rx, ry) => {
      obj.style.transform = `rotateX(${rx}deg) rotateY(${ry}deg)`;
      obj.style.setProperty("--sx", (50 + ry * 4) + "%"); obj.style.setProperty("--sy", (40 - rx * 4) + "%");
    };
    if (matchMedia("(hover:hover) and (pointer:fine)").matches) {
      stone.addEventListener("pointermove", e => {
        const r = stone.getBoundingClientRect();
        const x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
        set(-y * 16, x * 20);
      });
      stone.addEventListener("pointerleave", () => set(0, 0));
    } else {
      addEventListener("scroll", () => {
        const r = stone.getBoundingClientRect(), k = (r.top + r.height / 2) / innerHeight - .5;
        if (k > -1 && k < 1) set(k * 10, k * -14);
      }, { passive: true });
    }
  }

  // Mediciones reales de esta página (Navigation Timing). Solo se muestran si el navegador las da.
  const metrics = $("#metrics");
  if (metrics && "performance" in window) addEventListener("load", () => setTimeout(() => {
    const nav = performance.getEntriesByType("navigation")[0];
    if (!nav || !nav.responseStart || location.protocol === "file:") return;
    const load = Math.round(nav.loadEventEnd || performance.now());
    const ttfb = Math.round(nav.responseStart - nav.requestStart);
    const bytes = [nav, ...performance.getEntriesByType("resource")].reduce((s, e) => s + (e.transferSize || 0), 0);
    $("#m-load").textContent = load >= 1000 ? (load / 1000).toFixed(2) + " s" : load + " ms";
    $("#m-ttfb").textContent = ttfb + " ms";
    $("#m-kb").textContent = bytes ? Math.round(bytes / 1024) + " KB" : T.cache;
    metrics.hidden = false;
  }, 50));

  window.TETL = { CONFIG, ext };
})();
