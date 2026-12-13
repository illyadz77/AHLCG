#!/usr/bin/env bash
# =============================================================================
# descargar_arkhamdb.sh
#
# Descarga el contenido de ArkhamDB en español (es.arkhamdb.com) a ficheros
# JSON con sangría, listos para leer o comparar.
#
# El script se organiza en pasos numerados. Cada paso es independiente y se
# irán añadiendo más (cartas por pack, etc.) a medida que se necesiten.
#
# Uso (desde la raíz del repositorio, en macOS o Linux):
#   bash scripts/descargar_arkhamdb.sh
#
# Requisitos: curl y python3 3.9 o superior (python3 -m json.tool da la
# sangría; --no-ensure-ascii deja las tildes y la ñ legibles).
#
# Salida: data/arkhamdb/  (aparte de data/raw/, que usan build_db.py y
# admin_db.py, para no pisar sus ficheros).
# =============================================================================

set -euo pipefail

# --- Configuración -----------------------------------------------------------

# Dirección base de la API pública de ArkhamDB en español.
API="https://es.arkhamdb.com/api/public"

# Carpeta de salida, relativa a la raíz del repositorio (sea cual sea la
# carpeta desde la que se lance el script).
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
SALIDA="$RAIZ/data/arkhamdb"
mkdir -p "$SALIDA"

# --- Utilidades --------------------------------------------------------------

# descargar_json URL FICHERO
# Descarga URL y la guarda en FICHERO como JSON con sangría.
# Si la descarga o el JSON fallan, no deja un fichero a medias.
descargar_json() {
    local url="$1" fichero="$2" tmp
    tmp="$(mktemp)"
    if curl -sS --fail "$url" | python3 -m json.tool --no-ensure-ascii > "$tmp"; then
        mv "$tmp" "$fichero"
    else
        rm -f "$tmp"
        echo "ERROR: no se pudo descargar $url" >&2
        return 1
    fi
}

# =============================================================================
# PASO 1 · Todos los packs (productos) de ArkhamDB
#   Fuente: $API/packs/
#   Fichero: data/arkhamdb/packs.json
# =============================================================================
echo "Paso 1: descargando la lista de packs..."
descargar_json "$API/packs/" "$SALIDA/packs.json"
echo "  -> $SALIDA/packs.json ($(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))))' "$SALIDA/packs.json") packs)"

# -----------------------------------------------------------------------------
# Los pasos siguientes se añadirán aquí (PASO 2, PASO 3...).
# -----------------------------------------------------------------------------

echo "Hecho."
