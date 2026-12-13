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
#   Sin argumentos ejecuta todos los pasos. Para lanzar sólo algunos, se
#   indican sus números:
#
#       bash scripts/descargar_arkhamdb.sh 3       # sólo el paso 3
#       bash scripts/descargar_arkhamdb.sh 1 2     # pasos 1 y 2
#
#   El paso 3 necesita que antes se haya hecho el paso 2 (lee sus ficheros).
#   El paso 5 sólo comprueba: no descarga nada.
#
#   Variables de entorno opcionales (se ponen delante del comando):
#
#     AHLCG_IMAGENES=/ruta        Carpeta donde se guardan las imágenes del
#                                 paso 3 (y la que revisa el paso 5). Por
#                                 defecto, servidor/imagenes si existe (así
#                                 está en Cerberus) y si no images/cards.
#     AHLCG_TODOS_LOS_PACKS=1     El paso 3 baja TODOS los packs de packs.json
#                                 en vez de sólo las líneas sin comentar.
#
#   Ejemplo en Cerberus (todas las imágenes al volumen del servidor):
#
#       AHLCG_IMAGENES=servidor/imagenes AHLCG_TODOS_LOS_PACKS=1 \
#           bash scripts/descargar_arkhamdb.sh
#
#   Para dejarlo en segundo plano con un log, ver docs/descarga-cerberus.md.
#
# -----------------------------------------------------------------------------
# REQUISITOS
# -----------------------------------------------------------------------------
#   - curl     (viene con macOS).
#   - git      (sólo para el paso 4).
#   - python3  3.9 o superior. Se usa sólo para dar sangría al JSON con
#              "python3 -m json.tool". Comprobar la versión: python3 --version
#
# -----------------------------------------------------------------------------
# SALIDA
# -----------------------------------------------------------------------------
#   data/arkhamdb/            Carpeta de este script.
#     packs.json              Paso 1: lista de todos los packs (productos).
#     cartas/<code>.json      Paso 2: todas las cartas de cada pack, un fichero
#                             por pack (cartas/core.json, cartas/cob.json...).
#
#   images/cards/<code>/      Paso 3: imágenes de las cartas, una carpeta por
#                             pack (images/cards/core/01001.png, 01001b.png...).
#                             Estas subcarpetas también están en .gitignore.
#                             Las imágenes que ya están en images/cards/ (sin
#                             subcarpeta) son las que usa build_db.py: no se
#                             tocan.
#
#   data/arkhamdb/json-data/  Paso 4: copia del repositorio arkhamdb-json-data
#                             (fuente de datos de ArkhamDB, con traducciones).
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
#   13-dic-2026  Paso 2: cartas de cada pack, un JSON por pack (cartas/).
#   13-dic-2026  Paso 3: imágenes de cada pack en images/cards/<code>/.
#                Argumentos para lanzar sólo algunos pasos.
#   13-dic-2026  Paso 4: clonar/actualizar arkhamdb-json-data (json-data/).
#   13-dic-2026  Paso 3: respaldo de arkham.build para las imágenes que
#                ArkhamDB no tiene, y caras enlazadas.
#                Paso 5: comprobar que están todas las imágenes.
#                Variables AHLCG_IMAGENES y AHLCG_TODOS_LOS_PACKS; permisos
#                de lectura para todos al terminar el paso 3 (umask 027).
# =============================================================================

set -euo pipefail

# --- Configuración -----------------------------------------------------------

# Dirección base de la API pública de ArkhamDB en español.
API="https://es.arkhamdb.com/api/public"

# Raíz del repositorio (la carpeta padre de scripts/) y carpeta de salida.
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
SALIDA="$RAIZ/data/arkhamdb"
mkdir -p "$SALIDA"

# Pasos que se ejecutan: los que se pasen como argumentos o, si no se pasa
# ninguno, todos.
PASOS="${*:-1 2 3 4 5}"

# Carpeta de las imágenes (paso 3 y 5): AHLCG_IMAGENES o, si no se indica,
# servidor/imagenes si existe (Cerberus) y si no images/cards. Si es relativa,
# se toma desde la raíz del repositorio.
if [ -n "${AHLCG_IMAGENES:-}" ]; then
    IMAGENES="$AHLCG_IMAGENES"
elif [ -d "$RAIZ/servidor/imagenes" ]; then
    IMAGENES="servidor/imagenes"
else
    IMAGENES="images/cards"
fi
[[ "$IMAGENES" = /* ]] || IMAGENES="$RAIZ/$IMAGENES"

# 1 = el paso 3 baja todos los packs; 0 = sólo las líneas sin comentar.
TODOS_LOS_PACKS="${AHLCG_TODOS_LOS_PACKS:-0}"

# lista_packs
#   Escribe los códigos de pack de packs.json, uno por línea.
lista_packs() {
    python3 -c 'import json, sys; print("\n".join(p["code"] for p in json.load(open(sys.argv[1]))))' "$SALIDA/packs.json"
}

# quiere_paso N
#   Devuelve "sí" (0) si el paso N está en la lista PASOS.
quiere_paso() {
    [[ " $PASOS " == *" $1 "* ]]
}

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
if quiere_paso 1; then
echo "Paso 1: descargando la lista de packs..."
descargar_json "$API/packs/" "$SALIDA/packs.json"
echo "  -> $SALIDA/packs.json ($(contar "$SALIDA/packs.json") packs)"
fi

# =============================================================================
# PASO 2 · Todas las cartas de cada pack, un fichero por pack
# -----------------------------------------------------------------------------
#   URL:     https://es.arkhamdb.com/api/public/cards/<code>
#   Fichero: data/arkhamdb/cartas/<code>.json
#
#   Lee los códigos de pack ("code") de packs.json (paso 1) y hace una llamada
#   curl por cada uno. Así, cuando ArkhamDB publique un pack nuevo, basta con
#   volver a lanzar el script: el paso 1 lo trae y el paso 2 baja sus cartas.
#
#   Cada fichero es una lista con todas las cartas del pack: de jugador y de
#   encuentro (la API ya incluye las de encuentro sin pedir nada más). Algunos
#   campos útiles de cada carta:
#
#     code            Código de la carta ("01001", "12001"...).
#     name            Nombre (en español si ArkhamDB tiene la traducción).
#     type_code       Tipo: investigator, asset, event, skill, treachery,
#                     enemy, location, act, agenda, scenario...
#     faction_code    Clase: guardian, seeker, rogue, mystic, survivor,
#                     neutral, mythos.
#     xp              Nivel (experiencia).
#     text            Texto de reglas de la carta.
#     encounter_code  Conjunto de encuentros (sólo cartas de encuentro).
#     quantity        Copias de la carta en el producto.
#     imagesrc        Ruta de la imagen en arkhamdb.com, si la hay.
#
#   Notas:
#   - Packs sin traducir en es.arkhamdb.com (por ejemplo cob, Vástagos de la
#     sangre, a 13-dic-2026) salen con nombres y textos en inglés.
#   - Packs que ArkhamDB aún no ha cargado (known = 0) dan una lista vacía [].
#   - Entre llamada y llamada se espera medio segundo para no saturar el
#     servidor de ArkhamDB (116 packs, unos 2-3 minutos en total).
#   - Si falla un pack, se avisa y se sigue con el siguiente; al final se
#     listan los que han fallado para volver a lanzar el script.
#
#   Resultado esperado (13-dic-2026): 116 ficheros en data/arkhamdb/cartas/.
# =============================================================================
if quiere_paso 2; then
echo "Paso 2: descargando las cartas de cada pack..."
mkdir -p "$SALIDA/cartas"

# Lista de códigos de pack, uno por línea, en el orden de packs.json.
CODIGOS="$(python3 -c 'import json, sys; print("\n".join(p["code"] for p in json.load(open(sys.argv[1]))))' "$SALIDA/packs.json")"

TOTAL="$(echo "$CODIGOS" | wc -l | tr -d ' ')"
N=0
FALLOS=()
for CODE in $CODIGOS; do
    N=$((N + 1))
    if descargar_json "$API/cards/$CODE" "$SALIDA/cartas/$CODE.json"; then
        echo "  [$N/$TOTAL] $CODE: $(contar "$SALIDA/cartas/$CODE.json") cartas"
    else
        FALLOS+=("$CODE")
    fi
    sleep 0.5
done

if [ ${#FALLOS[@]} -gt 0 ]; then
    echo "  AVISO: fallaron ${#FALLOS[@]} packs: ${FALLOS[*]}" >&2
    echo "  Vuelve a lanzar el script para reintentarlo." >&2
fi
echo "  -> $SALIDA/cartas/ ($(ls "$SALIDA/cartas" | wc -l | tr -d ' ') ficheros)"
fi

# =============================================================================
# PASO 3 · Imágenes de las cartas, una carpeta por pack
# -----------------------------------------------------------------------------
#   Origen:  https://arkhamdb.com/bundles/cards/<fichero>.png
#   Destino: images/cards/<code>/<fichero>.png
#            (o $AHLCG_IMAGENES/<code>/<fichero>.png si se indica)
#
#   Para cada pack lee data/arkhamdb/cartas/<code>.json (paso 2) y baja las
#   imágenes que indican los campos de cada carta:
#
#     imagesrc        Anverso  (por ejemplo /bundles/cards/01001.png).
#     backimagesrc    Reverso, sólo en cartas con dos caras
#                     (investigadores, lugares, actos, plan...): 01001b.png.
#
#   Notas:
#   - NO SE REPITEN DESCARGAS: si la imagen ya existe (y no está vacía), se
#     salta. Se puede lanzar el paso las veces que haga falta; sólo baja lo
#     que falte. Para forzar que se baje otra vez, borrar el fichero o la
#     carpeta del pack.
#   - Las imágenes de ArkhamDB están en inglés (no hay escaneos en español).
#   - Hay cartas sin imagen en ArkhamDB (sin imagesrc), sobre todo en packs
#     recientes como cob, y caras enlazadas o reversos que ArkhamDB no tiene.
#     Esas se bajan de arkham.build (cdn.arkham.build/optimized/<code>.webp y
#     <code>b.webp para el reverso). Si arkham.build tampoco la tiene (404),
#     se cuenta como "no disponible", no como fallo.
#   - Las caras enlazadas (linked_card, p. ej. 01121b dentro de 01121a)
#     también se bajan.
#   - Cada imagen ocupa unos 250 KB: la caja básica (core) son unos 90 MB.
#     Todos los packs juntos son varios GB; por eso van pack a pack.
#   - Pausa de 0,2 s entre imágenes para no saturar el servidor.
#   - Cada imagen se baja a un temporal y sólo se mueve a su sitio si la
#     descarga termina bien: no quedan imágenes a medias.
#   - Al terminar se da permiso de lectura a todos (chmod -R a+rX), porque en
#     Cerberus la umask 027 deja los ficheros sin lectura para el contenedor.
#
#   CÓMO USARLO
#   Abajo hay una llamada por pack, en el orden de packs.json. Sólo está
#   activa la de core; las demás están comentadas. Para bajar otro pack,
#   quitar el "#" del principio de su línea.
#   Con AHLCG_TODOS_LOS_PACKS=1 se ignoran estas líneas y se bajan todos los
#   packs de packs.json, en su orden.
#   Si ArkhamDB publica un pack nuevo, añadir su línea a mano (el código
#   está en el campo "code" de packs.json).
# =============================================================================

# Servidores de las imágenes (la carpeta es $IMAGENES, arriba).
IMG_SERVIDOR="https://arkhamdb.com"
IMG_RESPALDO="https://cdn.arkham.build/optimized"

# imagenes_de_pack JSON
#   Escribe, una por línea, las imágenes de las cartas del pack separadas por
#   tabuladores: URL, nombre del fichero y origen (arkhamdb o arkham.build).
#   Lo usan el paso 3 (para bajarlas) y el paso 5 (para comprobarlas).
imagenes_de_pack() {
    python3 - "$1" "$IMG_SERVIDOR" "$IMG_RESPALDO" <<'PY'
import json, os, sys

fichero, servidor, respaldo = sys.argv[1:4]
cartas = []
for c in json.load(open(fichero)):
    cartas.append(c)
    if c.get("linked_card"):          # cara enlazada (01121a -> 01121b)
        cartas.append(c["linked_card"])
vistos = set()
for c in cartas:
    code = c["code"]
    caras = [(c.get("imagesrc"), code + ".webp")]
    # reverso: el de ArkhamDB o, en cartas de dos caras, el de arkham.build
    if c.get("backimagesrc") or c.get("double_sided") or c.get("type_code") == "investigator":
        caras.append((c.get("backimagesrc"), code + "b.webp"))
    for src, alternativa in caras:
        if src:
            url, nombre, origen = servidor + src, os.path.basename(src), "arkhamdb"
        else:
            url, nombre, origen = f"{respaldo}/{alternativa}", alternativa, "arkham.build"
        if nombre not in vistos:
            vistos.add(nombre)
            print(f"{url}\t{nombre}\t{origen}")
PY
}

# descargar_imagenes_pack CODE
#   Baja las imágenes (anverso y reverso) de todas las cartas del pack CODE a
#   $IMAGENES/CODE/, saltando las que ya existen.
descargar_imagenes_pack() {
    local code="$1" json="$SALIDA/cartas/$1.json" carpeta="$IMAGENES/$1"
    local url nombre origen destino tmp http nuevas=0 ya=0 fallos=0 nodisp=0

    if [ ! -f "$json" ]; then
        echo "  $code: falta $json (ejecuta antes el paso 2)" >&2
        return 0
    fi
    mkdir -p "$carpeta"

    while IFS=$'\t' read -r url nombre origen; do
        destino="$carpeta/$nombre"
        if [ -s "$destino" ]; then
            ya=$((ya + 1))
            continue
        fi
        tmp="$(mktemp)"
        http="$(curl -sS -o "$tmp" -w '%{http_code}' "$url" || true)"
        if [ "$http" = 200 ] && [ -s "$tmp" ]; then
            chmod 644 "$tmp"   # mktemp crea el fichero sólo legible por el usuario
            mv "$tmp" "$destino"
            nuevas=$((nuevas + 1))
        elif [ "$http" = 404 ] && [ "$origen" = arkham.build ]; then
            rm -f "$tmp"
            nodisp=$((nodisp + 1))  # ni ArkhamDB ni arkham.build la tienen
        else
            rm -f "$tmp"
            echo "    ERROR ($http): no se pudo bajar $url" >&2
            fallos=$((fallos + 1))
        fi
        sleep 0.2
    done < <(imagenes_de_pack "$json")

    echo "  $code: $nuevas nuevas, $ya ya estaban, $fallos fallos, $nodisp no disponibles"
}

if quiere_paso 3; then
echo "Paso 3: descargando imágenes de cartas por pack en $IMAGENES ..."

if [ "$TODOS_LOS_PACKS" = 1 ]; then
    for CODE in $(lista_packs); do
        descargar_imagenes_pack "$CODE"
    done
else
descargar_imagenes_pack core                    # Caja básica
# descargar_imagenes_pack cotr                    # La maldición del rougarou
# descargar_imagenes_pack coh                     # Carnevale de horrores
# descargar_imagenes_pack promo                   # Promo
# descargar_imagenes_pack dwl                     # El legado de Dunwich
# descargar_imagenes_pack tmm                     # El museo Miskatonic
# descargar_imagenes_pack tece                    # El Essex County Express
# descargar_imagenes_pack bota                    # Sangre en el altar
# descargar_imagenes_pack uau                     # Invisibles y sin dimensión
# descargar_imagenes_pack wda                     # Donde aguarda la perdición
# descargar_imagenes_pack litas                   # Perdidos en el tiempo y el espacio
# descargar_imagenes_pack ptc                     # El camino a Carcosa
# descargar_imagenes_pack books                   # Libros
# descargar_imagenes_pack hoth                    # Hour of the Huntress
# descargar_imagenes_pack eotp                    # Ecos del pasado
# descargar_imagenes_pack tuo                     # El juramento inconfesable
# descargar_imagenes_pack iotv                    # Ire of the Void
# descargar_imagenes_pack apot                    # El fantasma de la verdad
# descargar_imagenes_pack tpm                     # La máscara pálida
# descargar_imagenes_pack bsr                     # Surgen estrellas negras
# descargar_imagenes_pack tdor                    # La endecha de la razón
# descargar_imagenes_pack dca                     # Penumbrosa Carcosa
# descargar_imagenes_pack tftbw                   # Para combatir el Viento Negro
# descargar_imagenes_pack tfa                     # La era olvidada
# descargar_imagenes_pack lol                     # Los laberintos de la demencia
# descargar_imagenes_pack tdg                     # The Deep Gate
# descargar_imagenes_pack tof                     # Los hilos del destino
# descargar_imagenes_pack rtnotz                  # Regreso a La noche de la fanática
# descargar_imagenes_pack tbb                     # El límite del otro lado
# descargar_imagenes_pack hote                    # El corazón de los ancianos
# descargar_imagenes_pack tcoa                    # La Ciudad de los Archivos
# descargar_imagenes_pack tdoy                    # Las profundidades de Yoth
# descargar_imagenes_pack sha                     # Eones destrozados
# descargar_imagenes_pack guardians               # Guardianes del abismo
# descargar_imagenes_pack rtdwl                   # Regreso a El legado de Dunwich
# descargar_imagenes_pack tcu                     # El círculo roto
# descargar_imagenes_pack tsn                     # El nombre secreto
# descargar_imagenes_pack wos                     # La paga del pecado
# descargar_imagenes_pack fgg                     # Por el bien común
# descargar_imagenes_pack uad                     # Unión y desilusión
# descargar_imagenes_pack icc                     # En las garras del caos
# descargar_imagenes_pack bbt                     # Ante el trono negro
# descargar_imagenes_pack rtptc                   # Regreso a El camino a Carcosa
# descargar_imagenes_pack tde                     # Los devoradores de sueños
# descargar_imagenes_pack hotel                   # Asesinato en el hotel Excelsior
# descargar_imagenes_pack sfk                     # La búsqueda de Kadath
# descargar_imagenes_pack tsh                     # Mil formas de horror
# descargar_imagenes_pack dsm                     # El lado oscuro de la luna
# descargar_imagenes_pack pnr                     # Punto sin retorno
# descargar_imagenes_pack wgd                     # Donde moran los dioses
# descargar_imagenes_pack rod                     # Lee o muere
# descargar_imagenes_pack woc                     # Tejedora del cosmos
# descargar_imagenes_pack bob                     # Blood of Baalshandor
# descargar_imagenes_pack blob                    # La masa que lo devoraba todo
# descargar_imagenes_pack wog                     # La guerra de los Dioses Exteriores
# descargar_imagenes_pack rttfa                   # Regreso a La era olvidada
# descargar_imagenes_pack aon                     # Todo o nada
# descargar_imagenes_pack nat                     # Nathaniel Cho
# descargar_imagenes_pack har                     # Harvey Walters
# descargar_imagenes_pack win                     # Winifred Habbamock
# descargar_imagenes_pack jac                     # Jacqueline Fine
# descargar_imagenes_pack ste                     # Stella Clark
# descargar_imagenes_pack rcore                   # Caja básica. Edición revisada
# descargar_imagenes_pack tic                     # La conspiración de Innsmouth
# descargar_imagenes_pack itd                     # Hasta el cuello
# descargar_imagenes_pack dre                     # Dark Revelations
# descargar_imagenes_pack bad                     # Mala sangre
# descargar_imagenes_pack def                     # Arrecife del Diablo
# descargar_imagenes_pack hhg                     # Horror a toda máquina
# descargar_imagenes_pack lif                     # Una luz en la niebla
# descargar_imagenes_pack lod                     # La guarida de Dagón
# descargar_imagenes_pack itm                     # Hacia el remolino
# descargar_imagenes_pack btb                     # Siguiendo el procedimiento
# descargar_imagenes_pack rttcu                   # Regreso a El círculo roto
# descargar_imagenes_pack eoep                    # Los confines de la Tierra Expansión de investigadores
# descargar_imagenes_pack eoec                    # Los confines de la Tierra Expansión de campaña
# descargar_imagenes_pack rtr                     # Sube la Marea Roja
# descargar_imagenes_pack mtt                     # Maquinaciones por el tiempo
# descargar_imagenes_pack tskp                    # Las llaves escarlata Expansión de investigadores
# descargar_imagenes_pack tskc                    # Las llaves escarlata Expansión de campaña
# descargar_imagenes_pack fof                     # Fortuna e insensatez
# descargar_imagenes_pack otr                     # De nuevo en la carretera
# descargar_imagenes_pack blbe                    # La masa que devoraba todo ¡LO DEMÁS!
# descargar_imagenes_pack ltr                     # Reposo eterno
# descargar_imagenes_pack ptr                     # Path of the Righteous
# descargar_imagenes_pack rop                     # Relics of the Past
# descargar_imagenes_pack dwlp                    # El legado de Dunwich Expansión de investigadores
# descargar_imagenes_pack dwlc                    # El legado de Dunwich Expansión de campaña
# descargar_imagenes_pack ptcp                    # El camino a Carcosa Expansión de investigadores
# descargar_imagenes_pack ptcc                    # El camino a Carcosa Expansión de campaña
# descargar_imagenes_pack tcup                    # El círculo roto Expansión de investigadores
# descargar_imagenes_pack tcuc                    # El círculo roto Expansión de campaña
# descargar_imagenes_pack fhvp                    # La fiesta del Valle de la Cicuta Expansión de investigadores
# descargar_imagenes_pack fhvc                    # La fiesta del Valle de la Cicuta Expansión de campaña
# descargar_imagenes_pack hfa                     # Hunting for Answers
# descargar_imagenes_pack tfap                    # La era olvidada Expansión de investigadores
# descargar_imagenes_pack tfac                    # La era olvidada Expansión de campaña
# descargar_imagenes_pack pap                     # Pistols and Pearls
# descargar_imagenes_pack tmg                     # La gala del ecuador del invierno
# descargar_imagenes_pack tdep                    # Los devoradores de sueños Expansión de investigadores
# descargar_imagenes_pack tdec                    # Los devoradores de sueños Expansión de campaña
# descargar_imagenes_pack ticp                    # La conspiración de Innsmouth Expansión de investigadores
# descargar_imagenes_pack ticc                    # La conspiración de Innsmouth Expansión de campaña
# descargar_imagenes_pack aof                     # Aura de fe
# descargar_imagenes_pack tdcp                    # La ciudad sumergida Expansión de investigadores
# descargar_imagenes_pack tdcc                    # La ciudad sumergida Expansión de campaña
# descargar_imagenes_pack film_fatale             # Rodaje letal
# descargar_imagenes_pack enc                     # Enthralling Encore
# descargar_imagenes_pack core_2026               # Caja básica 2026
# descargar_imagenes_pack tom                     # Tommy Muldoon
# descargar_imagenes_pack car                     # Carolyn Fern
# descargar_imagenes_pack and                     # André Patel
# descargar_imagenes_pack mar                     # Marie Lambeau
# descargar_imagenes_pack mig                     # Miguel de la Cruz
# descargar_imagenes_pack cob                     # Children of Blood
# descargar_imagenes_pack traces_to_nowhere_pack  # Traces to Nowhere
fi

# Lectura para todos (carpetas y ficheros), por la umask 027 de Cerberus.
chmod -R a+rX "$IMAGENES"
echo "  -> $IMAGENES/<code>/"
fi

# =============================================================================
# PASO 4 · Repositorio de datos de ArkhamDB (arkhamdb-json-data)
# -----------------------------------------------------------------------------
#   Origen:  https://github.com/Kamalisk/arkhamdb-json-data
#   Destino: data/arkhamdb/json-data/
#
#   Es la fuente de la que se alimenta ArkhamDB: todas las cartas en inglés,
#   sus traducciones (translations/es/...), ciclos, packs, clases, tipos,
#   subtipos, conjuntos de encuentros y tabúes. El modelo de datos que se
#   construirá a partir de él está en docs/modelo-datos.md.
#
#   Notas:
#   - La primera vez hace un "git clone --depth 1" (sólo la última versión,
#     sin historial: unos 60 MB). Las siguientes, un "git pull" que sólo trae
#     los cambios.
#   - Trae la traducción al español de cob (Vástagos de la sangre), que la
#     API de es.arkhamdb.com todavía sirve en inglés (13-dic-2026).
#   - Si la carpeta existe pero no es un repositorio git, el paso se para
#     con un aviso para no borrar nada.
# =============================================================================
JSON_DATA_URL="https://github.com/Kamalisk/arkhamdb-json-data.git"
JSON_DATA="$SALIDA/json-data"

if quiere_paso 4; then
echo "Paso 4: repositorio arkhamdb-json-data..."
if [ -d "$JSON_DATA/.git" ]; then
    git -C "$JSON_DATA" pull --ff-only --quiet
    echo "  actualizado"
elif [ -e "$JSON_DATA" ]; then
    echo "  ERROR: $JSON_DATA existe y no es un repositorio git; muévelo o bórralo." >&2
    exit 1
else
    git clone --depth 1 --quiet "$JSON_DATA_URL" "$JSON_DATA"
    echo "  clonado"
fi
echo "  -> $JSON_DATA (último cambio: $(git -C "$JSON_DATA" log -1 --format=%cd --date=short))"
fi

# =============================================================================
# PASO 5 · Comprobar que están todas las imágenes
# -----------------------------------------------------------------------------
#   No descarga nada. Para cada pack de packs.json compara las imágenes que
#   espera el paso 3 (las de ArkhamDB y las de respaldo de arkham.build) con
#   los ficheros que hay en $IMAGENES/<code>/.
#
#   Muestra una línea por cada pack al que le faltan imágenes y un resumen
#   final. Si falta alguna, basta con volver a lanzar el paso 3: sólo baja
#   lo que falta.
#
#   Con AHLCG_TODOS_LOS_PACKS=1 revisa todos los packs; si no, sólo los que
#   ya tienen carpeta de imágenes.
# =============================================================================
if quiere_paso 5; then
echo "Paso 5: comprobando imágenes en $IMAGENES ..."
# Para cada pack, la lista de imágenes esperadas (imagenes_de_pack) va a un
# fichero temporal que lee el Python de abajo.
LISTAS="$(mktemp -d)"
for CODE in $(lista_packs); do
    if [ "$TODOS_LOS_PACKS" = 1 ] || [ -d "$IMAGENES/$CODE" ]; then
        if [ -f "$SALIDA/cartas/$CODE.json" ]; then
            imagenes_de_pack "$SALIDA/cartas/$CODE.json" > "$LISTAS/$CODE.tsv"
        else
            echo "  $CODE: falta $SALIDA/cartas/$CODE.json (paso 2)"
        fi
    fi
done
python3 - "$LISTAS" "$IMAGENES" <<'PY'
import os, sys

listas, imagenes = sys.argv[1], sys.argv[2]
esperadas = presentes = revisados = respaldo = 0
for f in sorted(os.listdir(listas)):
    code = f[:-4]
    carpeta = os.path.join(imagenes, code)
    filas = [l.rstrip("\n").split("\t") for l in open(os.path.join(listas, f)) if l.strip()]
    revisados += 1
    # Una imagen falta si no existe o está vacía.
    faltan = [(n, o) for _, n, o in filas
              if not (os.path.isfile(os.path.join(carpeta, n))
                      and os.path.getsize(os.path.join(carpeta, n)) > 0)]
    esperadas += len(filas)
    presentes += len(filas) - len(faltan)
    respaldo += sum(1 for _, _, o in filas if o == "arkham.build")
    if faltan:
        ab = sum(1 for _, o in faltan if o == "arkham.build")
        nombres = ", ".join(n for n, _ in faltan[:5]) + ("..." if len(faltan) > 5 else "")
        print(f"  {code}: faltan {len(faltan)} de {len(filas)}"
              + (f" ({ab} de arkham.build)" if ab else "") + f": {nombres}")
if revisados == 0:
    print("  No hay carpetas de imágenes que revisar (¿falta el paso 3 o AHLCG_IMAGENES?).")
else:
    print(f"  Resumen: {revisados} packs revisados, {presentes} de {esperadas} imágenes"
          f" ({respaldo} de arkham.build)"
          + (" -> COMPLETO" if presentes == esperadas else f" -> faltan {esperadas - presentes}"))
    print("  Las de arkham.build que salen como no disponibles en el paso 3 no existen"
          " en ningún sitio: es normal que falten.")
PY
rm -rf "$LISTAS"
fi

# -----------------------------------------------------------------------------
# Los pasos siguientes se añadirán aquí (PASO 6, PASO 7...) cuando se validen.
# -----------------------------------------------------------------------------

echo "Hecho."
