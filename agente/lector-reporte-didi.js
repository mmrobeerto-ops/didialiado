/* Lector del Dashboard semanal de DiDi Aliado (formato "Dashboard ___ Wxx ___ TIJ").
   Devuelve solo lo que el panel necesita. La CURP se ignora y no se guarda. */
function leerReporteDiDi(wb, XLSX) {
  const hoja = pref => wb.SheetNames.find(n => n.toLowerCase().startsWith(pref.toLowerCase()));
  const filas = nombre => {
    if (!nombre) return [];
    const m = XLSX.utils.sheet_to_json(wb.Sheets[nombre], { header: 1, raw: true, defval: null });
    const i = m.findIndex(r => r.some(c => String(c).trim().toLowerCase() === "id conductor"));
    if (i < 0) return [];
    const hdr = m[i].map(c => (c == null ? "" : String(c).trim().toLowerCase()));
    return m.slice(i + 1).map(r => { const o = {}; hdr.forEach((h, j) => { if (h) o[h] = r[j]; }); return o; })
            .filter(o => Object.values(o).some(v => v != null && v !== "null" && v !== ""));
  };
  const v = x => (x == null || x === "null" ? null : x);
  const n = x => { const f = parseFloat(v(x)); return isNaN(f) ? 0 : f; };
  const fecha = x => {
    x = v(x); if (x == null) return null;
    if (typeof x === "number") { const d = XLSX.SSF.parse_date_code(x); return `${d.y}-${String(d.m).padStart(2,"0")}-${String(d.d).padStart(2,"0")}`; }
    if (x instanceof Date) return x.toISOString().slice(0, 10);
    const s = String(x).slice(0, 10); return /^\d{4}-\d{2}-\d{2}$/.test(s) ? s : null;
  };
  const nombre = s => String(v(s) || "Sin nombre").toLowerCase().replace(/\s+/g, " ").trim().replace(/(^|\s)\S/g, c => c.toUpperCase());
  const tel = s => { const d = String(v(s) || "").replace(/\D/g, ""); return d.length >= 10 ? d.slice(-10) : ""; };

  // General: fecha de corte y metas de la semana
  const out = { corte: null, kpis: [], conductores: [], interesados: [] };
  const g = hoja("General");
  if (g) {
    const m = XLSX.utils.sheet_to_json(wb.Sheets[g], { header: 1, raw: true, defval: null });
    m.forEach(r => {
      const i = r.findIndex(c => typeof c === "string" && c.toLowerCase().includes("data hasta"));
      if (i >= 0) out.corte = fecha(r[i + 1]);
      const t = r.find(c => typeof c === "string" && c.length > 12 && !c.toLowerCase().includes("data hasta"));
      const nums = r.filter(c => typeof c === "number");
      if (t && nums.length >= 3 && !/^actual$/i.test(t)) out.kpis.push({ nombre: t.trim(), actual: nums[0], meta: nums[1], cumplimiento: nums[2], peso: nums[3] ?? null });
      if (t && /total cumplimiento/i.test(t) && nums.length) out.total = nums[nums.length - 1];
    });
    out.kpis = out.kpis.filter(k => !/total cumplimiento/i.test(k.nombre));
  }

  // Conductores: nuevos (Productividad) y recuperados (Recuperación)
  const add = (r, origen) => {
    const est = String(v(r["estatus conductor"]) || v(r["status del driver"]) || "");
    if (/otra ciudad/i.test(est)) return;
    out.conductores.push({
      id: String(v(r["id conductor"]) || ""), nombre: nombre(r["nombre"]), tel: tel(r["celular"]),
      origen, estatus: est, viajesSemana: n(r["viajes totales de la semana"]), ingresoSemana: n(r["ingreso por viajes"]),
      horasSemana: n(r["tiempo de conexión"]), ultimoViaje: fecha(r["fecha de ultimo viaje"]),
      primerViaje: fecha(r["fecha del primer viaje"]), regreso: fecha(r["fecha de regreso"]), promocion: v(r["promoción activa"]) || v(r["recompensa activa"])
    });
  };
  filas(hoja("Productividad")).forEach(r => add(r, "Nuevo"));
  filas(hoja("Recuperación") || hoja("Recuperacion")).forEach(r => add(r, "Recuperado"));

  // Interesados en proceso (Conversión)
  const etapa = s => /primer viaje/i.test(s) ? 3 : /listo para conducir/i.test(s) ? 2 : 1;
  filas(hoja("Conversi")).forEach(r => {
    if (v(r["id conductor"]) == null && v(r["nombre"]) == null) return; // filas sin datos (solo CURP)
    out.interesados.push({ id: String(v(r["id conductor"]) || ""), nombre: nombre(r["nombre"]), tel: tel(r["celular"]),
      auto: String(v(r["rol"]) || "Sin dato"), estatus: String(v(r["estatus"]) || ""), etapa: etapa(String(v(r["estatus"]) || "")),
      docs: { ine: v(r["status ine"]), licencia: v(r["status licencia"]), tarjeta: v(r["status tarjeta de circ."]), foto: v(r["foto de perfil"]) } });
  });
  return out;
}
if (typeof module !== "undefined") module.exports = leerReporteDiDi;
