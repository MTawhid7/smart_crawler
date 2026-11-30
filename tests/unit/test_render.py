import itertools
from pathlib import Path

from smart_crawler.domain import BlockKind
from smart_crawler.process.render import extract_main_xml, render_main_content

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "html"

GOLDEN_XML = """<doc><main>
<head rend="h1">Jupiter facts</head>
<p>Jupiter is the <hi rend="#b">fifth</hi> planet.</p>
<list rend="ul"><item>Io</item><item>Europa<list rend="ul"><item>Ice</item></list></item></list>
<list rend="ol"><item>First</item><item>Second</item></list>
<table><row><cell role="head">Moon</cell><cell role="head">Diameter</cell></row>\
<row><cell>Io</cell><cell>3,643 | km</cell></row></table>
<code>def mass():
    return 1

print(mass())</code>
<quote>Eppur si muove.</quote>
<p>Line one<lb/>line two</p>
</main></doc>"""

GOLDEN_MARKDOWN = """# Jupiter facts

Jupiter is the fifth planet.

- Io
- Europa
  - Ice

1. First
2. Second

| Moon | Diameter |
| --- | --- |
| Io | 3,643 \\| km |

```
def mass():
    return 1

print(mass())
```

> Eppur si muove.

Line one
line two"""


def test_render_golden() -> None:
    markdown, blocks = render_main_content(GOLDEN_XML)
    assert markdown == GOLDEN_MARKDOWN
    assert [b.kind for b in blocks] == [
        BlockKind.HEADING,
        BlockKind.PARAGRAPH,
        BlockKind.LIST,
        BlockKind.LIST,
        BlockKind.TABLE,
        BlockKind.CODE,
        BlockKind.QUOTE,
        BlockKind.PARAGRAPH,
    ]
    assert blocks[0].level == 1


def test_block_spans_cover_rendered_text() -> None:
    markdown, blocks = render_main_content(GOLDEN_XML)
    assert markdown[blocks[0].start : blocks[0].end] == "# Jupiter facts"
    assert [markdown[b.start : b.end] for b in blocks] == [
        "# Jupiter facts",
        "Jupiter is the fifth planet.",
        "- Io\n- Europa\n  - Ice",
        "1. First\n2. Second",
        "| Moon | Diameter |\n| --- | --- |\n| Io | 3,643 \\| km |",
        "```\ndef mass():\n    return 1\n\nprint(mass())\n```",
        "> Eppur si muove.",
        "Line one\nline two",
    ]
    for earlier, later in itertools.pairwise(blocks):
        assert earlier.end <= later.start


def test_table_without_head_row_uses_first_row() -> None:
    xml = "<doc><main><table><row><cell>a</cell><cell>b</cell></row>"
    xml += "<row><cell>1</cell><cell>2</cell></row></table></main></doc>"
    markdown, _ = render_main_content(xml)
    assert markdown == "| a | b |\n| --- | --- |\n| 1 | 2 |"


def test_extract_main_xml_on_article_fixture() -> None:
    html = (FIXTURES / "article.html").read_text(encoding="utf-8")
    xml = extract_main_xml(html, "https://site.test/jupiter")
    assert xml is not None
    assert "Jupiter is the fifth planet" in xml
    markdown, blocks = render_main_content(xml)
    code = [markdown[b.start : b.end] for b in blocks if b.kind is BlockKind.CODE]
    assert code and "return 1.898e27\n\nprint(mass())" in code[0]
