"""Server MCP: mariaIMUF24 usabile direttamente da un'IA (Claude e altre), solo su questo computer.

Comunica con stdin e stdout, senza rete e senza registri. Il risultato è anonimo in modo
predefinito: niente dati del contribuente né descrizioni degli immobili.
Restano comune, categoria, importi e quote. Installazione: pip install -e ".[mcp]"
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from mcp.server.mcpserver import MCPServer  # libreria mcp, versione 2

from .amn import caso_da_amn, leggi_amn
from .amn_scrivi import in_amn
from .archivio import (aliquote_dello_studio, anno_nuovo, apri_archivio, archivio_scelto, cerca_clienti, con_contribuente,
                       conserva_amn, conserva_calcolo, conserva_f24, conserva_modulo, conserva_prospetto,
                       e_in_archivio, studio_ricordato)
from .blocco import riassunto_blocco, rifai_per_anno
from .calcolo import calcola
from .campi import data
from .caso import in_toml, leggi_caso, scrivi_nuovo
from .compila import codici, compila, leggi_modulo, modello_vuoto, modulo_in_toml, riassunto, scrivi_modello
from .errori import ErroreCaso, descrizione
from .f24 import note_di_stampa, righe_della_rata, scadenza_di, scrivi_f24
from .norme import norme
from .prospetto import scrivi_prospetto
from .ravvedimento import Pagamento
from .resoconto import in_json, in_testo, prospetto

server = MCPServer("mariaIMUF24")


@server.tool()
def calcola_imu(percorso: str, anonimo: bool = True, formato: str = "json", aliquote: str | None = None,
                salva: str | None = None) -> str:
    """Calcola l'IMU di un caso e restituisce le righe dell'F24 (acconto e saldo).

    percorso: file del caso (.toml) su questo computer.
    anonimo: True (predefinito) toglie contribuente e descrizioni. False solo se l'utente lo chiede.
    formato: "json" (predefinito) o "testo".
    aliquote: cartella facoltativa con le tabelle dei comuni.
    salva: nuovo file .json per conservare il calcolo completo, mai sovrascritto.
    Comodato, inagibilità e pensionato estero sono ridotti solo con tutte le `condizioni` nel caso: chiederle all'utente,
    non confermarle da soli.
    Se manca un'aliquota il calcolo si ferma: non inventarla, chiedere la delibera all'utente.
    """
    if formato not in ("json", "testo"):
        return "Errore: formato non riconosciuto. Scegliere json o testo."
    try:
        r = calcola(leggi_caso(percorso), aliquote or aliquote_dello_studio())
        if salva:
            scrivi_nuovo(salva, in_json(r) + "\n")
        elif e_in_archivio(percorso, archivio_scelto()):
            conserva_calcolo(Path(percorso).parent, r)
    except (OSError, ValueError) as errore:
        return f"Errore: {descrizione(errore, anonimo)}"
    return in_json(r, anonimo) if formato == "json" else in_testo(r, anonimo)


@server.tool()
def stampa_f24(percorso: str, rata: str, uscita: str | None = None, aliquote: str | None = None,
               pagamento: str | None = None, erede: bool = False, schema_di_atto: bool = False,
               immobili_variati: bool = False, solo_prospetto: bool = False, modello: str = "semplificato",
               scadenza: bool = False) -> str:
    """Crea il PDF dell'F24 per l'IMU di un caso, con gli importi calcolati dal programma, pronto da firmare e pagare in banca, posta o tabaccheria.

    percorso: file del caso (.toml).
    uscita: nuovo file .pdf, mai sovrascritto. Si può omettere se il caso è nell'archivio dei clienti: va nella sua cartella.
    rata: "acconto", "saldo" oppure "unica" (acconto e saldo insieme).
    pagamento: giorno in cui si paga, gg/mm/aaaa, altrimenti oggi. Dopo la scadenza si aggiunge il ravvedimento.
    erede: paga un erede per chi è deceduto, solo interessi. schema_di_atto: il Comune ha già mandato lo schema di atto.
    solo_prospetto: True per vedere imposta, sanzione e interessi senza creare il PDF. modello: "semplificato" o "ordinario".
    scadenza: True per scrivere in piccolo in alto entro quando pagare.
    Per tributi diversi dall'IMU, o con importi già noti, usare compila_f24.
    Gli importi già pagati stanno nel caso, in [[versamenti]] con rata, comune, tributo, importo.
    Il PDF contiene i dati del contribuente. La risposta è anonima: righe, totale e note da riferire all'utente.
    """
    try:
        r = calcola(leggi_caso(percorso), aliquote or aliquote_dello_studio())
        come = Pagamento(data(pagamento) if pagamento else date.today(), erede, schema_di_atto, immobili_variati)
        righe, note = righe_della_rata(r, rata, come), [f"- {n}" for n in note_di_stampa(r, rata, come)]
        if solo_prospetto:
            return "\n".join([prospetto(r, rata, come), "Da controllare:"] + note)
        entro = scadenza_di(r, rata, come) if scadenza else None
        if uscita:
            fogli = scrivi_f24(r, rata, uscita, come, modello, entro)
        elif e_in_archivio(percorso, archivio_scelto()):
            fogli = conserva_f24(Path(percorso).parent, r, rata, come, modello, entro)[1]
        else:
            return "Errore: indicare `uscita`, il nuovo file PDF: il caso non è nell'archivio dei clienti."
    except (OSError, ValueError) as errore:
        return f"Errore: {descrizione(errore, True)}"
    return "\n".join([f"F24 creato, fogli: {fogli}. Totale {sum(x['importo'] for x in righe)} euro.",
                      prospetto(r, rata, come), "Da controllare:"] + note)


@server.tool()
def prospetto_cliente(percorso: str, uscita: str | None = None, rata: str | None = None, pagamento: str | None = None,
                      erede: bool = False, schema_di_atto: bool = False, aliquote: str | None = None) -> str:
    """Crea il PDF da dare al cliente: immobili, imposta di ognuno, quanto pagare ed entro quando. Non è un F24.

    percorso: file del caso (.toml).
    uscita: nuovo file .pdf, mai sovrascritto. Si può omettere se il caso è nell'archivio dei clienti: va nella sua cartella.
    rata: "acconto", "saldo" o "unica", solo se quel versamento è in ritardo o già pagato in parte: aggiunge il suo conto.
    pagamento, erede, schema_di_atto: come in stampa_f24.
    Il PDF contiene i dati del contribuente e l'intestazione dello studio scelta su questo computer. La risposta è anonima.
    """
    try:
        r = calcola(leggi_caso(percorso), aliquote or aliquote_dello_studio())
        come = Pagamento(data(pagamento) if pagamento else date.today(), erede, schema_di_atto)
        if uscita:
            scrivi_prospetto(r, uscita, studio_ricordato() or "", rata, come)
        elif e_in_archivio(percorso, archivio_scelto()):
            conserva_prospetto(Path(percorso).parent, r, rata, come)
        else:
            return "Errore: indicare `uscita`, il nuovo file PDF: il caso non è nell'archivio dei clienti."
    except (OSError, ValueError) as errore:
        return f"Errore: {descrizione(errore, True)}"
    return "\n".join([f"Prospetto creato. IMU {r.caso.anno}: acconto {r.totale_acconto} euro, saldo {r.totale_saldo} euro.",
                      *(["Da controllare prima di darlo al cliente:"] if r.avvisi else []), *(f"- {n}" for n in r.avvisi)])


@server.tool()
def guida_f24(modello: str) -> str:
    """Campi, formato e codici per compilare un F24. Da chiamare prima di compila_f24.

    modello: "semplificato" (erario, regioni, IMU e tributi locali: il più usato dai privati), "ordinario" (tutto, anche INPS,
    INAIL e altri enti) oppure "elide" (affitti e altri versamenti con elementi identificativi).
    """
    try:
        testo = modello_vuoto(modello)
    except ValueError as errore:
        return f"Errore: {descrizione(errore, True)}"
    ruoli, tipi, affitti = (codici()[k]["codici"] for k in ("secondo_codice_fiscale", "elide_tipi", "elide_affitti"))

    def elenco(titolo, voci):
        return [f"\n{titolo}"] + [f"- {k}: {v}" for k, v in voci.items()]
    righe = [testo, "Gli stessi campi si passano a compila_f24 in `dati`: ogni sezione [[nome]] è un elenco di righe, i campi facoltativi "
             "si omettono. Importi: numero con due decimali o testo italiano, es. \"1234,56\". Codici con zeri iniziali: sempre testo.",
             "Codici tributo, sede, causale e atto vengono dall'utente o dalla fonte ufficiale: non inventarli."]
    righe += elenco("codice_coobbligato", ruoli)
    if modello.strip().lower() == "elide":
        righe += elenco("tipo", tipi) + elenco("codice, affitti (tipo F). Per altri versamenti il codice va cercato nella fonte ufficiale", affitti)
        righe.append("\nAffitti: 1501-1504, 1509 e 1510 vogliono in `elementi` il codice del contratto di 17 caratteri; se manca, "
                     "ufficio/anno/serie/numero/sottonumero, es. TMD/2013/3/10725, e il programma lo compone. Prima registrazione: elementi vuoti, anno di stipula. "
                     "Adempimenti successivi: anno in cui scade l'adempimento. Coobbligato: l'altra parte, codice 63.")
    else:
        righe += elenco("tributo, atti privati (sezione Erario, anno di formazione dell'atto)", codici()["erario_atti_privati"]["codici"])
        righe += elenco("tributo, da un avviso dell'ufficio (codice ufficio, codice atto e anno sono scritti sull'avviso)", codici()["erario_avvisi"]["codici"])
        righe += elenco("tributo, IMU", norme()["tributi"])
    return "\n".join(righe)


@server.tool()
def compila_f24(dati: dict | None = None, percorso: str | None = None, cliente: str | None = None, uscita: str | None = None,
                solo_controllo: bool = False) -> str:
    """Compila un F24 ordinario, semplificato o ELIDE con importi già noti: controlla, fa i totali e crea il PDF da firmare.

    Prima leggere guida_f24. Per l'IMU da calcolare usare stampa_f24.
    dati: il modello compilato, es. {"modello": "elide", "contribuente": {...}, "versamenti": [{...}]}. In alternativa
    percorso: file .toml con gli stessi campi.
    cliente: nome completo o codice fiscale di un cliente in archivio: i suoi dati anagrafici si prendono da lì, senza mostrarli,
    e il PDF va nella sua cartella. In `contribuente` resta solo quello che manca, per esempio l'altra parte.
    uscita: nuovo file .pdf, mai sovrascritto; serve se non c'è `cliente`. Accanto si salva un .toml da riaprire nel programma.
    solo_controllo: True per vedere totali e note senza creare file. Conviene farlo prima e mostrare il risultato all'utente.
    La risposta è anonima: totali e note, da riferire all'utente. Il programma non paga e non invia niente.
    """
    try:
        if (dati is None) == (percorso is None):
            return "Errore: indicare `dati` oppure `percorso`, uno solo dei due."
        dati = leggi_modulo(percorso) if dati is None else dati
        scelto = None
        if cliente:
            trovati = cerca_clienti(apri_archivio(), cliente)
            if len(trovati) != 1:
                return f"Errore: clienti trovati {len(trovati)}, ne serve uno solo."
            scelto = trovati[0]
            dati = con_contribuente(dati, scelto)
        c = compila(dati)
        if solo_controllo:
            esito = "Controllo riuscito, nessun file creato."
        elif uscita:
            if Path(uscita).suffix.lower() != ".pdf":
                raise ErroreCaso("`uscita` deve essere un file .pdf.")
            esito = f"PDF creato, F24: {scrivi_modello(c, uscita)}."
            accanto = Path(uscita).with_suffix(".toml")
            if not accanto.exists():
                scrivi_nuovo(accanto, modulo_in_toml(dati))
        elif scelto:
            esito = f"PDF creato nella cartella del cliente, F24: {conserva_modulo(scelto.cartella, dati)[1]}."
        else:
            return "Errore: indicare `uscita`, il nuovo file PDF, oppure `cliente`."
    except (OSError, ValueError, AttributeError) as errore:
        return f"Errore: {descrizione(errore, True)}"
    return "\n".join([esito, riassunto(c), "Da controllare:"] + [f"- {n}" for n in c.note])


@server.tool()
def importa_amn(percorso: str, uscita: str, anno: int | None = None) -> str:
    """Trasforma un file .amn del vecchio sito in un nuovo caso TOML. L'originale non viene toccato.

    uscita: nuovo file .toml, mai sovrascritto. anno: riporta gli immobili a un altro anno.
    Restituisce solo le note da controllare, senza dati personali.
    """
    try:
        dati, note = caso_da_amn(leggi_amn(percorso), anno)
        scrivi_nuovo(uscita, in_toml(dati, note))
    except (OSError, ValueError) as errore:
        return f"Errore: {descrizione(errore, True)}"
    return "\n".join([f"Caso creato con {len(dati['immobili'])} immobili. Da controllare:"] + [f"- {n}" for n in note])


@server.tool()
def salva_amn(percorso: str, uscita: str | None = None, aliquote: str | None = None) -> str:
    """Salva il calcolo di un caso nel formato .amn, da riaprire qui o sul sito amministrazionicomunali.it («Carica File»).

    percorso: file del caso (.toml). uscita: nuovo file .amn, mai sovrascritto; si può omettere se il caso è nell'archivio
    dei clienti. Il file contiene i dati del contribuente; la risposta è anonima: note da riferire all'utente.
    """
    try:
        r = calcola(leggi_caso(percorso), aliquote or aliquote_dello_studio())
        if uscita:
            contenuto, note = in_amn(r)
            scrivi_nuovo(uscita, contenuto)
        elif e_in_archivio(percorso, archivio_scelto()):
            note = conserva_amn(Path(percorso).parent, r)[1]
        else:
            return "Errore: indicare `uscita`, il nuovo file .amn: il caso non è nell'archivio dei clienti."
    except (OSError, ValueError) as errore:
        return f"Errore: {descrizione(errore, True)}"
    return "\n".join(["File .amn creato. Da controllare:"] + [f"- {n}" for n in [*r.avvisi, *note]])


@server.tool()
def cerca_cliente(testo: str) -> str:
    """Cerca un cliente nell'archivio ed elenca i suoi file. Contiene nomi: cercare solo il cliente chiesto dall'utente.

    testo: cognome e nome, o codice fiscale, almeno 4 lettere. Oltre 5 risultati si chiede di precisare.
    """
    if len(testo.strip()) < 4:
        return "Errore: scrivere almeno 4 lettere del nome o del codice fiscale."
    try:
        trovati = cerca_clienti(apri_archivio(), testo)
        if len(trovati) > 5:
            return f"Clienti trovati: {len(trovati)}. Chiedere all'utente il nome completo."
        return "\n".join([f"Clienti trovati: {len(trovati)}."] + [str(d.percorso) for c in trovati for d in c.documenti()])
    except (OSError, ValueError) as errore:
        return f"Errore: {descrizione(errore, True)}"


@server.tool()
def prepara_anno(cliente: str, anno: int) -> str:
    """Crea il caso di un anno nuovo per un cliente, dal suo calcolo più recente. Non sovrascrive niente.

    cliente: nome completo o codice fiscale, deve indicarne uno solo. Le note vanno riferite all'utente e controllate
    con lui prima del calcolo: possono contenere la descrizione di un immobile.
    """
    try:
        trovati = cerca_clienti(apri_archivio(), cliente)
        if len(trovati) != 1:
            return f"Errore: clienti trovati {len(trovati)}, ne serve uno solo."
        nuovo, note = anno_nuovo(trovati[0], anno)
    except (OSError, ValueError) as errore:
        return f"Errore: {descrizione(errore, True)}"
    return "\n".join([f"Caso creato: {nuovo}", "Da controllare:"] + [f"- {n}" for n in note])


@server.tool()
def prepara_tutti(anno: int, dal: int | None = None, cartella_vecchi: str | None = None) -> str:
    """Crea il caso di un anno nuovo per tutti i clienti insieme. Usarlo solo se l'utente lo chiede. Non sovrascrive niente.

    dal: rifà chi ha un calcolo da questo anno in poi; senza, l'anno prima di `anno`.
    cartella_vecchi: cartella dei vecchi .amn, solo letta; senza, si usa solo l'archivio dei clienti.
    Risponde con i numeri e con il percorso di un elenco che contiene nomi: aprirlo solo se l'utente lo chiede.
    """
    try:
        return riassunto_blocco(rifai_per_anno(apri_archivio(), anno, dal or anno - 1, cartella_vecchi or None))
    except (OSError, ValueError) as errore:
        return f"Errore: {descrizione(errore, True)}"


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
