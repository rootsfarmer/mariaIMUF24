"""Errori comprensibili, con una versione senza dati personali per le IA."""
from tomllib import TOMLDecodeError


class ErroreCaso(ValueError):
    """Dato mancante o sbagliato nel caso. `anonimo` è il testo che si può mostrare a un'IA."""

    def __init__(self, messaggio: str, anonimo: str | None = None):
        super().__init__(messaggio)
        self.anonimo = messaggio if anonimo is None else anonimo


def descrizione(errore: Exception, anonimo: bool) -> str:
    if not anonimo:
        return str(errore)
    if isinstance(errore, ErroreCaso):
        return errore.anonimo
    if isinstance(errore, TOMLDecodeError):
        return "Controllare la sintassi del file TOML."
    # I messaggi di sistema contengono il percorso, che spesso è il nome del cliente.
    if isinstance(errore, FileExistsError):
        return "Il file esiste già. Scegliere un altro nome."
    if isinstance(errore, FileNotFoundError):
        return "File o cartella non trovati."
    if isinstance(errore, PermissionError):
        return "Accesso negato. Verificare i permessi del file e della cartella."
    if isinstance(errore, OSError):
        return "Verificare il percorso e la disponibilità del file."
    return "Dati non leggibili. Controllare il file sul computer."
