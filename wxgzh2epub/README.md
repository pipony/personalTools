# 微信公众号文章 → EPUB 生成器

把微信公众号文章链接抓取下来，打包成一个 EPUB 电子书文件。

## 安装

需要 Python 3.10+，clone 后执行：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 使用

1. 编辑 `urls.txt`，每行粘贴一个微信文章链接：

```
# 以 # 开头的是注释
https://mp.weixin.qq.com/s/xxxxxxx
https://mp.weixin.qq.com/s/yyyyyyy
```

2. 运行脚本：

```bash
source .venv/bin/activate
python3 make_epub.py
```

macOS 用户也可以双击 `生成EPUB.command` 直接运行。

3. 生成的 EPUB 文件在 `output/` 目录下。

## 说明

- 每次请求之间有随机延迟（3-8秒），避免被限制
- 文章中的图片会自动下载并嵌入 EPUB
- 支持指定其他 URL 文件：`python3 make_epub.py my_links.txt`
