"""Typeset the Markdown paper and its vector figure in two columns."""

import argparse
import html
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PAPER_DIR = ROOT / "reports" / "ccf-b-paper"

CHROME_CANDIDATES = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
]

CSS = """
@page {
  size: letter;
  margin: 15mm 15mm 16mm 15mm;
  @bottom-center {
    content: counter(page);
    font-family: "Times New Roman", Georgia, serif;
    font-size: 8.5pt;
    color: #4b5563;
  }
}
* { box-sizing: border-box; }
body {
  font-family: "Times New Roman", Georgia, "Microsoft YaHei", serif;
  font-size: 10pt;
  line-height: 1.28;
  color: #111827;
  margin: 0;
  padding: 0;
}
.paper-container {
  column-count: 2;
  column-gap: 6.5mm;
  text-align: justify;
  hyphens: auto;
}
.paper-header, .abstract-box, figure.wide-fig, .wide-table-wrap {
  column-span: all;
}
.paper-header {
  text-align: center;
  margin-bottom: 10pt;
  padding-bottom: 8pt;
  border-bottom: 1.2pt solid #1f2937;
}
h1.paper-title {
  font-size: 19pt;
  text-wrap: balance;
  line-height: 1.15;
  margin: 0;
  font-weight: 700;
  color: #111827;
}
.paper-meta {
  font-size: 9.2pt;
  color: #374151;
  margin: 0;
  line-height: 1.35;
}
.abstract-box {
  background: #f8fafc;
  border-left: 2.5pt solid #0072B2;
  padding: 7pt 10pt;
  margin: 0 0 11pt 0;
  font-size: 9.8pt;
  line-height: 1.35;
}
.abstract-box h2 {
  font-size: 9.5pt;
  margin: 0 0 3pt 0;
  text-transform: uppercase;
  letter-spacing: 0.4pt;
  color: #0072B2;
}
h2 {
  font-size: 11.7pt;
  font-weight: 700;
  margin: 10pt 0 4pt 0;
  color: #111827;
  border-bottom: 0.6pt solid #d1d5db;
  padding-bottom: 1.5pt;
  break-after: avoid;
}
h3 {
  font-size: 10.4pt;
  font-weight: 700;
  margin: 7pt 0 3pt 0;
  color: #1f2937;
  break-after: avoid;
}
p {
  margin: 0 0 5pt 0;
  orphans: 2;
  widows: 2;
}
ul, ol {
  margin: 0 0 5pt 0;
  padding-left: 14pt;
}
li {
  margin-bottom: 2.5pt;
}
code {
  font-family: Consolas, "Courier New", monospace;
  font-size: 8.2pt;
  background: #f3f4f6;
  padding: 0.5pt 2.5pt;
  border-radius: 2pt;
}
a {
  color: #0072B2;
  text-decoration: none;
}
figure.wide-fig {
  margin: 7pt 0 8pt 0;
  padding: 5pt 6pt;
  border: 0.6pt solid #d1d5db;
  background: #ffffff;
  break-inside: avoid;
}
.svg-wrap svg {
  width: 100%;
  height: auto;
  display: block;
}
figcaption {
  font-size: 9pt;
  color: #374151;
  margin-top: 4pt;
  text-align: left;
  line-height: 1.3;
}
.table-wrap, .wide-table-wrap {
  margin: 6pt 0 8pt 0;
  break-inside: avoid;
}
.table-caption {
  font-size: 9pt;
  font-weight: 700;
  color: #111827;
  margin: 0 0 3pt 0;
  text-align: left;
}
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 9pt;
  font-variant-numeric: tabular-nums;
  line-height: 1.25;
}
thead th {
  border-top: 1.3pt solid #111827;
  border-bottom: 0.8pt solid #111827;
  padding: 3pt 4pt;
  font-weight: 700;
  background: #f8fafc;
}
tbody td {
  padding: 2.6pt 4pt;
  border-bottom: 0.4pt solid #e5e7eb;
}
tbody tr:last-child td {
  border-bottom: 1.3pt solid #111827;
}
.wide-table-wrap th:first-child, .wide-table-wrap td:first-child {
  white-space: nowrap;
}
blockquote {
  margin: 5pt 0;
  padding: 4pt 8pt;
  border-left: 2pt solid #9ca3af;
  background: #f9fafb;
  font-size: 8.7pt;
}
.refs-list {
  font-size: 9pt;
  text-align: left;
  line-height: 1.28;
  padding-left: 14pt;
}
.refs-list li {
  margin-bottom: 3pt;
  break-inside: avoid;
}
@media screen {
  .paper-container { max-width: 1000px; margin: 32px auto; padding: 0 24px; }
}
@media screen and (max-width: 740px) {
  .paper-container { column-count: 1; text-align: left; padding: 0 16px; }
  .wide-table-wrap, figure.wide-fig { overflow-x: auto; }
  table, .svg-wrap { min-width: 630px; }
}
"""


def inline_fmt(text):
    # Handle escaped characters & clean simple inline math tokens
    text = html.escape(text, quote=False)
    # Code spans first (protect contents)
    code_stash = []

    def _stash_code(m):
        code_stash.append(f"<code>{m.group(1)}</code>")
        return f"\x00CODE{len(code_stash)-1}\x00"

    text = re.sub(r"`([^`]+)`", _stash_code, text)
    # Links [label](url)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    # Bold & Italic
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", text)
    # Inline LaTeX cleanup for clean academic HTML
    text = text.replace(r"$\tau_{\text{int}}$", "<em>τ</em><sub>int</sub>")
    text = text.replace(r"$p_{\text{Holm}}$", "<em>p</em><sub>Holm</sub>")
    text = re.sub(r"\$([^$]+)\$", lambda m: format_inline_math(m.group(1)), text)
    for idx, c in enumerate(code_stash):
        text = text.replace(f"\x00CODE{idx}\x00", c)
    return text


def format_inline_math(expr):
    expr = expr.replace(r"\Delta", "Δ").replace(r"\kappa", "κ").replace(r"\tau", "τ")
    expr = expr.replace(r"\times", "×").replace(r"\le", "≤").replace(r"\ge", "≥").replace(r"\approx", "≈")
    expr = re.sub(r"\\text\{([^}]+)\}", r"\1", expr)
    expr = expr.replace("_{rel}", "_rel").replace("_{irrel}", "_irrel")
    expr = re.sub(r"_\{([^}]+)\}", r"<sub>\1</sub>", expr)
    expr = re.sub(r"_([A-Za-z0-9]+)", r"<sub>\1</sub>", expr)
    return f"<span class=\"math\">{expr}</span>"


def parse_table(lines, idx, paper_dir):
    # Optional caption line immediately preceding table if buffered
    hdr = [c.strip() for c in lines[idx].strip().strip("|").split("|")]
    aligns = []
    if idx + 1 < len(lines) and re.match(r"^\s*\|[\s:\-\|]+\|\s*$", lines[idx + 1]):
        sep = [c.strip() for c in lines[idx + 1].strip().strip("|").split("|")]
        for s in sep:
            if s.endswith(":") and s.startswith(":"):
                aligns.append("center")
            elif s.endswith(":"):
                aligns.append("right")
            else:
                aligns.append("left")
        idx += 2
    else:
        idx += 1
        aligns = ["left"] * len(hdr)

    rows = []
    while idx < len(lines) and lines[idx].lstrip().startswith("|"):
        cells = [c.strip() for c in lines[idx].strip().strip("|").split("|")]
        if len(cells) < len(hdr):
            cells += [""] * (len(hdr) - len(cells))
        rows.append(cells[: len(hdr)])
        idx += 1

    cls = "wide-table-wrap" if len(hdr) >= 5 else "table-wrap"
    out = [f'<div class="{cls}"><table><thead><tr>']
    for j, h in enumerate(hdr):
        al = aligns[j] if j < len(aligns) else "left"
        out.append(f'<th style="text-align:{al};">{inline_fmt(h)}</th>')
    out.append("</tr></thead><tbody>")
    for row in rows:
        out.append("<tr>")
        for j, c in enumerate(row):
            al = aligns[j] if j < len(aligns) else "left"
            out.append(f'<td style="text-align:{al};">{inline_fmt(c)}</td>')
        out.append("</tr>")
    out.append("</tbody></table></div>")
    return "\n".join(out), idx


def md_to_html(md_text, paper_dir):
    lines = md_text.splitlines()
    title = "Paper"
    meta_lines = []
    body_blocks = []
    i = 0

    # Parse Title & Header Meta
    if i < len(lines) and lines[i].startswith("# "):
        title = lines[i][2:].strip()
        i += 1
    while i < len(lines) and not lines[i].startswith("## "):
        ln = lines[i].strip()
        if ln and ln != "---":
            meta_lines.append(ln)
        i += 1

    in_refs = False
    while i < len(lines):
        ln = lines[i].strip()
        if not ln or ln == "---":
            i += 1
            continue

        # Abstract special box
        if ln == "## Abstract":
            i += 1
            abs_paras = []
            while i < len(lines) and not lines[i].startswith("## "):
                aln = lines[i].strip()
                if aln and aln != "---":
                    abs_paras.append(f"<p>{inline_fmt(aln)}</p>")
                i += 1
            body_blocks.append(f'<div class="abstract-box"><h2>Abstract</h2>{"".join(abs_paras)}</div>')
            continue

        if ln.startswith("## "):
            h_txt = ln[3:].strip()
            in_refs = h_txt.lower().startswith("references")
            body_blocks.append(f"<h2>{inline_fmt(h_txt)}</h2>")
            i += 1
            continue

        if ln.startswith("### "):
            body_blocks.append(f"<h3>{inline_fmt(ln[4:].strip())}</h3>")
            i += 1
            continue

        # Table caption (**Table N: ...**) immediately before | ... |
        if ln.startswith("**Table ") and i + 1 < len(lines) and lines[i + 1].lstrip().startswith("|"):
            cap_html = f'<p class="table-caption">{inline_fmt(ln)}</p>'
            tbl_html, i = parse_table(lines, i + 1, paper_dir)
            # Inject caption inside the table-wrap div
            tbl_html = tbl_html.replace("><table>", f">{cap_html}<table>", 1)
            body_blocks.append(tbl_html)
            continue

        if ln.startswith("|"):
            tbl_html, i = parse_table(lines, i, paper_dir)
            body_blocks.append(tbl_html)
            continue

        # Image / SVG figure ![caption](path)
        m_fig = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", ln)
        if m_fig:
            cap, rel = m_fig.group(1), m_fig.group(2)
            fpath = paper_dir / rel
            if fpath.exists() and fpath.suffix.lower() == ".svg":
                svg_src = fpath.read_text(encoding="utf-8")
                body_blocks.append(
                    f'<figure class="wide-fig"><div class="svg-wrap">{svg_src}</div>'
                    f'<figcaption>{inline_fmt(cap)}</figcaption></figure>'
                )
            else:
                body_blocks.append(
                    f'<figure class="wide-fig"><img src="{html.escape(rel)}" style="width:100%;"/>'
                    f'<figcaption>{inline_fmt(cap)}</figcaption></figure>'
                )
            i += 1
            continue

        # Bullet or ordered lists
        if ln.startswith("- ") or re.match(r"^\d+\.\s+", ln):
            ordered = bool(re.match(r"^\d+\.\s+", ln))
            tag = "ol" if ordered else "ul"
            cls = ' class="refs-list"' if in_refs else ""
            items = []
            while i < len(lines):
                cln = lines[i].strip()
                if ordered and re.match(r"^\d+\.\s+", cln):
                    items.append(re.sub(r"^\d+\.\s+", "", cln))
                    i += 1
                elif not ordered and cln.startswith("- "):
                    items.append(cln[2:].strip())
                    i += 1
                else:
                    break
            li_html = "".join(f"<li>{inline_fmt(it)}</li>" for it in items)
            body_blocks.append(f"<{tag}{cls}>{li_html}</{tag}>")
            continue

        if ln.startswith("> "):
            qlines = []
            while i < len(lines) and lines[i].strip().startswith("> "):
                qlines.append(lines[i].strip()[2:])
                i += 1
            body_blocks.append(f"<blockquote><p>{inline_fmt(' '.join(qlines))}</p></blockquote>")
            continue

        # Paragraph
        p_lines = [ln]
        i += 1
        while (
            i < len(lines)
            and lines[i].strip()
            and lines[i].strip() != "---"
            and not lines[i].lstrip().startswith(("#", "|", "- ", "> ", "![", "**Table "))
            and not re.match(r"^\d+\.\s+", lines[i].strip())
        ):
            p_lines.append(lines[i].strip())
            i += 1
        body_blocks.append(f"<p>{inline_fmt(' '.join(p_lines))}</p>")

    meta_html = "<br/>".join(inline_fmt(m) for m in meta_lines)
    header_html = f'<header class="paper-header"><h1 class="paper-title">{inline_fmt(title)}</h1><p class="paper-meta">{meta_html}</p></header>'
    body_html = "\n".join(body_blocks)
    return (
        "<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\"/>\n"
        f"<title>{html.escape(title)}</title>\n<style>{CSS}</style>\n</head>\n"
        f"<body><div class=\"paper-container\">\n{header_html}\n{body_html}\n</div></body>\n</html>\n"
    )


def find_browser():
    for c in CHROME_CANDIDATES:
        if c.exists():
            return c
    raise FileNotFoundError("No Chrome or Edge binary found for headless PDF export.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--md", type=Path, default=PAPER_DIR / "paper.md")
    parser.add_argument("--html", type=Path, default=PAPER_DIR / "paper.html")
    parser.add_argument("--pdf", type=Path, default=PAPER_DIR / "paper.pdf")
    args = parser.parse_args()

    md_src = args.md.read_text(encoding="utf-8")
    html_src = md_to_html(md_src, args.md.parent)
    args.html.write_text(html_src, encoding="utf-8")
    print(f"Wrote {args.html} ({len(html_src)} chars)")

    browser = find_browser()
    cmd = [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={args.pdf.resolve()}",
        args.html.resolve().as_uri(),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0 or not args.pdf.exists() or args.pdf.stat().st_size == 0:
        raise RuntimeError(f"PDF export failed rc={proc.returncode}: {proc.stderr[:300]}")
    print(f"Wrote {args.pdf} ({args.pdf.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
