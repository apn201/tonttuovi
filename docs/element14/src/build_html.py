"""post.md -> post.html, one file with the pictures inside, for pasting into the element14 editor."""
import base64
import io
import os
import re

import markdown
from PIL import Image

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
md = open(os.path.join(D, "post.md"), encoding="utf-8").read()
h = markdown.markdown(md, extensions=["tables", "fenced_code", "sane_lists"])


def img(m):
    alt, src = m.group(1), m.group(2)
    im = Image.open(os.path.join(D, src)).convert("RGB")
    im.thumbnail((1200, 1200))
    b = io.BytesIO()
    png = src.endswith(".png") and "annotated" not in src
    im.save(b, "PNG", optimize=True) if png else im.save(b, "JPEG", quality=84)
    uri = "data:image/%s;base64,%s" % ("png" if png else "jpeg", base64.b64encode(b.getvalue()).decode())
    return (f'<img alt="{alt}" src="{uri}" style="max-width:100%;max-height:800px"><br>'
            f'<em style="color:#666">{alt}</em>')


h, n = re.subn(r'<img alt="([^"]*)" src="([^"]*)" ?/?>', img, h)
h = re.sub(r"\[(VIDEO|fill|STL files|link to)([^\]]*)\]", r'<mark>[\1\2]</mark>', h)
h = h.replace("<pre>", '<pre style="background:#f4f4f1;padding:12px;overflow-x:auto;font-size:14px;line-height:1.4">')
h = h.replace("<table>", '<table border="1" cellpadding="6" style="border-collapse:collapse">')
open(os.path.join(D, "post.html"), "w", encoding="utf-8").write(
    "<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'>"
    "<title>Elf Club: a tonttuovi with a bouncer</title><body style='max-width:820px;margin:30px auto;padding:0 16px;"
    "font:17px/1.55 Segoe UI,Arial,sans-serif;color:#222;background:#fff'>" + h + "</body></html>")
print(n, "pictures,", len(re.findall(r"<pre", h)), "code blocks,", len(re.sub("<[^>]+>", " ", re.sub(r'src="[^"]*"', "", h)).split()), "words")
