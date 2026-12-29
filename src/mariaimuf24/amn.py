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
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from functools import cache
from itertools import accumulate
from pathlib import Path

from .calcolo import base_imponibile, centesimi, imposta
from .caso import SCHEMA, Immobile, porta_ad_anno
from .errori import ErroreCaso
from .norme import CARTELLA, CODICE_COMUNE, norme

# Numero della categoria sul vecchio sito -> categoria del programma.
# Il sito raggruppava le abitazioni: A/2, A/3... diventano "A", da completare a mano.
CATEGORIE = {"0": "A", "1": "A", "3": "A", "4": "A/10", "5": "C/1", "6": "C/2", "7": "C/3", "8": "B", "9": "C/6", "10": "D",
             "11": "D/5", "12": "D/10", "13": "C/2", "14": "area", "15": "terreno", "16": "terreno", "17": "terreno",
             "19": "A", "24": "A", "25": "A"}
USI_SITO = {"0": "abitazione_principale", "1": "abitazione_principale", "12": "rurale_strumentale", "13": "rurale_strumentale",
            "19": "comodato", "20": "beni_merce", "24": "comodato", "25": "concordato"}
PERTINENZE = {"b": "C/2", "c": "C/6", "d": "C/7"}   # riquadri aggiuntivi del sito per l'abitazione e le sue pertinenze
CHIAVE = "mariaimuf24"   # voce aggiunta da amn_scrivi.py in ogni immobile, con i dati che il sito non prevede
_IMPRONTA = ("cod_cat_munic", "categoria", "subcat_cat", "rendita_a", "percentuale_a", "mese_inizio_a", "mese_fine_a",
             "mesi_possesso_a", "storico_a", "esente_imu", "rid_aire", "aliquota", "alibase", "rendita_b", "rendita_c", "rendita_d",
             "rendita_2_a")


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
    aliquota_acconto: Decimal | None = None
    uso: str = "altro"
    misura: Fraction = Fraction(1)       # canone concordato, pensionato estero
    detrazione: Decimal = Decimal(0)
    nostri: dict | None = None           # l'immobile come era in mariaIMUF24, se il sito non l'ha cambiato
    numero_nostro: int = 0


@dataclass
class FileAmn:
    contribuente: dict
    immobili: list[ImmobileAmn]
    imposte_salvate: list[tuple[int, Decimal]]   # quanti periodi ha l'immobile, imposta annua salvata
    versamenti: list[dict] = field(default_factory=list)


@cache
def _tabelle() -> dict:
    with open(CARTELLA / "amn.toml", "rb") as f:
        return tomllib.load(f, parse_float=Decimal)


def _codifica() -> tuple[dict, str]:
    return _tabelle()["coppie"], _tabelle()["riempimento"]


def categorie_sito() -> dict:
    return _tabelle()["categorie"]


def impronta(j: dict) -> str:
    """I valori da cui dipende il calcolo: se il sito li cambia, i nostri dati aggiuntivi non valgono più."""
    def testo(x):
        try:
            return format(Decimal(str(x or 0)).normalize(), "f")
        except InvalidOperation:
            return str(x)
    return " ".join(testo(j.get(k)) for k in _IMPRONTA)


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
    """Operazione inversa."""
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
    contribuente, immobili, imposte, scadenze, versamenti = None, [], [], set(), []
    for n, riga in enumerate(righe, 1):
        riga = riga.strip()
        if len(riga) < 4:
            continue
        try:
            etichetta, testo = decodifica_riga(riga)
            if contribuente is None:
                contribuente = _contribuente(etichetta, testo)
            elif etichetta == "it":
                periodi, salvata, altro = _immobile(testo)
                contribuente |= altro.get("contribuente", {})
                versamenti += altro.get("versamenti", [])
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
    return FileAmn(contribuente, immobili, imposte, versamenti)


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


def _immobile(testo: str) -> tuple[list[ImmobileAmn], Decimal, dict]:
    sezioni = [s.strip() for s in testo.split("#|#")]
    if sezioni[1].startswith("{"):
        j = json.loads(sezioni[1])
        j[CHIAVE] = _nostra_voce(j.get(CHIAVE))
        return *_formato_nuovo(j), j[CHIAVE]
    return *_formato_vecchio(sezioni[1].split("|"), sezioni[2].split("|")), {}


def _formato_nuovo(j: dict) -> tuple[list[ImmobileAmn], Decimal]:
    # Anno provvisorio, usato solo se il file non ha righe F24 con le scadenze.
    anno = next((int(str(j[k])[:4]) for k in ("ddinit_a", "ddend_a", "ddend_2")
                 if str(j.get(k) or "")[:4].isdigit()), 0)
    codice = str(j["categoria"])
    generale = CATEGORIE.get(str(j.get("subcat_cat")) if codice == "20" else codice)
    uso = USI_SITO.get(codice, "pensionato_estero" if str(j.get("rid_aire")) == "1" else "altro")
    misura = {"concordato": Fraction(3, 4)}.get(uso, Fraction(1))
    if uso == "pensionato_estero":
        misura = Fraction(3, 8) if anno == 2022 else Fraction(1, 2)
    base = _dec(j["alibase"]) if j.get("alibase") not in (None, "") else None
    esente = str(j.get("esente_imu") or "0") != "0"
    periodi = []

    def aggiungi(p, quale, storico, mesi, semestri, primo):
        importo = _dec(j.get(f"rendita_{quale}"))
        if not primo and (not importo or not mesi):
            return
        pertinenza = codice in USI_SITO and p in PERTINENZE
        periodi.append(ImmobileAmn(
            anno, j["cod_cat_munic"], j["nome_comune"], PERTINENZE[p] if pertinenza else generale, j.get("rif_immp") or "",
            importo, _dec(j[f"percentuale_{quale}"]), mesi, semestri if sum(semestri) == mesi else None, _dec(j["aliquota"]),
            str(j.get(storico)) in ("2", "3", "4"), esente, 0 if pertinenza and not quale.startswith("2") else len(periodi), base,
            "pertinenza" if pertinenza and uso == "abitazione_principale" else uso, misura,
            _dec(j.get("detr_util")) if primo and codice == "1" else Decimal(0)))

    def mesi_di(nome):
        return int(j.get(nome) or 0)
    for p in "abcd":
        if str(j.get(f"isbi_{p}")) == "1":  # due periodi nello stesso riquadro, con rendita o quota diverse
            for quale, storico, s in ((p, f"storico_{p}", ("1_1", "2_1")), (f"2_{p}", f"storico_2_{p}", ("1_2", "2_2"))):
                semestri = tuple(mesi_di(f"mesi_{x}_{p}") for x in s)
                aggiungi(p, quale, storico, sum(semestri), semestri, False)
        else:
            aggiungi(p, p, f"storico_{p}", mesi_di(f"mesi_possesso_{p}"),
                     (mesi_di(f"mesi_1_1_{p}"), mesi_di(f"mesi_2_2_{p}")), p == "a")
    nostro = j[CHIAVE]
    if len(periodi) == 1 and nostro.get("impronta") == impronta(j):
        periodi[0].nostri, periodi[0].numero_nostro = _dai_nostri(nostro["immobile"]), int(nostro["n"])
    return periodi, _dec(j["imposta_netta"])


def _nostra_voce(testo) -> dict:
    """La voce scritta da amn_scrivi.py; vuota se manca o se è rovinata."""
    try:
        voce = json.loads(base64.urlsafe_b64decode(testo))
        return voce if isinstance(voce, dict) else {}
    except (TypeError, ValueError):
        return {}


def _dai_nostri(d: dict) -> dict:
    """I campi di un caso, tornati numeri e date."""
    esito = {}
    for k, v in d.items():
        if k in ("rendita", "reddito_dominicale", "valore", "aliquota", "aliquota_acconto"):
            v = Decimal(v)
        elif k in ("dal", "al"):
            v = datetime.strptime(v, "%Y-%m-%d").date()
        elif k in ("quota", "quota_detrazione"):
            per_cento = Fraction(v) * 100
            esatta = Decimal(per_cento.numerator) / per_cento.denominator
            v = _pulito(esatta) if Fraction(esatta) == per_cento else v
        esito[k] = v
    return esito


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
    nuovo = Immobile(comune=i.comune, categoria=i.categoria, **{_campo_importo(i.categoria): i.importo})
    intera = imposta(base_imponibile(nuovo, i.dimezzata), Fraction(i.aliquota), Fraction(i.percentuale) / 100, i.mesi)
    return max(intera * i.misura - Fraction(i.detrazione), Fraction(0))


def confronta(f: FileAmn) -> list[tuple[Decimal, Decimal]]:
    """Coppie (imposta ricalcolata, imposta salvata), una per immobile."""
    esiti, da = [], 0
    for quanti, salvata in f.imposte_salvate:
        esiti.append((centesimi(sum(map(ricalcola, f.immobili[da:da + quanti]), Fraction(0))), salvata))
        da += quanti
    return esiti


def caso_da_amn(f: FileAmn, nuovo_anno: int | None = None, manca_tabella=lambda comune, anno: False) -> tuple[dict, list[str]]:
    """Dati del caso e note per chi controlla. Con `nuovo_anno` si riportano gli immobili a un altro anno.

    manca_tabella: dice se di un comune non si conoscono le aliquote di un anno. Allora per l'acconto si riprende quella che
    era nel file, se è dell'anno prima."""
    if nuovo_anno and any(i.nostri for i in f.immobili):
        dati, prima = caso_da_amn(f)
        dati, note = porta_ad_anno(dati, nuovo_anno)
        return dati, prima + note
    anni = {i.anno for i in f.immobili if i.anno}
    if nuovo_anno is None and len(anni) != 1:
        raise ErroreCaso("L'anno del file non è univoco: indicarlo con --anno.")
    anno = nuovo_anno or anni.pop()
    note, immobili = [], []
    if nuovo_anno is None and anno < norme()["primo_anno"]:
        raise ErroreCaso(f"Il file riguarda il {anno}: il programma calcola dal {norme()['primo_anno']}. "
                         "Per riportare gli immobili a un altro anno usare «Prepara» nella finestra, oppure --anno.")
    for n, i in enumerate(f.immobili, 1):
        ultimo = n == len(f.immobili) or f.immobili[n].periodo == 0
        if nuovo_anno and not ultimo:
            continue  # nell'anno nuovo vale la situazione finale
        k = len(immobili) + 1
        if i.nostri:
            r = dict(i.nostri)
            if r.get("stesso_immobile") and (n == 1 or f.immobili[n - 2].numero_nostro != i.numero_nostro - 1):
                del r["stesso_immobile"]
                note.append(f"immobile {k}, era un altro periodo di un immobile che nel file non c'è più: controllare i mesi")
            immobili.append(r)
            continue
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
        if i.uso != "altro":
            r["uso"] = i.uso
            if i.uso in norme()["condizioni"]:
                note.append(f"immobile {k}, riduzione: confermare le condizioni, altrimenti si paga l'imposta intera")
            if i.uso == "comodato":
                r.pop("riduzione", None)
            if i.uso in ("abitazione_principale", "beni_merce"):
                r.pop("esente", None)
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
            if (i.anno == anno - 1 and i.aliquota and not i.esente and i.uso != "abitazione_principale"
                    and manca_tabella(i.comune, i.anno)):
                r["aliquota_acconto"] = _pulito(i.aliquota)
                note.append(f"immobile {k}, aliquota {i.anno} del comune {i.comune} ripresa dal vecchio calcolo: verificarla")
        else:
            if not i.esente:
                r["aliquota"] = _pulito(i.aliquota)
                if i.aliquota_acconto and i.aliquota_acconto != i.aliquota:
                    r["aliquota_acconto"] = _pulito(i.aliquota_acconto)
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
    inizi = accumulate((quanti for quanti, _ in f.imposte_salvate), initial=0)
    diversi = [k for k, ((a, b), da) in enumerate(zip(confronta(f), inizi), 1)
               if abs(a - b) > Decimal("0.01") and not f.immobili[da].nostri]
    if diversi:
        note.append("importo ricalcolato diverso da quello salvato dal vecchio sito per gli immobili originali n. "
                    + ", ".join(map(str, diversi)))
    dati = {"schema": SCHEMA, "anno": anno, "contribuente": f.contribuente, "immobili": immobili}
    if f.versamenti and nuovo_anno is None:
        dati["versamenti"] = [v | {"importo": Decimal(v["importo"])} for v in f.versamenti]
    return dati, note
