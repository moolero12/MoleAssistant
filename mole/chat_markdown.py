"""Convert inert Markdown tokens to styled runs for the native conversation."""

from collections.abc import Iterator
from dataclasses import dataclass

from markdown_it import MarkdownIt
from markdown_it.token import Token

PARSER = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])


@dataclass(frozen=True)
class Run:
    text: str
    styles: tuple[str, ...] = ()


def _inline(tokens: list[Token], block: tuple[str, ...]) -> Iterator[Run]:
    styles = list(block)
    for token in tokens:
        kind = token.type
        if kind.endswith("_open"):
            styles.append(kind.removesuffix("_open"))
        elif kind.endswith("_close"):
            styles.pop()
        elif kind == "code_inline":
            yield Run(token.content, (*styles, "code"))
        elif kind in {"softbreak", "hardbreak"}:
            yield Run(" " if kind == "softbreak" else "\n", tuple(styles))
        elif token.content:
            # Links and images contribute useful labels without opening remote content.
            yield Run(token.content, tuple(styles))


def markdown_runs(text: str) -> Iterator[Run]:
    blocks: list[str] = []
    lists: list[int | None] = []
    cells = 0
    for token in PARSER.parse(text):
        match token.type:
            case "inline":
                yield from _inline(token.children or [], tuple(blocks))
            case "heading_open":
                blocks.append("heading")
            case "heading_close":
                yield Run("\n", tuple(blocks))
                blocks.pop()
            case "paragraph_close":
                yield Run(
                    "\n" if token.hidden or "quote" in blocks else "\n\n", tuple(blocks)
                )
            case "blockquote_open":
                blocks.append("quote")
            case "blockquote_close":
                blocks.pop()
            case "bullet_list_open" | "ordered_list_open":
                lists.append(
                    None
                    if token.type == "bullet_list_open"
                    else int(token.attrGet("start") or 1)
                )
            case "bullet_list_close" | "ordered_list_close":
                lists.pop()
            case "list_item_open":
                number = lists[-1]
                marker = "•" if number is None else f"{number}."
                yield Run(f"{'    ' * (len(lists) - 1)}{marker}  ", ("list",))
                if number is not None:
                    lists[-1] = number + 1
            case "fence" | "code_block":
                yield Run(token.content.rstrip("\n") + "\n", ("codeblock",))
                yield Run("\n")
            case "hr":
                yield Run("━━━━━━━━━━━━━━━━\n", ("separator",))
            case "table_open":
                blocks.append("table")
            case "table_close":
                blocks.pop()
                yield Run("\n")
            case "tr_open":
                cells = 0
            case "tr_close":
                yield Run("\n", tuple(blocks))
            case "th_open" | "td_open":
                if cells:
                    yield Run("   │   ", ("table", "separator"))
                cells += 1
                if token.type == "th_open":
                    blocks.append("strong")
            case "th_close":
                blocks.pop()
