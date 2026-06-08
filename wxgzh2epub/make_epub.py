#!/usr/bin/env python3
"""
微信公众号文章 → EPUB 生成器

用法:
  1. 把文章链接粘贴到 urls.txt，一行一个
  2. 运行: source .venv/bin/activate && python3 make_epub.py
  3. 输出: output/微信公众号文章合集_YYYY-MM-DD.epub

也支持指定文件:
  python3 make_epub.py my_links.txt
"""

import os
import re
import sys
import time
import random
import hashlib
from datetime import datetime

import requests
from bs4 import BeautifulSoup, Tag
from ebooklib import epub
from readability import Document

# ---------- 配置 ----------
DEFAULT_URLS_FILE = "urls.txt"
OUTPUT_DIR = "output"
REQUEST_DELAY = (3, 8)  # 每次请求间隔秒数范围，避免被限
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36"
    ),
}


# ---------- 抓取文章 ----------
def fetch_article(url: str) -> dict:
    """从 mp.weixin.qq.com 抓取单篇文章，返回标题、作者、正文HTML、发布时间。"""
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    resp.encoding = "utf-8"
    html = resp.text

    soup = BeautifulSoup(html, "lxml")

    # 标题
    title_el = soup.select_one("#activity-name")
    title = title_el.get_text(strip=True) if title_el else "未知标题"

    # 作者/公众号名
    author_el = soup.select_one("#js_name")
    author = author_el.get_text(strip=True) if author_el else "未知公众号"

    # 发布时间
    time_el = soup.select_one("#publish_time")
    publish_time = time_el.get_text(strip=True) if time_el else ""

    # 正文内容
    content_el = soup.select_one("#js_content")
    if not content_el:
        # 有些旧版页面结构不同，用 readability 兜底
        doc = Document(html)
        content_html = doc.summary()
    else:
        # 移除微信懒加载的隐藏样式（visibility:hidden / opacity:0）
        if content_el.has_attr("style"):
            del content_el["style"]

        # 处理图片：data-src → src
        for img in content_el.find_all("img"):
            data_src = img.get("data-src")
            if data_src:
                img["src"] = data_src
            # 移除 lazyload 相关属性
            for attr in list(img.attrs):
                if attr.startswith("data-") and attr != "data-src":
                    del img[attr]

        # 移除 script/style 标签
        for tag in content_el.find_all(["script", "style"]):
            tag.decompose()

        content_html = str(content_el)

    return {
        "title": title,
        "author": author,
        "content_html": content_html,
        "publish_time": publish_time,
    }


def download_images(content_html: str, book: epub.EpubBook) -> str:
    """下载文章中的图片并嵌入 EPUB，返回替换后的 HTML。"""
    soup = BeautifulSoup(content_html, "lxml")
    images = soup.find_all("img")

    for i, img in enumerate(images):
        src = img.get("src")
        if not src or src.startswith("data:"):
            continue

        try:
            resp = requests.get(src, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            content_type = resp.headers.get("Content-Type", "image/jpeg")
            ext = "jpg"
            if "png" in content_type:
                ext = "png"
            elif "gif" in content_type:
                ext = "gif"
            elif "webp" in content_type:
                ext = "webp"
            elif "svg" in content_type:
                ext = "svg"

            img_id = f"img_{hashlib.md5(src.encode()).hexdigest()[:10]}"
            img_path = f"images/{img_id}.{ext}"

            epub_image = epub.EpubImage()
            epub_image.file_name = img_path
            epub_image.media_type = content_type
            epub_image.content = resp.content
            book.add_item(epub_image)

            img["src"] = img_path
        except Exception:
            # 图片下载失败就跳过，保留原始 URL
            pass

    return str(soup)


# ---------- 构建 EPUB ----------
def build_epub(articles: list, output_path: str):
    """把文章列表打包成 EPUB 文件。"""
    book = epub.EpubBook()

    today = datetime.now().strftime("%Y-%m-%d")
    book.set_identifier(f"wechat-articles-{today}")
    book.set_title(f"微信公众号文章合集 {today}")
    book.set_language("zh-CN")

    # 基础 CSS 样式
    style = epub.EpubItem(
        uid="style",
        file_name="style/default.css",
        media_type="text/css",
        content="""
body { font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
       line-height: 1.8; padding: 0.5em 0.2em; color: #333; }
h1 { font-size: 1.4em; border-bottom: 1px solid #ccc; padding-bottom: 0.3em; }
h2 { font-size: 1.1em; color: #666; margin-top: 0.5em; }
img { max-width: 100%; height: auto; margin: 0.5em 0; }
.article { margin-bottom: 3em; page-break-after: always; }
.meta { color: #999; font-size: 0.85em; margin-bottom: 1em; }
""".encode("utf-8"),
    )
    book.add_item(style)

    chapters = []
    toc_items = []

    for idx, art in enumerate(articles):
        title = art["title"]
        author = art["author"]
        publish_time = art.get("publish_time", "")
        content_html = art["content_html"]

        # 下载图片并替换
        content_html = download_images(content_html, book)

        # 构建 body 内容（不要包含完整的 html/head/body，ebooklib 会自动包装）
        meta_line = author
        if publish_time:
            meta_line += f" | {publish_time}"

        body_html = (
            f'<div class="article">'
            f"<h1>{title}</h1>"
            f'<div class="meta">{meta_line}</div>'
            f"{content_html}"
            f"</div>"
        )

        chapter = epub.EpubHtml(
            title=title,
            file_name=f"article_{idx+1}.xhtml",
            lang="zh-CN",
        )
        chapter.set_content(body_html.encode("utf-8"))
        chapter.add_item(style)
        book.add_item(chapter)
        chapters.append(chapter)
        toc_items.append(chapter)

    # 目录
    book.toc = toc_items

    # 添加导航文件
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())

    # 书脊
    book.spine = ["nav"] + chapters

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    epub.write_epub(output_path, book, {})
    print(f"\n✅ EPUB 已生成: {output_path}")


# ---------- 主流程 ----------
def read_urls(filepath: str) -> list[str]:
    """从文件读取 URL 列表，忽略空行和注释。"""
    urls = []
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                urls.append(line)
    return urls


def main():
    urls_file = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URLS_FILE

    if not os.path.exists(urls_file):
        print(f"错误: 找不到 {urls_file}")
        print(f"请创建 {urls_file}，每行粘贴一个微信文章链接")
        sys.exit(1)

    urls = read_urls(urls_file)
    if not urls:
        print(f"错误: {urls_file} 里没有有效的链接")
        sys.exit(1)

    print(f"共 {len(urls)} 篇文章待处理\n")

    articles = []

    for i, url in enumerate(urls):
        print(f"[{i+1}/{len(urls)}] 处理: {url[:60]}...")

        # 抓取
        try:
            art = fetch_article(url)
            print(f"  ↳ 抓取成功: {art['title']} (by {art['author']})")
            articles.append(art)
        except Exception as e:
            print(f"  ↳ 抓取失败: {e}")

        # 延迟，避免被限
        if i < len(urls) - 1:
            delay = random.uniform(*REQUEST_DELAY)
            print(f"  ↳ 等待 {delay:.1f}s...")
            time.sleep(delay)

    if not articles:
        print("\n没有成功抓取到任何文章")
        sys.exit(1)

    # 生成 EPUB
    today = datetime.now().strftime("%Y-%m-%d")
    output_path = os.path.join(OUTPUT_DIR, f"微信公众号文章合集_{today}.epub")
    build_epub(articles, output_path)

    print(f"\n共收录 {len(articles)} 篇文章")


if __name__ == "__main__":
    main()
