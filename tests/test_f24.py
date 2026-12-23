"""Stampa dell'F24. I codici fiscali sono inventati e composti qui, perché nel progetto non se ne scrivono."""
import io
from datetime import date
from decimal import Decimal as D

import pytest

from mariaimuf24.calcolo import calcola
from mariaimuf24.caso import caso_da_dati
from mariaimuf24.cli import main
from mariaimuf24.errori import ErroreCaso
from mariaimuf24.f24 import carattere_di_controllo, note_di_stampa, righe_della_rata, scrivi_f24

CF = "SMPNTN50C25F604"
CF += carattere_di_controllo(CF)
PERSONA = {"codice_fiscale": CF, "cognome": "Esempio", "nome": "Niccolò", "sesso": "M",
           "data_nascita": date(1950, 3, 25), "comune_nascita": "Monteroni di Lecce", "provincia_nascita": "LE"}
CASA = {"comune": "F604", "categoria": "A/3", "rendita": 500, "aliquota": D("10.6"), "aliquota_acconto": D("10.6")}


def risultato(*immobili, persona=PERSONA):
    return calcola(caso_da_dati({"schema": 1, "anno": 2027, "contribuente": dict(persona),
                                 "immobili": [CASA | i for i in immobili or [{}]]}))


def parole(percorso):
    pypdf = pytest.importorskip("pypdf")
    return [p.extract_text().split() for p in pypdf.PdfReader(io.BytesIO(percorso.read_bytes())).pages]


def test_carattere_di_controllo():
    assert carattere_di_controllo("RSSMRA80A01H501") == "U"  # esempio di scuola, noto


@pytest.mark.parametrize("rata, importo", [("acconto", "445"), ("saldo", "445"), ("unica", "890")])
def test_contenuto_nelle_due_copie(tmp_path, rata, importo):
    pytest.importorskip("reportlab")
    f = tmp_path / "f24.pdf"
    assert scrivi_f24(risultato(), rata, f) == 1
    [pagina] = parole(f)
    for atteso in ("ESEMPIO", "NICCOLÒ", "3918", "2027"):
        assert pagina.count(atteso) == 2, atteso
    assert pagina.count(importo) == 4  # riga e saldo finale, per due copie
    assert pagina.count("X") == (4 if rata == "unica" else 2)


def test_non_sovrascrive(tmp_path):
    pytest.importorskip("reportlab")
    f = tmp_path / "f24.pdf"
    f.write_bytes(b"prima")
    with pytest.raises(FileExistsError):
        scrivi_f24(risultato(), "saldo", f)
    assert f.read_bytes() == b"prima"


def test_piu_fogli(tmp_path):
    pytest.importorskip("reportlab")
    f = tmp_path / "f24.pdf"
    assert scrivi_f24(risultato(*({"comune": f"A{n:03}"} for n in range(11))), "saldo", f) == 2
    prima, seconda = parole(f)
    assert prima.count("4450") == 2 and seconda.count("445") == 4  # ogni foglio ha il suo saldo finale


def test_numero_immobili_e_detrazione():
    venduta, comprata = {"al": date(2027, 3, 31)}, {"dal": date(2027, 9, 1)}
    r = risultato(venduta, comprata)
    assert [righe_della_rata(r, x)[0]["immobili"] for x in ("acconto", "saldo")] == [1, 2]
    # Un immobile che a metà anno cambia codice tributo compare in entrambe le righe.
    r = risultato(venduta, {"categoria": "D/8", "dal": date(2027, 4, 1), "stesso_immobile": True})
    assert {x.tributo: x.immobili for x in r.f24} == {"3918": 1, "3925": 1, "3930": 1}
    r = risultato({"categoria": "A/8", "uso": "abitazione_principale", "rendita": 1500,
                   "aliquota": D(6), "aliquota_acconto": D(6)})
    assert [righe_della_rata(r, x)[0]["detrazione"] for x in ("acconto", "saldo", "unica")] == [100, 100, 200]


@pytest.mark.parametrize("cambio, parola", [
    ({"codice_fiscale": ""}, "codice_fiscale"), ({"codice_fiscale": CF[:15] + "0"}, "non è valido"),
    ({"codice_fiscale": "12345678901"}, "non è valido"), ({"cognome": ""}, "cognome"),
    ({"cognome": "LUNGHISSIMO " * 12}, "troppo lungo"), ({"provincia_nascita": "Lecce"}, "sigla"),
    ({"data_nascita": "marzo 1950"}, "data_nascita"), ({"cognome": "Иванов"}, "latine")])
def test_dati_sbagliati(tmp_path, cambio, parola):
    pytest.importorskip("reportlab")
    with pytest.raises(ErroreCaso, match=parola):
        scrivi_f24(risultato(persona=PERSONA | cambio), "saldo", tmp_path / "f24.pdf")
    assert not list(tmp_path.iterdir())


def test_nulla_da_versare():
    with pytest.raises(ErroreCaso, match="nulla"):
        righe_della_rata(risultato({"dal": date(2027, 9, 1)}), "acconto")


def test_scadenza_passata():
    r = risultato()
    assert any("ravvedimento" in n for n in note_di_stampa(r, "acconto", date(2027, 6, 17)))
    assert not any("ravvedimento" in n for n in note_di_stampa(r, "acconto", date(2027, 6, 16)))
    assert not any("ravvedimento" in n for n in note_di_stampa(r, "saldo", date(2027, 6, 17)))


def test_comando_e_server(tmp_path, capsys):
    pytest.importorskip("reportlab")
    caso = tmp_path / "caso.toml"
    caso.write_text(f'schema = 1\nanno = 2027\n[contribuente]\ncodice_fiscale = "{CF}"\ncognome = "Esempio"\n[[immobili]]\n'
                    'comune = "F604"\ncategoria = "A/3"\nrendita = 500\naliquota = 10.6\naliquota_acconto = 10.6\n',
                    encoding="utf-8")
    assert main(["f24", str(caso), "--rata", "acconto"]) == 0
    assert (tmp_path / "caso_F24_2027_acconto.pdf").is_file() and "Firmare" in capsys.readouterr().out
    pytest.importorskip("mcp")
    from mariaimuf24.server_mcp import stampa_f24

    testo = stampa_f24(str(caso), str(tmp_path / "ia.pdf"), "saldo")
    assert "445 euro" in testo and "ESEMPIO" not in testo.upper() and CF not in testo
    assert stampa_f24(str(caso), str(tmp_path / "ia.pdf"), "saldo").startswith("Errore: Il file esiste già")
