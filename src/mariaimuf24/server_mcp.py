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
from .archivio import (aliquote_dello_studio, anno_nuovo, apri_archivio, archivio_scelto, cerca_clienti, conserva_amn, conserva_calcolo,
                       conserva_f24, e_in_archivio)
from .calcolo import calcola
from .campi import data
from .caso import in_toml, leggi_caso, scrivi_nuovo
from .errori import descrizione
from .f24 import note_di_stampa, righe_della_rata, scrivi_f24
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
               immobili_variati: bool = False, solo_prospetto: bool = False) -> str:
    """Crea il PDF del modello F24 semplificato, pronto da firmare e pagare in banca, posta o tabaccheria.

    percorso: file del caso (.toml).
    uscita: nuovo file .pdf, mai sovrascritto. Si può omettere se il caso è nell'archivio dei clienti: va nella sua cartella.
    rata: "acconto", "saldo" oppure "unica" (acconto e saldo insieme).
    pagamento: giorno in cui si paga, gg/mm/aaaa, altrimenti oggi. Dopo la scadenza si aggiunge il ravvedimento.
    erede: paga un erede per chi è deceduto, solo interessi. schema_di_atto: il Comune ha già mandato lo schema di atto.
    solo_prospetto: True per vedere imposta, sanzione e interessi senza creare il PDF.
    Gli importi già pagati stanno nel caso, in [[versamenti]] con rata, comune, tributo, importo.
    Il PDF contiene i dati del contribuente. La risposta è anonima: righe, totale e note da riferire all'utente.
    """
    try:
        r = calcola(leggi_caso(percorso), aliquote or aliquote_dello_studio())
        come = Pagamento(data(pagamento) if pagamento else date.today(), erede, schema_di_atto, immobili_variati)
        righe, note = righe_della_rata(r, rata, come), [f"- {n}" for n in note_di_stampa(r, rata, come)]
        if solo_prospetto:
            return "\n".join([prospetto(r, rata, come), "Da controllare:"] + note)
        if uscita:
            fogli = scrivi_f24(r, rata, uscita, come)
        elif e_in_archivio(percorso, archivio_scelto()):
            fogli = conserva_f24(Path(percorso).parent, r, rata, come)[1]
        else:
            return "Errore: indicare `uscita`, il nuovo file PDF: il caso non è nell'archivio dei clienti."
    except (OSError, ValueError) as errore:
        return f"Errore: {descrizione(errore, True)}"
    return "\n".join([f"F24 creato, fogli: {fogli}. Totale {sum(x['importo'] for x in righe)} euro.",
                      prospetto(r, rata, come), "Da controllare:"] + note)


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


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
