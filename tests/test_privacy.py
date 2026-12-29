"""Controllo di privacy: nel repository non devono finire dati personali.

Il test fallisce se trova, nei file del progetto:
- un codice fiscale (16 caratteri: 6 lettere, 2 cifre, 1 lettera, 2 cifre, 1 lettera, 3 cifre, 1 lettera);
- un indirizzo email;
- documenti che di solito contengono dati di clienti (PDF, email salvate, vecchi .amn).

Se un contributo lo fa fallire, va corretto togliendo il dato: non si disattiva il test.
"""

import hashlib
import os
import re
from pathlib import Path

RADICE = Path(__file__).parent.parent
CARTELLE_ESCLUSE = {".venv", ".git", "__pycache__", ".pytest_cache", "build", "dist"}
ESTENSIONI_VIETATE = {".pdf", ".eml", ".msg", ".xml", ".p7m", ".docx", ".xlsx", ".amn"}

# Unici PDF ammessi: i modelli F24 vuoti dell'Agenzia delle Entrate, e solo se sono proprio quei file.
MODELLI_F24 = {"54d19bde466846da94579ef7bf7609e20f70146401e9fc3df324861461146167",   # semplificato
               "a5429ca42c7330fdd514a4143734342b1e29dbe66edb27185e3be36a6d51712a",   # ordinario
               "9efbfe4422655ae8b09b9f5f7a5f008e5f4b88608925c36ba88ec9265b37c59d"}   # ELIDE

CODICE_FISCALE = re.compile(r"\b[A-Z]{6}\d{2}[A-EHLMPR-T]\d{2}[A-Z]\d{3}[A-Z]\b")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")


def file_del_progetto():
    # Evitare di percorrere .venv e .git per poi scartare ogni singolo file.
    # Sui dischi Windows montati in WSL anche solo leggere i metadati è costoso.
    for radice, cartelle, file in os.walk(RADICE):
        cartelle[:] = [c for c in cartelle if c not in CARTELLE_ESCLUSE and not c.endswith(".egg-info")]
        for nome in file:
            percorso = Path(radice) / nome
            if percorso.is_file():
                yield percorso


def test_nessun_documento_di_clienti():
    trovati = [str(p.relative_to(RADICE)) for p in file_del_progetto() if p.suffix.lower() in ESTENSIONI_VIETATE
               and hashlib.sha256(p.read_bytes()).hexdigest() not in MODELLI_F24]
    assert not trovati, f"Documenti da non pubblicare: {trovati}"


def test_nessun_codice_fiscale_ne_email():
    problemi = []
    for percorso in file_del_progetto():
        if percorso.suffix.lower() not in {".py", ".toml", ".md", ".yml", ".yaml", ".txt", ".json", ".csv"}:
            continue
        testo = percorso.read_text(encoding="utf-8", errors="ignore")
        for nome, schema in (("codice fiscale", CODICE_FISCALE), ("email", EMAIL)):
            for trovato in schema.findall(testo):
                problemi.append(f"{percorso.relative_to(RADICE)}: {nome} {trovato}")
    assert not problemi, "Dati personali nel repository:\n" + "\n".join(problemi)
