from bs4 import BeautifulSoup
from markdownify import markdownify as md


def html_to_markdown(file_path: str) -> str:
    """Parse an HTML file and convert it into Markdown."""

    with open(file_path, "r", encoding="utf-8") as file:
        html_content = file.read()

    soup = BeautifulSoup(html_content, "html.parser")

    for element in soup(["script", "style", "nav", "footer", "noscript"]):
        element.decompose()

    for tag in soup.find_all(attrs={"align": True}):
        del tag["align"]

    markdown_out = md(str(soup), heading_style="ATX", bullets="-")

    lines = [line.strip() for line in markdown_out.splitlines()]
    cleaned_markdown = "\n".join(line for line in lines if line)

    return cleaned_markdown