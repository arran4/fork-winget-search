import tempfile
import unittest
from pathlib import Path
import json
from catalogue_action import generate

class CatalogueActionTests(unittest.TestCase):
    def test_versions_and_empty(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "manifests"
            root.mkdir()
            empty = Path(temp) / "empty"
            generate(root, empty, "owner/test", "main", "https://owner.github.io/test/")
            self.assertEqual(json.loads((empty / "packages.json").read_text())["packages"], [])
            for version in ("1.0", "2.0"):
                folder = root / "e" / "Example" / "Tool" / version
                folder.mkdir(parents=True)
                (folder / "Example.Tool.yaml").write_text(
                    "PackageIdentifier: Example.Tool\nPackageVersion: '" + version +
                    "'\nPackageName: Tool\nManifestType: singleton\nInstallers:\n"
                    "  - Architecture: x64\n    InstallerUrl: https://example.com/tool.exe\n    InstallerSha256: abc\n")
            out = Path(temp) / "out"
            generate(root, out, "owner/test", "main", "https://owner.github.io/test/")
            catalog = json.loads((out / "packages.json").read_text())
            self.assertEqual(catalog["metadata"]["source"], "owner/test")
            self.assertEqual(catalog["packages"][0]["versions"], ["2.0", "1.0"])
            self.assertIn("InstallerSha256", (out / "packages/Example.Tool/1.0/index.html").read_text())
            self.assertIn("winget install --manifest", (out / "index.html").read_text())
            self.assertIn("packages/Example.Tool/2.0/", (out / "sitemap.xml").read_text())
            for folder in (empty, out):
                for page in folder.rglob("*.html"):
                    with self.subTest(page=page):
                        content = page.read_text()
                        self.assertIn('href="https://github.com/arran4/fork-winget-search"', content)
                        self.assertIn('href="https://github.com/arran4/fork-winget-search#deploy-your-catalogue"', content)
                        self.assertIn('href="https://github.com/solrevdev/winget-search"', content)
