"""Compila un F24 ordinario, semplificato o ELIDE: controlla i dati, fa i totali e scrive sul modello ufficiale.

I dati arrivano da un file TOML, dalla finestra o da un'IA, sempre nella stessa forma (vedi `modello_vuoto`).
I modelli ordinario ed ELIDE hanno tre pagine, due per la banca e una per chi paga; il semplificato ha due copie in una.
Firma, banca e IBAN restano da scrivere a mano. Fonti di modelli e codici in docs/PIANO.md e dati/f24.toml.
"""
from __future__ import annotations

import io
import re
import tomllib
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import cache

from .campi import numero
from .caso import in_valore, scrivi_nuovo
from .errori import ErroreCaso
from .moduli import DETRAZIONE, MODELLI, PASSO, SCADENZA, Campo, Modello, Sezione
from .norme import CARTELLA
from .resoconto import euro

SCHEMA = 1
FONT = "Helvetica-Bold"
LARGHEZZA = 595.276
FACOLTATIVI = {"rateazione", "a", "elementi", "posizione", "immobili", "debito", "credito", "detrazione"}

# Che cosa può stare in ogni casella. Prima si cerca «sezione.campo», poi il solo campo.
FORMATI = {
    "tributo": (r"[A-Z0-9]{4}", "quattro caratteri, es. 3918"), "codice": (r"[A-Z0-9]{4}", "quattro caratteri, es. 1501"),
    "anno": (r"(19|20)\d\d", "un anno, es. 2026"),
    "rateazione": (r"\d{4}", "quattro cifre fra virgolette: \"0101\" se si paga tutto insieme, \"0206\" per la seconda di sei rate, "
                             "\"0011\" per il mese di novembre"),
    "erario.rateazione": (r"\d{4}|\d\d|[A-Z]{2}", "quattro cifre fra virgolette: \"0101\" se si paga tutto insieme, \"0011\" per il mese di "
                                                  "novembre. Per alcuni tributi, il codice della regione o la sigla della provincia"),
    "immobili": (r"[1-9]\d{0,2}", "un numero da 1 a 999"),
    "sezione": (r"ER|RG|EL", "ER erario, RG regione, EL ente locale"),
    "righe.ente": (r"[A-Z]\d{3}|\d\d", "il codice catastale del comune, es. F604, o il codice della regione"),
    "locali.ente": (r"[A-Z]\d{3}", "il codice catastale del comune, es. F604"),
    "altri_enti.ente": (r"\d{4}", "le quattro cifre dell'ente, fra virgolette"),
    "regione": (r"\d\d", "le due cifre della regione, fra virgolette"),
    "inps.sede": (r"\d{4}", "le quattro cifre della sede, fra virgolette"),
    "inps.causale": (r"[A-Z0-9]{1,4}", "al massimo 4 caratteri"), "matricola": (r"[A-Z0-9/.-]{1,22}", "al massimo 22 caratteri"),
    "inail.sede": (r"[A-Z0-9]{1,6}", "al massimo 6 caratteri"), "ditta": (r"\d{1,10}", "solo cifre, al massimo 10"),
    "controllo": (r"\d{1,2}", "una o due cifre"), "riferimento": (r"[A-Z0-9]{1,7}", "al massimo 7 caratteri"),
    "inail.causale": (r"[A-Z0-9]{1,2}", "uno o due caratteri"),
    "altri_enti.sede": (r"[A-Z0-9]{1,6}", "al massimo 6 caratteri"), "altri_enti.causale": (r"[A-Z0-9]{1,5}", "al massimo 5 caratteri"),
    "posizione": (r"[A-Z0-9/.-]{1,13}", "al massimo 13 caratteri"),
    "elementi": (r"[A-Z0-9]{1,17}", "al massimo 17 lettere e cifre, senza spazi"),
    "ufficio": (r"[A-Z0-9]{3}", "i tre caratteri scritti sull'atto"), "atto": (r"\d{11}", "le undici cifre scritte sull'atto"),
    "identificativo_operazione": (r"[A-Z0-9]{1,18}", "al massimo 18 caratteri, come comunicato dal Comune"),
}


@cache
def codici() -> dict:
    with open(CARTELLA / "f24.toml", "rb") as f:
        return tomllib.load(f)


# --- Contribuente ---------------------------------------------------------------------------------

_DISPARI = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                    (1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 1, 0, 5, 7, 9, 13, 15, 17, 19, 21,
                     2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23)))


def carattere_di_controllo(primi15: str) -> str:
    """Sedicesimo carattere del codice fiscale (D.M. 23/12/1976)."""
    somma = sum(_DISPARI[c] if n % 2 == 0 else int(c, 36) - (10 if c.isalpha() else 0) for n, c in enumerate(primi15))
    return chr(65 + somma % 26)


def _codice_fiscale(testo, chi: str = "contribuente") -> str:
    cf = re.sub(r"\s", "", str(testo or "")).upper()
    if not cf:
        raise ErroreCaso("Per stampare l'F24 serve `codice_fiscale` in [contribuente].")
    if re.fullmatch(r"[0-9]{11}", cf):  # enti e società: l'ultima cifra è di controllo
        if (sum(map(int, cf[::2])) + sum(sum(divmod(2 * int(c), 10)) for c in cf[1::2])) % 10:
            raise ErroreCaso("Il codice fiscale numerico non è valido: controllarlo.")
        return cf
    if not re.fullmatch(r"[A-Z0-9]{16}", cf) or carattere_di_controllo(cf[:15]) != cf[15]:
        raise ErroreCaso(f"Il codice fiscale del {chi} non è valido: controllarlo sulla tessera sanitaria.")
    return cf


def _data(x, campo: str = "data_nascita") -> str:
    """ggmmaaaa, oppure vuoto."""
    if not x:
        return ""
    if isinstance(x, date):
        return f"{x:%d%m%Y}"
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return f"{datetime.strptime(str(x).strip(), formato):%d%m%Y}"
        except ValueError:
            pass
    raise ErroreCaso(f"`{campo}` non è valida. Scriverla come 25/03/2026.")


def _testo(x) -> str:
    """Maiuscolo, con i soli caratteri che il modello può mostrare."""
    t = " ".join(str(x or "").split()).upper()
    try:
        t.encode("cp1252")
    except UnicodeEncodeError:
        t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))
        try:
            t.encode("cp1252")
        except UnicodeEncodeError:
            raise ErroreCaso("Nome, luogo o indirizzo con caratteri non stampabili: scriverli in lettere latine.") from None
    return t


def _persona(c: dict, m: Modello) -> dict[str, str | bool]:
    if not isinstance(c, dict):
        raise ErroreCaso("La sezione [contribuente] non è valida.")
    ammessi = {r.campo.nome.partition(".")[2] for r in m.testata if r.campo.nome.startswith("contribuente.")}
    # I campi degli altri modelli si accettano e si ignorano: così gli stessi dati vanno bene per tutti e tre.
    _solo(c, ammessi | {r.campo.nome.partition(".")[2] for r in MODELLI["ordinario"].testata}, "in [contribuente]")
    p = {k: _testo(c.get(k)) for k in ("cognome", "nome", "sesso", "comune_nascita", "provincia_nascita",
                                       "comune_domicilio", "provincia_domicilio", "indirizzo_domicilio")}
    p["codice_fiscale"] = _codice_fiscale(c.get("codice_fiscale"))
    p["data_nascita"] = _data(c.get("data_nascita"))
    p["coobbligato"] = _codice_fiscale(c["coobbligato"], "coobbligato o erede") if c.get("coobbligato") else ""
    p["codice_coobbligato"] = str(c.get("codice_coobbligato") or "").strip()
    p["anno_a_cavallo"] = _spunta(c.get("anno_a_cavallo"), "`anno_a_cavallo`")
    if bool(p["coobbligato"]) != bool(p["codice_coobbligato"]):
        raise ErroreCaso("Per l'erede, il tutore o un altro coobbligato servono sia il codice fiscale sia il codice, es. 07 erede.")
    ruoli = codici()["secondo_codice_fiscale"]["codici"]
    if p["codice_coobbligato"] and p["codice_coobbligato"] not in ruoli:
        raise ErroreCaso("`codice_coobbligato` deve essere fra virgolette, uno di questi: "
                         + ", ".join(f"{k} {v}" for k, v in ruoli.items()) + ".")
    if not p["cognome"]:
        raise ErroreCaso("Per stampare l'F24 serve `cognome` (o la denominazione) in [contribuente].")
    if p["sesso"] not in ("", "M", "F"):
        raise ErroreCaso("`sesso` deve essere M o F.")
    for k in ("provincia_nascita", "provincia_domicilio"):
        if len(p[k]) > 2:
            raise ErroreCaso(f"`{k}` deve essere la sigla di due lettere, EE per l'estero.")
    return {"contribuente." + k: v for k, v in p.items() if k in ammessi}


# --- Righe ----------------------------------------------------------------------------------------

def _solo(dati: dict, ammessi: set, dove: str) -> None:
    ignoti = sorted(str(k) for k in set(dati) - ammessi)
    if ignoti:
        raise ErroreCaso(f"Campi sconosciuti {dove}: {', '.join(ignoti)}. Ammessi: {', '.join(sorted(ammessi))}.",
                         f"Campi sconosciuti {dove}. Ammessi: {', '.join(sorted(ammessi))}.")


def _spunta(x, dove: str) -> bool:
    if x in (None, "", False, 0):
        return False
    if x is True or x == 1 or str(x).strip().lower() in ("x", "s", "si", "sì", "true"):
        return True
    raise ErroreCaso(f"{dove} deve essere true o false.")


def importo(x, dove: str = "L'importo") -> Decimal:
    """Euro e centesimi, da un numero o da un testo all'italiana. Vuoto vale zero."""
    if x in (None, ""):
        return Decimal(0)
    try:
        n = numero(x) if isinstance(x, str) else Decimal(str(x))
    except (ValueError, InvalidOperation):
        n = None
    if n is None or isinstance(x, bool) or not n.is_finite() or n < 0 or n != n.quantize(Decimal("0.01")) or n >= 10**9:
        raise ErroreCaso(f"{dove} non si capisce: scrivere euro e centesimi, es. 1234,56, senza segno e senza il punto delle migliaia.")
    return n.quantize(Decimal("0.01"))


def _codice(x, sezione: str, campo: str, dove: str) -> str:
    t = re.sub(r"\s", "", str("" if x is None else x)).upper()
    formato, spiegazione = FORMATI.get(f"{sezione}.{campo}") or FORMATI[campo]
    if t and not (t.isascii() and re.fullmatch(formato, t)):
        raise ErroreCaso(f"{dove}`{campo}` non è valido. Serve {spiegazione}.")
    if len(t) == 4 and campo == "rateazione":
        prima, seconda = int(t[:2]), int(t[2:])
        if not (1 <= seconda <= 12 if prima == 0 else prima <= seconda):
            raise ErroreCaso(f"{dove}`rateazione` non è valida. Serve {spiegazione}.")
    return t


def _periodo(x, dove: str) -> str:
    if x in (None, ""):
        return ""
    t = f"{x:%m%Y}" if isinstance(x, date) else re.sub(r"[\s/.-]", "", str(x))
    if not re.fullmatch(r"(0[1-9]|1[0-2])(19|20)\d\d", t, re.ASCII):
        raise ErroreCaso(f"{dove} deve essere un mese con l'anno, es. \"01/2026\".")
    return t


def codice_contratto(ufficio: str, anno, serie, numero_, sottonumero=0) -> str:
    """Gli estremi di un contratto registrato, quando manca il codice di 17 caratteri (Ris. 14/E del 2014)."""
    t = f"{str(ufficio).strip().upper()}{int(anno) % 100:02}{str(serie).strip().upper():0>2}{int(numero_):06}{int(sottonumero or 0):03}"
    if not re.fullmatch(r"[A-Z0-9]{3}\d\d[A-Z0-9]{2}\d{6}\d{3}", t, re.ASCII):
        raise ErroreCaso("Estremi del contratto non validi. Servono ufficio di tre caratteri, anno, serie, numero, sottonumero.")
    return t


def _riga(r: dict, s: Sezione, dove: str) -> dict:
    _solo(r, {c.nome for c in s.campi} | ({"detrazione"} if s.nome == "locali" else set()), f"in {s.titolo}")
    esito = {}
    for c in s.campi:
        x = r.get(c.nome)
        if c.modo == "importo":
            esito[c.nome] = importo(x, f"{dove}`{c.nome}`")
        elif c.modo == "spunta":
            esito[c.nome] = _spunta(x, f"{dove}`{c.nome}`")
        elif c.modo == "periodo":
            esito[c.nome] = _periodo(x, f"{dove}`{c.nome}`")
        elif c.nome == "elementi" and "/" in str(x or ""):
            try:
                esito[c.nome] = codice_contratto(*str(x).split("/"))
            except (TypeError, ValueError):
                raise ErroreCaso(f"{dove}estremi del contratto non validi. Scrivere ufficio/anno/serie/numero, es. TMD/2013/3/10725, e in fondo "
                                 "il sottonumero se c'è.") from None
        elif c.nome == "tipo":
            esito[c.nome] = str(x or "").strip().upper()
        else:
            esito[c.nome] = _codice(x, s.nome, c.nome, dove)
    esito.setdefault("credito", Decimal(0))
    esito["detrazione"] = importo(r.get("detrazione"), f"{dove}`detrazione`")
    for nome in s.obbligatori:
        if not esito[nome]:
            raise ErroreCaso(f"{dove}manca `{nome}`.")
    if not esito["debito"] and not esito["credito"]:
        raise ErroreCaso(f"{dove}manca l'importo.")
    if esito["debito"] and esito["credito"]:
        raise ErroreCaso(f"{dove}debito e credito vanno in righe diverse.")
    if "da" in esito and esito["a"] and esito["da"][2:] + esito["da"][:2] > esito["a"][2:] + esito["a"][:2]:
        raise ErroreCaso(f"{dove}il periodo finisce prima di cominciare.")
    return esito


# --- Il modello compilato -------------------------------------------------------------------------

@dataclass(frozen=True)
class Compilato:
    modello: Modello
    testata: dict
    righe: dict[str, list[dict]]
    note: list[str]

    @property
    def saldo(self) -> Decimal:
        return sum((x["debito"] - x["credito"] for r in self.righe.values() for x in r), Decimal(0))

    def fogli(self) -> list[dict[str, list[dict]]]:
        """Le righe divise in fogli: ognuno è un F24 completo, con il suo saldo."""
        quanti = max(-(-len(self.righe[s.nome]) // s.righe) for s in self.modello.sezioni)
        return [{s.nome: self.righe[s.nome][n * s.righe:(n + 1) * s.righe] for s in self.modello.sezioni} for n in range(quanti)]


def modello_di(dati: dict) -> Modello:
    m = MODELLI.get(str(dati.get("modello", "")).strip().lower())
    if m is None:
        raise ErroreCaso("`modello` deve essere \"ordinario\", \"semplificato\" o \"elide\".")
    return m


def compila(dati: dict) -> Compilato:
    """Controlla i dati e prepara il modello. Si ferma al primo dato mancante o sbagliato, senza indovinare."""
    if not isinstance(dati, dict):
        raise ErroreCaso("I dati dell'F24 non sono validi.")
    m = modello_di(dati)
    if dati.get("schema", SCHEMA) != SCHEMA:
        raise ErroreCaso(f"`schema` deve essere {SCHEMA}.")
    testate = {r.campo.nome for r in m.testata if "." not in r.campo.nome}
    _solo(dati, {"schema", "modello", "scadenza", "contribuente", *testate, *(s.nome for s in m.sezioni)}
          | ({"detrazione"} if m.nome == "ordinario" else set()), f"nel modello {m.nome}")
    testata = {k: _codice(dati.get(k), "", k, "") for k in testate}
    scadenza = _data(dati.get("scadenza"), "scadenza")
    testata["scadenza"] = f"{scadenza[:2]}/{scadenza[2:4]}/{scadenza[4:]}" if scadenza else ""
    if testata["atto"] and not testata["ufficio"]:
        raise ErroreCaso("Con `atto` serve anche `ufficio`, come sono scritti sull'atto da pagare.")
    righe = {}
    for s in m.sezioni:
        elenco = dati.get(s.nome) or []
        if not isinstance(elenco, (list, tuple)) or not all(isinstance(r, dict) for r in elenco):
            raise ErroreCaso(f"Le righe di {s.titolo} si scrivono con [[{s.nome}]].")
        righe[s.nome] = [_riga(r, s, f"{s.titolo}, riga {n}: ") for n, r in enumerate(elenco, 1)
                         if any(x not in (None, "", False) for x in r.values())]
    if not any(righe.values()):
        raise ErroreCaso("Non c'è nessuna riga da versare: F24 non creato.")
    if len({r["ente"] for r in righe.get("altri_enti", [])}) > 1:
        raise ErroreCaso("Altri enti previdenziali: in un F24 può esserci un solo codice ente.")
    if detrazione := importo(dati.get("detrazione"), "`detrazione`"):
        if not righe["locali"]:
            raise ErroreCaso("La detrazione va insieme a una riga di IMU e altri tributi locali.")
        principale = next((r for r in righe["locali"] if r["tributo"] == "3912"), righe["locali"][0])
        principale["detrazione"] += detrazione
    testata |= _persona(dati.get("contribuente", {}), m)
    c = Compilato(m, testata, righe, [])
    if c.saldo < 0:
        raise ErroreCaso("I crediti superano i debiti: si possono usare solo fino ad azzerare il saldo.")
    if any(x["credito"] for r in righe.values() for x in r) and len(c.fogli()) > 1:
        raise ErroreCaso("Le righe non stanno in un foglio solo. Con i crediti va deciso come dividerle: preparare più F24.")
    if m.nome == "elide":
        _controlla_elide(c)
    else:
        for s, r in ((s, r) for s in m.sezioni for r in righe[s.nome] if "tributo" in r):
            if r["tributo"] in codici()["elide_affitti"]["codici"]:
                raise ErroreCaso(f"Il codice {r['tributo']} riguarda gli affitti: si paga solo con il modello ELIDE.")
            if r["tributo"] in codici()["erario_atti_privati"]["codici"] and (s.nome not in ("erario", "righe") or r.get("sezione", "ER") != "ER"):
                raise ErroreCaso(f"Il codice {r['tributo']} riguarda gli atti privati: va nella sezione Erario.")
    c.note.extend(_note(c))
    return c


def _controlla_elide(c: Compilato) -> None:
    tipi, affitti = codici()["elide_tipi"]["codici"], codici()["elide_affitti"]
    for n, r in enumerate(c.righe["versamenti"], 1):
        dove, codice, elementi = f"Riga {n}: ", r["codice"], r["elementi"]
        if r["tipo"] not in tipi:
            raise ErroreCaso(f"{dove}`tipo` deve essere uno di questi: " + ", ".join(f"{k} {v}" for k, v in tipi.items()) + ".")
        if codice in codici()["erario_atti_privati"]["codici"]:
            raise ErroreCaso(f"{dove}il codice {codice} riguarda gli atti privati: va nell'F24 ordinario o semplificato, sezione Erario.")
        if codice not in affitti["codici"]:
            continue
        if r["tipo"] != "F":
            raise ErroreCaso(f"{dove}per il codice {codice} il tipo è F.")
        if codice in affitti["da_avviso"]:
            if not c.testata["atto"]:
                raise ErroreCaso(f"{dove}per il codice {codice} servono `ufficio` e `atto`, scritti sull'avviso.")
        elif c.testata["ufficio"]:
            raise ErroreCaso(f"{dove}per il codice {codice} `ufficio` e `atto` vanno lasciati vuoti.")
        if codice in affitti["prima_registrazione"] and elementi:
            raise ErroreCaso(f"{dove}per la prima registrazione gli elementi identificativi vanno lasciati vuoti.")
        if (codice in affitti["adempimenti_successivi"] or elementi) and len(elementi) not in (16, 17):
            raise ErroreCaso(f"{dove}per il codice {codice} serve negli elementi identificativi il codice del contratto, 17 caratteri scritti "
                             "sulla ricevuta di registrazione. Se manca, scrivere ufficio/anno/serie/numero, es. TMD/2013/3/10725.")


def _note(c: Compilato) -> list[str]:
    """Che cosa controllare prima di pagare."""
    note, t, m = [], c.testata, c.modello
    cf = t["contribuente.codice_fiscale"]
    if len(cf) == 16:
        mancanti = [k for k in ("nome", "sesso", "data_nascita", "comune_nascita", "provincia_nascita") if not t["contribuente." + k]]
        if mancanti:
            note.append("mancano dati del contribuente: " + ", ".join(k.replace("_", " di ") for k in mancanti) + ".")
        note += _confronta_nascita(cf, t["contribuente.data_nascita"], t["contribuente.sesso"])
    if t["ufficio"] and not t["atto"]:
        note.append("c'è il codice ufficio ma non il codice atto: controllare sull'atto da pagare.")
    if t["scadenza"] and datetime.strptime(t["scadenza"], "%d/%m/%Y").date() < date.today():
        note.append("la scadenza scritta in alto è già passata.")
    if t["contribuente.coobbligato"] == cf:
        note.append("il codice fiscale del coobbligato è uguale a quello del contribuente.")
    if any(k.endswith("_domicilio") and not v for k, v in t.items()):
        note.append("il domicilio fiscale non è completo: su questo modello va scritto, comune, provincia e indirizzo.")
    for s in m.sezioni:
        for n, r in enumerate(c.righe[s.nome], 1):
            vuoti = [x.nome for x in s.campi if x.modo != "spunta" and x.nome not in FACOLTATIVI | {"ente"} and not r[x.nome]]
            if vuoti:
                note.append(f"{s.titolo}, riga {n}: vuoto {', '.join(vuoti)}.")
    locali = c.righe.get("locali", []) + [r for r in c.righe.get("righe", []) if r["sezione"] == "EL"]
    if any(r["sezione"] != "ER" and not r["ente"] for r in c.righe.get("righe", [])):
        note.append("nelle righe RG ed EL manca il codice dell'ente.")
    imu = [r for r in locali if r["tributo"].startswith("39")]
    if any(r["debito"] % 1 for r in imu):
        note.append("un importo dell'IMU ha i centesimi: si versa arrotondato all'euro, riga per riga.")
    if any(not (r["acconto"] or r["saldo"]) or not r["immobili"] for r in imu):
        note.append("in una riga dell'IMU manca il numero degli immobili, oppure acconto o saldo.")
    if any(r["credito"] for righe in c.righe.values() for r in righe):
        note.append("con crediti in compensazione il modello di carta non si può pagare in banca o in posta: va inviato con i servizi "
                    "telematici dell'Agenzia delle Entrate, anche se il saldo è zero.")
    note.append("chi ha partita IVA non può pagare con il modello di carta: deve versare per via telematica.")
    affitti = codici()["elide_affitti"]["codici"]
    if m.nome == "elide" and any(r["codice"] in affitti and not r["codice"].startswith("A") for r in c.righe["versamenti"]) \
            and t["contribuente.codice_coobbligato"] != "63":
        note.append("per un affitto va indicata anche l'altra parte del contratto: codice fiscale e codice 63.")
    if len(c.fogli()) > 1:
        note.append(f"gli F24 sono {len(c.fogli())}, ognuno con il suo saldo: vanno pagati tutti.")
    note.append("firmare le copie per la banca.")
    return [n[0].upper() + n[1:] for n in note]


def _confronta_nascita(cf: str, nascita: str, sesso: str) -> list[str]:
    cifre = str.maketrans("LMNPQRSTUV", "0123456789")   # omocodia
    giorno = cf[9:11].translate(cifre)
    if not (giorno + cf[6:8].translate(cifre)).isdigit():
        return []
    donna = int(giorno) > 40
    esito = []
    if sesso and sesso != ("F" if donna else "M"):
        esito.append("il sesso non corrisponde al codice fiscale.")
    atteso = (int(giorno) - 40 * donna, "ABCDEHLMPRST".find(cf[8]) + 1, int(cf[6:8].translate(cifre)))
    if nascita and atteso != (int(nascita[:2]), int(nascita[2:4]), int(nascita[6:])):
        esito.append("la data di nascita non corrisponde al codice fiscale.")
    return esito


# --- Stampa ---------------------------------------------------------------------------------------

def scrivi_modello(c: Compilato, uscita) -> int:
    """Crea il PDF, senza mai sovrascrivere. Restituisce il numero di F24, ognuno completo."""
    try:
        from pypdf import PdfReader, PdfWriter
        from reportlab.pdfgen.canvas import Canvas
    except ImportError:
        raise ErroreCaso('Per stampare l\'F24 mancano le librerie PDF: installare con pip install -e ".[pdf]".') from None
    m, fogli, memoria = c.modello, c.fogli(), io.BytesIO()
    tela = Canvas(memoria, pagesize=(LARGHEZZA, m.altezza))
    for foglio in fogli:
        for spostamento in m.copie:
            _foglio(tela, m, spostamento, c.testata, foglio)
        tela.showPage()
    tela.save()
    pdf = PdfWriter()
    for scritte in PdfReader(memoria).pages:
        for bianca in PdfReader(m.percorso).pages:
            pdf.add_page(bianca).merge_page(scritte)
    pdf.add_metadata({"/Title": f"Modello {m.titolo}", "/Producer": "mariaIMUF24"})
    finito = io.BytesIO()
    pdf.write(finito)
    scrivi_nuovo(uscita, finito.getvalue())
    return len(fogli)


def _foglio(tela, m: Modello, giu: float, testata: dict, righe: dict[str, list[dict]]) -> None:
    def scrivi(x, y, testo, corpo=9.0, dove="centro"):
        tela.setFont(FONT, corpo)
        {"centro": tela.drawCentredString, "sinistra": tela.drawString, "destra": tela.drawRightString}[dove](
            x, m.altezza - y - giu, testo)

    def adatta(testo, spazio, corpo):
        while corpo > 5 and tela.stringWidth(testo, FONT, corpo) > spazio:
            corpo -= 0.25
        if tela.stringWidth(testo, FONT, corpo) > spazio:
            raise ErroreCaso("Un nome, un luogo o un codice è troppo lungo per la casella del modello: abbreviarlo.")
        return corpo

    def cifre(c: Campo, y, valore):
        """Euro a destra della colonna, centesimi nelle due caselle. La virgola è già stampata."""
        interi, centesimi = f"{valore:.2f}".split(".")
        scrivi(c.destra - 17.5, y, interi, adatta(interi, c.destra - c.x - 19, 9), "destra")
        scrivi(c.destra - 10.7, y, centesimi[0], 8.5)
        scrivi(c.destra - 3.8, y, centesimi[1], 8.5)

    def campo(c: Campo, y, valore, corpo=9.0):
        if not valore:
            return
        if c.modo == "importo":
            cifre(c, y, valore)
        elif c.modo == "spunta":
            scrivi((c.x + c.destra) / 2, y, "X", corpo)
        elif c.modo == "celle":
            passo = (c.destra - c.x) / c.celle
            for n, lettera in enumerate(valore):
                scrivi(c.x + passo * (n + 0.5), y, lettera, corpo)
        elif c.modo == "periodo":
            scrivi(c.x + 7.2, y, valore[:2], corpo - 0.5)
            scrivi((c.x + 14.4 + c.destra) / 2, y, valore[2:], corpo - 0.5)
        elif c.modo == "testo":
            scrivi(c.x + 3.6, y, valore, adatta(valore, c.destra - c.x - 7, 9.5), "sinistra")
        else:
            scrivi((c.x + c.destra) / 2, y, valore, adatta(valore, c.destra - c.x - 1, corpo))

    for r in m.testata:
        nascita = r.campo.nome.endswith("data_nascita")   # la casella ha già scritto dentro giorno, mese e anno
        base = r.y + (13 if nascita else 9.6 if r.alto < 14 else 10.8 if r.campo.modo in ("testo", "centro") else 12)
        campo(r.campo, base, testata.get(r.campo.nome), 8.5 if nascita else 9 if r.alto < 14 else 10.5 if r.campo.celle == 16 else 9.5)
    if testata["scadenza"]:   # promemoria per chi paga: non è una casella del modello
        scrivi(*SCADENZA, f"Da pagare entro il {testata['scadenza']}", 7.5, "destra")
    saldo = Decimal(0)
    for s in m.sezioni:
        for n, r in enumerate(righe[s.nome]):
            for c in s.campi:
                if not (s.nome == "altri_enti" and c.nome == "ente" and n):   # la casella è una sola
                    campo(c, s.y + PASSO * (n + 1) - 2.2, r[c.nome])
        debiti, crediti = (sum((r[k] for r in righe[s.nome]), Decimal(0)) for k in ("debito", "credito"))
        saldo += debiti - crediti
        if s.totali and righe[s.nome]:
            y = s.totali + PASSO - 2.2
            for c in s.campi:
                if c.modo == "importo":
                    cifre(c, y, {"debito": debiti, "credito": crediti}[c.nome])
            scrivi(491.3, y, "-" if debiti < crediti else "+", 9)
            cifre(Campo("saldo", 494.9, 574.3), y, abs(debiti - crediti))
        if s.nome == "locali" and (detrazione := sum(r["detrazione"] for r in righe[s.nome])):
            campo(DETRAZIONE.campo, DETRAZIONE.y + PASSO - 2.2, detrazione)
    x, destra, y = m.totale
    cifre(Campo("saldo", x, destra), y + PASSO - 2.2, saldo)


# --- File -----------------------------------------------------------------------------------------

def leggi_modulo(percorso) -> dict:
    with open(percorso, "rb") as f:
        dati = tomllib.load(f, parse_float=Decimal)
    modello_di(dati)
    return dati


def riassunto(c: Compilato) -> str:
    """Sezioni, righe e saldo, senza dati del contribuente."""
    righe = [f"Modello {c.modello.titolo}, da pagare: {euro(c.saldo)} euro"]
    for s in c.modello.sezioni:
        if elenco := c.righe[s.nome]:
            crediti = sum(r["credito"] for r in elenco)
            righe.append(f"{s.titolo}: righe {len(elenco)}, debiti {euro(sum(r['debito'] for r in elenco))}"
                         + (f", crediti {euro(crediti)}" if crediti else ""))
    return "\n".join(righe)


def _pieno(x) -> bool:
    return x not in (None, "", False)


def modulo_in_toml(dati: dict) -> str:
    """I dati di un F24 in un file da riaprire, modificare e ristampare."""
    m = modello_di(dati)
    righe = [f"# {m.titolo} di mariaIMUF24. Contiene dati personali: tenerlo fuori dalla cartella del programma.",
             "", f"schema = {SCHEMA}", f"modello = \"{m.nome}\""]
    nomi = {"contribuente", "schema", "modello", *(s.nome for s in m.sezioni)}
    righe += [f"{k} = {in_valore(v)}" for k, v in dati.items() if k not in nomi and _pieno(v)]
    righe += ["", "[contribuente]"] + [f"{k} = {in_valore(v)}" for k, v in dati.get("contribuente", {}).items() if _pieno(v)]
    for s in m.sezioni:
        for r in dati.get(s.nome) or []:
            if any(_pieno(v) for v in r.values()):
                righe += ["", f"[[{s.nome}]]"] + [f"{k} = {in_valore(v)}" for k, v in r.items() if _pieno(v)]
    return "\n".join(righe) + "\n"


_ESEMPI = {"codice": "1501", "tipo": "F", "rateazione": "0101", "anno": "2026", "da": "01/2026", "a": "12/2026", "sezione": "EL",
           "immobili": 1, "locali.tributo": "3918", "righe.tributo": "3918"}
_SPIEGA = {"data_nascita": "es. 25/03/1950", "sesso": "M o F", "provincia_nascita": "sigla, EE per l'estero",
           "provincia_domicilio": "sigla", "cognome": "o la denominazione", "da": "Mese e anno"}


def modello_vuoto(nome: str) -> str:
    """Un file da riempire, con la spiegazione di ogni campo. Le righe che cominciano con # si attivano togliendo il #."""
    m = modello_di({"modello": nome})

    def voce(chiave: str, c: Campo, attiva: bool) -> str:
        breve = c.nome.rpartition(".")[2]
        esempio = _ESEMPI.get(chiave, _ESEMPI.get(c.nome, ""))
        valore = "0.00" if c.modo == "importo" else "true" if c.modo == "spunta" else in_valore(esempio)
        spiega = _SPIEGA.get(breve) or c.aiuto
        if not spiega and (formato := FORMATI.get(chiave) or FORMATI.get(breve)):
            spiega = formato[1]
        return f"{'' if attiva else '# '}{breve} = {valore}" + (f"   # {spiega}" if spiega else "")

    righe = [f"# {m.titolo}: riempire i campi, poi  mariaimuf24 compila-f24 QUESTO_FILE", "", f"schema = {SCHEMA}", f"modello = \"{m.nome}\"",
             "# scadenza = \"\"   # facoltativa, es. 16/12/2026: si scrive in piccolo in alto, come promemoria"]
    righe += [voce(r.campo.nome, r.campo, False) for r in m.testata if "." not in r.campo.nome]
    if m.nome == "ordinario":
        righe.append("# detrazione = 0.00   # IMU, solo per abitazione principale di lusso")
    righe += ["", "[contribuente]"]
    righe += [voce(r.campo.nome, r.campo, not r.campo.nome.endswith(("coobbligato", "a_cavallo"))) for r in m.testata if "." in r.campo.nome]
    for s in m.sezioni:
        attiva = len(m.sezioni) == 1
        righe += ["", f"# --- {s.titolo}: una sezione [[{s.nome}]] per ogni riga, al massimo {s.righe} per foglio"
                  + ("" if attiva else ". Togliere il # dove serve")]
        righe += [("" if attiva else "# ") + f"[[{s.nome}]]"]
        righe += [voce(f"{s.nome}.{c.nome}", c, attiva and c.nome in (*s.obbligatori, "debito", "ente", "immobili")) for c in s.campi]
    return "\n".join(righe) + "\n"
