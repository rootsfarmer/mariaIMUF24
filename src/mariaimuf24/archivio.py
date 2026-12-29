"""Archivio dei clienti: una cartella per cliente, con dentro file che si aprono anche senza il programma.

    ARCHIVIO/COGNOME NOME CODICEFISCALE/2027.toml                          il caso dell'anno
                                        2027 calcolo 2027-05-30 101500.json  ogni calcolo conservato
                                        2027 F24 acconto 2027-05-30 101501.pdf
                                        2027 F24 acconto ravvedimento ….txt  sanzione e interessi spiegati
                                        2027 IMU 2027-05-30 101500.amn     lo stesso calcolo, da riaprire sul vecchio sito
                                        2027 F24 elide 2027-05-30 101502.toml  un F24 compilato a mano, da riaprire e ristampare
                                        2022 nome originale.amn            copia del vecchio file
                                        versioni/                          i casi prima di ogni modifica
    ARCHIVIO/_aliquote/F604.toml                                           aliquote aggiunte dallo studio
    ARCHIVIO/_riepiloghi/2027 tutti i clienti ….csv                        elenco dell'anno nuovo fatto per tutti

Niente si sovrascrive e niente si cancella. L'archivio sta fuori dalla cartella del programma.
"""
from __future__ import annotations

import os
import re
import tomllib
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from .amn import FileAmn, caso_da_amn, leggi_amn
from .amn_scrivi import in_amn
from .calcolo import Risultato
from .caso import caso_da_dati, in_toml, in_valore, porta_ad_anno, scrivi_nuovo
from .compila import compila, leggi_modulo, modulo_in_toml, scrivi_modello
from .errori import ErroreCaso
from .f24 import scrivi_f24
from .norme import CODICE_COMUNE, norme, tabella_comune
from .prospetto import scrivi_prospetto
from .ravvedimento import Pagamento, voci
from .resoconto import in_json, prospetto

IMPOSTAZIONI = Path.home() / ".mariaimuf24.toml"
CODICE_FISCALE = re.compile(r"[A-Z]{6}[A-Z0-9]{9}[A-Z]|\d{11}")
TIPI = {".toml": "caso", ".json": "calcolo", ".pdf": "F24", ".amn": "vecchio sito"}
NOSTRO_AMN = re.compile(r"20\d\d IMU 20\d\d-\d\d-\d\d \d{6}( \(\d+\))?\.amn")   # quelli creati da conserva_amn
NOSTRO_MODULO = re.compile(r"20\d\d F24 (ordinario|semplificato|elide) .*\.toml")   # creati da conserva_modulo
NOSTRO_PROSPETTO = re.compile(r"20\d\d prospetto .*\.pdf")   # creati da conserva_prospetto
DA_CONTROLLARE = "# DA CONTROLLARE: "


# --- Cartella scelta ------------------------------------------------------------------------------

def _voce(voce: str) -> str | None:
    try:
        with open(IMPOSTAZIONI, "rb") as f:
            scelto = tomllib.load(f).get(voce)
    except FileNotFoundError:
        return None
    return scelto if isinstance(scelto, str) else None


def _ricordata(voce: str) -> Path | None:
    scelto = _voce(voce)
    return Path(scelto) if scelto else None


def _ricorda(voce: str, cartella: Path | str) -> None:
    try:
        with open(IMPOSTAZIONI, "rb") as f:
            dati = tomllib.load(f)
    except (FileNotFoundError, tomllib.TOMLDecodeError):
        dati = {}
    dati[voce] = str(cartella)
    IMPOSTAZIONI.write_text("".join(f"{k} = {in_valore(x)}\n" for k, x in dati.items()), encoding="utf-8")


def archivio_scelto() -> Path | None:
    """Cartella ricordata su questo computer, oppure None."""
    return _ricordata("archivio")


def vecchi_ricordati() -> Path | None:
    """Cartella dei vecchi file .amn usata l'ultima volta per l'anno nuovo di tutti, se c'è ancora."""
    cartella = _ricordata("vecchi")
    return cartella if cartella and cartella.is_dir() else None


def ricorda_vecchi(cartella) -> None:
    _ricorda("vecchi", Path(cartella).resolve())


def studio_ricordato() -> str | None:
    """L'intestazione dello studio per i prospetti, scritta solo su questo computer. None se non è mai stata chiesta."""
    return _voce("studio")


def ricorda_studio(testo: str) -> None:
    _ricorda("studio", "\n".join(x.strip() for x in testo.splitlines() if x.strip()))


def _non_adatta(cartella: Path) -> str | None:
    """Perché una cartella non può essere l'archivio: contiene già altro, o è fra i vecchi file."""
    if any(p.is_file() and not p.name.startswith((".", "_")) and p.name.lower() not in ("desktop.ini", "thumbs.db")
           for p in cartella.iterdir()):
        return "contiene già altri file"
    if any(next(p.glob("*.[aA][mM][nN]"), None) for p in cartella.parents):
        return "si trova fra i vecchi file .amn"
    return None


def _controlla_archivio(cartella: Path) -> None:
    if motivo := _non_adatta(cartella):
        raise ErroreCaso(f"Questa cartella {motivo}: {cartella}\nPer l'archivio nuovo serve una cartella vuota, separata dai "
                         "vecchi file.", f"La cartella dell'archivio {motivo}: serve una cartella vuota e separata.")


def scegli_archivio(cartella) -> Path:
    """Ricorda la cartella dell'archivio, creandola se manca."""
    cartella = Path(cartella).expanduser().resolve()
    programma = Path(__file__).resolve().parents[2]
    if (programma / "pyproject.toml").is_file() and cartella.is_relative_to(programma):
        raise ErroreCaso("L'archivio dei clienti deve stare fuori dalla cartella del programma.")
    if cartella.is_dir():
        _controlla_archivio(cartella)
    cartella.mkdir(parents=True, exist_ok=True)
    _ricorda("archivio", cartella)
    return cartella


def apri_archivio(cartella=None) -> Path:
    scelto = Path(cartella) if cartella else archivio_scelto()
    if scelto is None:
        raise ErroreCaso("Archivio dei clienti non ancora scelto: indicare la cartella con --archivio.")
    if not scelto.is_dir():
        raise ErroreCaso(f"La cartella dell'archivio non c'è: {scelto}", "La cartella dell'archivio non c'è.")
    _controlla_archivio(scelto)
    return scelto


def aliquote_dello_studio(archivio: Path | None = None) -> Path | None:
    archivio = archivio or archivio_scelto()
    return archivio / "_aliquote" if archivio and (archivio / "_aliquote").is_dir() else None


# --- Clienti --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Documento:
    percorso: Path
    anno: int      # 0 se non si conosce
    tipo: str


@dataclass(frozen=True)
class Cliente:
    cartella: Path

    @property
    def codice_fiscale(self) -> str:
        ultima = self.cartella.name.rpartition(" ")[2]
        return ultima if CODICE_FISCALE.fullmatch(ultima) else ""

    @property
    def nome(self) -> str:
        return self.cartella.name.removesuffix(self.codice_fiscale).strip() or self.cartella.name

    def documenti(self) -> list[Documento]:
        """Prima gli anni più recenti; nello stesso anno prima il caso, poi i file più nuovi."""
        trovati = []
        for p in self.cartella.iterdir():
            if p.suffix.lower() in TIPI and p.is_file():
                anno = re.match(r"(20\d\d)\b", p.name)
                tipo = "amn" if NOSTRO_AMN.fullmatch(p.name) else "modulo" if NOSTRO_MODULO.fullmatch(p.name) \
                    else "prospetto" if NOSTRO_PROSPETTO.fullmatch(p.name) else TIPI[p.suffix.lower()]
                trovati.append(Documento(p, int(anno[1]) if anno else 0, tipo))
        return sorted(trovati, key=_dal_piu_recente)


def _dal_piu_recente(d: Documento):
    return -d.anno, [*TIPI.values(), "amn", "modulo", "prospetto"].index(d.tipo), len(d.percorso.stem) if d.tipo == "caso" else 0, \
        -d.percorso.stat().st_mtime, d.percorso.name


def _semplice(testo: str) -> str:
    """Senza accenti e maiuscole, per cercare."""
    scomposto = unicodedata.normalize("NFKD", testo)
    return "".join(c for c in scomposto if not unicodedata.combining(c)).casefold()


def cerca_clienti(archivio: Path, testo: str = "") -> list[Cliente]:
    parole = _semplice(testo).split()
    trovati = [Cliente(p) for p in Path(archivio).iterdir()
               if p.is_dir() and not p.name.startswith(("_", ".")) and all(x in _semplice(p.name) for x in parole)]
    return sorted(trovati, key=lambda c: _semplice(c.cartella.name))


def _pulito(testo, lunghezza: int = 60) -> str:
    """Testo adatto a un nome di file su Windows e Linux."""
    testo = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', " ", str(testo or ""))
    return " ".join(testo.split())[:lunghezza].strip(" ._")


def _indice(archivio: Path) -> dict[str, Cliente]:
    """I clienti per codice fiscale o, se manca, per nome."""
    return {c.codice_fiscale or _semplice(c.nome): c for c in cerca_clienti(archivio)}


def _nome_e_codice(contribuente: dict) -> tuple[str, str]:
    cf = re.sub(r"\s", "", str(contribuente.get("codice_fiscale") or "")).upper()
    return (_pulito(f"{contribuente.get('cognome') or ''} {contribuente.get('nome') or ''}").upper(),
            cf if CODICE_FISCALE.fullmatch(cf) else "")


def chiave_cliente(contribuente: dict) -> str:
    """Che cosa distingue un cliente dall'altro: il codice fiscale o, se manca, il nome."""
    nome, cf = _nome_e_codice(contribuente)
    return cf or _semplice(nome)


def cartella_cliente(archivio: Path, contribuente: dict, indice: dict[str, Cliente] | None = None) -> Cliente:
    """Il cliente con quel codice fiscale, oppure uno nuovo. Senza codice fiscale vale il nome."""
    nome, cf = _nome_e_codice(contribuente)
    if not nome and not cf:
        raise ErroreCaso("Servono almeno il cognome o il codice fiscale del cliente.")
    indice = _indice(archivio) if indice is None else indice
    chiave = chiave_cliente(contribuente)
    if chiave not in indice:
        nuova = Path(archivio) / f"{nome} {cf}".strip()
        nuova.mkdir()
        indice[chiave] = Cliente(nuova)
    return indice[chiave]


def _libero(cartella: Path, nome: str, estensione: str) -> Path:
    percorso, n = cartella / f"{nome}{estensione}", 1
    while percorso.exists():
        n += 1
        percorso = cartella / f"{nome} ({n}){estensione}"
    return percorso


# --- Vecchi file .amn -----------------------------------------------------------------------------

@dataclass
class Importazione:
    copiati: int = 0
    clienti: list[Cliente] = field(default_factory=list)   # quelli dei file letti
    presenti: int = 0
    non_letti: list[tuple[Path, str]] = field(default_factory=list)


def contribuente_del_file(f: FileAmn, percorso: Path, origine: Path | None) -> dict:
    chi = f.contribuente
    if any(chi.get(k) for k in ("cognome", "nome", "codice_fiscale")):
        return chi
    # Calcolo salvato senza nome: resta quello della cartella, o del file, in cui era.
    return {"cognome": percorso.stem if percorso.parent == origine else percorso.parent.name}


def importa_archivio(origine, archivio: Path, avanza=lambda n: None, dal: int = 0) -> Importazione:
    """Copia ogni .amn leggibile nella cartella del suo cliente. Si può ripetere: i file già copiati si saltano.

    origine: una cartella, con tutte le sue sottocartelle, oppure un elenco di file .amn.
    dal: si saltano i calcoli degli anni prima.
    """
    archivio = Path(archivio).resolve()
    if isinstance(origine, (list, tuple)):
        file = [Path(p).resolve() for p in origine]
        origine = None
        separati = not any(p.is_relative_to(archivio) for p in file)
    else:
        origine = Path(origine).resolve()
        if not origine.is_dir():
            raise ErroreCaso("La cartella dei vecchi file non esiste.")
        file = (Path(radice) / nome for radice, _, nomi in os.walk(origine) for nome in sorted(nomi))
        separati = not (origine.is_relative_to(archivio) or archivio.is_relative_to(origine))
    if not separati:
        raise ErroreCaso("L'archivio nuovo e la cartella dei vecchi file devono essere separati.")
    esito, indice, copie, letti = Importazione(), _indice(archivio), {}, 0
    for percorso in file:
        if percorso.suffix.lower() != ".amn":
            continue
        letti += 1
        avanza(letti)
        try:
            f = leggi_amn(percorso)
            if max(i.anno for i in f.immobili) < dal:
                continue
            contenuto, data = percorso.read_bytes(), percorso.stat().st_mtime_ns
            cliente = cartella_cliente(archivio, contribuente_del_file(f, percorso, origine), indice)
        except (OSError, ValueError) as errore:
            esito.non_letti.append((percorso, str(errore)))
            continue
        if cliente not in copie:
            esito.clienti.append(cliente)
            copie[cliente] = {d.percorso.read_bytes() for d in cliente.documenti() if d.tipo in ("vecchio sito", "amn")}
        if contenuto in copie[cliente]:
            esito.presenti += 1
            continue
        anno = max(i.anno for i in f.immobili) or "anno ignoto"
        copia = _libero(cliente.cartella, f"{anno} {_pulito(percorso.stem, 80)}", ".amn")
        scrivi_nuovo(copia, contenuto)
        os.utime(copia, ns=(data, data))
        copie[cliente].add(contenuto)
        esito.copiati += 1
    return esito


# --- Casi -----------------------------------------------------------------------------------------

def leggi_dati(percorso) -> tuple[dict, list[str]]:
    """Dati grezzi di un caso .toml o di un vecchio .amn, con le note da controllare."""
    percorso = Path(percorso)
    if percorso.suffix.lower() == ".amn":
        return caso_da_amn(leggi_amn(percorso))
    testo = percorso.read_text(encoding="utf-8")
    note = [r.removeprefix(DA_CONTROLLARE) for r in testo.splitlines() if r.startswith(DA_CONTROLLARE)]
    return tomllib.loads(testo, parse_float=Decimal), note


def salva_caso(percorso, dati: dict, note: list[str] = (), letto_il: int | None = None) -> int:
    """Salva un caso e mette la versione di prima in `versioni/`. Restituisce l'ora del file, per il prossimo salvataggio.

    letto_il: ora del file quando è stato aperto. Se intanto qualcun altro l'ha cambiato, non si salva.
    """
    percorso = Path(percorso)
    caso_da_dati(dati)
    testo = in_toml(dati, list(note))
    if not percorso.exists():
        scrivi_nuovo(percorso, testo)
        return percorso.stat().st_mtime_ns
    if letto_il is None:
        raise ErroreCaso(f"Il caso {percorso.stem} esiste già.")
    if percorso.stat().st_mtime_ns != letto_il:
        raise ErroreCaso("Il caso è stato modificato da un altro computer o programma: riaprirlo prima di salvare.")
    if percorso.read_text(encoding="utf-8") == testo:
        return letto_il
    versioni = percorso.parent / "versioni"
    versioni.mkdir(exist_ok=True)
    nuovo = _libero(percorso.parent, f".{percorso.stem}", ".tmp")
    scrivi_nuovo(nuovo, testo)
    scrivi_nuovo(_libero(versioni, f"{percorso.stem} fino al {_adesso()}", ".toml"), percorso.read_bytes())
    os.replace(nuovo, percorso)
    return percorso.stat().st_mtime_ns


def anno_nuovo(cliente: Cliente, anno: int, da: Path | None = None) -> tuple[Path, list[str]]:
    """Crea il caso dell'anno nuovo da `da` o dal documento più recente. Restituisce il file e che cosa controllare."""
    nuovo = cliente.cartella / f"{anno}.toml"
    if nuovo.exists():
        raise ErroreCaso(f"Il caso {anno} c'è già.")
    origini = [d for d in cliente.documenti() if d.tipo in ("caso", "vecchio sito") and 0 < d.anno < anno]
    if da is None:
        if not origini:
            raise ErroreCaso(f"Per questo cliente non c'è nessun calcolo di anni prima del {anno}.")
        da = origini[0].percorso
    if da.suffix.lower() == ".amn":
        studio = aliquote_dello_studio(cliente.cartella.parent)
        dati, note = caso_da_amn(leggi_amn(da), anno, lambda comune, a: str(a) not in tabella_comune(comune, studio))
    else:
        dati, note = porta_ad_anno(leggi_dati(da)[0], anno)
    stessi = Counter(d.anno for d in origini)[next((d.anno for d in origini if d.percorso == da), 0)]
    if stessi > 1:
        note.insert(0, f"ripreso dal file «{da.name}», ma ci sono {stessi} file dello stesso anno: verificare che sia quello giusto")
    salva_caso(nuovo, dati, note)
    return nuovo, note


# --- Calcoli e F24 conservati ---------------------------------------------------------------------

def _adesso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H%M%S")


def e_in_archivio(percorso, archivio: Path | None) -> bool:
    return archivio is not None and Path(percorso).resolve().parent.parent == Path(archivio).resolve()


def conserva_calcolo(cartella: Path, r: Risultato) -> Path | None:
    """Conserva il calcolo completo. Se è uguale all'ultimo già conservato per quell'anno non lo ripete."""
    testo = in_json(r) + "\n"
    ultimi = [d for d in Cliente(cartella).documenti() if d.tipo == "calcolo" and d.anno == r.caso.anno]
    if ultimi and max(ultimi, key=lambda d: d.percorso.stat().st_mtime_ns).percorso.read_text(encoding="utf-8") == testo:
        return None
    percorso = _libero(cartella, f"{r.caso.anno} calcolo {_adesso()}", ".json")
    scrivi_nuovo(percorso, testo)
    return percorso


def conserva_amn(cartella: Path, r: Risultato) -> tuple[Path, list[str]]:
    """Salva il calcolo anche nel formato .amn. Restituisce il file e che cosa può cambiare riaprendolo sul vecchio sito."""
    contenuto, note = in_amn(r)
    for d in Cliente(cartella).documenti():
        if d.tipo == "amn" and d.percorso.read_bytes() == contenuto:
            return d.percorso, note
    percorso = _libero(cartella, f"{r.caso.anno} IMU {_adesso()}", ".amn")
    scrivi_nuovo(percorso, contenuto)
    return percorso, note


def conserva_f24(cartella: Path, r: Risultato, rata: str, come: Pagamento = Pagamento(),
                 modello: str = "semplificato", scadenza: date | None = None) -> tuple[Path, int]:
    """Stampa l'F24 nella cartella del cliente, insieme al calcolo da cui viene. Restituisce file e numero di fogli."""
    in_ritardo = any(v.ritardo.giorni for v in voci(r, rata, come))
    percorso = _libero(cartella, f"{r.caso.anno} F24 {rata} {'ravvedimento ' if in_ritardo else ''}{_adesso()}", ".pdf")
    fogli = scrivi_f24(r, rata, percorso, come, modello, scadenza)
    if in_ritardo:
        scrivi_nuovo(_libero(cartella, percorso.stem, ".txt"), prospetto(r, rata, come) + "\n")
    conserva_calcolo(cartella, r)
    return percorso, fogli


def conserva_prospetto(cartella: Path, r: Risultato, rata: str | None = None, come: Pagamento = Pagamento()) -> Path:
    """Mette nella cartella del cliente il prospetto da dargli, insieme al calcolo da cui viene."""
    percorso = _libero(cartella, f"{r.caso.anno} prospetto {_adesso()}", ".pdf")
    scrivi_prospetto(r, percorso, studio_ricordato() or "", rata, come)
    conserva_calcolo(cartella, r)
    return percorso


def contribuente_di(cliente: Cliente) -> dict:
    """I dati anagrafici più recenti di un cliente, dai suoi file. Il coobbligato no: cambia da un F24 all'altro."""
    insieme: dict = {}
    for d in sorted(cliente.documenti(), key=lambda d: (-d.anno, d.tipo != "modulo")):
        if d.tipo not in ("modulo", "caso", "vecchio sito"):
            continue
        try:
            dati = leggi_modulo(d.percorso) if d.tipo == "modulo" else leggi_dati(d.percorso)[0]
        except (OSError, ValueError):
            continue
        for k, v in (dati.get("contribuente") or {}).items():
            if v and k not in ("coobbligato", "codice_coobbligato", "anno_a_cavallo"):
                insieme.setdefault(k, v)
        if insieme.get("codice_fiscale") and insieme.get("indirizzo_domicilio"):
            break
    if not insieme.get("codice_fiscale") and cliente.codice_fiscale:
        insieme["codice_fiscale"] = cliente.codice_fiscale
    return insieme


def con_contribuente(dati: dict, cliente: Cliente) -> dict:
    """I dati di un F24 completati con quelli del cliente. Quello che c'è già non cambia."""
    scritti = {k: v for k, v in (dati.get("contribuente") or {}).items() if v not in (None, "")}
    suo = contribuente_di(cliente)
    cf = [re.sub(r"\s", "", str(x.get("codice_fiscale") or "")).upper() for x in (scritti, suo)]
    if all(cf) and cf[0] != cf[1]:
        raise ErroreCaso("Il codice fiscale dell'F24 non è quello del cliente scelto.")
    return dati | {"contribuente": suo | scritti}


def conserva_modulo(cartella: Path, dati: dict) -> tuple[Path, int]:
    """Stampa un F24 compilato nella cartella del cliente, con accanto i dati per riaprirlo. Restituisce PDF e numero di F24."""
    c = compila(dati)
    percorso = _libero(cartella, f"{datetime.now().year} F24 {c.modello.nome} {_adesso()}", ".pdf")
    fogli = scrivi_modello(c, percorso)
    scrivi_nuovo(_libero(cartella, percorso.stem, ".toml"), modulo_in_toml(dati))
    return percorso, fogli


# --- Aliquote aggiunte dallo studio ---------------------------------------------------------------

FATTISPECIE = {"altri_fabbricati": "Altri fabbricati", "gruppo_d": "Gruppo D", "terreni": "Terreni agricoli",
               "aree": "Aree fabbricabili", "abitazione_lusso": "Abitazione principale A/1, A/8, A/9",
               "rurali": "Rurali strumentali", "comodato": "Comodato ai parenti", "beni_merce": "Costruiti per la vendita"}


def salva_aliquote(archivio: Path, codice: str, comune: str, anno: int, fonte: str, aliquote: dict,
                   per_categoria: dict | None = None, particolari: dict | None = None) -> Path:
    """Aggiunge o corregge un anno di un comune in `_aliquote`. Il file di prima resta in `_aliquote/versioni`."""
    codice, fonte = codice.strip().upper(), " ".join(fonte.split())
    if not CODICE_COMUNE.fullmatch(codice):
        raise ErroreCaso("Codice catastale del comune non valido: servono una lettera e tre cifre, es. F604.")
    if not norme()["primo_anno"] <= anno <= 2100:
        raise ErroreCaso(f"Anno non valido: serve un anno dal {norme()['primo_anno']}.")
    if not fonte:
        raise ErroreCaso("Indicare la delibera: numero, data e dove è stata letta.")
    aliquote = {k: v for k, v in aliquote.items() if v is not None}
    if not aliquote or set(aliquote) - set(FATTISPECIE):
        raise ErroreCaso("Indicare almeno un'aliquota.")
    massima = norme()["aliquote_per_mille"]["massima"]["valore"]
    for nome, v in [*aliquote.items(), *(per_categoria or {}).items(), *(particolari or {}).items()]:
        if not isinstance(v, Decimal) or not 0 <= v <= massima:
            raise ErroreCaso(f"{FATTISPECIE.get(nome, nome)}: l'aliquota va scritta in per mille, da 0 a {massima}, es. 10,6.")
    if aliquote.get("gruppo_d", massima) < norme()["aliquote_per_mille"]["quota_stato_d"]["valore"]:
        raise ErroreCaso("Per il gruppo D l'aliquota non può essere sotto il 7,6 per mille (c. 753).")
    cartella = Path(archivio) / "_aliquote"
    cartella.mkdir(exist_ok=True)
    percorso = cartella / f"{codice}.toml"
    prima = percorso.read_bytes() if percorso.exists() else None
    tabella = tomllib.loads(prima.decode("utf-8"), parse_float=Decimal) if prima else {}
    tabella["comune"] = " ".join(comune.split()) or tabella.get("comune") or codice
    nuova = {"fonte": fonte} | aliquote
    nuova |= {k: v for k, v in (("per_categoria", per_categoria), ("particolari", particolari)) if v}
    tabella[str(anno)] = nuova
    righe = ["# Aliquote IMU in per mille aggiunte dallo studio. Una tabella per anno, sempre con la delibera.",
             f"comune = {in_valore(tabella['comune'])}"]
    for a in sorted(k for k in tabella if k.isdigit()):
        righe += ["", f"[{a}]"] + [f"{k} = {in_valore(v)}" for k, v in tabella[a].items()]
    nuovo = _libero(cartella, f".{codice}", ".tmp")
    scrivi_nuovo(nuovo, "\n".join(righe) + "\n")
    if prima:
        (cartella / "versioni").mkdir(exist_ok=True)
        scrivi_nuovo(_libero(cartella / "versioni", f"{codice} fino al {_adesso()}", ".toml"), prima)
    os.replace(nuovo, percorso)
    return percorso
