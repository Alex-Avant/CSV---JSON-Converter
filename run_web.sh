#!/data/data/com.termux/files/usr/bin/bash
# Lanza la interfaz web de csv2json y abre el navegador.
cd "$(dirname "$0")" || exit 1
echo "Iniciando csv2json en http://127.0.0.1:5000 ..."
exec python3 -m csv2json.server --open-browser "$@"
