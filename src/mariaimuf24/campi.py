"""Dal testo scritto nella finestra ai dati del caso, e viceversa. Numeri e date all'italiana.

Un testo che non si capisce resta com'è nei dati, così non si perde, e `primo_errore` lo segnala.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal

NUMERI = {"rendita": "Rendita", "reddito_dominicale": "Reddito dominicale", "valore": "Valore",
          "aliquota": "Aliquota dell'anno", "aliquota_acconto": "Aliquota dell'anno prima",
          "importo": "Importo versato"}
QUOTE = {"quota": "Quota di possesso", "quota_detrazione": "Quota della detrazione"}
DATE = {"dal": "Dal", "al": "Al", "data_nascita": "Data di nascita"}
MESI = {"mesi_acconto": "Mesi gennaio-giugno", "mesi_saldo": "Mesi luglio-dicembre"}


def numero(testo: str) -> Decimal:
    n = _numero(testo)
    if n is None:
        raise ValueError(f"«{testo}» non è un importo. Scrivere ad esempio 1234,56.")
    return n


def data(testo: str) -> date:
    x = da_testo("dal", testo)
    if not isinstance(x, date):
        raise ValueError(f"«{testo}» non è una data. Scrivere ad esempio 30/06/2027.")
    return x


def _numero(testo: str) -> Decimal | None:
    t = testo.replace(" ", "").replace("€", "").replace("%", "")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+,\d+", t):
        t = t.replace(".", "")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
        return None  # 1.234 può voler dire milleduecento oppure uno virgola due: meglio chiedere
    t = t.replace(",", ".")
    return Decimal(t) if re.fullmatch(r"\d+(\.\d+)?", t) else None


def da_testo(campo: str, testo: str):
    """Valore per il caso, None se il campo è vuoto, il testo stesso se non si capisce."""
    testo = testo.strip()
    if not testo:
        return None
    if campo in NUMERI:
        n = _numero(testo)
        return testo if n is None else n
    if campo in QUOTE:
        if re.fullmatch(r"\d+\s*/\s*\d+", testo):
            return testo.replace(" ", "")
        n = _numero(testo)
        return testo if n is None else n
    if campo in DATE:
        for formato in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(testo, formato).date()
            except ValueError:
                pass
        return testo
    if campo in MESI:
        return int(testo) if re.fullmatch(r"[0-6]", testo) else testo
    return testo


def a_testo(x) -> str:
    if x is None:
        return ""
    if isinstance(x, date):
        return f"{x:%d/%m/%Y}"
    if isinstance(x, (Decimal, float)):
        return format(x, "f").replace(".", ",")
    return str(x)


def _spiega(campo: str, x) -> str | None:
    if not isinstance(x, str):
        return None
    if campo in NUMERI:
        return f"{NUMERI[campo]} «{x}» non si capisce. Scrivere ad esempio 1234,56, senza il punto delle migliaia."
    if campo in QUOTE and "/" not in x:
        return f"{QUOTE[campo]} «{x}» non si capisce. Scrivere una percentuale, 33,33, o una frazione, 1/3."
    if campo in DATE:
        return f"{DATE[campo]} «{x}» non è una data. Scrivere ad esempio 30/06/2027."
    if campo in MESI:
        return f"{MESI[campo]} «{x}»: scrivere un numero da 0 a 6."
    return None


def primo_errore(dati: dict) -> str | None:
    for campo, x in dati.get("contribuente", {}).items():
        if testo := _spiega(campo, x):
            return testo
    for n, immobile in enumerate(dati.get("immobili", []), 1):
        for campo, x in immobile.items():
            if testo := _spiega(campo, x):
                return f"Immobile {n}. {testo}"
    for n, versamento in enumerate(dati.get("versamenti", []), 1):
        if testo := _spiega("importo", versamento.get("importo")):
            return f"Versamento {n}. {testo}"
    return None


# --- Aliquote di un comune --------------------------------------------------------------------------

def coppie_da_testo(testo: str) -> dict[str, Decimal]:
    """«C/1 = 8,1; A/10 = 9,1» diventa un dizionario."""
    coppie = {}
    for pezzo in filter(None, (p.strip() for p in testo.split(";"))):
        nome, uguale, valore = pezzo.partition("=")
        n = _numero(valore.strip())
        if not uguale or not nome.strip() or n is None:
            raise ValueError(f"«{pezzo}» non si capisce. Scrivere ad esempio: C/1 = 8,1; A/10 = 9,1")
        coppie[nome.strip()] = n
    return coppie


def coppie_in_testo(coppie: dict) -> str:
    return "; ".join(f"{k} = {a_testo(v)}" for k, v in coppie.items())
