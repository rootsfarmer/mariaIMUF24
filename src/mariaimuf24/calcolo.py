"""Motore: dal caso all'imposta e alle righe dell'F24.

I conti intermedi sono frazioni esatte. Si arrotonda in due soli punti: al centesimo l'imposta
di ogni immobile, all'euro ogni riga dell'F24 (art. 1, c. 166, L. 296/2006).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction

from .caso import LUSSO, Caso, Immobile
from .errori import ErroreCaso
from .norme import Aliquota, cerca_aliquota, moltiplicatore, norme, tabella_comune, valore

A_MANO = "indicata nel caso"   # fonte di un'aliquota scritta nel caso e non presa dalle tabelle
MINIMO_DA_CONTROLLARE = 12  # euro: sotto questa cifra il regolamento comunale può non chiedere il versamento


def centesimi(x: Fraction) -> Decimal:
    """Arrotonda al centesimo, la metà per eccesso."""
    return Decimal(int(x * 100 + Fraction(1, 2))) / 100


def euro_interi(x: Decimal) -> int:
    """0,49 per difetto e 0,50 per eccesso."""
    return int(x + Decimal("0.5"))


@dataclass
class RigaImmobile:
    numero: int
    immobile: Immobile
    base: Fraction
    mesi: tuple[int, int]
    aliquota: Aliquota | None
    aliquota_acconto: Aliquota | None
    tributo: str | None
    annua: Decimal
    acconto: Decimal
    detrazione: Decimal
    detrazione_acconto: Decimal
    motivo_esenzione: str = ""
    ridotta: bool = False       # base al 50%
    misura: Fraction = Fraction(1)  # parte dell'imposta dovuta: canone concordato, pensionato estero


@dataclass
class RigaF24:
    comune: str
    tributo: str
    anno: int
    annua: Decimal
    acconto: int
    saldo: int
    immobili: int
    immobili_acconto: int  # solo quelli posseduti nel primo semestre
    detrazione: Decimal
    detrazione_acconto: Decimal
    acconto_preciso: Decimal  # prima dell'arrotondamento all'euro


@dataclass
class Risultato:
    caso: Caso
    righe: list[RigaImmobile]
    f24: list[RigaF24]
    scadenze: tuple[date, date]
    avvisi: list[str] = field(default_factory=list)

    @property
    def totale_acconto(self) -> int:
        return sum(r.acconto for r in self.f24)

    @property
    def totale_saldo(self) -> int:
        return sum(r.saldo for r in self.f24)


def scadenza(anno: int, rata: str) -> date:
    dati = norme()["scadenze"][rata]
    giorno = date(anno, dati["mese"], dati["giorno"])
    while giorno.weekday() >= 5:
        giorno += timedelta(days=1)
    return giorno


def base_imponibile(i: Immobile, dimezzata: bool = False) -> Fraction:
    """La rendita rivalutata non si arrotonda prima di applicare il moltiplicatore."""
    if i.valore is not None:
        base = Fraction(i.valore)
    elif i.categoria == "terreno":
        base = Fraction(i.reddito_dominicale) * valore("rivalutazione", "terreni") * moltiplicatore("terreno")
    else:
        base = Fraction(i.rendita) * valore("rivalutazione", "fabbricati") * moltiplicatore(i.categoria)
    if dimezzata:
        base *= valore("riduzioni", "base_dimezzata")
    return base


def imposta(base: Fraction, per_mille: Fraction, quota: Fraction, mesi: int) -> Fraction:
    return base * per_mille / 1000 * quota * mesi / 12


def _classifica(i: Immobile, di_lusso: bool, agevolato: bool) -> tuple[str, str]:
    """Fattispecie nella tabella delle aliquote e codice tributo."""
    if i.categoria == "terreno":
        return "terreni", "3914"
    if i.categoria == "area":
        return "aree", "3916"
    if i.uso == "rurale_strumentale":
        return "rurali", "3913"
    if i.uso == "beni_merce":
        return "beni_merce", "3939"
    if i.uso in ("abitazione_principale", "pertinenza") and di_lusso:
        return "abitazione_lusso", "3912"
    if i.categoria.startswith("D"):
        return "gruppo_d", "D"  # diviso fra 3925 e 3930
    return ("comodato" if i.uso == "comodato" and agevolato else "altri_fabbricati"), "3918"


def _esenzione(i: Immobile, anno: int, di_lusso: bool) -> str:
    if i.esente:
        return i.esente
    if i.uso == "abitazione_principale" and not di_lusso:
        return "abitazione principale non di lusso (c. 740)"
    if i.uso == "pertinenza" and not di_lusso:
        return "pertinenza dell'abitazione principale (c. 740 e 741)"
    if i.uso == "beni_merce" and anno >= valore("beni_merce", "esenti_dal"):
        return "fabbricato costruito per la vendita (c. 751)"
    return ""


def _altre_abitazioni(n: int, caso: Caso) -> list[int]:
    """Abitazioni che tolgono la riduzione del comodato: tutte, tranne quella in cui abita chi dà la casa
    (c. 747, lett. c). Contano solo i periodi in cui i due possessi si sovrappongono."""
    questo, trovate = caso.immobili[n - 1], []
    for k, i in enumerate(caso.immobili, 1):
        dello_stesso = all(x.stesso_immobile for x in caso.immobili[min(k, n):max(k, n)])
        if k == n or dello_stesso or not i.categoria.startswith("A") or i.categoria == "A/10" or i.uso == "rurale_strumentale":
            continue
        if i.uso == "abitazione_principale" and i.comune == questo.comune and i.categoria not in LUSSO:
            continue
        if _insieme(i, questo, caso.anno):
            trovate.append(k)
    return trovate


def _insieme(a: Immobile, b: Immobile, anno: int) -> bool:
    if a.mesi_acconto is None and b.mesi_acconto is None:
        inizio, fine = date(anno, 1, 1), date(anno, 12, 31)
        return max(a.dal or inizio, b.dal or inizio) <= min(a.al or fine, b.al or fine)
    return any(x and y for x, y in zip(a.mesi(anno), b.mesi(anno)))


def _spetta(n: int, caso: Caso, avvisi: list[str]) -> bool:
    """Se comodato, inagibilità e pensionato estero hanno tutte le condizioni. Altrimenti si paga l'imposta intera."""
    i = caso.immobili[n - 1]
    nome = {"comodato": "comodato", "inagibile": "inagibilità", "pensionato_estero": "pensionato estero"}.get(i.caso_condizionato)
    if nome is None:
        return True
    mancanti = i.condizioni_mancanti()
    if mancanti:
        avvisi.append(f"Immobile {n}: riduzione per {nome} NON applicata. Da confermare: " + "; ".join(mancanti) + ".")
        return False
    if i.uso == "comodato" and i.categoria.startswith("A") and (altre := _altre_abitazioni(n, caso)):
        avvisi.append(f"Immobile {n}: riduzione per comodato NON applicata, perché nel caso ci sono altre abitazioni (immobile "
                      f"{', '.join(map(str, altre))}). Se sono state possedute in periodi diversi indicare le date (c. 747, lett. c).")
        return False
    return True


def _abitazione_di_lusso(caso: Caso, avvisi: list[str]) -> bool:
    principali = [i for i in caso.immobili if i.uso == "abitazione_principale"]
    distinte = [i for i in principali if not i.stesso_immobile]
    pertinenze = [i.categoria for i in caso.immobili if i.uso == "pertinenza" and not i.stesso_immobile]
    if pertinenze and not principali:
        raise ErroreCaso("C'è una pertinenza ma manca l'abitazione principale: indicare anche quella.")
    if len(distinte) > 1:
        avvisi.append("Ci sono più abitazioni principali: verificare che i periodi non si sovrappongano.")
    doppie = sorted({c for c in pertinenze if pertinenze.count(c) > 1})
    if doppie:
        raise ErroreCaso(f"Più pertinenze della stessa categoria ({', '.join(doppie)}): "
                         "ne è ammessa una sola per C/2, C/6 e C/7 (c. 741).")
    lusso = {i.categoria in LUSSO for i in principali}
    if len(lusso) > 1:
        raise ErroreCaso("Abitazioni principali di lusso e non di lusso nello stesso anno: fare due casi separati.")
    return True in lusso


def _aliquote(n: int, i: Immobile, anno: int, fattispecie: str, cartella, avvisi: list[str]) -> tuple[Aliquota, Aliquota]:
    """Aliquota dell'anno e aliquota dell'acconto, che è quella dell'anno prima (c. 762)."""
    tabella = tabella_comune(i.comune, cartella)

    def cerca(a):
        return cerca_aliquota(tabella, a, fattispecie, i.categoria, i.aliquota_comune)

    if i.aliquota is not None:
        attuale = Aliquota(Fraction(i.aliquota), A_MANO, anno)
    else:
        attuale = cerca(anno)
    precedente = Aliquota(Fraction(i.aliquota_acconto), A_MANO, anno - 1) \
        if i.aliquota_acconto is not None else cerca(anno - 1)
    if attuale is None and precedente is None:
        raise ErroreCaso(f"Immobile {n}, comune {i.comune}: manca l'aliquota {anno} per «{fattispecie}». "
                         "Aggiungerla alla tabella del comune con la delibera, o scrivere `aliquota` nel caso.")
    if attuale is None:
        avvisi.append(f"Immobile {n}: manca l'aliquota {anno} del comune {i.comune}. Il saldo è PROVVISORIO, "
                      f"calcolato con l'aliquota {anno - 1}: rifarlo con la delibera {anno}, pubblicata dal Ministero "
                      "entro il 28 ottobre. Se il comune non pubblica niente restano quelle dell'anno prima; valgono le "
                      "aliquote di base solo se non ha mai pubblicato un prospetto dal 2025 (c. 767)."
                      if anno >= 2025 else f"Immobile {n}: manca l'aliquota {anno} del comune {i.comune}. Il saldo è "
                      f"PROVVISORIO, calcolato con l'aliquota {anno - 1}: rifarlo con la delibera {anno}.")
        attuale = precedente
    elif precedente is None:
        avvisi.append(f"Immobile {n}: manca l'aliquota {anno - 1} del comune {i.comune}. L'acconto usa quella "
                      f"del {anno}: verificare, perché la legge chiede l'aliquota dell'anno prima (c. 762).")
        precedente = attuale
    if i.aliquota is None and i.aliquota_comune is None and fattispecie in ("altri_fabbricati", "gruppo_d", "terreni", "comodato"):
        # Un'aliquota agevolata non si applica mai da sola, ma va fatta conoscere.
        altre = [k for k in tabella.get(str(attuale.anno), {}).get("particolari", {}) if k != "alloggi_erp"]
        avviso = (f"{tabella.get('comune', i.comune)} {attuale.anno} ha anche aliquote particolari, usate solo se indicate "
                  f"nell'immobile: {', '.join(altre)}.")
        if altre and avviso not in avvisi:
            avvisi.append(avviso)
    return attuale, precedente


def calcola(caso: Caso, cartella_aliquote=None) -> Risultato:
    avvisi: list[str] = []
    di_lusso = _abitazione_di_lusso(caso, avvisi)
    residuo = [Fraction(0), Fraction(0)]  # detrazione non ancora usata: annua e in acconto
    righe: list[RigaImmobile | None] = [None] * len(caso.immobili)
    # Prima le abitazioni principali: alle pertinenze va la detrazione che resta.
    ordine = sorted(range(len(caso.immobili)), key=lambda k: caso.immobili[k].uso != "abitazione_principale")
    for k in ordine:
        righe[k] = _calcola_immobile(k + 1, caso, di_lusso, residuo, cartella_aliquote, avvisi)
    f24 = _righe_f24(caso, righe, avvisi)
    return Risultato(caso, righe, f24, (scadenza(caso.anno, "acconto"), scadenza(caso.anno, "saldo")), avvisi)


def _calcola_immobile(n, caso, di_lusso, residuo, cartella, avvisi) -> RigaImmobile:
    i = caso.immobili[n - 1]
    motivo = _esenzione(i, caso.anno, di_lusso)
    spetta = not motivo and _spetta(n, caso, avvisi)
    ridotta = spetta and (i.uso == "comodato" or i.riduzione is not None)
    mesi, base = i.mesi(caso.anno), base_imponibile(i, ridotta)
    zero = Decimal("0.00")
    if i.categoria in ("A", "D"):
        avvisi.append(f"Immobile {n}: completare la categoria catastale, ora c'è solo il gruppo {i.categoria}.")
    if i.categoria == "D/10" and i.uso == "altro":
        avvisi.append(f"Immobile {n}: categoria D/10. Se è un rurale strumentale indicare uso = \"rurale_strumentale\".")
    if i.riduzione == "inagibile_o_storico":
        avvisi.append(f"Immobile {n}: base dimezzata nel vecchio archivio. Verificare il motivo e che valga ancora.")
    if motivo:
        return RigaImmobile(n, i, base, mesi, None, None, None, zero, zero, zero, zero, motivo)
    fattispecie, tributo = _classifica(i, di_lusso, spetta)
    attuale, precedente = _aliquote(n, i, caso.anno, fattispecie, cartella, avvisi)
    if tributo == "D" and min(attuale.per_mille, precedente.per_mille) < valore("aliquote_per_mille", "quota_stato_d"):
        raise ErroreCaso(f"Immobile {n}: per il gruppo D l'aliquota non può essere sotto il 7,6 per mille (c. 753).")
    annua = imposta(base, attuale.per_mille, i.quota, sum(mesi))
    acconto = imposta(base, precedente.per_mille, i.quota, mesi[0])
    misura = Fraction(1)
    if i.uso == "concordato":
        misura = valore("riduzioni", "canone_concordato")
    elif i.uso == "pensionato_estero" and spetta:
        misura = valore("pensionati_esteri", "misura_2022" if caso.anno == 2022 else "misura")
    annua, acconto = annua * misura, acconto * misura
    usata = usata_acconto = Fraction(0)
    if tributo == "3912":
        if i.uso == "abitazione_principale":
            intera = valore("detrazione", "annua") * i.quota_detrazione / 12
            residuo[0] += intera * sum(mesi)
            residuo[1] += intera * mesi[0]
        usata, usata_acconto = min(residuo[0], annua), min(residuo[1], acconto)
        residuo[0] -= usata
        residuo[1] -= usata_acconto
        annua, acconto = annua - usata, acconto - usata_acconto
    return RigaImmobile(n, i, base, mesi, attuale, precedente, tributo,
                        centesimi(annua), centesimi(acconto), centesimi(usata), centesimi(usata_acconto),
                        ridotta=ridotta, misura=misura)


def quota_stato(r: RigaImmobile) -> tuple[Decimal, Decimal]:
    stato = valore("aliquote_per_mille", "quota_stato_d")
    return tuple(centesimi(imposta(r.base, stato, r.immobile.quota, m)) for m in (sum(r.mesi), r.mesi[0]))


def _righe_f24(caso: Caso, righe: list[RigaImmobile], avvisi: list[str]) -> list[RigaF24]:
    gruppi: dict[tuple[str, str], list] = {}
    unita = 0  # i periodi dello stesso immobile hanno lo stesso numero, così si contano una volta sola
    for r in righe:
        if not r.immobile.stesso_immobile:
            unita = r.numero
        if r.tributo is None:
            continue
        parti = [(r.tributo, r.annua, r.acconto)]
        if r.tributo == "D":
            annua, acconto = quota_stato(r)
            parti = [("3925", annua, acconto), ("3930", r.annua - annua, r.acconto - acconto)]
        for tributo, annua, acconto in parti:
            g = gruppi.setdefault((r.immobile.comune, tributo), [Decimal(0), Decimal(0), set(), set(), Decimal(0), Decimal(0)])
            g[0] += annua
            g[1] += acconto
            if sum(r.mesi):
                g[2].add(unita)
            if r.mesi[0]:
                g[3].add(unita)
            g[4] += r.detrazione
            g[5] += r.detrazione_acconto
    f24 = []
    for (comune, tributo), (annua, acconto, unita_anno, unita_acconto, detrazione, detrazione_acconto) in sorted(gruppi.items()):
        if not annua and not acconto:
            continue
        prima = euro_interi(acconto)
        resto = annua - prima
        if resto < 0:
            if resto <= Decimal("-0.5"):
                avvisi.append(f"Comune {comune}, tributo {tributo}: l'acconto supera l'imposta annua di {-resto} euro. "
                              "Il saldo è zero: valutare rimborso o compensazione.")
            resto = Decimal(0)
        # Il saldo è a conguaglio: imposta annua meno l'acconto già arrotondato (c. 762).
        f24.append(RigaF24(comune, tributo, caso.anno, annua, prima, euro_interi(resto),
                           len(unita_anno), len(unita_acconto), detrazione, detrazione_acconto, acconto))
    for comune in sorted({r.comune for r in f24}):
        totale = sum(r.annua for r in f24 if r.comune == comune)
        if totale <= MINIMO_DA_CONTROLLARE:
            avvisi.append(f"Comune {comune}: imposta annua di {totale} euro. Controllare nel regolamento comunale "
                          "l'importo minimo sotto il quale non si versa.")
    return f24
