"""Lettura delle tabelle: regole nazionali e aliquote dei comuni. Nessun numero di legge sta nel codice."""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from functools import cache
from pathlib import Path

from .errori import ErroreCaso

CARTELLA = Path(__file__).parent / "dati"
CODICE_COMUNE = re.compile(r"[A-Z]\d{3}")


def _leggi(percorso: Path) -> dict:
    with open(percorso, "rb") as f:
        return tomllib.load(f, parse_float=Decimal)


@cache
def norme() -> dict:
    return _leggi(CARTELLA / "norme.toml")


def valore(sezione: str, voce: str) -> Fraction:
    return Fraction(norme()[sezione][voce]["valore"])


def moltiplicatore(categoria: str) -> Fraction:
    tabella = norme()["moltiplicatori"]
    trovato = tabella.get(categoria, tabella.get(categoria.split("/")[0]))
    if trovato is None:
        raise ErroreCaso(f"Categoria {categoria}: moltiplicatore non previsto.")
    return Fraction(trovato)


@dataclass(frozen=True)
class Aliquota:
    per_mille: Fraction
    fonte: str
    anno: int


def tabella_comune(comune: str, cartella: str | Path | None = None) -> dict:
    """Aliquote di un comune, per anno. Gli anni in una cartella propria hanno la precedenza su quelli del programma."""
    if not CODICE_COMUNE.fullmatch(comune):
        raise ErroreCaso("Codice catastale del comune non valido: servono una lettera e tre cifre, es. F604.")
    tabella = {}
    for base in (CARTELLA / "aliquote", cartella):
        if base is not None and (Path(base) / f"{comune}.toml").is_file():
            tabella |= _leggi(Path(base) / f"{comune}.toml")
    return tabella


def cerca_aliquota(tabella: dict, anno: int, fattispecie: str, categoria: str,
                   particolare: str | None = None) -> Aliquota | None:
    """Aliquota deliberata, oppure None. Un'aliquota mancante non è mai trattata come zero."""
    dati = tabella.get(str(anno))
    if dati is None:
        return None
    if particolare is not None:
        numero = dati.get("particolari", {}).get(particolare)
    else:
        numero = dati.get(fattispecie)
        # Il comodato segue l'aliquota ordinaria se il comune non ne ha deliberata una propria.
        if numero is None and fattispecie == "comodato":
            fattispecie, numero = "altri_fabbricati", dati.get("altri_fabbricati")
        if fattispecie in ("altri_fabbricati", "gruppo_d"):
            numero = dati.get("per_categoria", {}).get(categoria, numero)
    if numero is None:
        return None
    return Aliquota(Fraction(numero), dati["fonte"], anno)
