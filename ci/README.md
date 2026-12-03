# CI workflow

This copy is kept outside .github/workflows because the initial publishing token did not have the GitHub workflow scope. To enable it, copy this file to .github/workflows/build-windows.yml (or add it through the GitHub web UI with a token that has workflow scope).

It builds the PyInstaller app, compiles the Inno Setup installer, and attaches both artifacts to a tag release.
