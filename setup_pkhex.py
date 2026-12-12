"""Download PKHeX.Core.dll from NuGet into the folders that need it.

    python setup_pkhex.py

PKHeX.Core is 19 MB, so it isn't kept in git. The helpers in this repo were built
against version 26.10.18, and this puts that exact file where each one expects it.
PKHeX.Core is GPL v3 (https://github.com/kwsch/PKHeX).
"""

from __future__ import annotations

import io
import urllib.request
import zipfile
from pathlib import Path

VERSION = "26.10.18"
URL = f"https://api.nuget.org/v3-flatcontainer/pkhex.core/{VERSION}/pkhex.core.{VERSION}.nupkg"
ROOT = Path(__file__).resolve().parent
TARGETS = [
    ROOT / "gen3-legal-shiny" / "pkhex",                # legalize.exe runs next to it
    ROOT / "gen2-shiny-inject-and-cart" / "pkhex",      # gsc_pkhex.exe runs next to it
    ROOT / "gen2-shiny-inject-and-cart" / "pkhex_src",  # referenced when rebuilding gsc_pkhex
]


def main() -> None:
    print(f"Downloading PKHeX.Core {VERSION} from NuGet...")
    with urllib.request.urlopen(URL) as resp:
        package = zipfile.ZipFile(io.BytesIO(resp.read()))
    dll = package.read("lib/net10.0/PKHeX.Core.dll")
    for folder in TARGETS:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "PKHeX.Core.dll").write_bytes(dll)
        print(f"  {folder.relative_to(ROOT) / 'PKHeX.Core.dll'}")
    print("Done.")


if __name__ == "__main__":
    main()
