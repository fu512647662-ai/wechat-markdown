"""Convert a UTF-8 Markdown article to a standalone, copyable HTML preview."""

from __future__ import annotations

import argparse
import html
import re
from pathlib import Path
from urllib.parse import urlsplit


THEME = {
    "name": "深海蓝",
    "accent": "#1565c0",
    "accent_dark": "#0f3d6b",
    "accent_soft": "#f3f7fc",
    "border": "#d7e3f0",
    "h1": (
        "color:#0f3d6b;text-align:left;font-size:20px;font-weight:700;"
        "margin:22px 0 16px;padding:0 0 10px;border-bottom:2px solid #1565c0;"
        "line-height:1.45;letter-spacing:0.3px;"
        "font-family:PingFang SC,Helvetica Neue,Helvetica,Arial,sans-serif"
    ),
    "h2": (
        "color:#0f3d6b;font-size:17.5px;font-weight:700;margin:30px 0 14px;"
        "padding:2px 0 2px 12px;border-left:4px solid #1565c0;text-align:left;"
        "line-height:1.45;letter-spacing:0.2px;"
        "font-family:PingFang SC,Helvetica Neue,Helvetica,Arial,sans-serif"
    ),
    "h3": (
        "color:#1565c0;font-size:16px;font-weight:700;margin:22px 0 10px;"
        "padding-left:10px;border-left:3px solid #7aa7d9;text-align:left;"
        "line-height:1.45;letter-spacing:0.2px;"
        "font-family:PingFang SC,Helvetica Neue,Helvetica,Arial,sans-serif"
    ),
    "p": (
        "line-height:1.85;color:#262626;margin:15px 0;text-indent:0;"
        "text-align:left;font-size:15.5px;letter-spacing:0.25px;"
        "font-family:PingFang SC,Helvetica Neue,Helvetica,Arial,sans-serif"
    ),
}

TABLE_SEP_CELL_RE = re.compile(r"^:?-{3,}:?$")


# Match tokens before rendering so formatting never alters generated attributes.
INLINE = re.compile(
    r"`([^`]+)`"
    r"|\[([^\]]+)\]\((https?://[^\s)]+)\)"
    r"|<(https?://[^\s<>]+)>"
    r"|\*\*([^*]+)\*\*"
    r"|\*([^*]+)\*"
)


def web_url(url: str, *, image: bool = False) -> bool:
    if any(c.isspace() or ord(c) < 32 or c in '<>"\\' for c in url):
        return False
    try:
        parts = urlsplit(url)
        schemes = ("https",) if image else ("https", "http")
        return bool(parts.scheme in schemes and parts.hostname and parts.username is None)
    except ValueError:
        return False


def parse_inline(text: str) -> str:
    result = []
    pos = 0
    for match in INLINE.finditer(text):
        result.append(html.escape(text[pos:match.start()]))
        code, label, link, auto, bold, italic = match.groups()
        if code:
            result.append(
                '<code style="background:#f3f4f6;border-radius:4px;padding:0 4px;'
                f'font-size:0.93em;">{html.escape(code)}</code>'
            )
        elif link or auto:
            href = link or auto
            if web_url(href):
                result.append(
                    f'<a href="{html.escape(href)}" style="color:#1565c0;'
                    f'text-decoration:underline;">{html.escape(label or auto)}</a>'
                )
            else:
                result.append(html.escape(match.group()))
        elif bold:
            result.append(f'<strong style="color:#0f3d6b;font-weight:700;">{html.escape(bold)}</strong>')
        else:
            result.append(f"<em>{html.escape(italic)}</em>")
        pos = match.end()
    result.append(html.escape(text[pos:]))
    return "".join(result)


def split_table_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [cell.strip() for cell in s.split("|")]


def parse_table_separator(line: str) -> list[str] | None:
    if "|" not in line:
        return None
    cells = split_table_row(line)
    if not cells or any(not TABLE_SEP_CELL_RE.match(c) for c in cells):
        return None
    aligns: list[str] = []
    for c in cells:
        if c.startswith(":") and c.endswith(":"):
            aligns.append("center")
        elif c.endswith(":"):
            aligns.append("right")
        else:
            aligns.append("left")
    return aligns


def parse_markdown(content: str) -> list[tuple[str, object]]:
    lines = content.lstrip("\ufeff").splitlines()
    result: list[tuple[str, object]] = []
    i = 0
    n = len(lines)
    in_code_block = False
    code_content: list[str] = []

    while i < n:
        raw_line = lines[i]
        if raw_line.startswith("```"):
            if in_code_block:
                result.append(("code", "\n".join(code_content)))
                code_content = []
                in_code_block = False
            else:
                in_code_block = True
            i += 1
            continue

        if in_code_block:
            code_content.append(raw_line)
            i += 1
            continue

        line = raw_line.strip()
        if not line:
            i += 1
            continue

        # ::摘要 ... :: 核心看点卡片
        if line == "::摘要":
            i += 1
            items: list[str] = []
            while i < n and lines[i].strip() != "::":
                item_line = lines[i].strip()
                if item_line:
                    if item_line.startswith(("- ", "* ")):
                        item_line = item_line[2:].strip()
                    items.append(parse_inline(item_line))
                i += 1
            if i == n:
                raise ValueError("摘要缺少单独一行的结束标记 ::")
            i += 1
            if items:
                result.append(("summary", items))
            continue

        # Markdown 图片（检查下一非空行是否为 *图注*）
        image_match = re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)", line)
        if image_match:
            alt = image_match.group(1).strip()
            src = image_match.group(2).strip()
            if not web_url(src, image=True):
                raise ValueError(f"第 {i + 1} 行的图片需要有效的 HTTPS 地址")
            result.append(("image", (alt, src)))
            # 检查紧随的纯斜体图注（如 *图：...*）
            j = i + 1
            while j < n and not lines[j].strip():
                j += 1
            if j < n:
                cap_match = re.fullmatch(r"\*([^*\n]+)\*", lines[j].strip())
                if cap_match and not lines[j].strip().startswith("**"):
                    result.append(("caption", html.escape(cap_match.group(1).strip())))
                    i = j + 1
                    continue
            i += 1
            continue

        # Markdown 表格（表头行 + 分隔行 + 数据行）
        if "|" in line and i + 1 < n:
            aligns = parse_table_separator(lines[i + 1].strip())
            if aligns is not None:
                headers = [parse_inline(c) for c in split_table_row(line)]
                if len(headers) == len(aligns):
                    i += 2
                    body_rows: list[list[str]] = []
                    while i < n:
                        row_line = lines[i].strip()
                        if not row_line or "|" not in row_line:
                            break
                        raw_cells = split_table_row(row_line)
                        if all(not c.strip() for c in raw_cells):
                            i += 1
                            continue
                        cells = [parse_inline(c) for c in raw_cells]
                        if len(cells) < len(headers):
                            cells.extend([""] * (len(headers) - len(cells)))
                        elif len(cells) > len(headers):
                            raise ValueError(f"第 {i + 1} 行的列数超过表头，请检查竖线")
                        body_rows.append(cells)
                        i += 1
                    result.append(("table", (headers, aligns, body_rows)))
                    continue

        if line.startswith("\\# ") or line.startswith("\\## ") or line.startswith("\\### "):
            line = line[1:]

        if line.startswith("# "):
            result.append(("h1", line[2:].strip()))
        elif line.startswith("## "):
            result.append(("h2", line[3:].strip()))
        elif line.startswith("### "):
            result.append(("h3", line[4:].strip()))
        elif line.startswith("- ") or line.startswith("* "):
            result.append(("ul_li", parse_inline(line[2:].strip())))
        elif re.match(r"^\d+\.\s+", line):
            item_text = re.sub(r"^\d+\.\s+", "", line)
            result.append(("ol_li", parse_inline(item_text.strip())))
        elif line.startswith("> "):
            result.append(("blockquote", parse_inline(line[2:].strip())))
        else:
            result.append(("p", parse_inline(line)))

        i += 1

    if in_code_block:
        result.append(("code", "\n".join(code_content)))
    return result


def render_summary_card(items: list[str], theme: dict[str, str]) -> str:
    rows_html = []
    for item in items:
        rows_html.append(
            '<p style="margin:7px 0;font-size:14.5px;line-height:1.75;color:#243447;'
            'text-indent:0;text-align:left;">'
            f'<span style="color:{theme["accent"]};font-weight:700;margin-right:6px;">▪</span>{item}</p>'
        )
    return (
        f'<section style="background:{theme["accent_soft"]};border:1px solid {theme["border"]};'
        f'border-left:4px solid {theme["accent"]};border-radius:6px;padding:14px 16px;margin:16px 0 22px;">'
        f'<p style="margin:0 0 8px;font-size:14px;font-weight:700;color:{theme["accent_dark"]};'
        'letter-spacing:0.6px;text-indent:0;">核心看点</p>'
        + "".join(rows_html)
        + "</section>"
    )


def render_table(headers: list[str], aligns: list[str], body_rows: list[list[str]], theme: dict[str, str]) -> str:
    th_cells = []
    for h_text, align in zip(headers, aligns):
        th_cells.append(
            f'<th style="padding:9px 10px;border:1px solid {theme["border"]};background:#eaf2fb;'
            f'color:{theme["accent_dark"]};font-weight:700;text-align:{align};'
            'font-size:13.5px;line-height:1.5;">'
            f"{h_text}</th>"
        )
    tr_html = [f"<tr>{''.join(th_cells)}</tr>"]
    for idx, row in enumerate(body_rows):
        bg = "#ffffff" if idx % 2 == 0 else "#f8fbfe"
        td_cells = []
        for cell, align in zip(row, aligns):
            td_cells.append(
                f'<td style="padding:8px 10px;border:1px solid {theme["border"]};background:{bg};'
                f'color:#262626;text-align:{align};font-size:13.5px;line-height:1.55;">'
                f"{cell}</td>"
            )
        tr_html.append(f"<tr>{''.join(td_cells)}</tr>")

    return (
        '<section style="margin:18px 0;overflow-x:auto;">'
        '<table style="width:100%;border-collapse:collapse;border-spacing:0;'
        'font-family:PingFang SC,Helvetica Neue,Helvetica,Arial,sans-serif;">'
        f"<thead>{tr_html[0]}</thead>"
        f"<tbody>{''.join(tr_html[1:])}</tbody>"
        "</table></section>"
    )


def generate_html(
    title: str,
    content_lines: list[tuple[str, object]],
    theme: dict[str, str],
) -> str:
    content_html: list[str] = []
    list_kind: str | None = None
    list_items: list[str] = []

    def flush_list() -> None:
        nonlocal list_kind, list_items
        if list_kind and list_items:
            tag = "ul" if list_kind == "ul_li" else "ol"
            content_html.append(f'<{tag} style="margin:12px 0 16px;padding-left:1.5em;">' + "".join(list_items) + f"</{tag}>")
        list_kind = None
        list_items = []

    for tag, payload in content_lines:
        if tag in ("ul_li", "ol_li"):
            if list_kind and list_kind != tag:
                flush_list()
            list_kind = tag
            list_items.append(
                '<li style="line-height:1.85;color:#262626;margin:6px 0;font-size:15.5px;'
                f'letter-spacing:0.2px;text-align:left;">{payload}</li>'
            )
            continue

        flush_list()

        if tag == "h1":
            content_html.append(f'<h1 style="{theme["h1"]}">{html.escape(str(payload))}</h1>')
        elif tag == "h2":
            content_html.append(f'<h2 style="{theme["h2"]}">{html.escape(str(payload))}</h2>')
        elif tag == "h3":
            content_html.append(f'<h3 style="{theme["h3"]}">{html.escape(str(payload))}</h3>')
        elif tag == "summary":
            content_html.append(render_summary_card(payload, theme))  # type: ignore[arg-type]
        elif tag == "table":
            headers, aligns, body_rows = payload  # type: ignore[misc]
            content_html.append(render_table(headers, aligns, body_rows, theme))
        elif tag == "image":
            alt, src = payload  # type: ignore[misc]
            content_html.append(
                '<p style="margin:18px 0 12px;text-align:center;text-indent:0;">'
                f'<img src="{html.escape(src, quote=True)}" alt="{html.escape(alt, quote=True)}" '
                'style="max-width:100%;height:auto;border-radius:6px;display:block;margin:0 auto;" />'
                "</p>"
            )
        elif tag == "caption":
            content_html.append(
                '<p style="margin:-4px 0 18px;text-align:center;text-indent:0;'
                f'color:#6b7c8f;font-size:13px;line-height:1.55;">{payload}</p>'
            )
        elif tag == "blockquote":
            content_html.append(
                f'<blockquote style="background:{theme["accent_soft"]};border-left:3px solid {theme["accent"]};'
                'padding:13px 16px;margin:18px 0;color:#2c435a;font-size:14.5px;line-height:1.8;'
                f'border-radius:0 6px 6px 0;text-align:left;text-indent:0;">{payload}</blockquote>'
            )
        elif tag == "code":
            content_html.append(
                '<pre style="background:#263238;color:#aed581;padding:14px;border-radius:8px;'
                f'overflow-x:auto;font-size:13px;line-height:1.6;margin:14px 0;"><code>{html.escape(str(payload))}</code></pre>'
            )
        else:
            content_html.append(f'<p style="{theme["p"]}">{payload}</p>')

    flush_list()

    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="referrer" content="no-referrer">
    <title>{html.escape(title)}</title>
    <style>
        body {{ max-width: 740px; margin: 0 auto; background: #f3f6fa;
                color: #0f3d6b; font: 14px/1.5 system-ui, sans-serif; }}
        header {{ display: flex; align-items: center; justify-content: space-between;
                  gap: 12px; padding: 16px; }}
        button {{ background: #1565c0; color: white; border: none; padding: 10px 18px;
                  border-radius: 6px; cursor: pointer; font: inherit; white-space: nowrap; }}
        #content {{ background: white; padding: 12px clamp(16px, 5vw, 44px) 36px;
                    border-radius: 8px; overflow-wrap: anywhere; }}
        @media print {{ header {{ display: none; }} }}
    </style>
</head>
<body>
    <header>
        <span id="status" role="status">正文预览</span>
        <button type="button" onclick="copyContent()">复制正文</button>
    </header>
    <main id="content">{''.join(content_html)}</main>
    <script>
        function copyContent() {{
            const range = document.createRange();
            range.selectNodeContents(document.getElementById('content'));
            const selection = window.getSelection();
            selection.removeAllRanges();
            selection.addRange(range);
            let copied = false;
            try {{ copied = document.execCommand('copy'); }} catch {{ /* Keep text selected. */ }}
            document.getElementById('status').textContent = copied
                ? '已复制，可粘贴到编辑器'
                : '正文已选中，请手动复制';
            if (copied) selection.removeAllRanges();
        }}
    </script>
</body>
</html>'''


def render(content: str) -> str:
    blocks = parse_markdown(content)
    if not blocks:
        raise ValueError("文章为空，请加上正文")
    title = next((str(value) for tag, value in blocks if tag == "h1"), "文章预览")
    return generate_html(title, blocks, THEME)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="UTF-8 Markdown 文件")
    parser.add_argument("-o", "--output", type=Path, help="另存为 .html，默认与原文同名")
    args = parser.parse_args()
    destination = args.output or args.source.with_suffix(".html")
    if destination.suffix.lower() != ".html":
        parser.error("输出文件名应以 .html 结尾")
    try:
        page = render(args.source.read_text(encoding="utf-8-sig"))
        with destination.open("x", encoding="utf-8") as stream:
            stream.write(page)
    except FileExistsError:
        parser.error("目标文件已存在，请用 -o 另选一个文件名")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(destination)


if __name__ == "__main__":
    main()
