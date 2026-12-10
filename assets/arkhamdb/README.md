# Recursos gráficos de ArkhamDB

Copiados de [github.com/Kamalisk/arkhamdb](https://github.com/Kamalisk/arkhamdb)
(`src/AppBundle/Resources/public/`) para dar al constructor de mazos el mismo
estilo visual. El repositorio original no declara licencia: uso personal.
Los símbolos del juego son © Fantasy Flight Games.

## Tipografías

| Uso en ArkhamDB | Fuente | Origen |
|---|---|---|
| Nombres de cartas, título del sitio | **Julius Sans One** (700) | Google Fonts |
| Texto de las cartas | **Amiri** 16px/20px (400, 400i, 700) | Google Fonts |
| Interfaz general | **Open Sans** 14px (400, 700) | Google Fonts |
| Lema de portada | Open Sans Condensed 300 | Google Fonts |
| Iconos del juego | **arkham-icons** (`fonts/arkham-icons.*`) | este repositorio |

`fonts/arkham.*` es una versión antigua de la fuente de iconos, con menos símbolos.

## Iconos: fuente `arkham-icons`

Cada símbolo es una letra de la fuente (`css/icons.css`). Etiquetas del texto
de las cartas en la API (`[action]`, `[reaction]`…) → carácter:

| Etiqueta | Carácter | | Etiqueta | Carácter |
|---|---|---|---|---|
| action | `i` | | skull | `k` |
| reaction | `!` | | cultist | `l` |
| fast / free | `j` | | tablet | `q` |
| willpower | `p` | | elder_thing | `n` |
| intellect | `b` | | elder_sign | `o` |
| combat | `c` | | auto_fail | `m` |
| agility | `a` | | bless | `v` |
| wild | `?` | | curse | `w` |
| per_investigator | `u` | | frost | `x` |
| unique | `s` | | seal_a…e | `1` `=2` `3` `4` `5` |

Colores de los iconos de habilidad: voluntad `#003961`, intelecto `#4e1a45`,
combate `#661e09`, agilidad `#00543a`, comodín `#635120`.

Iconos de clase: `images/factions/<clase>.png` (16×16).

## Colores

Clases (`css/faction-colors.css`):

| Clase | Texto (`fg-`) | Fondo (`bg-`) | Fondo suave (`faint-`) |
|---|---|---|---|
| Guardián | `#2b80c5` | `#2b80c5` | `rgba(43,128,237,.2)` |
| Buscador | `#ec8426` | `#ff8f3f` | `rgba(255,143,63,.2)` |
| Rebelde | `#107116` | `#107116` | `rgba(16,113,22,.2)` |
| Místico | `#4331b9` | `#5d5593` | `rgba(123,85,197,.3)` |
| Superviviente | `#cc3038` | `#cc3038` | `rgba(204,48,56,.2)` |
| Neutral | `#606060` | `#808080` | `rgba(128,128,128,.2)` |
| Multiclase | `#c0c000` | `#c0c000` | |

Interfaz (`bootstrap.css` del tema):

| Elemento | Color |
|---|---|
| Barra de navegación | `#415d43` (verde oscuro) |
| Enlaces y botón principal | `#2015a0` (azul índigo) |
| Barra alternativa | `#2015a0`, borde `#170f73` |
| Texto | `#000000` sobre blanco |
