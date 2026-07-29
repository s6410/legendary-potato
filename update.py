#!/usr/bin/env python3
"""Uppdatera Kassaboken till senaste versionen och starta den.

Hämtar ny kod, installerar det som ändrats, bygger om gränssnittet och startar
appen — så du slipper komma ihåg stegen.

    python update.py             # hämta, bygg om vid behov, starta
    python update.py --no-pull   # bara bygg om och starta (ingen git-hämtning)
    python update.py --force     # bygg om även om inget verkar ha ändrats
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend"
BACKEND = ROOT / "backend"

sys.path.insert(0, str(ROOT))
from run import build_frontend, frontend_needs_build, main as run_main  # noqa: E402


def step(text: str) -> None:
    print(f"\n\033[1m▸ {text}\033[0m")


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def pull_latest() -> bool:
    """Hämta ny kod. Returnerar True om något faktiskt ändrades."""
    if not (ROOT / ".git").exists():
        print("Ingen git-katalog — hoppar över hämtning.")
        return False
    if git("status", "--porcelain").stdout.strip():
        print("⚠ Du har lokala ändringar — hoppar över hämtning så inget skrivs över.")
        return False

    before = git("rev-parse", "HEAD").stdout.strip()
    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "main"
    result = git("pull", "--ff-only", "origin", branch)
    if result.returncode != 0:
        print(f"⚠ Kunde inte hämta ny kod: {result.stderr.strip() or 'okänt fel'}")
        print("  Fortsätter med koden du redan har.")
        return False

    after = git("rev-parse", "HEAD").stdout.strip()
    if before == after:
        print("Redan senaste versionen.")
        return False
    count = git("rev-list", "--count", f"{before}..{after}").stdout.strip()
    print(f"Hämtade {count} ny(a) commit(s).")
    return True


def install_backend() -> None:
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-e", str(BACKEND), "-q"],
        check=False,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Uppdatera och starta Kassaboken")
    parser.add_argument("--no-pull", action="store_true", help="hämta inte ny kod")
    parser.add_argument("--force", action="store_true", help="bygg om även om inget ändrats")
    parser.add_argument("--no-open", action="store_true", help="öppna inte webbläsaren")
    parser.add_argument("--port", type=int, default=8014)
    args = parser.parse_args()

    updated = False
    if not args.no_pull:
        step("Hämtar senaste versionen")
        updated = pull_latest()

    if updated:
        step("Uppdaterar backend-paket")
        install_backend()

    step("Kontrollerar gränssnittet")
    if args.force or frontend_needs_build():
        build_frontend()
    else:
        print("Bygget är redan aktuellt.")

    step("Startar Kassaboken")
    print("Tips: ladda om med Ctrl+F5 om webbläsaren visar en cachad sida.\n")
    sys.argv = [sys.argv[0], "--port", str(args.port)] + (["--no-open"] if args.no_open else [])
    run_main()


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        cmd = exc.cmd[0] if isinstance(exc.cmd, list) else exc.cmd
        sys.exit(f"\n✗ Steget misslyckades: {cmd}. Se felutskriften ovan.")
    except KeyboardInterrupt:
        sys.exit(0)
