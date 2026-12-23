"""Lettura dei vecchi file .amn salvati dal sito amministrazionicomunali.it.

Formato: una riga per record. Due lettere di etichetta (zz contribuente, it immobile, cc righe F24),
poi testo in base64 dove ogni carattere è scritto con una coppia di lettere (tabella dati/amn.toml).
Il file originale si apre solo in lettura.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
import tomllib
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from functools import cache
from pathlib import Path

from .calcolo import base_imponibile, centesimi, imposta
from .caso import Immobile
from .errori import ErroreCaso
from .norme import CARTELLA, CODICE_COMUNE, norme

# Numero della categoria sul vecchio sito -> categoria del programma.
# Il sito raggruppava le abitazioni: A/2, A/3... diventano "A", da completare a mano.
CATEGORIE = {"3": "A", "4": "A/10", "5": "C/1", "6": "C/2", "7": "C/3", "9": "C/6", "10": "D",
             "14": "area", "15": "terreno", "16": "terreno"}


@dataclass
class ImmobileAmn:
    """Un periodo di possesso di un immobile, come era salvato nel file."""
    anno: int
    comune: str
    nome_comune: str
    categoria: str | None
    descrizione: str
    importo: Decimal                     # rendita, reddito dominicale o valore
    percentuale: Decimal
    mesi: int
    semestri: tuple[int, int] | None     # noti solo nei file più recenti
    aliquota: Decimal
    dimezzata: bool
    esente: bool
    periodo: int                         # 0 il primo, 1 il secondo


@dataclass
class FileAmn:
    contribuente: dict
    immobili: list[ImmobileAmn]
    imposte_salvate: list[tuple[int, Decimal]]   # quanti periodi ha l'immobile, imposta annua salvata


@cache
def _codifica() -> tuple[dict, str]:
    with open(CARTELLA / "amn.toml", "rb") as f:
        dati = tomllib.load(f)
    return dati["coppie"], dati["riempimento"]


def decodifica_riga(riga: str) -> tuple[str, str]:
    coppie, riempimento = _codifica()
    corpo = riga[2:]
    try:
        codice = "".join("=" if corpo[k:k + 2] == riempimento else coppie[corpo[k:k + 2]]
                         for k in range(0, len(corpo), 2))
        return riga[:2], base64.b64decode(codice, validate=True).decode("utf-8")
    except (KeyError, binascii.Error, UnicodeDecodeError):
        raise ErroreCaso("contenuto non riconosciuto") from None


def codifica_riga(etichetta: str, testo: str) -> str:
    """Operazione inversa: serve per creare file di prova con dati inventati."""
    coppie, riempimento = _codifica()
    inverse = {v: k for k, v in coppie.items()} | {"=": riempimento}
    return etichetta + "".join(inverse[c] for c in base64.b64encode(testo.encode()).decode())


def _dec(x) -> Decimal:
    try:
        d = Decimal(str(x or 0))
    except InvalidOperation:
        raise ErroreCaso("numero non leggibile") from None
    if not d.is_finite() or d < 0:
        raise ErroreCaso("numero non valido")
    return d


def _pulito(d: Decimal) -> Decimal:
    """Toglie gli zeri finali senza passare alla notazione con l'esponente."""
    return Decimal(format(d.normalize(), "f"))


def leggi_amn(percorso) -> FileAmn:
    try:
        righe = Path(percorso).read_text(encoding="ascii").splitlines()
    except UnicodeDecodeError:
        raise ErroreCaso("Il file non è un .amn leggibile: potrebbe essere danneggiato.") from None
    contribuente, immobili, imposte, scadenze = None, [], [], set()
    for n, riga in enumerate(righe, 1):
        riga = riga.strip()
        if len(riga) < 4:
            continue
        try:
            etichetta, testo = decodifica_riga(riga)
            if contribuente is None:
                contribuente = _contribuente(etichetta, testo)
            elif etichetta == "it":
                periodi, salvata = _immobile(testo)
                immobili += periodi
                imposte.append((len(periodi), salvata))
            elif etichetta == "cc":
                scadenze |= {int(a) for a in re.findall(r"\b\d\d/\d\d/(20\d\d)\b", testo)}
        except ErroreCaso as errore:
            raise ErroreCaso(f"Riga {n} del file .amn: {errore}.") from None
        except (IndexError, KeyError, StopIteration, TypeError, ValueError):
            raise ErroreCaso(f"Riga {n} del file .amn: struttura non prevista.") from None
    if contribuente is None:
        raise ErroreCaso("Il file .amn è vuoto.")
    if not immobili:
        raise ErroreCaso("Il file .amn non contiene immobili.")
    # L'anno d'imposta è quello delle scadenze F24. Le date dentro gli immobili possono essere
    # rimaste quelle di un calcolo precedente, riaperto sul sito e salvato per un altro anno.
    if len(scadenze) == 1:
        anno = scadenze.pop()
        for i in immobili:
            i.anno = anno
    return FileAmn(contribuente, immobili, imposte)


def _contribuente(etichetta: str, testo: str) -> dict:
    campi = testo.split("|")
    if len(campi) > 1 and campi[1] == "dichiarazione":
        raise ErroreCaso("è una dichiarazione IMU, non un calcolo. Non è ancora importabile")
    if etichetta != "zz" or len(campi) < 10:
        raise ErroreCaso("non è un file di calcolo del vecchio sito")
    nomi = ("codice_fiscale", "cognome", "nome", "comune_nascita", "provincia_nascita", "sesso")
    dati = {k: v.strip() for k, v in zip(nomi, campi[3:9])}
    try:
        dati["data_nascita"] = datetime.strptime(campi[9].strip(), "%d/%m/%Y").date()
    except ValueError:
        pass
    return dati


def _immobile(testo: str) -> tuple[list[ImmobileAmn], Decimal]:
    sezioni = [s.strip() for s in testo.split("#|#")]
    if sezioni[1].startswith("{"):
        return _formato_nuovo(json.loads(sezioni[1]))
    return _formato_vecchio(sezioni[1].split("|"), sezioni[2].split("|"))


def _formato_nuovo(j: dict) -> tuple[list[ImmobileAmn], Decimal]:
    # Anno provvisorio, usato solo se il file non ha righe F24 con le scadenze.
    anno = next((int(str(j[k])[:4]) for k in ("ddinit_a", "ddend_a", "ddend_2")
                 if str(j.get(k) or "")[:4].isdigit()), 0)
    comuni = (anno, j["cod_cat_munic"], j["nome_comune"], CATEGORIE.get(str(j["categoria"])), j.get("rif_immp") or "")
    periodi = []
    for p in "abcd":
        importo, mesi = _dec(j.get(f"rendita_{p}")), int(j.get(f"mesi_possesso_{p}") or 0)
        if p != "a" and (not importo or not mesi):
            continue
        semestri = (int(j.get(f"mesi_1_1_{p}") or 0), int(j.get(f"mesi_2_2_{p}") or 0))
        periodi.append(ImmobileAmn(
            *comuni, importo, _dec(j[f"percentuale_{p}"]), mesi, semestri if sum(semestri) == mesi else None,
            _dec(j["aliquota"]), str(j.get(f"storico_{p}")) == "3", str(j.get("esente_imu")) == "1", len(periodi)))
    return periodi, _dec(j["imposta_netta"])


def _formato_vecchio(c: list[str], esiti: list[str]) -> tuple[list[ImmobileAmn], Decimal]:
    comuni = (int(c[0]), c[8], c[9], CATEGORIE.get(c[11]), c[66])
    periodi = []
    for inizio in (18, 43):  # rendita, rivalutata, valore, percentuale, mesi del primo e del secondo periodo
        importo, mesi = _dec(c[inizio]), int(c[inizio + 4] or 0)
        if inizio != 18 and (not importo or not mesi):
            continue
        periodi.append(ImmobileAmn(
            *comuni, importo, _dec(c[inizio + 3]), mesi, (6, 6) if mesi == 12 else None,
            _dec(esiti[0]), c[68] == "3", False, len(periodi)))
    return periodi, _dec(esiti[1])


def _campo_importo(categoria: str) -> str:
    return {"terreno": "reddito_dominicale", "area": "valore"}.get(categoria, "rendita")


def ricalcola(i: ImmobileAmn) -> Fraction:
    """Imposta annua con il motore del programma, per il confronto con quella salvata dal sito."""
    if i.esente:
        return Fraction(0)
    if i.categoria is None:
        raise ErroreCaso("categoria del vecchio sito non prevista")
    nuovo = Immobile(comune=i.comune, categoria=i.categoria, riduzione="inagibile_o_storico" if i.dimezzata else None,
                     **{_campo_importo(i.categoria): i.importo})
    return imposta(base_imponibile(nuovo), Fraction(i.aliquota), Fraction(i.percentuale) / 100, i.mesi)


def confronta(f: FileAmn) -> list[tuple[Decimal, Decimal]]:
    """Coppie (imposta ricalcolata, imposta salvata), una per immobile."""
    esiti, da = [], 0
    for quanti, salvata in f.imposte_salvate:
        esiti.append((centesimi(sum(map(ricalcola, f.immobili[da:da + quanti]), Fraction(0))), salvata))
        da += quanti
    return esiti


def caso_da_amn(f: FileAmn, nuovo_anno: int | None = None) -> tuple[dict, list[str]]:
    """Dati del caso e note per chi controlla. Con `nuovo_anno` si riportano gli immobili a un altro anno."""
    anni = {i.anno for i in f.immobili if i.anno}
    if nuovo_anno is None and len(anni) != 1:
        raise ErroreCaso("L'anno del file non è univoco: indicarlo con --anno.")
    anno = nuovo_anno or anni.pop()
    note, immobili = [], []
    if nuovo_anno is None and anno < norme()["primo_anno"]:
        raise ErroreCaso(f"Il file riguarda il {anno}: il programma calcola dal {norme()['primo_anno']}. "
                         "Per riportare gli immobili a un altro anno usare --anno.")
    for n, i in enumerate(f.immobili, 1):
        ultimo = n == len(f.immobili) or f.immobili[n].periodo == 0
        if nuovo_anno and not ultimo:
            continue  # nell'anno nuovo vale la situazione finale
        k = len(immobili) + 1
        if i.categoria is None:
            raise ErroreCaso(f"Immobile {k}: categoria del vecchio sito non prevista.")
        if not CODICE_COMUNE.fullmatch(i.comune):
            raise ErroreCaso(f"Immobile {k}: codice del comune non valido.")
        r = {"descrizione": i.descrizione.strip(), "comune": i.comune, "nome_comune": i.nome_comune,
             "categoria": i.categoria, _campo_importo(i.categoria): _pulito(i.importo),
             "quota": _pulito(i.percentuale)}
        if i.dimezzata:
            r["riduzione"] = "inagibile_o_storico"
        if i.esente:
            r["esente"] = "esente nel vecchio archivio, motivo da indicare"
            note.append(f"immobile {k}, era segnato esente: indicare il motivo e verificare che valga ancora")
        if i.categoria in ("A", "D"):
            note.append(f"immobile {k}, categoria: il vecchio sito non distingueva il numero (es. A/3)")
        if i.percentuale in (Decimal("33.33"), Decimal("66.67"), Decimal("16.67")):
            note.append(f"immobile {k}, quota {i.percentuale}: per il valore esatto scrivere una frazione, es. \"1/3\"")
        if nuovo_anno:
            if i.mesi != 12:
                note.append(f"immobile {k}, nel {i.anno} il possesso era di {i.mesi} mesi: "
                            "verificare se c'è ancora, qui è riportato per tutto l'anno")
            if i.categoria == "area":
                note.append(f"immobile {k}, area fabbricabile: aggiornare il valore venale al 1° gennaio {anno}")
        else:
            r["aliquota"] = _pulito(i.aliquota)
            if i.semestri is None:
                r["mesi"] = i.mesi
                note.append(f"immobile {k}, mesi: sostituire `mesi` con le date `dal` e `al`")
            elif i.semestri != (6, 6):
                r["mesi_acconto"], r["mesi_saldo"] = i.semestri
            if i.periodo:
                r["stesso_immobile"] = True
        immobili.append(r)
    if nuovo_anno:
        note.insert(0, f"immobili ripresi da un calcolo del {min(anni) if anni else 'passato'}: verificare con una "
                       "visura aggiornata acquisti, vendite, rendite e quote")
    diversi = [k for k, (a, b) in enumerate(confronta(f), 1) if abs(a - b) > Decimal("0.01")]
    if diversi:
        note.append("importo ricalcolato diverso da quello salvato dal vecchio sito per gli immobili originali n. "
                    + ", ".join(map(str, diversi)))
    return {"anno": anno, "contribuente": f.contribuente, "immobili": immobili}, note
