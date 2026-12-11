"""Build a catalogue for an independent WinGet manifest repository."""
import argparse
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
import re
import tempfile
from urllib.parse import quote
import xml.etree.ElementTree as ET

import yaml
from build_site import build_site, normalize_public_base_url, SITEMAP_NS
from extract_packages import extract_package_info, version_sort_key, EnhancedJSONEncoder

SOURCE = Path(__file__).resolve().parent

def e(value):
    return escape(str(value or ""), quote=True)

def dump(value):
    return json.dumps(value, ensure_ascii=False, cls=EnhancedJSONEncoder)

def collect(root):
    result = {}
    for folder in sorted({p.parent for p in root.rglob("*.yaml")} |
                         {p.parent for p in root.rglob("*.yml")}):
        info = extract_package_info(folder)
        if not info or not info.get("version"):
            continue
        ident = info["id"]
        version = str(info["version"])
        if not isinstance(ident, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", ident):
            raise ValueError(f"Invalid package ID: {ident!r}")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+@-]*", version):
            raise ValueError(f"Unsupported package version: {version!r}")
        directory = "manifests/" + folder.relative_to(root).as_posix()
        installers = []
        for file in sorted(folder.iterdir()):
            if file.suffix not in (".yaml", ".yml"):
                continue
            doc = yaml.safe_load(file.read_text(encoding="utf-8"))
            if not isinstance(doc, dict) or doc.get("ManifestType") not in ("installer", "singleton"):
                continue
            for item in doc.get("Installers", []):
                if isinstance(item, dict):
                    installers.append({k: item.get(k, doc.get(k)) for k in (
                        "Architecture", "InstallerType", "InstallerUrl", "InstallerSha256", "Scope", "InstallerLocale")})
        info.update(version=version, directory=directory, installers=installers,
                    page="packages/" + ident + "/",
                    installCommand="winget install --manifest '.\\" + directory.replace("/", "\\").replace("'", "''") + "'")
        versions = result.setdefault(ident, {})
        if version in versions:
            raise ValueError(f"Duplicate manifest: {ident} {version}")
        versions[version] = info
    return {ident: sorted(versions.values(), key=lambda p: version_sort_key(p["version"]), reverse=True)
            for ident, versions in sorted(result.items(), key=lambda item: item[0].casefold())}

def write_page(out, name, title, body, base, home):
    dest = out / name / "index.html"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} — WinGet package catalogue</title><link rel="canonical" href="{e(base + name + '/')}">
<style>:root{{color-scheme:light dark}}body{{font:16px/1.6 system-ui,sans-serif;max-width:72rem;margin:auto;padding:1.5rem}}pre{{padding:1rem;border:1px solid #8886;white-space:pre-wrap;overflow-wrap:anywhere}}table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;padding:.6rem;border-bottom:1px solid #8886;overflow-wrap:anywhere}}a{{color:inherit}}code{{overflow-wrap:anywhere}}</style></head>
<body><nav><a href="{e(home)}">Catalogue search</a></nav><main><h1>{e(title)}</h1>{body}</main></body></html>""", encoding="utf-8")

def generate(root, out, repository, ref, base):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("repository must be owner/name")
    if not re.fullmatch(r"[A-Za-z0-9_./-]+", ref):
        raise ValueError("invalid source revision")
    base = normalize_public_base_url(base)
    if not root.is_dir():
        raise ValueError("manifest directory does not exist")
    if out.exists() and any(out.iterdir()):
        raise ValueError("output directory must be empty")
    groups = collect(root)
    packages = [dict(versions[0], versions=[p["version"] for p in versions])
                for versions in groups.values()]
    source = "https://github.com/" + repository
    setup = ("git clone " + source + ".git\ncd " + repository.split("/")[-1] +
             "\n# Enable LocalManifestFiles in an elevated PowerShell first:\nwinget settings --enable LocalManifestFiles")
    catalog = {"packages": packages, "metadata": {"total": len(packages),
               "extracted_at": datetime.now(timezone.utc).isoformat(), "source": repository}}
    with tempfile.TemporaryDirectory() as temporary:
        data = Path(temporary) / "packages.json"
        data.write_text(dump(catalog), encoding="utf-8")
        build_site(SOURCE, out, data, base, allow_empty=True)
    for name in ("index.html", "agent-access.html", "llms.txt"):
        p = out / name
        s = p.read_text(encoding="utf-8")
        s = s.replace("microsoft/winget-pkgs", repository).replace(
            "winget install -e --id NSSM.NSSM", "winget install --manifest .\\manifests\\path\\to\\version").replace(
            "winget install -e --id <PACKAGE_ID>", "winget install --manifest <LOCAL_MANIFEST_DIRECTORY>")
        if name == "index.html":
            s = s.replace("const command = `winget install -e --id ${pkg.id}`;",
                          "const command = pkg.installCommand || 'See package instructions';")
            s = s.replace('<span class="pkg-id">${highlightMatch(pkg.id, query)}</span>',
                          '<span class="pkg-id">${highlightMatch(pkg.id, query)}</span><p><a href="${escapeAttribute(pkg.page)}">Package details and versions</a></p>')
            # Independent buckets should not advertise apps absent from their index.
            s = re.sub(r"const EXAMPLE_SEARCHES = \[[\s\S]*?\n    \];", "const EXAMPLE_SEARCHES = [];", s, count=1)
            s = s.replace("Start with a common package", "Browse this repository").replace("try a common search below", "browse all packages below")
            s = s.replace("Search and install Windows Package Manager packages", "Search this independent WinGet manifest repository")
            rows = "".join(f'<li><a href="{e(p["page"])}">{e(p["name"] or p["id"])}</a> — {e(p["version"])}<br><code>{e(p["installCommand"])}</code></li>' for p in packages)
            s = s.replace('<div id="results"></div>', '<div id="results"></div><section><h2>Getting started</h2><p>These are local manifests, not a registered WinGet source. Review manifests before installing.</p><pre>' + e(setup) + '</pre><h2>All packages</h2><ul>' + (rows or '<li>No packages yet.</li>') + '</ul></section>')
        p.write_text(s, encoding="utf-8")
    sm = ET.parse(out / "sitemap.xml")
    ET.register_namespace("", SITEMAP_NS)
    def sitemap(name):
        ET.SubElement(ET.SubElement(sm.getroot(), f"{{{SITEMAP_NS}}}url"), f"{{{SITEMAP_NS}}}loc").text = base + name + "/"
    for ident, versions in groups.items():
        prefix = "packages/" + ident
        body = "<p>" + e(versions[0].get("description")) + "</p><h2>Versions</h2><ul>" + "".join(
            f'<li><a href="{e(quote(p["version"], safe=""))}/">{e(p["version"])}</a></li>' for p in versions) + "</ul>"
        write_page(out, prefix, ident, body, base, "../../")
        sitemap(prefix)
        for p in versions:
            name = prefix + "/" + p["version"]
            recipe = source + "/tree/" + quote(ref, safe="") + "/" + quote(p["directory"], safe="/")
            rows = "".join(f"<tr><th>{e(k)}</th><td>{e(v)}</td></tr>" for k,v in
                           ((k, p.get(k)) for k in ("publisher", "license", "homepage")) if v)
            installers = "".join("<li><pre>" + e(dump(i)) + "</pre></li>" for i in p["installers"])
            body = (f'<p>{e(p.get("description"))}</p><p><a href="{e(recipe)}">Source manifests</a> · <a href="../">All versions</a></p>'
                    f"<h2>Installation</h2><pre>{e(setup + chr(10) + p['installCommand'])}</pre>"
                    f"<h2>Metadata</h2><table>{rows}</table><h2>Installers and hashes</h2><ul>{installers}</ul>")
            write_page(out, name, ident + " " + p["version"], body, base, "../../../")
            sitemap(name)
    sm.write(out / "sitemap.xml", encoding="utf-8", xml_declaration=True)
    (out / ".nojekyll").touch()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifests", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--ref", required=True)
    parser.add_argument("--base-url", required=True)
    a = parser.parse_args()
    generate(a.manifests, a.output, a.repository, a.ref, a.base_url)
