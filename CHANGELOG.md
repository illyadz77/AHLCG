# Historial de versiones

Arkham Horror Support: constructor de mazos, biblioteca y asistente de campañas de
*Arkham Horror: El juego de cartas*. La versión vigente está en el fichero `VERSION`
y se muestra en la cabecera de la aplicación y de la interfaz de mantenimiento.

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
