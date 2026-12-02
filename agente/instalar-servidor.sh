#!/usr/bin/env bash
# Instala o actualiza el agente en el servidor Ubuntu donde nginx ya sirve la página.
# Uso (como root):  bash /opt/sitios/didialiado/agente/instalar-servidor.sh
# Se puede correr las veces que sea: no borra la base de datos, las fotos ni el .env.
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"           # .../didialiado/agente
DATOS=/var/lib/zona-este
SITIO=/etc/nginx/sites-enabled/sitio-didialiado.conf
SNIP=/etc/nginx/snippets/agente-zona-este.conf
PUERTO=8000

echo "== 1/5 Paquetes de Python"
apt-get install -y -qq python3-venv >/dev/null
python3 -m venv "$DIR/.venv"
"$DIR/.venv/bin/pip" install -q --upgrade pip
"$DIR/.venv/bin/pip" install -q -r "$DIR/requirements.txt"

echo "== 2/5 Datos y configuración"
mkdir -p "$DATOS/fotos_equipo"
if [ ! -f "$DIR/.env" ]; then
  CLAVE=$(python3 -c "import secrets;print(secrets.token_urlsafe(18))")
  cat > "$DIR/.env" <<EOF
ADMIN_KEY=$CLAVE
DB_PATH=$DATOS/zona_este.db
FOTOS_DIR=$DATOS/fotos_equipo
ORIGENES_WEB=https://didialiadotijuana.com,https://www.didialiadotijuana.com
TZ_NEGOCIO=America/Tijuana
REGISTRO_URL=https://d.didiglobal.com/jesus
WA_VERIFY_TOKEN=$(python3 -c "import secrets;print(secrets.token_urlsafe(18))")
EOF
  chmod 600 "$DIR/.env"
  echo "   Se creó $DIR/.env"
fi

echo "== 3/5 Servicio (arranca solo al prender el servidor)"
cat > /etc/systemd/system/agente-zona-este.service <<EOF
[Unit]
Description=Agente Aliado Zona Este
After=network.target

[Service]
WorkingDirectory=$DIR
EnvironmentFile=$DIR/.env
ExecStart=$DIR/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port $PUERTO --proxy-headers --forwarded-allow-ips 127.0.0.1
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable -q agente-zona-este
systemctl restart agente-zona-este

echo "== 4/5 nginx: /api/, /admin/ y /webhook van al agente"
cat > "$SNIP" <<EOF
location ^~ /api/ {
    proxy_pass http://127.0.0.1:$PUERTO;
    proxy_set_header Host \$host;
    proxy_set_header X-Forwarded-For \$remote_addr;
    proxy_set_header X-Forwarded-Proto \$scheme;
    client_max_body_size 10m;
}
location = /webhook {
    proxy_pass http://127.0.0.1:$PUERTO;
    proxy_set_header Host \$host;
    proxy_set_header X-Forwarded-For \$remote_addr;
    client_max_body_size 5m;
}
location ^~ /admin/ {
    proxy_pass http://127.0.0.1:$PUERTO;
    proxy_set_header Host \$host;
    proxy_set_header X-Forwarded-For \$remote_addr;
    client_max_body_size 20m;
}
EOF
if ! grep -q "agente-zona-este.conf" "$SITIO"; then
  cp "$SITIO" "/root/sitio-didialiado.conf.$(date +%Y%m%d%H%M%S).respaldo"
  # va dentro del bloque que sirve la página (el que tiene "root .../docs;")
  sed -i "0,/root \/opt\/sitios\/didialiado\/docs;/s//&\n    include snippets\/agente-zona-este.conf;/" "$SITIO"
fi
if nginx -t 2>/dev/null; then
  systemctl reload nginx
else
  echo "   nginx -t falló: se restaura el respaldo"
  cp "$(ls -t /root/sitio-didialiado.conf.*.respaldo | head -1)" "$SITIO"
  nginx -t && systemctl reload nginx
  exit 1
fi

echo "== 5/5 Prueba"
for i in $(seq 1 20); do curl -fsS "http://127.0.0.1:$PUERTO/" >/dev/null 2>&1 && break; sleep 1; done
curl -fsS "http://127.0.0.1:$PUERTO/" && echo || { echo "   El agente no arrancó. Revisa: journalctl -u agente-zona-este -n 30"; }
curl -fsS "https://didialiadotijuana.com/api/equipo" && echo "   /api/equipo responde ✔"
echo
echo "Listo. Tu clave del panel (https://didialiadotijuana.com/admin-equipo.html):"
grep '^ADMIN_KEY=' "$DIR/.env" | cut -d= -f2-
