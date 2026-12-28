"""Stampa dell'F24 semplificato: scrive i dati sul modello ufficiale dell'Agenzia delle Entrate.

Modello e avvertenze scaricati dal sito dell'Agenzia il 23/12/2026 (fonte in docs/PIANO.md).
Le caselle sono misurate sul PDF ufficiale, in punti dall'alto. Il foglio contiene due copie uguali:
sopra quella di chi paga, sotto quella della banca. Firma, banca e IBAN restano da scrivere a mano.
"""
from __future__ import annotations

import io
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from .calcolo import Risultato
from .caso import scrivi_nuovo
from .errori import ErroreCaso
from .norme import norme
from .ravvedimento import RATE, Pagamento, voci
from .ravvedimento import note as note_dei_versamenti

MODELLO = Path(__file__).parent / "dati" / "f24_semplificato.pdf"
RIGHE_PER_FOGLIO = 10
ALTEZZA = 841.89
COPIE = (0, 408)          # distanza della seconda copia dalla prima
PRIMA_RIGA, PASSO = 215.93, 12
CELLA = 14.4
FONT = "Helvetica-Bold"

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
    if re.fullmatch(r"\d{11}", cf):  # enti e società: l'ultima cifra è di controllo
        if (sum(map(int, cf[::2])) + sum(sum(divmod(2 * int(c), 10)) for c in cf[1::2])) % 10:
            raise ErroreCaso("Il codice fiscale numerico non è valido: controllarlo.")
        return cf
    if not re.fullmatch(r"[A-Z0-9]{16}", cf) or carattere_di_controllo(cf[:15]) != cf[15]:
        raise ErroreCaso(f"Il codice fiscale del {chi} non è valido: controllarlo sulla tessera sanitaria.")
    return cf


def _data(x) -> str:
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
    raise ErroreCaso("`data_nascita` non è valida. Scriverla come 1950-03-25.")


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
            raise ErroreCaso("Nome o luogo di nascita con caratteri non stampabili: scriverli in lettere latine.") from None
    return t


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


def scrivi_f24(r: Risultato, rata: str, uscita, come: Pagamento = Pagamento()) -> int:
    """Crea il PDF, senza mai sovrascrivere. Restituisce il numero di fogli, ognuno un F24 completo."""
    try:
        from pypdf import PdfReader, PdfWriter
        from reportlab.pdfgen.canvas import Canvas
    except ImportError:
        raise ErroreCaso('Per stampare l\'F24 mancano le librerie PDF: installare con pip install -e ".[pdf]".') from None
    righe = righe_della_rata(r, rata, come)
    c = r.caso.contribuente
    persona = {"cf": _codice_fiscale(c.get("codice_fiscale")), "nascita": _data(c.get("data_nascita"))}
    persona |= {k: _testo(c.get(k)) for k in ("cognome", "nome", "sesso", "comune_nascita", "provincia_nascita")}
    persona["coobbligato"] = _codice_fiscale(c["coobbligato"], "coobbligato o erede") if c.get("coobbligato") else ""
    persona["codice"] = str(c.get("codice_coobbligato") or "")
    if bool(persona["coobbligato"]) != bool(persona["codice"]):
        raise ErroreCaso("Per l'erede, il tutore o il curatore servono sia il codice fiscale sia il codice (02, 03 o 07).")
    if persona["codice"] and persona["codice"] not in norme()["codici_identificativi"]:
        raise ErroreCaso("`codice_coobbligato` deve essere 02 genitore o tutore, 03 curatore fallimentare, 07 erede.")
    if not persona["cognome"]:
        raise ErroreCaso("Per stampare l'F24 serve `cognome` (o la denominazione) in [contribuente].")
    if persona["sesso"] not in ("", "M", "F"):
        raise ErroreCaso("`sesso` deve essere M o F.")
    if len(persona["provincia_nascita"]) > 2:
        raise ErroreCaso("`provincia_nascita` deve essere la sigla di due lettere, EE per l'estero.")

    fogli = [righe[k:k + RIGHE_PER_FOGLIO] for k in range(0, len(righe), RIGHE_PER_FOGLIO)]
    memoria = io.BytesIO()
    tela = Canvas(memoria, pagesize=(595.276, ALTEZZA))
    for foglio in fogli:
        for spostamento in COPIE:
            _copia(tela, spostamento, persona, foglio)
        tela.showPage()
    tela.save()
    uscita_pdf = PdfWriter()
    for scritte in PdfReader(memoria).pages:
        pagina = uscita_pdf.add_page(PdfReader(MODELLO).pages[0])
        pagina.merge_page(scritte)
    uscita_pdf.add_metadata({"/Title": "Modello F24 semplificato", "/Producer": "mariaIMUF24"})
    finito = io.BytesIO()
    uscita_pdf.write(finito)
    scrivi_nuovo(uscita, finito.getvalue())
    return len(fogli)


def _copia(tela, giu: float, p: dict, righe: list[dict]) -> None:
    def scrivi(x, y, testo, corpo=9.5, dove="centro"):
        tela.setFont(FONT, corpo)
        {"centro": tela.drawCentredString, "sinistra": tela.drawString, "destra": tela.drawRightString}[dove](
            x, ALTEZZA - y - giu, testo)

    def caselle(x, y, testo, larghezza=CELLA, corpo=9.5):
        for n, lettera in enumerate(testo):
            scrivi(x + larghezza * (n + 0.5), y, lettera, corpo)

    def adatta(x, y, testo, spazio):
        corpo = 9.5
        while corpo > 5 and tela.stringWidth(testo, FONT, corpo) > spazio:
            corpo -= 0.25
        if tela.stringWidth(testo, FONT, corpo) > spazio:
            raise ErroreCaso("Un nome o un luogo è troppo lungo per la casella del modello: abbreviarlo nel caso.")
        scrivi(x, y, testo, corpo, "sinistra")

    def importo(y, valore, destra, primo, secondo):
        """Euro a destra della colonna, centesimi nelle due caselle. La virgola è già stampata."""
        interi, centesimi = f"{valore:.2f}".split(".")
        scrivi(destra, y, interi, 9, "destra")
        scrivi(primo, y, centesimi[0], 8.5)
        scrivi(secondo, y, centesimi[1], 8.5)

    caselle(113.32, 104.4, p["cf"], corpo=10.5)
    adatta(117, 127.3, p["cognome"], 288)
    adatta(419.5, 127.3, p["nome"], 144)
    caselle(113.4, 153.6, p["nascita"], corpo=8.5)
    scrivi(250.1, 151.4, p["sesso"])
    adatta(275.5, 151.4, p["comune_nascita"], 251)
    caselle(538, 153.2, p["provincia_nascita"])
    caselle(185.3, 176.2, p["coobbligato"], corpo=10.5)
    caselle(537.8, 176.2, p["codice"], corpo=10.5)
    for n, r in enumerate(righe):
        y = PRIMA_RIGA + PASSO * n - 2.2
        caselle(30.81, y, "EL", 18, 9)
        scrivi(95.4, y, r["tributo"], 9)
        caselle(117.7, y, r["comune"], 10.8, 9)
        if r["ravvedimento"]:
            scrivi(174, y, "X", 9)
        if r["variati"]:
            scrivi(194.1, y, "X", 9)
        if r["acconto"]:
            scrivi(214.05, y, "X", 9)
        if r["saldo"]:
            scrivi(233.6, y, "X", 9)
        scrivi(254.7, y, str(r["immobili"]), 9)
        # Rateazione vuota: per l'IMU si compila solo se lo chiede l'Agenzia (avvertenze ufficiali).
        scrivi(326.3, y, str(r["anno"]), 9)
        if r["detrazione"]:
            importo(y, r["detrazione"], 381.5, 389, 396)
        importo(y, r["importo"], 467, 473.5, 480.5)
    importo(333.9, sum(r["importo"] for r in righe), 549.5, 556.2, 563.2)
