"""補 SEO 標記＋產 sitemap.xml（2026-12-02）。

做什麼：
  1. 37 個單元頁：補 description、canonical、og:*、twitter:*，<html lang> 統一成 zh-Hant-TW
     描述一律取自 list.html 卡片上現成的說明（不另寫文案）
  2. 主頁（index／list／portfolio／大富翁兩頁）：補缺的 canonical、description、og:*，統一 lang
  3. 產 sitemap.xml（lastmod 取該檔最後一次 git commit 日期）

規則：
  - 只補「沒有的」標記；已經手寫的 meta 不覆蓋
  - 自動補的標記包在 <!-- seo:auto --> … <!-- /seo:auto --> 之間，重跑只換這一段（可重複執行）
  - 新增單元：先把卡片加進 list.html，再跑 `python tools/seo.py`

用法：在 repo 根目錄 `python tools/seo.py`；`--check` 只列出會改哪些檔、不寫入
"""
import html
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://u8961310.github.io/edtech-portfolio/"
OG_IMAGE = SITE + "assets/og/og-cover.jpg"
SITE_NAME = "資訊教育互動教材地圖"
LANG = "zh-Hant-TW"
BEGIN, END = "<!-- seo:auto -->", "<!-- /seo:auto -->"

# 主頁：路徑 → (canonical 路徑, 沒有 description 時才用的說明)
# 大富翁說明與個人網站 src/data/games.ts 同一份文字
PAGES = {
    "index.html": ("", None),
    "list.html": ("list.html", "國小資訊課 {n} 個互動遊戲單元總覽，依年級與主題分組：滑鼠、鍵盤打字、運算思維、資訊安全與數位創作。免安裝、免登入，教室電腦打開瀏覽器就能玩。"),
    "portfolio.html": ("portfolio.html", None),
    "board/index.html": ("board/", "資訊大富翁：森林大冒險。擲骰走格子答題，練資安、護眼、密碼、個資和硬體常識；過關可列印證書。"),
    "board/ocean.html": ("board/ocean.html", "資訊大富翁：海洋大探索。同一套大富翁玩法，主題換成檔案管理：存放位置、資料夾、資源回收桶、檔名與備份。"),
}

# 作品集頁的人物結構化資料，@id 指向個人網站同一個人，讓搜尋引擎把兩站連起來
PERSON_JSONLD = (
    '<script type="application/ld+json">'
    '{"@context":"https://schema.org","@type":"ProfilePage",'
    '"url":"' + SITE + 'portfolio.html",'
    '"mainEntity":{"@type":"Person","@id":"https://u8961310.github.io/#person","name":"陳冠廷","alternateName":"蛋糕",'
    '"url":"https://u8961310.github.io/","jobTitle":"軟體工程師",'
    '"description":"國小資訊教師兼資訊組長、軟體工程師；製作免費的 K12 資訊課互動教材。",'
    '"sameAs":["https://github.com/u8961310","https://u8961310.github.io/"]}}'
    "</script>"
)


def strip_tags(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s)).strip()


def read_cards():
    """list.html 每張單元卡：slug → (標題, 說明)"""
    src = (ROOT / "list.html").read_text(encoding="utf-8")
    cards = {}
    for m in re.finditer(r'<a href="\./units/([^/"]+)/index\.html" class="card"[^>]*>(.*?)</a>', src, re.S):
        slug, inner = m.group(1), m.group(2)
        t = re.search(r'<h3 class="card-title">(.*?)</h3>', inner, re.S)
        d = re.search(r'<p class="card-desc">(.*?)</p>', inner, re.S)
        if t and d:
            cards[slug] = (strip_tags(t.group(1)), strip_tags(d.group(1)))
    return cards


def has(head: str, attr: str, name: str) -> bool:
    """head（扣掉自動區段）裡是否已有這個 meta／link"""
    return re.search(rf'{attr}="{re.escape(name)}"', head) is not None


def build_block(head_manual: str, url: str, title: str, desc: str | None, extra: str = "") -> str:
    tags = []
    esc = lambda s: html.escape(s, quote=True)
    if desc and not has(head_manual, "name", "description"):
        tags.append(f'<meta name="description" content="{esc(desc)}">')
    if not re.search(r'rel="canonical"', head_manual):
        tags.append(f'<link rel="canonical" href="{url}">')
    og = {
        "og:type": "website",
        "og:locale": "zh_TW",
        "og:site_name": SITE_NAME,
        "og:title": title,
        "og:url": url,
        "og:image": OG_IMAGE,
    }
    if desc:
        og["og:description"] = desc
    for k, v in og.items():
        if not has(head_manual, "property", k):
            tags.append(f'<meta property="{k}" content="{esc(v)}">')
    if not has(head_manual, "name", "twitter:card"):
        tags.append('<meta name="twitter:card" content="summary_large_image">')
    if extra:
        tags.append(extra)
    if not tags:
        return ""
    return BEGIN + "\n" + "\n".join(tags) + "\n" + END


def patch(path: Path, url: str, desc: str | None, extra: str = "", write: bool = True) -> bool:
    raw = path.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    text = raw.replace("\r\n", "\n")

    # 先拿掉舊的自動區段，再判斷手寫的有哪些
    text_wo = re.sub(rf"\n?{re.escape(BEGIN)}.*?{re.escape(END)}", "", text, flags=re.S)
    head_end = text_wo.find("</head>")
    if head_end < 0:
        print(f"  ⚠ {path.relative_to(ROOT)} 沒有 </head>，略過")
        return False
    head_manual = text_wo[:head_end]
    t = re.search(r"<title>(.*?)</title>", head_manual, re.S)
    title = strip_tags(t.group(1)) if t else SITE_NAME

    block = build_block(head_manual, url, title, desc, extra)
    new = text_wo
    if block:
        # 放在 </title> 後面（沒有 title 就放 </head> 前）
        anchor = new.find("</title>")
        pos = anchor + len("</title>") if anchor >= 0 else head_end
        new = new[:pos] + "\n" + block + new[pos:]

    # lang 統一
    new = re.sub(r'<html([^>]*?)\slang="[^"]*"', rf'<html\1 lang="{LANG}"', new, count=1)

    if new == text:
        return False
    if write:
        path.write_bytes(new.replace("\n", nl).encode("utf-8"))
    return True


def lastmod(path: Path) -> str:
    out = subprocess.run(
        ["git", "log", "-1", "--format=%cs", "--", str(path.relative_to(ROOT))],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    ).stdout.strip()
    return out or subprocess.run(["git", "log", "-1", "--format=%cs"], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main():
    write = "--check" not in sys.argv
    cards = read_cards()
    changed, urls = [], []

    for rel, (canon, fallback_desc) in PAGES.items():
        p = ROOT / rel
        if not p.exists():
            print(f"  ⚠ 找不到 {rel}，略過")
            continue
        desc = fallback_desc.format(n=len(cards)) if fallback_desc else None
        extra = PERSON_JSONLD if rel == "portfolio.html" else ""
        if patch(p, SITE + canon, desc, extra, write):
            changed.append(rel)
        urls.append((SITE + canon, lastmod(p)))

    missing = []
    for slug, (title, desc) in sorted(cards.items()):
        p = ROOT / "units" / slug / "index.html"
        if not p.exists():
            missing.append(slug)
            continue
        url = f"{SITE}units/{slug}/index.html"
        if patch(p, url, desc, "", write):
            changed.append(f"units/{slug}")
        urls.append((url, lastmod(p)))

    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url>\n    <loc>{u}</loc>\n    <lastmod>{d}</lastmod>\n  </url>\n" for u, d in urls)
        + "</urlset>\n"
    )
    if write:
        (ROOT / "sitemap.xml").write_text(sitemap, encoding="utf-8", newline="\n")

    print(f"單元卡 {len(cards)} 張；{'改了' if write else '會改'} {len(changed)} 個檔；sitemap {len(urls)} 個網址")
    if missing:
        print("  ⚠ list.html 有卡片但找不到單元頁：", ", ".join(missing))
    for c in changed:
        print("  -", c)


if __name__ == "__main__":
    main()
