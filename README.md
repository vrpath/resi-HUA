# Cronograma de la residencia

Página con el cronograma mensual (académico, quirófano, macro y reserva). Se arma sola a partir de la base **Actividades** de Notion: cada 30 minutos GitHub lee Notion y, si algo cambió, actualiza la página.

- `index.html`: el mes en curso. A partir del día 20 muestra el mes siguiente.
- `enero-2027.html`, `febrero-2027.html`, etc.: cada mes por separado.

## Puesta en marcha (una sola vez)

1. **Crear la integración de Notion.** Entrá a https://www.notion.so/profile/integrations → *Nueva integración* → tipo *Interna*, con permiso solo de **lectura de contenido**. Copiá el *Secreto de integración interna* (empieza con `ntn_` o `secret_`).
2. **Darle acceso a las bases.** En Notion abrí la página *Residencia HUA 2026-2027* → menú `•••` → *Conexiones* → agregá la integración. Así puede leer *Actividades* y *Residentes*.
3. **Guardar el secreto en GitHub.** En el repositorio: *Settings* → *Secrets and variables* → *Actions* → *New repository secret*. Nombre: `NOTION_TOKEN`, valor: el secreto del paso 1.
4. **Activar la página.** *Settings* → *Pages* → *Source: Deploy from a branch* → rama `main`, carpeta `/ (root)`.
5. **Primera actualización.** *Actions* → *Actualizar cronograma desde Notion* → *Run workflow*. En un minuto queda la página en `https://TU-USUARIO.github.io/NOMBRE-DEL-REPO/`.

## Uso diario

- Cambiás algo en Notion y en 30 minutos aparece en la página.
- Si lo necesitás ya: *Actions* → *Actualizar cronograma desde Notion* → *Run workflow*.
- GitHub puede atrasar unos minutos las tareas programadas en horarios de mucho uso.

## Cómo lee Notion

- Quirófano: `Actividad` = Quirófano Mañana / Quirófano Tarde.
- Macro: `Actividad` = Macro; el turno sale de `Clase` (Mañana, Mediodía, Tarde) o, si no lo dice, de la hora.
- Reserva: `Actividad` = Reserva, con su hora.
- Académico: Ateneo interno, Comité de tumores, Clases, Club, Jornadas, Cursos y Reuniones. Un ateneo cuya `Clase` dice "Vacaciones" se muestra como "Sin ateneo".
- Vacaciones, Rotación externa y actividades "Otro" de varios días sin hora (por ejemplo, un examen) aparecen como avisos.
- Los feriados (`Actividad` = Feriado) se marcan en el día.
- Lo que tenga `Status` = Cancelado no se muestra.

Los colores de cada residente están en `COLORES`, al principio de `build.py`.

## Privacidad

La página es pública: la puede ver cualquiera que tenga el link, aunque no aparezca en buscadores. El secreto de Notion queda guardado en GitHub y no aparece en la página.
