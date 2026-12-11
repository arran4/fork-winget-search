# WinGet repository catalogue action

Generate a searchable static website from your own WinGet manifest repository using the upstream Python extractor and MiniSearch UI. Includes a package listing, package/version pages, installer metadata and SHA-256 hashes, source links, local-manifest instructions, JSON and sitemap. No hosted search service or Go toolchain is required.

## Deploy your catalogue

Enable Settings → Pages → Source: GitHub Actions in your package repository. Add `.github/workflows/pages.yml`:

~~~yaml
name: Package catalogue
on:
  push:
    branches: [main]
  pull_request:
    branches: [main]
  workflow_dispatch:
  schedule:
    - cron: '30 22 * * *'
permissions:
  contents: read
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          persist-credentials: false
      - uses: arran4/fork-winget-search@latest
      - uses: actions/upload-artifact@v4
        with:
          name: catalogue-preview
          path: public
      - uses: actions/upload-pages-artifact@v5
        if: github.ref == 'refs/heads/main' && github.event_name != 'pull_request'
        with:
          path: public
  deploy:
    needs: build
    if: github.ref == 'refs/heads/main' && github.event_name != 'pull_request'
    runs-on: ubuntu-latest
    concurrency:
      group: github-pages
      cancel-in-progress: false
    permissions:
      pages: write
      id-token: write
    environment: github-pages
    steps:
      - uses: actions/deploy-pages@v5
~~~

Use @latest once the first verified release is published, or pin a numbered release for reproducibility. Python 3.11 and the declared dependencies are installed in an isolated environment. No manifests or installer scripts are executed.

## Inputs

| Input | Default | Purpose |
|---|---|---|
| source | manifests | Manifest directory relative to checkout (standard WinGet layout) |
| output | public | Empty output directory |
| repository | caller owner/name | Source repository for links |
| ref | caller SHA | Source revision for links |
| base-url | caller Pages URL | Override for custom domains |

An independent manifest repository is not a registered WinGet source. Clone the repository, enable LocalManifestFiles in elevated PowerShell, and install using the package's local manifest directory. The catalogue provides the appropriate commands.

Example consumer: [arran4/winget-pkgs](https://github.com/arran4/winget-pkgs) · [catalogue after deployment](https://arran4.github.io/winget-pkgs/).

## Development and credits

This fork retains the [MIT-licensed upstream project](https://github.com/solrevdev/winget-search), its search interface and tests. See [upstream README](README.upstream.md). The new `catalogue_action.py` adapts it to independent repositories, while leaving the original latest-only extractor available. Run Python unittest discovery and Node tests as documented upstream. CI verifies the action against the actual consumer repository. Releases are managed independently by this fork.
