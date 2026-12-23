"""Il caso: un contribuente, un anno e i suoi immobili, in un file di testo TOML."""
from __future__ import annotations

import calendar
import json
import os
import tomllib
from dataclasses import dataclass, field, fields
from datetime import date
from decimal import Decimal
from fractions import Fraction

from .errori import ErroreCaso
from .norme import norme

SCHEMA = 1
USI = ("altro", "abitazione_principale", "pertinenza", "comodato", "concordato", "rurale_strumentale", "beni_merce")
RIDUZIONI = ("inagibile", "storico", "inagibile_o_storico")
LUSSO = ("A/1", "A/8", "A/9")


@dataclass
class Immobile:
    comune: str
    categoria: str                      # "A/3", "C/1", "D/8", "terreno", "area"
    descrizione: str = ""
    nome_comune: str = ""
    rendita: Decimal | None = None
    reddito_dominicale: Decimal | None = None
    valore: Decimal | None = None       # aree fabbricabili, o D a valori contabili
    quota: Fraction = Fraction(1)
    dal: date | None = None             # primo giorno di possesso
    al: date | None = None              # ultimo giorno di possesso (il giorno prima della cessione)
    mesi_acconto: int | None = None     # in alternativa alle date: mesi da gennaio a giugno
    mesi_saldo: int | None = None       # e da luglio a dicembre
    uso: str = "altro"
    riduzione: str | None = None
    esente: str | None = None           # motivo dell'esenzione, da scrivere per esteso
    aliquota: Decimal | None = None     # per mille, solo se manca nelle tabelle
    aliquota_acconto: Decimal | None = None
    aliquota_comune: str | None = None  # nome di un'aliquota particolare della delibera
    quota_detrazione: Fraction = Fraction(1)
    stesso_immobile: bool = False       # altro periodo dell'immobile precedente

    def mesi(self, anno: int) -> tuple[int, int]:
        """Mesi di possesso nel primo e nel secondo semestre (art. 1, c. 761, L. 160/2019)."""
        if self.mesi_acconto is not None:
            return self.mesi_acconto, self.mesi_saldo
        validi = [self._mese_valido(anno, m) for m in range(1, 13)]
        return sum(validi[:6]), sum(validi[6:])

    def _mese_valido(self, anno: int, mese: int) -> bool:
        durata = calendar.monthrange(anno, mese)[1]
        primo, ultimo = date(anno, mese, 1), date(anno, mese, durata)
        inizio = max(primo, self.dal or primo)
        fine = min(ultimo, self.al or ultimo)
        giorni = (fine - inizio).days + 1
        if giorni <= 0:
            return False
        # A parità di giorni il mese resta a chi acquista, cioè a chi possiede fino a fine mese.
        acquirente = inizio > primo and fine == ultimo
        return giorni * 2 >= durata if acquirente else giorni * 2 > durata


@dataclass
class Caso:
    anno: int
    immobili: list[Immobile]
    contribuente: dict = field(default_factory=dict)


CAMPI = {f.name for f in fields(Immobile)}
CONTRIBUENTE = {"codice_fiscale", "cognome", "nome", "sesso", "data_nascita", "comune_nascita", "provincia_nascita"}


def leggi_caso(percorso) -> Caso:
    with open(percorso, "rb") as f:
        return caso_da_dati(tomllib.load(f, parse_float=Decimal))


def caso_da_dati(dati: dict) -> Caso:
    _solo(dati, {"schema", "anno", "contribuente", "immobili"}, "nel file")
    if dati.get("schema") != SCHEMA:
        raise ErroreCaso(f"Il file deve contenere schema = {SCHEMA}.")
    anno = dati.get("anno")
    primo = norme()["primo_anno"]
    if type(anno) is not int or not primo <= anno <= 2100:
        raise ErroreCaso(f"Indicare l'anno d'imposta, dal {primo} in poi.")
    contribuente = dati.get("contribuente", {})
    if not isinstance(contribuente, dict):
        raise ErroreCaso("La sezione [contribuente] non è valida.")
    _solo(contribuente, CONTRIBUENTE, "in [contribuente]")
    righe = dati.get("immobili")
    if not isinstance(righe, list) or not righe or not all(isinstance(r, dict) for r in righe):
        raise ErroreCaso("Indicare almeno un immobile, con [[immobili]].")
    return Caso(anno, [_immobile(r, n, anno) for n, r in enumerate(righe, 1)], contribuente)


def _solo(dati: dict, ammessi: set, dove: str) -> None:
    ignoti = sorted(set(dati) - ammessi)
    if ignoti:
        raise ErroreCaso(f"Campi sconosciuti {dove}: {', '.join(ignoti)}.", f"Campi sconosciuti {dove}.")


def _immobile(r: dict, n: int, anno: int) -> Immobile:
    def errore(testo):
        return ErroreCaso(f"Immobile {n}: {testo}")

    if "mesi" in r:
        raise errore("sono noti solo i mesi totali. Togliere `mesi` e indicare `dal` e `al`, "
                     "oppure `mesi_acconto` e `mesi_saldo`.")
    _solo(r, CAMPI, f"nell'immobile {n}")
    r = dict(r)
    for nome in ("comune", "categoria", "descrizione", "nome_comune", "uso", "riduzione", "esente", "aliquota_comune"):
        if nome in r and (not isinstance(r[nome], str) or (nome != "descrizione" and not r[nome].strip())):
            raise errore(f"`{nome}` deve essere un testo.")
    if "comune" not in r or "categoria" not in r:
        raise errore("servono `comune` (codice catastale) e `categoria`.")
    for nome in ("rendita", "reddito_dominicale", "valore", "aliquota", "aliquota_acconto"):
        if nome in r:
            r[nome] = _numero(r[nome], nome, errore)
    for nome in ("quota", "quota_detrazione"):
        if nome in r:
            r[nome] = _quota(r[nome], nome, errore)
    for nome in ("dal", "al"):
        if nome in r and type(r[nome]) is not date:
            raise errore(f"`{nome}` deve essere una data senza virgolette, es. 2027-03-10.")
    if "stesso_immobile" in r and type(r["stesso_immobile"]) is not bool:
        raise errore("`stesso_immobile` deve essere true o false.")
    mesi = [r.get("mesi_acconto"), r.get("mesi_saldo")]
    if mesi != [None, None]:
        if any(type(m) is not int or not 0 <= m <= 6 for m in mesi):
            raise errore("`mesi_acconto` e `mesi_saldo` vanno indicati insieme, da 0 a 6.")
        if "dal" in r or "al" in r:
            raise errore("indicare le date oppure i mesi, non entrambi.")
    i = Immobile(**r)
    i.comune, i.categoria = i.comune.strip().upper(), _categoria(i.categoria, errore)
    _controlla(i, anno, errore)
    return i


def _numero(x, nome, errore) -> Decimal:
    if type(x) is int:
        x = Decimal(x)
    if not isinstance(x, Decimal) or not x.is_finite() or x < 0:
        raise errore(f"`{nome}` deve essere un numero non negativo, senza virgolette e con il punto per i decimali.")
    return x


def _quota(x, nome, errore) -> Fraction:
    """Percentuale (33.33) oppure frazione esatta tra virgolette ("1/3")."""
    try:
        if isinstance(x, str) and "/" in x:
            q = Fraction(x.replace(" ", ""))
        else:
            q = Fraction(_numero(x, nome, errore)) / 100
    except (ValueError, ZeroDivisionError):
        raise errore(f"`{nome}` deve essere una percentuale, es. 50, o una frazione, es. \"1/3\".") from None
    if not 0 < q <= 1:
        raise errore(f"`{nome}` deve essere maggiore di 0 e al massimo 100.")
    return q


def _categoria(testo: str, errore) -> str:
    c = testo.strip().upper().replace(" ", "")
    if c in ("TERRENO", "AREA"):
        return c.lower()
    gruppo, _, numero = c.partition("/")
    massimi = {"A": 11, "B": 8, "C": 7, "D": 10}
    if gruppo not in massimi or (numero and (not numero.isdecimal() or not 1 <= int(numero) <= massimi[gruppo])):
        raise errore("categoria non riconosciuta. Usare ad esempio A/3, C/6, D/8, terreno o area.")
    if gruppo == "C" and not numero:
        raise errore("per il gruppo C serve la categoria completa, es. C/2.")
    return f"{gruppo}/{int(numero)}" if numero else gruppo


def _controlla(i: Immobile, anno: int, errore) -> None:
    if i.uso not in USI:
        raise errore(f"`uso` non riconosciuto. Valori ammessi: {', '.join(USI)}.")
    if i.riduzione is not None and i.riduzione not in RIDUZIONI:
        raise errore(f"`riduzione` non riconosciuta. Valori ammessi: {', '.join(RIDUZIONI)}.")
    basi = {n for n in ("rendita", "reddito_dominicale", "valore") if getattr(i, n) is not None}
    attesi = {"terreno": [{"reddito_dominicale"}], "area": [{"valore"}]}.get(i.categoria, [{"rendita"}])
    if i.categoria.startswith("D"):
        attesi.append({"valore"})
    if basi not in attesi:
        raise errore(f"per la categoria {i.categoria} indicare solo " + " oppure ".join(f"`{min(a)}`" for a in attesi) + ".")
    if i.categoria in ("terreno", "area") and (i.uso != "altro" or i.riduzione):
        raise errore("`uso` e `riduzione` valgono solo per i fabbricati.")
    for d in (i.dal, i.al):
        if d is not None and d.year != anno:
            raise errore(f"le date di possesso devono essere nel {anno}. Per tutto l'anno ometterle.")
    if i.dal and i.al and i.dal > i.al:
        raise errore("`dal` viene dopo `al`.")
    abitazione = i.categoria.startswith("A") and i.categoria != "A/10"
    if i.uso == "abitazione_principale" and (not abitazione or i.categoria == "A"):
        raise errore("per l'abitazione principale serve la categoria completa, es. A/3.")
    if i.uso == "pertinenza" and i.categoria not in ("C/2", "C/6", "C/7"):
        raise errore("le pertinenze dell'abitazione principale sono solo C/2, C/6 e C/7 (c. 741).")
    if i.uso == "comodato" and (i.categoria in LUSSO or not (abitazione or i.categoria in ("C/2", "C/6", "C/7"))):
        raise errore("la riduzione per comodato non spetta per questa categoria (c. 747, lett. c).")
    if i.uso == "comodato" and i.riduzione:
        raise errore("comodato e altra riduzione insieme: il cumulo è DA VERIFICARE e non viene calcolato.")
    if i.uso == "concordato" and not (abitazione or i.categoria in ("C/2", "C/6", "C/7")):
        raise errore("il canone concordato riguarda le abitazioni e le loro pertinenze.")
    if i.aliquota is not None and i.aliquota_comune is not None:
        raise errore("indicare `aliquota` oppure `aliquota_comune`, non entrambe.")
    massima = norme()["aliquote_per_mille"]["massima"]["valore"]
    for a in (i.aliquota, i.aliquota_acconto):
        if a is not None and a > massima:
            raise errore(f"aliquota oltre il massimo del {massima} per mille. Va scritta in per mille, es. 10.6.")


# --- Scrittura ---------------------------------------------------------------------------------

def _toml(x) -> str:
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, (int, Decimal)):
        return format(x, "f") if isinstance(x, Decimal) else str(x)
    if isinstance(x, date):
        return x.isoformat()
    # Le stringhe JSON sono valide anche in TOML, tranne il carattere DEL.
    return json.dumps(str(x), ensure_ascii=False).replace("\x7f", "")


def in_toml(dati: dict, note: list[str]) -> str:
    righe = ["# Caso di mariaIMUF24. Contiene dati personali: tenerlo fuori dalla cartella del programma."]
    righe += ["# DA CONTROLLARE: " + " ".join(n.split()) for n in note]
    righe += ["", f"schema = {SCHEMA}", f"anno = {dati['anno']}", "", "[contribuente]"]
    righe += [f"{k} = {_toml(v)}" for k, v in dati["contribuente"].items() if v]
    for i in dati["immobili"]:
        righe += ["", "[[immobili]]"] + [f"{k} = {_toml(v)}" for k, v in i.items() if v is not None and v != ""]
    return "\n".join(righe) + "\n"


def scrivi_nuovo(percorso, contenuto: str | bytes) -> None:
    """Crea un file senza mai sovrascrivere. Su Linux lo legge solo il proprietario."""
    if isinstance(contenuto, str):
        contenuto = contenuto.encode("utf-8")
    with open(percorso, "xb", opener=lambda nome, flags: os.open(nome, flags, 0o600)) as f:
        f.write(contenuto)
