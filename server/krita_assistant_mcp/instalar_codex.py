"""Instala las 15 Agent Skills de Codex CLI y deja el servidor MCP listo.

Copia cada `SKILL.md` a `%USERPROFILE%\\.agents\\skills\\<comando>\\` (ruta
actual de Codex) y también a `%USERPROFILE%\\.codex\\skills\\<comando>\\`
por si queda una instalación antigua. No toca el resto de `config.toml`.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

COMANDOS = (
    "idea",
    "boceto",
    "huesos",
    "volumenes",
    "lineart",
    "color",
    "sombras",
    "detalles",
    "poses-clave",
    "transicion",
    "timing",
    "limpieza",
    "exportar",
    "revisar",
    "animar",
)


def origen_skills() -> Path:
    aqui = Path(__file__).resolve()
    candidatos = [
        aqui.parent / "skills_codex",
        aqui.parents[2] / ".agents" / "skills",
        aqui.parents[1] / ".agents" / "skills",
    ]
    for candidato in candidatos:
        if (candidato / "idea" / "SKILL.md").is_file():
            return candidato
    raise FileNotFoundError("No encuentro las Agent Skills de los 15 comandos.")


def destinos_skills(home: Path | None = None) -> list[Path]:
    raiz = Path(home) if home is not None else Path.home()
    return [raiz / ".agents" / "skills", raiz / ".codex" / "skills"]


def instalar_skills(origen: Path | None = None, home: Path | None = None) -> list[Path]:
    fuente = Path(origen) if origen is not None else origen_skills()
    escritos = []
    for comando in COMANDOS:
        skill = fuente / comando / "SKILL.md"
        if not skill.is_file():
            raise FileNotFoundError("Falta la skill %s." % comando)
        for destino_raiz in destinos_skills(home):
            destino = destino_raiz / comando
            destino.mkdir(parents=True, exist_ok=True)
            shutil.copy2(skill, destino / "SKILL.md")
            escritos.append(destino / "SKILL.md")
    return escritos


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Instala las Agent Skills de Krita para Codex CLI ($idea, $boceto, …)."
    )
    parser.add_argument("--origen", help="Carpeta con las skills (por defecto, las del repositorio).")
    parser.add_argument("--home", help="HOME de destino. Por defecto, el del usuario.")
    args = parser.parse_args(argv)
    try:
        escritos = instalar_skills(
            origen=Path(args.origen) if args.origen else None,
            home=Path(args.home) if args.home else None,
        )
    except (OSError, FileNotFoundError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print("Skills instaladas: %d archivos." % len(escritos))
    print("En Codex CLI: /skills o $idea, $boceto, …")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
