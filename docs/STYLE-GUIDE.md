# M.O.L.E. desktop style guide

![M.O.L.E. waveform in a hexagonal outline](../assets/desktop/mole.png)

M.O.L.E. looks like a voice console. Ink-blue surfaces frame the conversation.
The waveform and its label show what the microphone and speaker are doing.
Keep the transcript easy to read and give the talk button the strongest visual
emphasis. A reply’s playback button sits directly below that reply.

The implemented values live in [the desktop view](../mole/chat_window.py).
Update this guide and the view together whenever a shared style changes.

## Colour

On Windows 11 the native title bar uses the panel colour and main text colour.
Windows draws the standard window controls.

| Role | Token | Value | Use |
| --- | --- | --- | --- |
| Canvas | `SURFACE` | `#101926` | Transcript and scroll track |
| Panel | `PANEL` | `#172537` | Window header, footer, and Markdown tables |
| Voice rail | `RAIL` | `#121F2F` | Brand, waveform, and wake control |
| Control surface | `CONTROL` | `#20354A` | Secondary controls, user messages, inline code and code blocks |
| Main text | `INK` | `#E8F0F7` | Conversation text, headings and selection text |
| Secondary text | `MUTED` | `#A4B8CA` | Hints, author labels, quotations, disabled controls and idle voice |
| Voice accent | `ACCENT` | `#A9EDF3` | Primary button fill, secondary button text, focus, assistant label and activation |
| Structure | `LINE` | `#34485D` | Fine panel borders and the outer waveform ring |
| Microphone capture | `MIC` | `#FFCD93` | Active capture waveform and status text |
| Speaker output | Playback signal | `#B6C7FF` | Playback waveform and status text |

| Interaction detail | Value | Use |
| --- | --- | --- |
| On-accent ink | `#10232E` | Talk button text and microphone glyph |
| Pressed primary fill | `#D1FBFF` | Active talk button |
| Pressed secondary fill | `#2A4862` | Active secondary control, with main text |
| Text selection | `#315C71` | Selected transcript text, with main text |
| Signal track | `#294358` | Inner and outer indicator rings |
| Signal recess | `#16283A` | Background inside the indicator |

Use colour alongside a label or shape. The idle and active signals must make
sense without colour perception. Keep the cyan focus outline visible on keyboard
controls. Key text-to-background contrast measurements for this palette are
listed below. The numbers describe those colour pairs, independent of OS font
rendering and display settings.

| Foreground / background | Contrast |
| --- | ---: |
| Main text / canvas | 15.34:1 |
| Secondary text / canvas | 8.65:1 |
| Secondary text / control surface | 6.16:1 |
| Accent / control surface | 9.64:1 |
| On-accent ink / accent | 12.36:1 |
| Main text / selection | 6.29:1 |

## Typography

Sizes are Tk font points. Use sentence case for actions, state labels and hints.
Keep the product name as **M.O.L.E.**

| Role | Typeface and weight | Windowed | Full screen |
| --- | --- | ---: | ---: |
| Wordmark | Bahnschrift Bold | 26 | 26 |
| Conversation title | Bahnschrift Bold | 19 | 19 |
| Welcome headline | Bahnschrift Bold | 29 | 29 |
| Message text | Segoe UI Regular | 13 | 16 |
| Markdown heading | Segoe UI Bold | 16 | 19 |
| Emphasis | Segoe UI Bold or Italic | 13 | 16 |
| Inline and block code | Consolas Regular | 12 | 15 |
| Author labels and buttons | Segoe UI Bold | 10 | 10 |
| Status and keyboard hints | Segoe UI Regular | 10 | 10 |

## Layout and spacing

The window starts maximized with its native title bar and controls visible.
The dimensions below apply to the restored window.

- The restored window measures up to **1240 × 800** logical pixels, with a
  **760 × 520** minimum when the display has room. At startup, Windows uses
  native DPI rendering and the layout scales to the window's display DPI.
- The **224-unit voice rail** holds the brand at the top, the signal in the
  middle and wake activation at the bottom. Keep feature controls in the main
  pane or beside the message they affect.
- The conversation header places the status below the title and keeps the
  full-screen button on the right.
- **Tareas activas** sits below the header. Each row keeps the task name on
  the left, its countdown in cyan monospace and the cancellation button on
  the right. Update the value in place to preserve keyboard focus.
  The footer holds the main talk button and keyboard hints. Button padding is
  **15 horizontal / 8 vertical**, with tighter horizontal padding for the
  rail's wake control.
- The transcript expands between header and footer. Use the existing
  **26-unit left gutter** and **19-unit vertical gutter**. The reading column
  is centred when space allows and capped at about **940 units** in the window
  and **1120 units** in full screen. Keep message content left aligned within it.
- Show a scrollbar when the transcript overflows. Keep the scroll position,
  conversation, and playback controls intact when changing window mode.

## Conversation and voice states

| Voice state | Rail label | Visual signal |
| --- | --- | --- |
| Idle | Micrófono cerrado | Short muted bars |
| Armed | Activación por voz | Small, steady cyan waveform |
| Listening | Capturando voz | Pulsing amber waveform |
| Working | Procesando | Cyan arcs rotating around three moving dots |
| Playing | Salida de voz | Periwinkle waveform with a slower rhythm |

Draw the signal on a 166-unit canvas at the display's pixel density. The
movement indicates activity in the current state. Stop the animation when the
window is hidden and use the static state shapes when Windows animations are off.

Label recognized input **Tú** and use the control surface behind it. Label
assistant replies **M.O.L.E.** in cyan and render their Markdown on the canvas.
Keep headings, lists, quotations, tables, links and code readable. Links and
image captions are rendered as text. The transcript opens no links and fetches
no images from the reply.

| Reply audio | Control copy | Behaviour |
| --- | --- | --- |
| Preparing live audio | Detener audio | The written result is visible and the stream can be stopped |
| Ready | Reproducir audio | Enabled, with the play icon |
| Playing live audio | Detener audio | Stops the stream and makes replay available |
| Playing a local reply | Detener audio | Stops the recorded reply and makes replay available |
| Live audio interrupted | Reintentar audio | Restarts the narration without repeating the request |
| Unavailable | Audio no disponible | Disabled, with the result still readable |

Hold **Space** or the main button to talk. The pause control manages
«Oye, Mole». **F11** toggles **Pantalla completa** and **Esc** returns to the
normal window. Keep the exit control visible in full screen. Preserve visible
focus and the microphone/speaker handoff when styling any of these controls.

## Iconography

The brand is a hexagonal outline with a cyan waveform and one amber point.
Use its existing transparent assets. Keep the waveform legible at the smallest
window icon size, and pair control icons with text.

| Asset | Purpose |
| --- | --- |
| [`mole.png`](../assets/desktop/mole.png) | 64 px brand mark for the rail and portable window icon |
| [`mole.ico`](../assets/desktop/mole.ico) | Windows window icon at 16, 24, 32, 48, 64, 128 and 256 px |
| [`microphone.png`](../assets/desktop/microphone.png) | 22 px glyph for the primary talk control |
| [`play.png`](../assets/desktop/play.png) and [`pause.png`](../assets/desktop/pause.png) | 22 px playback and wake control glyphs |
| [`fullscreen.png`](../assets/desktop/fullscreen.png) and [`restore.png`](../assets/desktop/restore.png) | 22 px enter and exit full-screen glyphs |

Before merging a visual change, review a native Windows window at minimum width
and at presentation size. Include a short local reply, a long Markdown reply,
and the preparing, ready and unavailable audio states. Check keyboard focus and
readability with the screen scaling used for the demo.
