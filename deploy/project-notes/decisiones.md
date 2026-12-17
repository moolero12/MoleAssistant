# Cómo funciona M.O.L.E.

## Windows

M.O.L.E. arranca con «Oye, Mole» activo y también permite pulsar para hablar.
Transcribe en castellano en el propio PC. Sin conexión al VPS puede abrir la
Calculadora, Visual Studio Code y el navegador, controlar el volumen y el
silencio y poner, consultar o cancelar temporizadores. El panel Tareas activas
muestra la cuenta atrás.

## Agenda, notas y búsquedas

FastAPI conecta M.O.L.E. con OpenClaw en el VPS. El resumen de estas notas
usa OpenClaw y conserva Groq directo como respaldo. La búsqueda web devuelve
un resumen breve con enlaces procedentes de la búsqueda. Con Google Calendar
se puede consultar la agenda principal, preparar eventos y cancelar eventos
personales. Crear o borrar requiere una vista previa y una confirmación.

## Conversación y voz

M.O.L.E. interpreta distintas formas de pedir una misma acción, con reglas
locales y apoyo del modelo si hace falta. Si pregunta por un dato, como el
título de un evento o la duración de un temporizador, conserva lo que ya se
ha dicho y escucha la respuesta después de hablar. Pocket TTS narra la
respuesta mientras llega el audio del VPS. Los avisos habituales usan el
banco local y la narración se puede detener o repetir.

## Telegram y observabilidad

El bot privado admite texto y notas de voz desde el móvil. Comparte las
funciones remotas de agenda, notas y búsqueda. Las aclaraciones y
confirmaciones se responden en el mismo chat. Langfuse recibe trazas
sanitizadas por defecto si está disponible.
