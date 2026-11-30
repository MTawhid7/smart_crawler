"""Unit tests for the clean HTML-to-Markdown extractor."""

from smart_crawler.extractor import html_to_markdown


def test_html_to_markdown_strips_noise_and_keeps_structure() -> None:
    html = """
    <html>
      <body>
        <nav><a href="/">Home</a> | <a href="/login">Login</a></nav>
        <main>
          <h1>Solar System</h1>
          <p>Planets orbit the Sun.</p>
          <ul>
            <li>Mercury</li>
            <li>Venus</li>
          </ul>
          <table>
            <tr><th>Planet</th><th>Moons</th></tr>
            <tr><td>Earth</td><td>1</td></tr>
            <tr><td>Mars</td><td>2</td></tr>
          </table>
        </main>
        <footer>Copyright 2026</footer>
        <script>console.log("ignore me");</script>
      </body>
    </html>
    """
    md = html_to_markdown(html)
    assert "Home" not in md
    assert "Login" not in md
    assert "Copyright 2026" not in md
    assert "console.log" not in md

    assert "# Solar System" in md
    assert "- Mercury" in md
    assert "| Planet | Moons |" in md
    assert "| --- | --- |" in md
    assert "| Earth | 1 |" in md
