"""Che cosa resta da versare, e il ravvedimento per chi paga in ritardo.

Il ravvedimento si applica da solo quando la data del pagamento viene dopo la scadenza: sanzione ridotta e interessi
legali giorno per giorno, sommati all'imposta con lo stesso codice tributo. Non è possibile se il Comune ha già
contestato la violazione.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction

from .calcolo import Risultato, centesimi, euro_interi
from .errori import ErroreCaso
from .norme import norme, valore

RATE = ("acconto", "saldo", "unica")


@dataclass(frozen=True)
class Pagamento:
    """Come si paga. Senza data vale il pagamento in tempo."""
    data: date | None = None
    erede: bool = False         # la sanzione non passa agli eredi: solo interessi (art. 8 D.Lgs. 472/1997)
    schema_atto: bool = False   # il Comune ha già mandato lo schema di atto
    variati: bool = False       # casella «immobili variati» dell'F24


@dataclass(frozen=True)
class Ritardo:
    giorni: int
    percentuale: Fraction       # sanzione ridotta, in per cento
    sanzione: Decimal
    interessi: Decimal


@dataclass(frozen=True)
class Voce:
    """Una rata di un tributo in un comune."""
    comune: str
    tributo: str
    anno: int
    rata: str
    scadenza: date
    dovuto: Decimal
    versato: Decimal | None     # None se il caso non lo dice
    residuo: Decimal
    ritardo: Ritardo
    totale: int                 # imposta, sanzione e interessi, arrotondati all'euro
    immobili: int
    detrazione: Decimal


def _anni_dopo(giorno: date, anni: int) -> date:
    try:
        return giorno.replace(year=giorno.year + anni)
    except ValueError:  # 29 febbraio
        return giorno.replace(year=giorno.year + anni, day=28)


def percentuale_sanzione(scadenza: date, pagamento: date, schema_atto: bool = False) -> Fraction:
    """Sanzione ridotta in per cento dell'imposta non versata."""
    r = norme()["ravvedimento"]
    giorni = (pagamento - scadenza).days
    if giorni <= 0:
        return Fraction(0)
    nuove = scadenza >= r["nuove_misure_dal"]
    sanzione = valore("ravvedimento", "sanzione_dopo" if nuove else "sanzione_prima")
    if giorni <= r["giorni_meta"]:
        sanzione /= 2
    if giorni <= r["giorni_quindicesimi"]:
        sanzione = sanzione * giorni / r["giorni_quindicesimi"]
    if schema_atto:
        if not nuove:
            raise ErroreCaso("La riduzione dopo lo schema di atto vale solo per le scadenze dal 01/09/2024. "
                             "Per quelle di prima sentire l'ufficio tributi del Comune.")
        voce = "schema_di_atto"
    elif giorni <= 30:
        voce = "entro_30_giorni"
    elif giorni <= 90:
        voce = "entro_90_giorni"
    elif pagamento <= _anni_dopo(scadenza, 1):
        voce = "entro_un_anno"
    elif nuove or pagamento <= _anni_dopo(scadenza, 2):
        voce = "oltre_un_anno"
    else:
        voce = "oltre_due_anni"
    return sanzione / r[voce]


def interessi_legali(importo, scadenza: date, pagamento: date) -> Fraction:
    """Interessi semplici, dal giorno dopo la scadenza a quello del pagamento, con il tasso di ogni anno."""
    tassi, totale = norme()["interessi_legali"], Fraction(0)
    for anno in range(scadenza.year, pagamento.year + 1):
        da, a = max(scadenza, date(anno - 1, 12, 31)), min(pagamento, date(anno, 12, 31))
        if a <= da:
            continue
        if str(anno) not in tassi:
            raise ErroreCaso(f"Manca il tasso di interesse legale del {anno}: aggiornare il programma.")
        totale += Fraction(importo) * valore("interessi_legali", str(anno)) / 100 * (a - da).days / 365
    return totale


def ravvedi(importo, scadenza: date, pagamento: date | None, erede: bool = False, schema_atto: bool = False) -> Ritardo:
    """Sanzione e interessi su un importo non versato alla scadenza."""
    if pagamento is None or pagamento <= scadenza or importo <= 0:
        return Ritardo(0, Fraction(0), Decimal("0.00"), Decimal("0.00"))
    percentuale = Fraction(0) if erede else percentuale_sanzione(scadenza, pagamento, schema_atto)
    return Ritardo((pagamento - scadenza).days, percentuale, centesimi(Fraction(importo) * percentuale / 100),
                   centesimi(interessi_legali(importo, scadenza, pagamento)))


def _versato(r: Risultato, rata: str, comune: str, tributo: str) -> Decimal | None:
    trovati = [v.importo for v in r.caso.versamenti if (v.rata, v.comune, v.tributo) == (rata, comune, tributo)]
    return sum(trovati, Decimal(0)) if trovati else None


def voci(r: Risultato, rata: str, come: Pagamento = Pagamento()) -> list[Voce]:
    """Tutte le voci della rata scelta, anche quelle già pagate."""
    if rata not in RATE:
        raise ErroreCaso(f"Rata non riconosciuta. Scegliere {', '.join(RATE)}.")
    elenco = []
    for quale in ("acconto", "saldo"):
        if rata not in (quale, "unica"):
            continue
        for x in r.f24:
            scadenza, dovuto = r.scadenze[quale == "saldo"], Decimal(x.acconto if quale == "acconto" else x.saldo)
            if quale == "saldo":
                in_acconto = _versato(r, "acconto", x.comune, x.tributo)
                if in_acconto is not None and in_acconto > x.acconto:  # il di più versato a giugno si scala
                    dovuto = Decimal(euro_interi(max(Decimal(0), x.annua - in_acconto)))
            versato = _versato(r, quale, x.comune, x.tributo)
            residuo = max(Decimal(0), dovuto - (versato or 0))
            ritardo = ravvedi(residuo, scadenza, come.data, come.erede, come.schema_atto)
            elenco.append(Voce(
                x.comune, x.tributo, x.anno, quale, scadenza, dovuto, versato, residuo, ritardo,
                euro_interi(residuo + ritardo.sanzione + ritardo.interessi),
                x.immobili_acconto if quale == "acconto" else x.immobili,
                x.detrazione_acconto if quale == "acconto" else max(Decimal(0), x.detrazione - x.detrazione_acconto)))
    return elenco


def note(r: Risultato, rata: str, come: Pagamento = Pagamento()) -> list[str]:
    """Che cosa controllare su versamenti e ritardi."""
    elenco, testi = voci(r, rata, come), []
    if rata == "saldo":
        for x in r.f24:
            prima = _versato(r, "acconto", x.comune, x.tributo)
            if prima is None and x.acconto:
                testi.append(f"Comune {x.comune}, tributo {x.tributo}: si presume versato l'acconto di {x.acconto} euro. "
                             "Se non è così, scrivere l'importo versato nella riga dell'acconto.")
            elif prima is not None and prima < x.acconto:
                testi.append(f"Comune {x.comune}, tributo {x.tributo}: per l'acconto mancano {_euro(x.acconto - prima)} euro, "
                             "non compresi qui. Si pagano a parte, scegliendo l'acconto oppure tutto insieme.")
    righe = {(x.comune, x.tributo) for x in r.f24}
    for v in r.caso.versamenti:
        if (v.comune, v.tributo) not in righe:
            testi.append(f"Versamento di {_euro(v.importo)} euro, comune {v.comune}, tributo {v.tributo}: nel calcolo non "
                         "c'è nessuna imposta con questo codice. Controllare, forse va chiesto il rimborso.")
    for v in elenco:
        if v.versato is not None and v.versato > v.dovuto and not (v.rata == "acconto" and rata == "unica"):
            testi.append(f"Comune {v.comune}, tributo {v.tributo}, {v.rata}: versati {_euro(v.versato - v.dovuto)} euro in più. "
                         + ("Si scalano dal saldo." if v.rata == "acconto" else "Valutare rimborso o compensazione."))
    if any(v.ritardo.giorni and v.residuo for v in elenco):
        testi.append("Ravvedimento: non è possibile se il Comune ha già contestato il mancato pagamento o iniziato un "
                     "controllo di cui il contribuente ha avuto notizia.")
        testi.append(f"Sanzione e interessi valgono solo pagando il {come.data:%d/%m/%Y}. Se il giorno cambia, rifare l'F24.")
        if come.erede:
            testi.append("Erede: nessuna sanzione, solo interessi. Vale per le violazioni di chi è deceduto, "
                         "non per le scadenze successive alla morte.")
    return testi


def _euro(x) -> str:
    return f"{x:.2f}".replace(".", ",")
