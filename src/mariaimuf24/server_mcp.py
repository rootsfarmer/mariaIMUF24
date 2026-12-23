"""Server MCP: mariaIMUF24 usabile direttamente da un'IA (Claude e altre), solo su questo computer.

Comunica con stdin e stdout, senza rete e senza registri. Il risultato è anonimo in modo
predefinito: niente dati del contribuente né descrizioni degli immobili.
Restano comune, categoria, importi e quote. Installazione: pip install -e ".[mcp]"
"""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer  # libreria mcp, versione 2

from .amn import caso_da_amn, leggi_amn
from .calcolo import calcola
from .caso import in_toml, leggi_caso, scrivi_nuovo
from .errori import descrizione
from .f24 import note_di_stampa, righe_della_rata, scrivi_f24
from .resoconto import in_json, in_testo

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
    Se manca un'aliquota il calcolo si ferma: non inventarla, chiedere la delibera all'utente.
    """
    if formato not in ("json", "testo"):
        return "Errore: formato non riconosciuto. Scegliere json o testo."
    try:
        r = calcola(leggi_caso(percorso), aliquote)
        if salva:
            scrivi_nuovo(salva, in_json(r) + "\n")
    except (OSError, ValueError) as errore:
        return f"Errore: {descrizione(errore, anonimo)}"
    return in_json(r, anonimo) if formato == "json" else in_testo(r, anonimo)


@server.tool()
def stampa_f24(percorso: str, uscita: str, rata: str, aliquote: str | None = None) -> str:
    """Crea il PDF del modello F24 semplificato, pronto da firmare e pagare in banca, posta o tabaccheria.

    percorso: file del caso (.toml). uscita: nuovo file .pdf su questo computer, mai sovrascritto.
    rata: "acconto", "saldo" oppure "unica" (acconto e saldo insieme, entro la scadenza di giugno).
    Il PDF contiene i dati del contribuente. La risposta è anonima: righe, totale e note da riferire all'utente.
    """
    try:
        r = calcola(leggi_caso(percorso), aliquote)
        fogli = scrivi_f24(r, rata, uscita)
        righe = righe_della_rata(r, rata)
    except (OSError, ValueError) as errore:
        return f"Errore: {descrizione(errore, True)}"
    return "\n".join([f"F24 creato, fogli: {fogli}. Totale {sum(x['importo'] for x in righe)} euro."]
                     + [f"{x['comune']} {x['tributo']} anno {x['anno']}: {x['importo']} euro" for x in righe]
                     + ["Da controllare:"] + [f"- {n}" for n in note_di_stampa(r, rata)])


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


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
