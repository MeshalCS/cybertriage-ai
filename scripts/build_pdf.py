"""Render a Markdown report to PDF (A4) with tables and Mermaid diagrams.

    pip install -r requirements-docs.txt          # markdown (documentation only; not needed by the agent)
    python scripts/build_pdf.py notes/MAI580_Final_Project_Report.md notes/MAI580_Final_Progress_Note.md

Markdown -> HTML (python-markdown: tables, fenced code), ```mermaid blocks -> Mermaid diagrams
(mermaid@11.4.1 from jsDelivr), then headless Google Chrome prints the page to PDF. Writes the PDF
next to the Markdown file and prints the page count.
"""
import html
import re
import subprocess
import sys
from pathlib import Path

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
MERMAID = "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js"
CSS = """
@page { size: A4; margin: 16mm 15mm 16mm 15mm; }
body { font-family: "Charter", "Georgia", serif; font-size: 10.2pt; line-height: 1.38; color: #111; }
h1 { font-size: 19pt; margin: 0 0 6pt; line-height: 1.2; }
h2 { font-size: 13.2pt; margin: 14pt 0 4pt; border-bottom: 1px solid #bbb; padding-bottom: 2pt; break-after: avoid; }
h3 { font-size: 11pt; margin: 10pt 0 3pt; break-after: avoid; }
p { margin: 4pt 0; text-align: justify; hyphens: auto; }
ul, ol { margin: 3pt 0 3pt 16pt; padding: 0; } li { margin: 1.5pt 0; }
table { border-collapse: collapse; width: 100%; margin: 5pt 0 7pt; font-size: 8.6pt; line-height: 1.25; break-inside: avoid; }
th, td { border: 1px solid #9a9a9a; padding: 2.2pt 4pt; vertical-align: top; text-align: left; }
th { background: #ececec; }
code { font-family: "Menlo", monospace; font-size: 8.2pt; background: #f3f3f3; padding: 0 1.5pt; overflow-wrap: anywhere; }
pre:not(.mermaid) { font-size: 8pt; background: #f6f6f6; padding: 5pt; white-space: pre-wrap; break-inside: avoid; }
pre.mermaid { text-align: center; background: none; margin: 4pt 0; break-inside: avoid; }
pre.mermaid svg { max-height: 95mm; width: auto !important; max-width: 100%; }
blockquote { margin: 5pt 0; padding: 3pt 8pt; border-left: 3px solid #888; background: #f7f7f7; }
.caption { font-size: 8.6pt; color: #333; text-align: center; margin: 0 0 8pt; }
.titleblock { border-bottom: 2px solid #222; margin-bottom: 8pt; padding-bottom: 6pt; }
.titleblock p { text-align: left; margin: 1pt 0; }
.pagebreak { break-after: page; }
"""


def to_html(markdown_text: str, title: str) -> str:
    import markdown

    blocks = {}

    def keep_mermaid(match):
        key = f"MERMAIDBLOCK{len(blocks)}"
        blocks[key] = f'<pre class="mermaid">{html.escape(match.group(1))}</pre>'
        return key

    text = re.sub(r"```mermaid\n(.*?)```", keep_mermaid, markdown_text, flags=re.S)
    # python-markdown needs a blank line before a list that follows a paragraph line
    lines, fixed, in_fence = text.splitlines(), [], False
    for index, line in enumerate(lines):
        if line.startswith("```"):
            in_fence = not in_fence
        is_item = re.match(r"\s*([-*]|\d+\.)\s+", line) is not None
        previous = lines[index - 1] if index else ""
        if (not in_fence and is_item and previous.strip() and not re.match(r"\s*([-*]|\d+\.)\s+", previous)
                and not previous.startswith(("|", "#", "<", ">"))):
            fixed.append("")
        fixed.append(line)
    # nested list items indented by 2 or 3 spaces need 4 (python-markdown)
    fixed = [re.sub(r"^( {1,3})(?=([-*]|\d+\.)\s)", lambda m: "    ", line) for line in fixed]
    text = "\n".join(fixed)
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists", "md_in_html"])
    for key, block in blocks.items():
        body = body.replace(f"<p>{key}</p>", block).replace(key, block)
    return (f'<!doctype html><html><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f"<style>{CSS}</style><script src=\"{MERMAID}\"></script></head><body>{body}"
            "<script>mermaid.initialize({startOnLoad: true, theme: 'neutral', flowchart: {useMaxWidth: true}});</script>"
            "</body></html>")


def build(source: Path) -> Path:
    page = source.with_suffix(".html")
    pdf = source.with_suffix(".pdf")
    title = next((line[2:].strip() for line in source.read_text(encoding="utf-8").splitlines() if line.startswith("# ")), source.stem)
    page.write_text(to_html(source.read_text(encoding="utf-8"), title), encoding="utf-8")
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--virtual-time-budget=20000",
                    f"--print-to-pdf={pdf}", str(page)], check=True, capture_output=True)
    page.unlink()
    return pdf


def main() -> None:
    for name in sys.argv[1:]:
        pdf = build(Path(name))
        try:
            from pypdf import PdfReader

            print(pdf, len(PdfReader(str(pdf)).pages), "pages")
        except ImportError:
            print(pdf)


if __name__ == "__main__":
    main()
