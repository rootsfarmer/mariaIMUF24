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
from .norme import CODICE_COMUNE, norme, valore

SCHEMA = 1
USI = ("altro", "abitazione_principale", "pertinenza", "comodato", "concordato", "rurale_strumentale", "beni_merce",
       "pensionato_estero")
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
    condizioni: tuple[str, ...] = ()    # requisiti confermati per comodato, inagibilità, pensionato estero (norme.toml)
    esente: str | None = None           # motivo dell'esenzione, da scrivere per esteso
    aliquota: Decimal | None = None     # per mille, solo se manca nelle tabelle
    aliquota_acconto: Decimal | None = None
    aliquota_comune: str | None = None  # nome di un'aliquota particolare della delibera
    quota_detrazione: Fraction = Fraction(1)
    stesso_immobile: bool = False       # altro periodo dell'immobile precedente

    @property
    def caso_condizionato(self) -> str | None:
        """La riduzione chiesta, se dipende da condizioni da confermare."""
        return next((x for x in (self.uso, self.riduzione) if x in norme()["condizioni"]), None)

    def condizioni_mancanti(self) -> list[str]:
        """Le condizioni non ancora confermate, per esteso."""
        richieste = norme()["condizioni"].get(self.caso_condizionato, {})
        return [testo for nome, testo in richieste.items() if nome not in self.condizioni]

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


@dataclass(frozen=True)
class Versamento:
    """Un importo già versato per una rata."""
    rata: str        # "acconto" o "saldo"
    comune: str
    tributo: str
    importo: Decimal


@dataclass
class Caso:
    anno: int
    immobili: list[Immobile]
    contribuente: dict = field(default_factory=dict)
    versamenti: list[Versamento] = field(default_factory=list)


CAMPI = {f.name for f in fields(Immobile)}
CONTRIBUENTE = {"codice_fiscale", "cognome", "nome", "sesso", "data_nascita", "comune_nascita", "provincia_nascita",
                "comune_domicilio", "provincia_domicilio", "indirizzo_domicilio", "coobbligato", "codice_coobbligato"}


def leggi_caso(percorso) -> Caso:
    with open(percorso, "rb") as f:
        return caso_da_dati(tomllib.load(f, parse_float=Decimal))


def caso_da_dati(dati: dict) -> Caso:
    _solo(dati, {"schema", "anno", "contribuente", "immobili", "versamenti"}, "nel file")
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
    return Caso(anno, [_immobile(r, n, anno) for n, r in enumerate(righe, 1)], contribuente,
                _versamenti(dati.get("versamenti", [])))


def _versamenti(righe) -> list[Versamento]:
    if not isinstance(righe, list) or not all(isinstance(r, dict) for r in righe):
        raise ErroreCaso("I versamenti si scrivono con [[versamenti]].")
    esito = []
    for n, r in enumerate(righe, 1):
        def errore(testo):
            return ErroreCaso(f"Versamento {n}: {testo}")
        _solo(r, {"rata", "comune", "tributo", "importo"}, f"nel versamento {n}")
        if r.get("rata") not in ("acconto", "saldo"):
            raise errore("`rata` deve essere \"acconto\" o \"saldo\".")
        if not CODICE_COMUNE.fullmatch(str(r.get("comune"))) or str(r.get("tributo")) not in norme()["tributi"]:
            raise errore("servono `comune`, es. F604, e `tributo`, es. 3918.")
        esito.append(Versamento(r["rata"], r["comune"], str(r["tributo"]), _numero(r.get("importo"), "importo", errore)))
    return esito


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
    if "condizioni" in r:
        if not isinstance(r["condizioni"], (list, tuple)) or not all(isinstance(c, str) for c in r["condizioni"]):
            raise errore("`condizioni` è un elenco di nomi, es. [\"contratto\", \"residenza\"].")
        r["condizioni"] = tuple(r["condizioni"])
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
    ammesse = norme()["condizioni"].get(i.caso_condizionato, {})
    if ignote := sorted(set(i.condizioni) - set(ammesse)):
        raise errore(f"condizioni non previste per questo caso: {', '.join(ignote)}. "
                     + (f"Ammesse: {', '.join(ammesse)}." if ammesse else "Servono solo per comodato, inagibile e pensionato_estero."))
    for e in norme()["esenzioni"].values():
        if i.esente == e["nome"] and (anno < e["dal"] or not i.categoria.startswith(e["solo"])):
            raise errore(f"esenzione non applicabile: vale dal {e['dal']}" + (f", solo per {e['solo']}." if e["solo"] else "."))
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
    if i.uso == "comodato" and i.riduzione == "inagibile":
        raise errore("comodato e inagibilità non possono stare insieme (c. 747): per il comodato la casa deve essere "
                     "l'abitazione principale del familiare, per l'inagibilità non deve essere usata. "
                     "Se si sono succeduti nell'anno, scrivere due periodi.")
    if i.uso == "comodato" and i.riduzione:
        raise errore("comodato e immobile storico insieme: il cumulo è DA VERIFICARE e non viene calcolato.")
    if i.uso == "pensionato_estero" and (not abitazione or i.categoria == "A" or anno < valore("pensionati_esteri", "dal")):
        raise errore("la riduzione per i pensionati esteri vale dal 2021 e solo per un'abitazione, es. A/3 "
                     "(c. 48, L. 178/2020).")
    if i.uso == "concordato" and not (abitazione or i.categoria in ("C/2", "C/6", "C/7")):
        raise errore("il canone concordato riguarda le abitazioni e le loro pertinenze.")
    if i.aliquota is not None and i.aliquota_comune is not None:
        raise errore("indicare `aliquota` oppure `aliquota_comune`, non entrambe.")
    massima = norme()["aliquote_per_mille"]["massima"]["valore"]
    for a in (i.aliquota, i.aliquota_acconto):
        if a is not None and a > massima:
            raise errore(f"aliquota oltre il massimo del {massima} per mille. Va scritta in per mille, es. 10.6.")


# --- Anno nuovo --------------------------------------------------------------------------------

def porta_ad_anno(dati: dict, anno: int) -> tuple[dict, list[str]]:
    """Riporta un caso a un anno successivo: vale la situazione finale. Restituisce dati e note da controllare."""
    vecchio = dati.get("anno")
    if type(vecchio) is not int or anno <= vecchio:
        raise ErroreCaso("L'anno nuovo deve venire dopo quello del caso di partenza.")
    note = [f"immobili ripresi dal caso del {vecchio}: verificare con una visura aggiornata acquisti, vendite, rendite e quote"]
    righe, immobili = dati.get("immobili") or [], []
    for n, vecchia in enumerate(righe):
        if n + 1 < len(righe) and righe[n + 1].get("stesso_immobile"):
            continue  # dello stesso immobile si tiene l'ultimo periodo
        r = dict(vecchia)
        r.pop("stesso_immobile", None)
        al, mesi = r.pop("al", None), r.pop("mesi", None)
        r.pop("dal", None)
        semestri = r.pop("mesi_acconto", None), r.pop("mesi_saldo", None)
        nome = r.get("descrizione") or f"{r.get('categoria')} a {r.get('nome_comune') or r.get('comune')}"
        if (al is not None and al < date(vecchio, 12, 31)) or semestri[1] == 0:
            note.append(f"non riportato perché nel {vecchio} il possesso era finito: {nome}")
            continue
        k = len(immobili) + 1
        if mesi not in (None, 12) or semestri[1] not in (None, 6):
            note.append(f"immobile {k}, nel {vecchio} il possesso non era di tutto l'anno: verificare se c'è ancora, "
                        "qui è riportato per tutto l'anno")
        aliquota = r.pop("aliquota", None)
        r.pop("aliquota_acconto", None)
        if aliquota is not None and anno == vecchio + 1:
            r["aliquota_acconto"] = aliquota  # l'acconto usa l'aliquota dell'anno prima (c. 762)
        if r.get("aliquota_comune"):
            note.append(f"immobile {k}, aliquota particolare «{r['aliquota_comune']}»: verificare che valga ancora")
        if r.get("esente"):
            note.append(f"immobile {k}, esente: verificare che il motivo valga ancora")
        if r.pop("condizioni", None):
            note.append(f"immobile {k}, riduzione: confermare di nuovo le condizioni per il {anno}. Finché non ci sono tutte "
                        "si paga l'imposta intera")
        elif r.get("riduzione") or r.get("uso") in ("comodato", "concordato", "pensionato_estero"):
            note.append(f"immobile {k}, riduzione: verificare che le condizioni valgano ancora")
        if str(r.get("categoria", "")).strip().lower() == "area":
            note.append(f"immobile {k}, area fabbricabile: aggiornare il valore venale al 1° gennaio {anno}")
        immobili.append(r)
    if not immobili:
        raise ErroreCaso(f"Alla fine del {vecchio} non risultava più nessun immobile.")
    return {"schema": SCHEMA, "anno": anno, "contribuente": dict(dati.get("contribuente", {})), "immobili": immobili}, note


# --- Scrittura ---------------------------------------------------------------------------------

def in_valore(x) -> str:
    """Un valore scritto come lo vuole il formato TOML."""
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, (int, Decimal)):
        return format(x, "f") if isinstance(x, Decimal) else str(x)
    if isinstance(x, date):
        return x.isoformat()
    if isinstance(x, (list, tuple)):
        return "[" + ", ".join(in_valore(v) for v in x) + "]"
    if isinstance(x, dict):
        return "{ " + ", ".join(f"{json.dumps(k, ensure_ascii=False)} = {in_valore(v)}" for k, v in x.items()) + " }"
    # Le stringhe JSON sono valide anche in TOML, tranne il carattere DEL.
    return json.dumps(str(x), ensure_ascii=False).replace("\x7f", "")


def in_toml(dati: dict, note: list[str]) -> str:
    righe = ["# Caso di mariaIMUF24. Contiene dati personali: tenerlo fuori dalla cartella del programma."]
    righe += ["# DA CONTROLLARE: " + " ".join(n.split()) for n in note]
    righe += ["", f"schema = {SCHEMA}", f"anno = {dati['anno']}", "", "[contribuente]"]
    righe += [f"{k} = {in_valore(v)}" for k, v in dati["contribuente"].items() if v]
    for i in dati["immobili"]:
        righe += ["", "[[immobili]]"] + [f"{k} = {in_valore(v)}" for k, v in i.items() if v not in (None, "", [], ())]
    for v in dati.get("versamenti", []):
        righe += ["", "[[versamenti]]"] + [f"{k} = {in_valore(x)}" for k, x in v.items()]
    return "\n".join(righe) + "\n"


def scrivi_nuovo(percorso, contenuto: str | bytes) -> None:
    """Crea un file senza mai sovrascrivere. Su Linux lo legge solo il proprietario."""
    if isinstance(contenuto, str):
        contenuto = contenuto.encode("utf-8")
    with open(percorso, "xb", opener=lambda nome, flags: os.open(nome, flags, 0o600)) as f:
        f.write(contenuto)
