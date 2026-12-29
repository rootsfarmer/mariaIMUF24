"""Dal calcolo dell'IMU alle righe dell'F24. Controlli e stampa del modello stanno in `compila.py`."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from .calcolo import Risultato
from .compila import carattere_di_controllo, compila, scrivi_modello  # noqa: F401  (il primo serve alle prove)
from .errori import ErroreCaso
from .ravvedimento import RATE, Pagamento, voci  # noqa: F401
from .ravvedimento import note as note_dei_versamenti


def righe_della_rata(r: Risultato, rata: str, come: Pagamento = Pagamento()) -> list[dict]:
    """Le righe del modello con un importo da versare. Acconto e saldo dello stesso tributo stanno in una riga sola
    se si pagano in tempo e per intero, altrimenti in due, perché il ravvedimento è diverso."""
    gruppi: dict[tuple, list] = {}
    for v in voci(r, rata, come):
        if v.totale:
            intera = not v.versato and not v.ritardo.giorni
            gruppi.setdefault((v.comune, v.tributo, "" if intera else v.rata), []).append(v)
    righe = []
    for (comune, tributo, _), insieme in gruppi.items():
        rate = {v.rata for v in insieme}
        righe.append({
            "comune": comune, "tributo": tributo, "anno": insieme[0].anno, "importo": sum(v.totale for v in insieme),
            "immobili": insieme[-1].immobili, "acconto": "acconto" in rate, "saldo": "saldo" in rate,
            # Con un versamento già fatto la detrazione è già stata indicata in quell'F24.
            "detrazione": Decimal(0) if insieme[0].versato else sum(v.detrazione for v in insieme),
            "ravvedimento": insieme[0].ritardo.giorni > 0, "variati": come.variati})
    if not righe:
        raise ErroreCaso("Non c'è nulla da versare per questa rata: F24 non creato.")
    return sorted(righe, key=lambda x: (x["comune"], x["tributo"], not x["acconto"]))


def note_di_stampa(r: Risultato, rata: str, come: Pagamento = Pagamento()) -> list[str]:
    """Che cosa controllare a mano prima di pagare."""
    elenco = note_dei_versamenti(r, rata, come) + r.avvisi
    if not come.variati:
        elenco.append("«Immobili variati» non è barrato: serve se c'è una variazione che richiede la dichiarazione IMU.")
    elenco.append("«Identificativo operazione» è vuoto: compilarlo solo se lo ha comunicato il Comune.")
    elenco.append("Firmare la copia per la banca.")
    return elenco


def scadenza_di(r: Risultato, rata: str, come: Pagamento = Pagamento()) -> date:
    """Entro quando pagare l'F24. In ritardo vale il giorno del pagamento, perché sanzione e interessi sono contati fino a lì."""
    da_pagare = [v for v in voci(r, rata, come) if v.totale]
    if not da_pagare:
        raise ErroreCaso("Non c'è nulla da versare per questa rata.")
    return come.data if any(v.ritardo.giorni for v in da_pagare) else min(v.scadenza for v in da_pagare)


def modulo_imu(r: Risultato, rata: str, come: Pagamento = Pagamento(), modello: str = "semplificato",
               scadenza: date | None = None) -> dict:
    """Il calcolo dell'IMU nella forma che si può compilare, su semplificato o ordinario."""
    if modello not in ("semplificato", "ordinario"):
        raise ErroreCaso("L'IMU si paga con l'F24 semplificato o ordinario.")
    # Rateazione vuota: per l'IMU si compila solo se lo chiede l'Agenzia (avvertenze ufficiali).
    righe = [{"ente": x["comune"], "tributo": x["tributo"], "anno": x["anno"], "debito": x["importo"], "detrazione": x["detrazione"],
              **{k: x[k] for k in ("immobili", "acconto", "saldo", "ravvedimento", "variati")}} for x in righe_della_rata(r, rata, come)]
    if modello == "semplificato":
        righe = [{"sezione": "EL", **x} for x in righe]
    return {"modello": modello, "scadenza": scadenza, "contribuente": dict(r.caso.contribuente), "righe" if modello == "semplificato" else "locali": righe}


def scrivi_f24(r: Risultato, rata: str, uscita, come: Pagamento = Pagamento(), modello: str = "semplificato",
               scadenza: date | None = None) -> int:
    """Crea il PDF, senza mai sovrascrivere. Restituisce il numero di fogli, ognuno un F24 completo."""
    return scrivi_modello(compila(modulo_imu(r, rata, come, modello, scadenza)), uscita)
