import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

spec = importlib.util.spec_from_file_location("discovery", Path(__file__).with_name("public-discovery.py"))
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)

class DiscoveryTest(unittest.TestCase):
    def fixture(self, root, prefix=""):
        cfg={"origin":"https://example.org","prefix":prefix,"name":"Example","author":"Example Author","description":"A public site","full_text":True,"allow_crawlers":True,"related_sites":[]}
        urls=[prefix+"/",prefix+"/report",prefix+"/private"]
        root.joinpath("sitemap.xml").write_text('<urlset xmlns="'+d.NS+'">'+"".join("<url><loc>"+u+"</loc></url>" for u in urls)+"</urlset>")
        for i,u in enumerate(urls):
            p=d.file_for(root,d.public_url(u,cfg["origin"],prefix),prefix)
            p.parent.mkdir(parents=True,exist_ok=True)
            robots='<meta name="robots" content="noindex">' if i==2 else ""
            p.write_text('<html><head><title>Example '+str(i)+'</title>'+robots+'</head><body><main id="content"><h2>Evidence</h2><p>Measured value 42.</p><script>DO_NOT_EXPORT</script><div hidden>HIDDEN_TEXT</div><nav>NAVIGATION</nav><a href="https://example.org/source">Source</a></main></body></html>')
        root.joinpath("rss.xml").write_text('<rss version="2.0"><channel><link>'+prefix+'/</link>'+''.join('<item><title>Test</title><link>'+u+'</link><guid>'+u+'</guid></item>' for u in urls)+'</channel></rss>')
        return cfg
    def test_root_and_prefix(self):
        for prefix in ("","/pro-log"):
            with self.subTest(prefix=prefix), tempfile.TemporaryDirectory() as t:
                root=Path(t); cfg=self.fixture(root,prefix)
                d.run(root,cfg); d.run(root,cfg)
                catalog=json.loads((root/"research.json").read_text())
                self.assertEqual(len(catalog["pages"]),2)
                search=json.loads((root/"search-index.json").read_text())
                self.assertEqual(len(search["pages"]),2)
                self.assertTrue(all("Measured value 42" in p["text"] for p in search["pages"]))
                self.assertTrue(all(r["url"].startswith(cfg["origin"]+prefix+"/") for r in catalog["pages"]))
                self.assertFalse((root/"private/index.md").exists())
                corpus=(root/"llms-full.txt").read_text()
                self.assertIn("Measured value 42",corpus)
                self.assertIn("https://example.org/source",corpus)
                for x in ("DO_NOT_EXPORT","HIDDEN_TEXT","NAVIGATION"): self.assertNotIn(x,corpus)
                page=(root/"report/index.html").read_text()
                self.assertEqual(page.count('rel="canonical"'),1)
                self.assertEqual(page.count('application/ld+json'),1)
                self.assertIn('property="og:title"',page)
                self.assertNotIn("cloudflareinsights",page)
                self.assertNotIn("private",(root/"rss.xml").read_text())
                self.assertEqual((root/"robots.txt").exists(),not prefix)
    def test_explicit_static_catalog(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); cfg=self.fixture(root)
            p=root/"gallery";p.mkdir()
            (p/"index.html").write_text('<html><head><title>Gallery</title></head><body><main>Public gallery</main></body></html>')
            (p/"catalog.json").write_text(json.dumps({"entries":[{"name":"Model X","summary":"Recurrent mechanism","sources":[{"label":"Paper","url":"https://example.org/paper"}]}]}))
            cfg["extra_public_pages"]=[{"path":"/gallery/","catalog":"gallery/catalog.json"}]
            d.run(root,cfg)
            d.run(root,cfg)
            j=json.loads((root/"research.json").read_text())
            self.assertEqual(len(j["pages"]),3)
            self.assertIn("Recurrent mechanism",(p/"index.md").read_text())
            self.assertIn("https://example.org/paper",(p/"index.md").read_text())
            self.assertIn("Recurrent mechanism",(root/"search-index.json").read_text())
    def test_manual_mode(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); cfg=self.fixture(root); cfg["analytics"]="cloudflare-manual"
            with self.assertRaises(ValueError): d.run(root,cfg)
            d.run(root,cfg,"a"*32); d.run(root,cfg,"a"*32)
            self.assertEqual((root/"index.html").read_text().count("static.cloudflareinsights.com/beacon.min.js"),1)
    def test_reject_external_or_traversal(self):
        for url in ("https://other.org/x","/pro-log/%2e%2e/secret","/outside"):
            with self.assertRaises(ValueError): d.public_url(url,"https://example.org","/pro-log")
if __name__=="__main__": unittest.main()
