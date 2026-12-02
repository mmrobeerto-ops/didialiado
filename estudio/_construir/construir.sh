#!/usr/bin/env bash
# Regenera todas las páginas de Tetl Digital (español e inglés).
# Uso: bash estudio/_construir/construir.sh
set -e
cd "$(dirname "$0")"
python3 portada.py
python3 caso_bigs.py      # también regenera el caso de Aliado
python3 i18n.py           # crea estudio/en/ y llena el botón ES/EN
