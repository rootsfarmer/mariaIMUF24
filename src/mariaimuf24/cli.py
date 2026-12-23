"""Riga di comando: importa, calcola, f24, verifica-archivio."""
from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

from . import DEDICA, NOME, __version__
from .amn import caso_da_amn, confronta, leggi_amn
from .calcolo import calcola
from .caso import in_toml, leggi_caso, scrivi_nuovo
from .errori import descrizione
from .f24 import RATE, note_di_stampa, scrivi_f24
from .resoconto import AVVERTENZA, LINK_DONAZIONI, in_json, in_testo


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mariaimuf24", description=f"{NOME}: IMU e righe F24. Programma {DEDICA}.",
                                epilog=f"Programma gratuito. Per sostenerlo: {LINK_DONAZIONI}")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    s = p.add_subparsers(dest="comando", required=True)

    i = s.add_parser("importa", help="trasforma un vecchio file .amn in un caso TOML da controllare")
    i.add_argument("amn")
    i.add_argument("-o", "--uscita", help="nuovo file TOML, mai sovrascritto (altrimenti a video)")
    i.add_argument("--anno", type=int, help="riporta gli immobili a questo anno, senza le vecchie aliquote")

    c = s.add_parser("calcola", help="calcola l'IMU e le righe dell'F24 di un caso TOML")
    c.add_argument("caso")
    c.add_argument("--json", action="store_true", help="risultato in JSON")
    c.add_argument("--anonimo", action="store_true", help="senza dati del contribuente e descrizioni")
    c.add_argument("--aliquote", metavar="CARTELLA", help="cartella con le proprie tabelle dei comuni")
    c.add_argument("--salva", metavar="FILE", help="salva il risultato completo in un nuovo file JSON")

    f = s.add_parser("f24", help="stampa in PDF il modello F24 semplificato di un caso TOML")
    f.add_argument("caso")
    f.add_argument("--rata", choices=RATE, required=True, help="unica: acconto e saldo insieme, entro la scadenza di giugno")
    f.add_argument("-o", "--uscita", help="nuovo file PDF, mai sovrascritto (altrimenti accanto al caso)")
    f.add_argument("--aliquote", metavar="CARTELLA", help="cartella con le proprie tabelle dei comuni")

    v = s.add_parser("verifica-archivio", help="ricalcola tutti i .amn di una cartella e conta le differenze")
    v.add_argument("cartella")
    v.add_argument("--elenco", action="store_true", help="mostra anche i nomi dei file con differenze (dati personali)")
    return p


def main(argv: list[str] | None = None) -> int:
    for flusso in (sys.stdout, sys.stderr):
        if hasattr(flusso, "reconfigure"):
            flusso.reconfigure(encoding="utf-8")
    a = _parser().parse_args(argv)
    try:
        return {"importa": _importa, "calcola": _calcola, "f24": _f24, "verifica-archivio": _verifica}[a.comando](a)
    except (OSError, ValueError) as errore:
        print(f"Errore: {descrizione(errore, getattr(a, 'anonimo', False))}", file=sys.stderr)
        return 2


def _importa(a) -> int:
    dati, note = caso_da_amn(leggi_amn(a.amn), a.anno)
    testo = in_toml(dati, note)
    if a.uscita is None:
        print(testo, end="")
        return 0
    scrivi_nuovo(a.uscita, testo)
    print(f"Caso salvato in {a.uscita}. Controllarlo prima del calcolo.")
    for n in note:
        print(f"- {n}")
    return 0


def _calcola(a) -> int:
    r = calcola(leggi_caso(a.caso), a.aliquote)
    if a.salva:
        scrivi_nuovo(a.salva, in_json(r) + "\n")
    print(in_json(r, a.anonimo) if a.json else in_testo(r, a.anonimo))
    return 0


def _f24(a) -> int:
    r = calcola(leggi_caso(a.caso), a.aliquote)
    caso = Path(a.caso)
    uscita = a.uscita or caso.with_name(f"{caso.stem}_F24_{r.caso.anno}_{a.rata}.pdf")
    fogli = scrivi_f24(r, a.rata, uscita)
    print(f"F24 salvato in {uscita}" + (f": {fogli} fogli, da pagare tutti." if fogli > 1 else "."))
    print("\nDA CONTROLLARE")
    for n in note_di_stampa(r, a.rata):
        print(f"- {n}")
    print(f"\n{AVVERTENZA}")
    return 0


def _verifica(a) -> int:
    """Confronto con gli importi del vecchio sito. Mostra solo conteggi, salvo --elenco."""
    if not Path(a.cartella).is_dir():
        raise FileNotFoundError("La cartella da verificare non esiste.")
    conti, elenco = Counter(), []
    for radice, _, nomi in os.walk(a.cartella):
        for nome in sorted(nomi):
            if not nome.lower().endswith(".amn"):
                continue
            percorso = Path(radice) / nome
            conti["file"] += 1
            try:
                esiti = confronta(leggi_amn(percorso))
            except (OSError, ValueError) as errore:
                conti["file non calcolabili"] += 1
                elenco.append(f"{percorso}: {errore}")
                continue
            for mio, suo in esiti:
                scarto = abs(mio - suo)
                conti["immobili"] += 1
                conti["uguali" if not scarto else "un centesimo" if scarto <= Decimal("0.01") else "diversi"] += 1
                if scarto > Decimal("0.01"):
                    elenco.append(f"{percorso}: ricalcolo {mio}, salvato {suo}")
    for voce in ("file", "file non calcolabili", "immobili", "uguali", "un centesimo", "diversi"):
        print(f"{voce:<22}{conti[voce]:>7}")
    if a.elenco:
        print(*elenco, sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
