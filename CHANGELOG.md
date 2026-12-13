# Historial de versiones

Arkham Horror Support: constructor de mazos, biblioteca y asistente de campañas de
*Arkham Horror: El juego de cartas*. La versión vigente está en el fichero `VERSION`
y se muestra en la cabecera de la aplicación y de la interfaz de mantenimiento.

## 0.7.0 — 13-dic-2026

**Base de datos**
- `build_db.py` construye la BD con lo que baja `descargar_arkhamdb.sh` (`data/arkhamdb/`): API en español + repositorio arkhamdb-json-data. Ya no descarga nada salvo con `--descargar`, y sin `--packs` carga **todos** los productos (unas 6.100 cartas).
- Tablas nuevas: `cycles`, `pack_reprints`, `card_links` (reediciones, alternativas, reversos, vinculadas, exclusivas), `taboos` y `taboo_cards`. `packs`, `factions` y `cards` ganan columnas (ciclo, capítulo, reverso, alternativas…).
- Traducciones más recientes (arkhamdb-json-data), incluida Vástagos de la sangre (cob).
- Imágenes: se buscan en la carpeta de su pack: `$AHLCG_IMAGENES/<pack>/`, `servidor/imagenes/<pack>/` (Cerberus) o `images/cards/<pack>/`.
- Se retiran del repositorio las 1.563 imágenes sueltas de `images/cards/`: la BD y la web se generan en Cerberus con `servidor/imagenes` (guía en docs/descarga-cerberus.md, punto 6).

**Descarga** (`descargar_arkhamdb.sh`)
- Paso 3: las imágenes que ArkhamDB no tiene (cob, reversos, caras enlazadas) se bajan de arkham.build; las que tampoco están allí cuentan como "no disponibles".
- Usa `servidor/imagenes` por defecto si existe.

**Web**
- `export_web.py` exporta sólo los productos de la web (`--packs` o los guardados por `build_db.py`); con los mismos productos genera la misma web que antes.

**Mantenimiento** (`admin_db.py`)
- Compara y descarga contra `data/arkhamdb/` en vez de `data/raw/`; sirve imágenes de las carpetas por pack.

## 0.6.1 — 13-dic-2026

**Descarga de ArkhamDB** (rama `constructor`)
- `scripts/descargar_arkhamdb.sh`, por pasos: 1) packs, 2) cartas de cada pack, 3) imágenes por pack en `images/cards/<pack>/` sin repetir descargas, 4) copia del repositorio arkhamdb-json-data, 5) comprobación de imágenes. Salida en `data/arkhamdb/` (fuera de Git).
- Guía para lanzarlo en Cerberus en segundo plano: docs/descarga-cerberus.md.
- Propuesta de modelo de datos a partir de arkhamdb-json-data: docs/modelo-datos.md.

## 0.6.0 — 10-dic-2026

**Docker**
- Contenedor `AHLCG` con Docker Compose en el puerto 8800 para publicarlo en un servidor propio (Cerberus, `/opt/docker/stacks/apps/AHLCG`). Guía en docs/docker.md.
- Servidor sin dependencias (docker/server.py) que sirve la web y guarda mazos y campañas por usuario en `servidor/datos`, con autenticación básica opcional (`AHLCG_USERS`).
- La app usa ese almacenamiento cuando no está dentro de Claude; si no lo encuentra, sigue guardando en el navegador.

## 0.5.3 — 10-dic-2026

Cambios hechos desde el propio artefacto, pasados al repositorio:

**Mazos**
- Los mazos de campaña cuya campaña ya no existe o que no forman parte de ella se marcan en rojo.
- Los retratos de investigadores cuya imagen va en un paquete aparte se cargan al mostrarse (lazyPor).

**Campañas**
- La pestaña Campañas tiene dos secciones plegables: Mis campañas y Crear campaña, con el asistente siempre visible.

## 0.5.2 — 10-dic-2026

**Mazos**
- La pestaña Mazos se divide en tres secciones plegables e independientes: Mis mazos, Mazos de campaña y Crear investigador.
- Las filas de mazo muestran la clase con su icono, el estado (válido, incompleto o no válido) en color y las habilidades, salud y cordura del investigador (cambios hechos desde el propio artefacto).

## 0.5.1 — 10-dic-2026

**Mazos**
- Las tarjetas de «Mis mazos», los mazos de campaña y la lista de campañas son ahora filas alargadas como las de los investigadores.
- Se quita la gráfica «Costes de las cartas», que repetía la curva de costes.
- Gráficas: iconos de habilidad a todo el ancho y, debajo, tipos de apoyo, curva de costes y cartas por clase en una fila.
**Aspecto**
- Fondo de papel amarillo sucio con manchas y cercos de café, en lugar del gris.
- El marco de rayas gris pasa a ser una carpeta de archivador de cartulina con canto y sombra.
- Pestañas Biblioteca, Mazos y Campañas con etiqueta sin fondo, texto más grande y en negrita.

**Campañas**
- Botón «Guía de campaña» en la pantalla de la campaña: abre el PDF de la guía en una ventana modal, en la página del escenario en curso, con zoom, salto de página y edición original o revisada cuando hay dos. Los PDF van en `web/guias/` (fuera de Git; se publican con el constructor).

**Mazos**
- La ficha emergente de una carta se abre justo encima de su nombre (o debajo si no cabe), sin tapar la fila.
- Editor: columna izquierda con la ficha del mazo y, debajo, el resumen del mazo entero (sin barra de desplazamiento), las cartas extra para mejorar, la debilidad básica, la experiencia y el historial.

## 0.5.0 — 10-dic-2026

**Mazos**
- Nombre por defecto «Investigador - default|manual|IA vN».
- Aviso cuando un mazo propuesto de la expansión está incompleto.
- Etiquetas de arquetipo (función, motor y formato) al crear y editar mazos; la IA también las propone y se ven en la lista.

**Base de datos**
- Cargadas la caja básica del Capítulo 1 (`core`) y la caja básica revisada (`rcore`).

**Campañas**
- Guías íntegras de La noche de la fanática y El camino a Carcosa (original y revisada) en `docs/campanas/`.
- La noche de la fanática y El camino a Carcosa se pueden iniciar en el asistente.
- Panel de marcas de campaña (Dudas, Convicciones y Persiguiendo al Extranjero) que deciden pasos de la preparación.
- Interludios con elección: cada opción anota notas, marcas, PX y cambios de la bolsa.
- Las resoluciones pueden fijar fichas de la bolsa y omitir el interludio siguiente.

## 0.4.0 — 10-dic-2026

**Aplicación**
- La aplicación pasa a llamarse **Arkham Horror Support**.
- El diseño es más ancho: llega a 1800 px.

**Biblioteca**
- Solapas Capítulo 1 y Capítulo 2.
- Menú de sets por ciclo, ordenado por id.
- Selector de cartas de jugador o de encuentro.
- Resultados en una tabla que se ordena por cualquier columna.
- Las reediciones (expansión de investigadores y expansión de campaña) agrupan las cartas de sus packs originales.

**Base de datos**
- Cargado El camino a Carcosa (`ptc`, `ptcp`, `ptcc`).
- Las imágenes del Capítulo 1 van empaquetadas por set en `web/enc/<pack>-p.json`, para respetar el límite de 512 ficheros del artefacto.
- Exportar a la web avisa con claridad si falta Pillow (`requirements.txt`).

**Mazos**
- El selector de investigadores se divide por capítulo y es legible sobre la cartulina.
- El pool de cartas, la validación, la IA y la debilidad aleatoria se limitan al capítulo del investigador.
- Control de versión: cada mazo nace como v1. El botón «Generar nueva versión» guarda los cambios como versión nueva y deja la anterior intacta.
- La pestaña «Notas sobre el mazo» sustituye a «Por qué este mazo». Los mazos manuales y los mazos por defecto traen una plantilla vacía: Introducción, Resumen, Estrategia principal y Ruta de mejoras.
- En el resumen, los apoyos se agrupan por ranura, con el recuento entre paréntesis.
- Gráficas nuevas:
  - Cartas por clase.
  - Costes.
  - Iconos de habilidad, con eje Y de 1 en 1.
  - Tipos de apoyo.
  - Curva de costes, con líneas rectas y puntos.

**Campañas**
- Cada investigador entra en la campaña como un clon de su mazo; el original no se modifica.
- El botón «Gastar experiencia» abre el mazo de la campaña y permite volver a ella.
- Resoluciones de Vástagos de la sangre: sus notas pasan al registro de campaña y el texto de la resolución queda en el historial.
- Escenario independiente Rastros a ninguna parte.
- El camino a Carcosa aparece en el asistente, a la espera de la guía de campaña.
- La bolsa de caos tiene el botón «Sacar ficha», con «Revelar otra» para las fichas de Sangre, Bendición y Maldición.

## 0.3.0 — 10-dic-2026 (PR #3)
- Aspecto de carpeta de expediente, con pestañas: Inicio, Biblioteca, Mazos y Campañas.

## 0.2.0 — 10-dic-2026 (PR #2)
- Dorsos oficiales de clase.
- Interfaz local de mantenimiento de la BD con la API de ArkhamDB (`scripts/admin_db.py`).

## 0.1.0 — 10-dic-2026 (PR #1)
- Base de datos de cartas del Capítulo 2.
- Constructor de mazos.
- Asistente de campañas de Vástagos de la sangre y Hermanos de las cenizas.
