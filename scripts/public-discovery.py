#!/usr/bin/env python3
"""Goku optional post-build public discovery integration (stdlib only).
Exports rendered, intentionally public sitemap pages, never source trees or evidence directories.
"""
import argparse
import html
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit, unquote, quote
import xml.etree.ElementTree as ET

NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
ATOM = "http://www.w3.org/2005/Atom"
VOID = set("area base br col embed hr img input link meta param source track wbr".split())
SKIP = set("script style svg nav aside template noscript button input select textarea canvas".split())
BLOCK = set("p div section article main figure figcaption blockquote pre ul ol dl table tr details summary hr".split())

class Page(HTMLParser):
    def __init__(self, source, url):
        super().__init__(convert_charrefs=True)
        self.url = url
        self.stack = []
        self.meta = {}
        self.canonical = []
        self.title = ""
        self.parts = []
        self.roots = 0
        self.feed(source)
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        parent = self.stack[-1] if self.stack else {}
        content = parent.get("content", False) or a.get("id") == "content" or tag == "main"
        if content and not parent.get("content"): self.roots += 1
        skip = parent.get("skip", False) or tag in SKIP or "hidden" in a or a.get("aria-hidden") == "true" or "meta-container" in a.get("class", "").split()
        if tag == "meta" and not content:
            k = a.get("name") or a.get("property")
            if k: self.meta[k.lower()] = a.get("content", "")
        if tag == "link" and "canonical" in a.get("rel", "").split(): self.canonical.append(a.get("href", ""))
        if tag == "title": self.title = ""
        if content and not skip:
            if tag in BLOCK: self.parts.append("\n\n")
            if re.fullmatch(r"h[1-6]", tag): self.parts.append("\n\n" + "#" * int(tag[1]) + " ")
            if tag == "li": self.parts.append("\n- ")
            if tag in ("br","hr"): self.parts.append("\n")
            if tag in ("th","td"): self.parts.append(" | ")
            if tag == "img" and a.get("alt"): self.parts.append(" [Image: " + a["alt"] + "] ")
        if tag not in VOID:
            self.stack.append({"tag": tag, "content": content, "skip": skip, "href": a.get("href") if tag == "a" else None})
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID: self.handle_endtag(tag)
    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i]["tag"] == tag:
                frame = self.stack[i]
                del self.stack[i:]
                if frame["content"] and not frame["skip"]:
                    if tag == "a" and frame["href"]:
                        u = urljoin(self.url, frame["href"])
                        if urlsplit(u).scheme in ("http", "https"):
                            self.parts.append(" (" + u + ")")
                    if tag in BLOCK or re.fullmatch(r"h[1-6]", tag): self.parts.append("\n\n")
                break
    def handle_data(self, data):
        f = self.stack[-1] if self.stack else {}
        if f.get("tag") == "title": self.title += data
        if f.get("content") and not f.get("skip"):
            in_pre = any(x["tag"] == "pre" for x in self.stack)
            self.parts.append(data if in_pre else re.sub(r"\s+", " ", data))
    def text(self):
        return re.sub(r"\n\s*\n(?:\s*\n)*", "\n\n", "".join(self.parts)).strip()

def esc(x): return html.escape(str(x), quote=True)
def json_script(x): return json.dumps(x, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
def write(path, value): path.write_text(value, encoding="utf-8")
def xml_write(path, root, ns=None):
    if ns: ET.register_namespace("", ns)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
def public_url(value, origin, prefix):
    u = urlsplit(urljoin(origin + "/", value))
    if (u.scheme, u.netloc) != (urlsplit(origin).scheme, urlsplit(origin).netloc):
        raise ValueError("unexpected public URL: " + value)
    path = u.path.rstrip("/") + "/"
    if not path.startswith(prefix + "/"):
        raise ValueError("URL outside site prefix: " + value)
    if u.query or u.fragment or any(x in (".","..") for x in unquote(path).split("/")):
        raise ValueError("invalid canonical path: " + value)
    return origin + path
def file_for(out, url, prefix):
    path = unquote(urlsplit(url).path)
    f = (out / path[len(prefix):].strip("/") / "index.html").resolve()
    if not f.is_relative_to(out.resolve()): raise ValueError("unsafe page path")
    return f

def upsert_head(source, tags):
    # Replace only previously generated blocks and pre-existing canonical/OG URL.
    source = re.sub(r"<!-- goku-discovery:start -->[\s\S]*?<!-- goku-discovery:end -->\s*", "", source)
    m = re.search(r"<head\b[^>]*>([\s\S]*?)</head\s*>", source, re.I)
    if not m: raise ValueError("HTML missing head")
    head = m.group(1)
    def remove(match):
        tag = match.group(0)
        p = Page(tag, "")
        if p.canonical or "og:url" in p.meta: return ""
        return tag
    head = re.sub(r"<(?:meta|link)\b(?:\"[^\"]*\"|'[^']*'|[^'\">])*>", remove, head, flags=re.I)
    return source[:m.start(1)] + head + "\n<!-- goku-discovery:start -->\n" + "\n".join(tags) + "\n<!-- goku-discovery:end -->\n" + source[m.end(1):]

def run(out, cfg, token=""):
    origin = cfg["origin"].rstrip("/")
    prefix = cfg.get("prefix", "").rstrip("/")
    if not re.fullmatch(r"https://[^/]+", origin): raise ValueError("origin must be HTTPS hostname")
    if prefix and not re.fullmatch(r"/[a-zA-Z0-9/_-]+", prefix): raise ValueError("invalid prefix")
    base = origin + prefix + "/"
    author = {"@type":"Person", "@id":origin+"/#person", "name":cfg["author"], "url":origin+"/", "sameAs":cfg.get("author_same_as", [])}
    site = {"@type":"WebSite", "@id":base+"#website", "name":cfg["name"], "url":base, "publisher":{"@id":author["@id"]}}
    sitemap = ET.parse(out / "sitemap.xml").getroot()
    # Explicit opt-in for public static pages copied outside Goku's page index.
    existing = {public_url(x.text, origin, prefix) for x in sitemap.findall(".//{"+NS+"}loc") if x.text}
    extra = {}
    for item in cfg.get("extra_public_pages", []):
        url = public_url(item["path"], origin, prefix)
        extra[url] = item
        if url not in existing:
            ET.SubElement(ET.SubElement(sitemap, "{"+NS+"}url"), "{"+NS+"}loc").text = url
            existing.add(url)
    rows = []
    excluded = set()
    seen = set()
    mode = cfg.get("analytics", "cloudflare-auto")
    if mode not in ("off", "cloudflare-auto", "cloudflare-manual"): raise ValueError("unknown analytics mode")
    if mode == "cloudflare-manual" and not re.fullmatch(r"[0-9a-fA-F]{32}", token):
        raise ValueError("manual Cloudflare mode requires a valid public site token in CF_WEB_ANALYTICS_TOKEN")
    for node in list(sitemap):
        loc = node.find("{"+NS+"}loc")
        if loc is None or not loc.text: raise ValueError("sitemap entry without location")
        url = public_url(loc.text, origin, prefix)
        if url in seen: raise ValueError("duplicate public page: "+url)
        seen.add(url)
        path = file_for(out, url, prefix)
        source = path.read_text(encoding="utf-8")
        source = re.sub(r"<!-- goku-discovery:start -->[\s\S]*?<!-- goku-discovery:end -->\s*", "", source)
        page = Page(source, url)
        directives = " ".join(v for k,v in page.meta.items() if k in ("robots","googlebot","gptbot","claudebot","ccbot","oai-searchbot","bingbot","claude-searchbot")).lower()
        # Conservative: never re-export a page with an indexing or snippet restriction.
        if any(re.search(r"\b"+x+r"\b", directives) for x in ("noindex","none","nosnippet","noarchive")) or page.meta.get("goku-agent-export","").lower()=="off":
            excluded.add(url); sitemap.remove(node)
            (path.parent / "index.md").unlink(missing_ok=True)
            continue
        if page.canonical:
            try: canonical = public_url(page.canonical[0],origin,prefix)
            except ValueError: canonical = None
            if canonical != url:
                excluded.add(url); sitemap.remove(node)
                (path.parent / "index.md").unlink(missing_ok=True)
                continue
        if not page.roots: raise ValueError("missing content root: "+str(path))
        loc.text = url
        title = page.title.strip() or cfg["name"]
        description = page.meta.get("description") or page.meta.get("og:description") or (cfg.get("description","") if url == base else "")
        date = page.meta.get("article:published_time")
        modified = page.meta.get("article:modified_time")
        lastmod = node.find("{"+NS+"}lastmod")
        if not date and lastmod is not None: date = lastmod.text
        if modified:
            if lastmod is None: lastmod = ET.SubElement(node,"{"+NS+"}lastmod")
            lastmod.text = modified
        md_url = url + "index.md"
        kind = "ProfilePage" if not prefix and url == base else "CollectionPage" if url == base or url.endswith(("-thread/","/archive/")) else cfg.get("article_type","TechArticle")
        graph = {"@type":kind,"@id":url+"#page","url":url,"name":title,"isPartOf":{"@id":site["@id"]}}
        if description: graph["description"] = description
        if kind == "ProfilePage": graph["mainEntity"]={"@id":author["@id"]}
        elif kind != "CollectionPage":
            graph["headline"]=title
            graph["author"]={"@id":author["@id"]}
            if date: graph["datePublished"]=date
            if modified: graph["dateModified"]=modified
        tags = ['<link rel="canonical" href="'+esc(url)+'">','<meta property="og:url" content="'+esc(url)+'">','<link rel="alternate" type="text/markdown" href="'+esc(md_url)+'" title="Agent-readable article text">']
        if description and not page.meta.get("description"): tags.append('<meta name="description" content="'+esc(description)+'">')
        if not page.meta.get("og:title"): tags.append('<meta property="og:title" content="'+esc(title)+'">')
        if not page.meta.get("og:description") and description: tags.append('<meta property="og:description" content="'+esc(description)+'">')
        if not page.meta.get("og:type"): tags.append('<meta property="og:type" content="'+("website" if kind in ("ProfilePage","CollectionPage") else "article")+'">')
        tags.append('<script type="application/ld+json">'+json_script({"@context":"https://schema.org","@graph":[author,site,graph]})+'</script>')
        if mode == "cloudflare-manual" and "static.cloudflareinsights.com/beacon.min.js" not in re.sub(r"<!-- goku-discovery:start -->[\s\S]*?<!-- goku-discovery:end -->","",source):
            tags.append('<script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon="'+esc(json.dumps({"token":token},separators=(",",":")))+'"></script>')
        write(path, upsert_head(source,tags))
        body = page.text()
        # Curated public JSON catalogs are included only when explicitly configured.
        # Render human-readable data fields; do not reattribute cited external papers.
        if extra.get(url, {}).get("catalog"):
            catalog_path = (out / extra[url]["catalog"]).resolve()
            if not catalog_path.is_relative_to(out.resolve()): raise ValueError("unsafe catalog path")
            data = json.loads(catalog_path.read_text(encoding="utf-8"))
            entries = data["entries"]
            body += "\n\n## Public architecture catalogue (curated summaries, not original authorship)\n"
            for entry in entries:
                body += "\n### " + entry["name"] + "\n"
                for key in ("date","status","families","summary","novelty","mixing","state","evidence","limits"):
                    value = entry.get(key)
                    if value: body += key + ": " + (", ".join(value) if isinstance(value,list) else str(value)) + "\n"
                for source in entry.get("sources", []):
                    u = source.get("url","")
                    if urlsplit(u).scheme in ("https","http"): body += source.get("label","Source") + ": " + u + "\n"
        header = "# " + title + "\n\nCanonical URL: " + url + "\nAuthor/site attribution: " + cfg["author"] + "\n"
        if date: header += "Published: " + date + "\n"
        if modified: header += "Updated: " + modified + "\n"
        if description: header += "\n" + description + "\n"
        write(path.parent/"index.md",header+"\nRendered public text (figures and interactive behavior may be omitted):\n\n"+body+"\n")
        rows.append({"title":title,"url":url,"markdown":md_url,"description":description,"published":date,"updated":modified,"type":kind})
    xml_write(out/"sitemap.xml",sitemap,NS)
    for name in ("rss.xml","atom.xml"):
        f=out/name
        if not f.exists(): continue
        root=ET.parse(f).getroot()
        for parent in root.iter():
            for child in list(parent):
                if child.tag.split("}")[-1] in ("entry","item"):
                    link=next((x for x in child if x.tag.split("}")[-1]=="link"),None)
                    if link is not None:
                        val=link.get("href") or link.text or ""
                        if val and public_url(val,origin,prefix) in excluded: parent.remove(child)
        for node in root.iter():
            local=node.tag.split("}")[-1]
            if local in ("link","guid","id") and node.text and node.text.startswith("/"):
                node.text=public_url(node.text,origin,prefix)
            if local=="link" and node.get("href","").startswith("/"):
                node.set("href",public_url(node.get("href"),origin,prefix))
        xml_write(f,root,ATOM if name=="atom.xml" else None)
    rows.sort(key=lambda r:r["url"])
    catalog={"schema_version":1,"site":cfg["name"],"url":base,"author":author,"pages":rows}
    write(out/"research.json",json.dumps(catalog,ensure_ascii=False,indent=2)+"\n")
    search_docs = [{**r, "text": file_for(out,r["url"],prefix).with_name("index.md").read_text(encoding="utf-8")} for r in rows]
    write(out/"search-index.json",json.dumps({"schema_version":1,"site":cfg["name"],"pages":search_docs},ensure_ascii=False,separators=(",",":"))+"\n")
    lines=["# "+cfg["name"],"","> "+cfg.get("description","Public website."),"","## Public pages"]
    for r in rows:
        lines.append("- ["+r["title"].replace("[","").replace("]","")+"]("+r["markdown"]+"): "+(r["description"] or "Public page") + " (canonical: "+r["url"]+")")
    if cfg.get("related_sites"):
        lines += ["","## Related sites"] + ["- ["+x["name"]+"]("+x["url"]+"llms.txt)" for x in cfg["related_sites"]]
    write(out/"llms.txt","\n".join(lines)+"\n")
    if cfg.get("full_text",False):
        chunks=[file_for(out,r["url"],prefix).with_name("index.md").read_text(encoding="utf-8") for r in rows]
        write(out/"llms-full.txt","\n\n---\n\n".join(chunks))
    if not prefix and cfg.get("allow_crawlers",False):
        # Only the origin-root robots file is authoritative for all subpaths.
        urls=[base+"sitemap.xml"]+[x["url"]+"sitemap.xml" for x in cfg.get("related_sites",[])]
        write(out/"robots.txt","User-agent: *\nAllow: /\n\n"+"\n".join("Sitemap: "+u for u in urls)+"\n")
    print("Public discovery:",len(rows),"pages;",len(excluded),"excluded; analytics:",mode)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--build",type=Path,default=Path("build"))
    p.add_argument("--config",type=Path,default=Path("publishing.json"))
    a=p.parse_args()
    run(a.build,json.loads(a.config.read_text(encoding="utf-8")),os.environ.get("CF_WEB_ANALYTICS_TOKEN",""))
if __name__=="__main__": main()
