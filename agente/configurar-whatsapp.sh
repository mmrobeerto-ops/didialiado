#!/usr/bin/env bash
# Conecta el WhatsApp de Gaxi (663 148 5878) y la clave de Claude al agente del servidor.
# Uso (como root):  bash /opt/sitios/didialiado/agente/configurar-whatsapp.sh
# Las claves se escriben sin mostrarse en pantalla y quedan solo en agente/.env (permiso 600).
# Si dejas un dato vacío (Enter), se conserva el que ya estaba.
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
ENV="$DIR/.env"
[ -f "$ENV" ] || { echo "Primero corre: bash $DIR/instalar-servidor.sh"; exit 1; }

poner() {  # poner CLAVE valor  → reemplaza o agrega la línea en .env sin romper caracteres especiales
  python3 - "$ENV" "$1" "$2" <<'PY'
import sys
ruta, k, v = sys.argv[1:4]
lineas = open(ruta).read().splitlines()
lineas = [l for l in lineas if not l.startswith(k + "=")] + [f"{k}={v}"]
open(ruta, "w").write("\n".join(lineas) + "\n")
PY
}
actual() { grep "^$1=" "$ENV" | tail -1 | cut -d= -f2- || true; }
secreto() {  # secreto CLAVE "Texto"
  local v; read -r -s -p "$2 (Enter = dejar igual): " v; echo
  [ -n "$v" ] && poner "$1" "$v" || true
}
dato() {  # dato CLAVE "Texto" valor_por_defecto
  local v def="${3:-$(actual "$1")}"; read -r -p "$2 [$def]: " v
  poner "$1" "${v:-$def}"
}

echo "== WhatsApp de Gaxi: 663 148 5878"
echo "   1) 360dialog  (recomendado para Coexistence: sigues usando WhatsApp Business en el celular)"
echo "   2) Meta Cloud API directo"
read -r -p "Proveedor [1]: " op
if [ "${op:-1}" = "2" ]; then
  poner WA_PROVIDER meta
  secreto WA_TOKEN "Token permanente de Meta (usuario del sistema)"
  dato WA_PHONE_NUMBER_ID "Phone number ID del 663 148 5878" ""
  secreto WA_APP_SECRET "App secret de la app de Meta"
else
  poner WA_PROVIDER 360dialog
  secreto WA_TOKEN "API key de 360dialog"
fi

echo "== Claude (console.anthropic.com → API keys)"
secreto ANTHROPIC_API_KEY "Clave de API de Anthropic"

echo "== Avisos al asesor"
dato ASESOR_TEL "Celular de Jesús para avisos" "6644512083"

poner MOCK_LLM 0
[ -n "$(actual WA_VERIFY_TOKEN)" ] || poner WA_VERIFY_TOKEN "$(python3 -c 'import secrets;print(secrets.token_urlsafe(18))')"
[ -n "$(actual WA_WEBHOOK_KEY)" ] || poner WA_WEBHOOK_KEY "$(python3 -c 'import secrets;print(secrets.token_urlsafe(18))')"
chmod 600 "$ENV"

systemctl restart agente-zona-este
for i in $(seq 1 20); do curl -fsS http://127.0.0.1:8000/ >/dev/null 2>&1 && break; sleep 1; done

echo
echo "== Revisión"
for k in WA_PROVIDER WA_TOKEN WA_PHONE_NUMBER_ID WA_APP_SECRET ANTHROPIC_API_KEY ASESOR_TEL; do
  v="$(actual $k)"; if [ -z "$v" ]; then estado="(vacío)"; elif [[ $k == WA_PROVIDER || $k == ASESOR_TEL || $k == WA_PHONE_NUMBER_ID ]]; then estado="$v"; else estado="✔ guardada"; fi
  printf "   %-20s %s\n" "$k" "$estado"
done
systemctl is-active --quiet agente-zona-este && echo "   Agente: activo ✔" || echo "   Agente: NO arrancó → journalctl -u agente-zona-este -n 30"
URL_WH="https://didialiadotijuana.com/webhook?k=$(actual WA_WEBHOOK_KEY)"
if [ "$(actual WA_PROVIDER)" = "360dialog" ] && [ -n "$(actual WA_TOKEN)" ]; then
  echo
  echo "== Registrando el webhook en 360dialog"
  if curl -fsS -X POST https://waba-v2.360dialog.io/v1/configs/webhook \
       -H "D360-API-KEY: $(actual WA_TOKEN)" -H "Content-Type: application/json" \
       -d "{\"url\": \"$URL_WH\"}" >/dev/null; then
    echo "   Webhook registrado ✔"
  else
    echo "   No se pudo registrar solo. Ponlo a mano en el panel de 360dialog (dato de abajo)."
  fi
fi
echo
echo "== Datos para el webhook (cópialos en 360dialog o en Meta)"
echo "   URL del webhook:  $URL_WH"
echo "   Verify token:     $(actual WA_VERIFY_TOKEN)   (solo lo pide Meta)"
