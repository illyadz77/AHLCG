#!/usr/bin/env bash
# =============================================================================
# descargar_arkhamdb.sh
# -----------------------------------------------------------------------------
# Descarga el contenido de ArkhamDB en español (es.arkhamdb.com) a ficheros
# JSON con sangría, fáciles de leer, buscar y comparar.
#
# Se construye PASO A PASO: cada paso se añade, se prueba y se valida antes de
# pasar al siguiente. No se añaden pasos que no se hayan pedido.
#
# -----------------------------------------------------------------------------
# USO
# -----------------------------------------------------------------------------
#   Desde la raíz del repositorio (en el Mac o en Linux):
#
#       bash scripts/descargar_arkhamdb.sh
#
#   Se puede lanzar desde cualquier carpeta: el script calcula la raíz del
#   repositorio a partir de su propia ubicación.
#
# -----------------------------------------------------------------------------
# REQUISITOS
# -----------------------------------------------------------------------------
#   - curl     (viene con macOS).
#   - python3  3.9 o superior. Se usa sólo para dar sangría al JSON con
#              "python3 -m json.tool". Comprobar la versión: python3 --version
#
# -----------------------------------------------------------------------------
# SALIDA
# -----------------------------------------------------------------------------
#   data/arkhamdb/            Carpeta de este script.
#     packs.json              Paso 1: lista de todos los packs (productos).
#
#   La carpeta está en .gitignore: son datos descargados que se pueden volver
#   a generar en cualquier momento lanzando el script.
#
# -----------------------------------------------------------------------------
# NOTAS
# -----------------------------------------------------------------------------
#   - API pública de ArkhamDB: no necesita usuario ni clave. La documentación
#     está en https://es.arkhamdb.com/api/ (en inglés).
#   - Se usa es.arkhamdb.com para tener nombres y textos en español. La misma
#     API en inglés está en arkhamdb.com.
#   - data/raw/ NO se toca: ahí guardan sus descargas scripts/build_db.py y
#     scripts/admin_db.py (por ejemplo data/raw/packs_es.json). Este script
#     escribe sólo en data/arkhamdb/ para no pisarlas.
#   - "python3 -m json.tool" sin opciones escribe las tildes como á. Con
#     --no-ensure-ascii se ven tal cual ("Caja básica").
#   - Cada descarga se guarda primero en un fichero temporal: si falla la red
#     o la respuesta no es JSON válido, el fichero anterior queda intacto.
#   - "set -euo pipefail" hace que el script se pare en el primer error en vez
#     de seguir con datos incompletos.
#
# -----------------------------------------------------------------------------
# CÓMO AÑADIR UN PASO NUEVO
# -----------------------------------------------------------------------------
#   1. Copiar el bloque de un paso existente al final, antes de "Hecho.".
#   2. Numerarlo (PASO 2, PASO 3...) y documentar: qué baja, de qué URL y a
#      qué fichero.
#   3. Usar la función descargar_json URL FICHERO.
#   4. Añadir el fichero nuevo a la lista de SALIDA de esta cabecera y una
#      línea al HISTORIAL.
#
# -----------------------------------------------------------------------------
# HISTORIAL
# -----------------------------------------------------------------------------
#   13-dic-2026  Paso 1: todos los packs con sangría (packs.json).
# =============================================================================

set -euo pipefail

# --- Configuración -----------------------------------------------------------

# Dirección base de la API pública de ArkhamDB en español.
API="https://es.arkhamdb.com/api/public"

# Raíz del repositorio (la carpeta padre de scripts/) y carpeta de salida.
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
SALIDA="$RAIZ/data/arkhamdb"
mkdir -p "$SALIDA"

# --- Utilidades --------------------------------------------------------------

# descargar_json URL FICHERO
#   Descarga URL y la guarda en FICHERO como JSON con sangría de 4 espacios.
#   --fail hace que curl dé error si el servidor responde 404, 500, etc.
#   Si algo falla, borra el temporal y no toca FICHERO.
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

# contar FICHERO
#   Muestra cuántos elementos tiene la lista JSON de FICHERO.
contar() {
    python3 -c 'import json, sys; print(len(json.load(open(sys.argv[1]))))' "$1"
}

# =============================================================================
# PASO 1 · Todos los packs (productos) de ArkhamDB
# -----------------------------------------------------------------------------
#   URL:     https://es.arkhamdb.com/api/public/packs/
#   Fichero: data/arkhamdb/packs.json
#
#   Un "pack" es cada producto publicado: caja básica, expansiones de campaña,
#   paquetes Mitos, mazos de investigador, escenarios independientes...
#   Es una lista; cada elemento tiene estos campos:
#
#     name            Nombre en español ("Caja básica").
#     code            Código corto que usa toda la API ("core", "core_2026",
#                     "cob"...). Es el que se usará para pedir las cartas.
#     id              Número interno de ArkhamDB.
#     chapter         1 = Capítulo 1 (juego original), 2 = Capítulo 2
#                     (caja de 2026 en adelante). Puede ir vacío.
#     cycle_position  Número del ciclo al que pertenece (core_2026 = 12, cob = 13).
#     position        Orden del pack dentro de su ciclo.
#     available       Fecha de publicación (AAAA-MM-DD).
#     known           Cartas que ArkhamDB tiene ya cargadas de ese pack.
#     total           Cartas que tiene el producto completo. En productos aún
#                     sin publicar del todo, known < total.
#     replaced        true si el pack se ha sustituido por una reedición.
#     reprint_packs   Packs que lo reeditan.
#     reprint_type    Tipo de reedición: "player" (cartas de jugador) o
#                     "campaign" (cartas de campaña). Vacío si no hay.
#     url             Página del pack en ArkhamDB.
#
#   Resultado esperado (13-dic-2026): 116 packs.
# =============================================================================
echo "Paso 1: descargando la lista de packs..."
descargar_json "$API/packs/" "$SALIDA/packs.json"
echo "  -> $SALIDA/packs.json ($(contar "$SALIDA/packs.json") packs)"

# -----------------------------------------------------------------------------
# Los pasos siguientes se añadirán aquí (PASO 2, PASO 3...) cuando se validen.
# -----------------------------------------------------------------------------

echo "Hecho."
