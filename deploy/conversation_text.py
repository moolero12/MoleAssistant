"""Use one readable text response for the conversation and speech."""

import re
from collections.abc import Iterator

VOICE_STYLE = (
    "La misma respuesta se mostrará en pantalla y se leerá en voz alta. "
    "Escribe en castellano, con frases completas y breves. Usa párrafos cortos "
    "y, si ayudan, títulos y listas cortas de un solo nivel. "
    "Evita tablas, diagramas, bloques de código y separadores decorativos. "
    "Cuando cites una fuente, intégrala al final de la frase."
)
PIPE = re.compile(r"(?<!\\)\|")
DIVIDER = re.compile(r":?-+:?")
WRAPPED_MARKDOWN = re.compile(
    r"\A[\x60]{3}(?:markdown|md|text)?[ \t]*\n(.*?)\n[\x60]{3}\s*\Z", re.DOTALL
)


def _cells(line: str) -> list[str]:
    cells = [part.strip() for part in PIPE.split(line.strip())]
    if len(cells) > 1 and not cells[0]:
        cells.pop(0)
    if len(cells) > 1 and not cells[-1]:
        cells.pop()
    return cells


def _spoken_rows(lines: list[str]) -> Iterator[str]:
    index = 0
    while index < len(lines):
        headings = _cells(lines[index])
        divider = _cells(lines[index + 1]) if index + 1 < len(lines) else []
        if (
            len(headings) < 2
            or len(divider) != len(headings)
            or not all(DIVIDER.fullmatch(cell) for cell in divider)
        ):
            yield lines[index]
            index += 1
            continue

        # Keep each row together, including its labels and source citations.
        index += 2
        yield ""
        has_rows = False
        while index < len(lines) and PIPE.search(lines[index]):
            cells = _cells(lines[index])
            if not any(cells):
                break
            phrases = []
            for column, cell in enumerate(cells):
                if not cell:
                    continue
                label = headings[column].rstrip(":") if column < len(headings) else ""
                phrase = f"{label}: {cell}" if label else cell
                phrases.append(
                    phrase if phrase.endswith((".", "!", "?")) else phrase + "."
                )
            yield "- " + " ".join(phrases)
            has_rows = True
            index += 1
        if not has_rows:
            yield "Columnas previstas: " + ", ".join(filter(None, headings)) + "."
        yield ""


def conversation_text(text: str) -> str:
    """Linearize any Markdown tables that pass the provider's instructions."""
    text = text.strip()
    if wrapped := WRAPPED_MARKDOWN.fullmatch(text):
        text = wrapped[1]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(_spoken_rows(text.splitlines()))).strip()
