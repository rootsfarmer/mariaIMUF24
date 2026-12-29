"""Il prospetto in PDF per il cliente. Dati inventati."""
from datetime import date
from decimal import Decimal as D

import pytest

from mariaimuf24 import archivio
from mariaimuf24.calcolo import calcola
from mariaimuf24.caso import caso_da_dati
from mariaimuf24.cli import main
from mariaimuf24.prospetto import scrivi_prospetto
from mariaimuf24.ravvedimento import Pagamento

pytest.importorskip("reportlab")
CASA = {"comune": "F604", "nome_comune": "Monteroni di Lecce", "categoria": "A/3", "rendita": 500, "descrizione": "Casa",
        "aliquota": D("10.6"), "aliquota_acconto": D("10.6")}


def risultato(*immobili, **altro):
    return calcola(caso_da_dati({"schema": 1, "anno": 2027, "contribuente": {"cognome": "ESEMPIO", "nome": "Niccolò"},
                                 "immobili": [CASA | i for i in immobili or [{}]]} | altro))


def leggi(percorso) -> str:
    pypdf = pytest.importorskip("pypdf")
    return " ".join(" ".join(p.extract_text().split()) for p in pypdf.PdfReader(percorso).pages)


def test_importi_scadenze_e_intestazione(tmp_path):
    f = tmp_path / "p.pdf"
    scrivi_prospetto(risultato(), f, "Studio di prova\nVia Inventata 1", oggi=date(2027, 5, 3))
    t = leggi(f)
    for atteso in ("Studio di prova", "Via Inventata 1", "ESEMPIO Niccolò", "Preparato il 03/05/2027", "890,40", "Monteroni di Lecce",
                   "Acconto: 445,00 euro entro il 16/06/2027.", "Saldo: 445,00 euro entro il 16/12/2027.", "3918 Altri fabbricati"):
        assert atteso in t, atteso
    assert "Questo versamento" not in t and "provvisorio" not in t and "indicata nel caso" not in t


def test_ravvedimento_e_gia_pagato(tmp_path):
    r = risultato(versamenti=[{"rata": "acconto", "comune": "F604", "tributo": "3918", "importo": D(200)}])
    f = tmp_path / "p.pdf"
    scrivi_prospetto(r, f, rata="acconto", come=Pagamento(date(2027, 7, 1)))
    t = leggi(f)
    # 245 euro, 15 giorni: sanzione 12,5% × 15/15 / 10 = 1,25% = 3,06; interessi 3,4% × 15/365 = 0,34
    for atteso in ("Da pagare il 01/07/2027: 248,00 euro.", "200,00", "15 giorni di ritardo", "3,06", "0,34"):
        assert atteso in t, atteso


def test_esente_e_riduzione_spiegate(tmp_path):
    f = tmp_path / "p.pdf"
    scrivi_prospetto(risultato({"uso": "abitazione_principale"}, {"uso": "concordato", "descrizione": "Affittata"}), f)
    t = leggi(f)
    assert "Imposta non dovuta" in t and "dovuto il 75%, canone concordato" in t


def test_saldo_provvisorio(tmp_path):
    casa = {k: v for k, v in CASA.items() if not k.startswith("aliquota")} | {"comune": "Z999", "nome_comune": "Paese"}
    (tmp_path / "Z999.toml").write_text('comune = "Paese"\n[2026]\nfonte = "delibera di prova"\naltri_fabbricati = 9.6\n', encoding="utf-8")
    r = calcola(caso_da_dati({"schema": 1, "anno": 2027, "immobili": [casa]}), tmp_path)
    scrivi_prospetto(r, tmp_path / "p.pdf")
    assert "Il saldo è provvisorio: le aliquote 2027 di Paese" in leggi(tmp_path / "p.pdf")
    assert "Paese 2026: delibera di prova" in leggi(tmp_path / "p.pdf")


def test_caratteri_strani_e_molti_immobili(tmp_path):
    f = tmp_path / "p.pdf"
    scrivi_prospetto(risultato(*({"descrizione": f"<b>Casa & orto</i> Łódź ć {n}"} for n in range(60))), f, "<Studio> & C.")
    t = leggi(f)
    assert "<Studio> & C." in t and "<b>Casa & orto</i>" in t and "pagina 3" in t


def test_non_sovrascrive(tmp_path):
    f = tmp_path / "p.pdf"
    f.write_bytes(b"prima")
    with pytest.raises(FileExistsError):
        scrivi_prospetto(risultato(), f)


def test_comando_archivio_e_intestazione(tmp_path, capsys):
    assert archivio.studio_ricordato() is None
    assert main(["clienti", "intestazione", "Studio di prova", " Via Inventata 1 "]) == 0
    assert archivio.studio_ricordato() == "Studio di prova\nVia Inventata 1"
    radice = archivio.scegli_archivio(tmp_path / "clienti")
    assert archivio.studio_ricordato()   # cambiare archivio non la cancella
    cartella = radice / "ESEMPIO Niccolo"
    cartella.mkdir()
    archivio.salva_caso(cartella / "2027.toml", {"schema": 1, "anno": 2027, "contribuente": {"cognome": "ESEMPIO"}, "immobili": [CASA]})
    assert main(["prospetto", str(cartella / "2027.toml")]) == 0
    [d] = [d for d in archivio.Cliente(cartella).documenti() if d.tipo == "prospetto"]
    assert "Studio di prova" in leggi(d.percorso) and "Prospetto salvato" in capsys.readouterr().out
    assert not [d for d in archivio.Cliente(cartella).documenti() if d.tipo == "F24"]
