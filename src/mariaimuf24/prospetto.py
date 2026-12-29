"""Il prospetto in PDF da dare al cliente: immobili, imposta, quanto pagare ed entro quando.

Sobrio e in bianco e nero, come una relazione. L'intestazione dello studio arriva da fuori: qui non ce n'è nessuna.
"""
from __future__ import annotations

import io
import unicodedata
from datetime import date
from xml.sax.saxutils import escape

from . import DEDICA, NOME, __version__
from .calcolo import A_MANO, RigaImmobile, Risultato
from .caso import scrivi_nuovo
from .errori import ErroreCaso
from .norme import norme, tabella_comune
from .ravvedimento import Pagamento, voci
from .resoconto import AVVERTENZA, _numero, euro

MISURE = {"concordato": "canone concordato", "pensionato_estero": "pensionato residente all'estero"}


def _pulito(testo) -> str:
    """Solo i caratteri che il PDF sa mostrare, e nessuno che possa essere preso per un comando di stile."""
    t = " ".join(str(testo or "").split())
    try:
        t.encode("cp1252")
    except UnicodeEncodeError:
        t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))
        t = t.encode("cp1252", "replace").decode("cp1252")
    return escape(t)


def _comuni(r: Risultato) -> dict[str, str]:
    """Nome di ogni comune: dal caso, altrimenti dalle tabelle del programma, altrimenti il codice."""
    nomi: dict[str, str] = {}
    for x in r.righe:
        if x.immobile.nome_comune or x.immobile.comune not in nomi:
            codice = x.immobile.comune
            nomi[codice] = x.immobile.nome_comune or tabella_comune(codice).get("comune", codice)
    return nomi


def _particolari(x: RigaImmobile, anno: int) -> str:
    if x.motivo_esenzione:
        return f"Imposta non dovuta: {x.motivo_esenzione}"
    note = []
    if x.ridotta:
        note.append("base già ridotta al 50%")
    if x.misura != 1:
        note.append(f"dovuto il {_numero(x.misura * 100)}%, {MISURE.get(x.immobile.uso, 'riduzione di legge')}")
    if x.detrazione:
        note.append(f"detrazione di {euro(x.detrazione)} euro")
    if x.aliquota_acconto.per_mille != x.aliquota.per_mille:
        note.append(f"acconto con l'aliquota {anno - 1}, {_numero(x.aliquota_acconto.per_mille)} per mille")
    return "; ".join(note)


def _frase(r: Risultato, da_pagare: list, come: Pagamento) -> str:
    """La cosa che interessa a chi legge: quanto e quando."""
    if da_pagare:
        totale = sum(v.totale for v in da_pagare)
        if not totale:
            return "Per questa rata risulta già pagato tutto."
        tardi = any(v.ritardo.giorni and v.totale for v in da_pagare)
        quando = f"il {come.data:%d/%m/%Y}" if tardi else f"entro il {min(v.scadenza for v in da_pagare if v.totale):%d/%m/%Y}"
        return f"Da pagare {quando}: {euro(totale)} euro."
    rate = [(n, t, s) for n, t, s in (("Acconto", r.totale_acconto, r.scadenze[0]), ("Saldo", r.totale_saldo, r.scadenze[1])) if t]
    if not rate:
        return f"Per il {r.caso.anno} non c'è IMU da pagare."
    return " ".join(f"{n}: {euro(t)} euro entro il {s:%d/%m/%Y}." for n, t, s in rate)


def scrivi_prospetto(r: Risultato, uscita, studio: str = "", rata: str | None = None, come: Pagamento = Pagamento(),
                     oggi: date | None = None) -> None:
    """Crea il PDF, senza mai sovrascrivere.

    `rata` e `come` servono solo se qualcosa è già stato pagato o si paga in ritardo: si aggiunge il conto di quel versamento.
    """
    try:
        from reportlab.lib.colors import HexColor
        from reportlab.lib.enums import TA_CENTER, TA_RIGHT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError:
        raise ErroreCaso('Per creare il prospetto mancano le librerie PDF: installare con pip install -e ".[pdf]".') from None

    nero, grigio = HexColor("#111111"), HexColor("#555555")

    def stile(nome, **altro):
        return ParagraphStyle(nome, **({"fontName": "Times-Roman", "fontSize": 10.5, "leading": 13.6, "textColor": nero} | altro))

    corpo = stile("corpo", spaceAfter=4)
    titolo = stile("titolo", fontName="Times-Bold", fontSize=16, leading=20, alignment=TA_CENTER, spaceAfter=3)
    centro = stile("centro", alignment=TA_CENTER, fontSize=9.5, leading=12)
    sezione = stile("sezione", fontName="Times-Bold", fontSize=11.5, leading=15, spaceBefore=11, spaceAfter=4, keepWithNext=1)
    evidenza = stile("evidenza", fontName="Times-Bold", fontSize=12, leading=16, spaceBefore=8, spaceAfter=2)
    piccolo = stile("piccolo", fontSize=8.5, leading=10.6, textColor=grigio, spaceAfter=2)
    cella, destra = stile("cella", fontSize=9, leading=11), stile("destra", fontSize=9, leading=11, alignment=TA_RIGHT)
    larghezza = A4[0] - 44 * mm - 12   # il margine interno della pagina di reportlab

    def tavola(righe, misure, testo=1, totale=0):
        """Tre filetti e nessun fondino. Le prime `testo` colonne sono parole, le altre numeri; le ultime `totale` righe sono totali."""
        dati = []
        for n, contenuto in enumerate(righe):
            forte = n == 0 or n >= len(righe) - totale
            dati.append([Paragraph(f"<b>{c}</b>" if forte and c else c, cella if k < testo else destra) for k, c in enumerate(contenuto)])
        t = Table(dati, colWidths=[larghezza * m / sum(misure) for m in misure], repeatRows=1)
        filetti = [("LINEABOVE", (0, 0), (-1, 0), 0.9, nero), ("LINEBELOW", (0, 0), (-1, 0), 0.45, nero),
                   ("LINEBELOW", (0, -1), (-1, -1), 0.9, nero), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                   ("TOPPADDING", (0, 0), (-1, -1), 2.4), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.4),
                   ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
        if totale:
            filetti.append(("LINEABOVE", (0, -totale), (-1, -totale), 0.45, nero))
        t.setStyle(TableStyle(filetti))
        return t

    anno, nomi, c = r.caso.anno, _comuni(r), r.caso.contribuente
    da_pagare = voci(r, rata, come) if rata else []
    if not any(v.versato is not None or (v.ritardo.giorni and v.residuo) for v in da_pagare):
        da_pagare = []   # versamento normale: bastano acconto e saldo
    pagina = []
    intestazione = [_pulito(x) for x in studio.splitlines() if x.strip()]
    if intestazione:
        pagina += [Paragraph(f"<b>{intestazione[0]}</b>", stile("studio", alignment=TA_CENTER, fontSize=12, leading=15))]
        pagina += [Paragraph(x, centro) for x in intestazione[1:]]
        pagina += [Spacer(1, 2 * mm), HRFlowable(width="100%", thickness=0.5, color=nero), Spacer(1, 5 * mm)]
    pagina.append(Paragraph(f"IMU {anno}: prospetto di calcolo", titolo))
    nome = _pulito(f"{c.get('cognome') or ''} {c.get('nome') or ''}")
    if nome:
        pagina.append(Paragraph(nome, stile("nome", alignment=TA_CENTER, fontSize=11.5, leading=15)))
    if c.get("codice_fiscale"):
        pagina.append(Paragraph(f"Codice fiscale {_pulito(c['codice_fiscale'])}", centro))
    pagina.append(Paragraph(f"Preparato il {oggi or date.today():%d/%m/%Y}", centro))
    pagina.append(Paragraph(_frase(r, da_pagare, come), evidenza))
    provvisori = sorted({nomi[x.immobile.comune] for x in r.righe if x.aliquota and x.aliquota.anno < anno})
    if provvisori and r.totale_saldo:
        pagina.append(Paragraph(f"Il saldo è provvisorio: le aliquote {anno} di {_pulito(', '.join(provvisori))} non sono ancora nel "
                                f"programma e il conto usa quelle del {anno - 1}. Va rifatto prima di dicembre.", corpo))

    pagina.append(Paragraph("Immobili", sezione))
    righe = [["", "Immobile", "Base imponibile", "Aliquota per mille", "Quota", "Mesi", f"Imposta {anno}, euro"]]
    for x in r.righe:
        i, dovuta = x.immobile, not x.motivo_esenzione
        testo = f"{_pulito(i.descrizione) or f'Immobile {x.numero}'}, {_pulito(nomi[i.comune])}, " \
                + {"terreno": "terreno", "area": "area fabbricabile"}.get(i.categoria, f"categoria {_pulito(i.categoria)}")
        if note := _particolari(x, anno):
            testo += f"<br/><font size='8' color='#555555'>{_pulito(note)}</font>"
        righe.append([str(x.numero), testo, euro(x.base) if dovuta else "", _numero(x.aliquota.per_mille) if dovuta else "",
                      f"{_numero_corto(i.quota * 100)}%", str(sum(x.mesi)), euro(x.annua)])
    righe.append(["", "Totale", "", "", "", "", euro(sum(x.annua for x in r.righe))])
    pagina.append(tavola(righe, (3, 48, 13, 10, 9, 6, 13), testo=2, totale=1))

    if r.f24:
        nomi_tributi = norme()["tributi"]
        righe = [["Comune", "Tributo", "Acconto, euro", "Saldo, euro"]]
        for x in r.f24:
            tributo = f"{x.tributo} {nomi_tributi.get(x.tributo, '')}".strip()
            righe.append([_pulito(nomi.get(x.comune, x.comune)), _pulito(tributo), euro(x.acconto), euro(x.saldo)])
        righe.append(["Totale", "", euro(r.totale_acconto), euro(r.totale_saldo)])
        righe.append(["Scadenza", "", f"{r.scadenze[0]:%d/%m/%Y}", f"{r.scadenze[1]:%d/%m/%Y}"])
        pagina.append(KeepTogether([Paragraph("Versamenti dell'anno", sezione), tavola(righe, (26, 44, 15, 15), testo=2, totale=2),
                                    Paragraph("Gli importi dell'F24 si arrotondano all'euro, riga per riga.", piccolo)]))
    if da_pagare:
        righe = [["Comune, tributo e rata", "Dovuto", "Già pagato", "Sanzione", "Interessi", "Da pagare, euro"]]
        for v in da_pagare:
            testo = f"{_pulito(nomi.get(v.comune, v.comune))}, {v.tributo}, {v.rata}"
            if v.ritardo.giorni and v.residuo:
                testo += f"<br/><font size='8' color='#555555'>{v.ritardo.giorni} giorni di ritardo</font>"
            righe.append([testo, euro(v.dovuto), euro(v.versato or 0), euro(v.ritardo.sanzione), euro(v.ritardo.interessi), euro(v.totale)])
        righe.append(["Totale", "", "", "", "", euro(sum(v.totale for v in da_pagare))])
        parti = [Paragraph("Questo versamento", sezione), tavola(righe, (36, 12, 12, 12, 12, 16), totale=1)]
        if any(v.ritardo.giorni and v.residuo for v in da_pagare):
            parti.append(Paragraph(f"Sanzione e interessi valgono solo pagando il {come.data:%d/%m/%Y}: se il giorno cambia, il conto va rifatto.",
                                   piccolo))
        pagina.append(KeepTogether(parti))

    finale = [Paragraph("Prima di pagare", sezione),
              Paragraph("Controllare che immobili, quote e mesi siano giusti. Se nell'anno qualcosa è cambiato, come un acquisto, una vendita, "
                        "una successione, un affitto o la residenza, avvisare prima di pagare. L'F24 si firma e si paga in banca, alla posta "
                        "o dal tabaccaio.", corpo)]
    fonti = {f"{nomi[x.immobile.comune]} {a.anno}: {a.fonte}": None for x in r.righe if not x.motivo_esenzione
             for a in ((x.aliquota,) if x.aliquota.fonte == x.aliquota_acconto.fonte else (x.aliquota_acconto, x.aliquota)) if a.fonte != A_MANO}
    if fonti:
        finale.append(Paragraph("Aliquote. " + _pulito("; ".join(fonti)) + ".", piccolo))
    finale.append(Paragraph(_pulito(f"{AVVERTENZA} Calcolato con {NOME} {__version__}, {DEDICA}."), piccolo))
    pagina.append(KeepTogether(finale))

    def piede(tela, documento):
        tela.setFont("Times-Roman", 8.5)
        tela.setFillColor(grigio)
        tela.drawCentredString(A4[0] / 2, 11 * mm, f"IMU {anno}, pagina {documento.page}")

    memoria = io.BytesIO()
    SimpleDocTemplate(memoria, pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm, topMargin=18 * mm, bottomMargin=20 * mm,
                      title=f"IMU {anno}, prospetto di calcolo", author=NOME).build(pagina, onFirstPage=piede, onLaterPages=piede)
    scrivi_nuovo(uscita, memoria.getvalue())


def _numero_corto(x) -> str:
    """Una quota come 66,67 e non 66,666667."""
    return f"{float(x):.2f}".rstrip("0").rstrip(".").replace(".", ",")
