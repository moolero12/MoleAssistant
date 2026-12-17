import pytest

from deploy.conversation_text import conversation_text


def test_table_preserves_each_row_and_source():
    original = (
        "## Pendientes\n\n"
        "| Acción | Prioridad | Fuente |\n| --- | :---: | --- |\n"
        "| Revisar el calendario | Alta | pendientes.md |\n"
        "| Probar la voz | Media | decisiones.md |\n\n"
        "Empezaría por el calendario."
    )
    assert conversation_text(original) == (
        "## Pendientes\n\n"
        "- Acción: Revisar el calendario. Prioridad: Alta. Fuente: pendientes.md.\n"
        "- Acción: Probar la voz. Prioridad: Media. Fuente: decisiones.md.\n\n"
        "Empezaría por el calendario."
    )


@pytest.mark.parametrize("fence", ["", "```markdown"])
def test_preserves_prose_and_a_literal_pipe(fence: str):
    text = "## Decisiones\n\n- La etiqueta A | B se conserva."
    assert conversation_text(f"{fence}\n{text}\n```" if fence else text) == text


def test_unaligned_row_keeps_extra_data_and_escaped_pipes():
    result = conversation_text(
        "Nombre | Detalles\n-|:-:\nEntrada | A \\| B | Nota adicional"
    )
    assert result == "- Nombre: Entrada. Detalles: A \\| B. Nota adicional."
