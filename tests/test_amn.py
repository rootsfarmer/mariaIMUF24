"""Lettura dei vecchi .amn, con file creati qui e dati inventati."""
import json
import tomllib
from decimal import Decimal as D

import pytest

from mariaimuf24.amn import caso_da_amn, codifica_riga, confronta, decodifica_riga, leggi_amn
from mariaimuf24.calcolo import calcola
from mariaimuf24.caso import caso_da_dati, in_toml
from mariaimuf24.cli import main
from mariaimuf24.errori import ErroreCaso

TESTA = "1|0|amministrazionicomunali.it|CODICEFINTO|ESEMPIO|Nicolò \"Nino\"|LECCE|LE|M|01/02/1950|x|2022-05-30|"


def nuovo(**altro):
    j = {"cod_cat_munic": "F604", "nome_comune": "MONTERONI DI LECCE", "categoria": "3", "rendita_a": "500",
         "percentuale_a": "50", "mesi_possesso_a": 12, "mesi_1_1_a": 6, "mesi_2_2_a": 6, "aliquota": "10.6",
         "storico_a": 1, "esente_imu": 0, "imposta_netta": "445.2", "ddinit_a": "2021-01-01", "rif_immp": "via Prova"}
    return "1#|#" + json.dumps(j | altro) + "#|#100"


def vecchio(mesi="12", storico="1", imposta="445.2", secondo=()):
    c = ["0"] * 70
    c[0], c[8], c[9], c[11], c[66] = "2019", "F604", "MONTERONI DI LECCE", "3", ""
    c[18], c[21], c[22], c[68] = "500", "50", mesi, storico
    for k, v in zip((43, 46, 47), secondo):
        c[k] = v
    return "1#|#" + "|".join(c) + f"#|#10.6|{imposta}|0"


def scrivi(cartella, *righe, anno=2022, testa=TESTA):
    f = cartella / "prova.amn"
    righe = [("zz", testa)] + [("it", r) for r in righe] + [("cc", f"1|F604|3918|16/06/{anno}|16/12/{anno}|0")]
    f.write_text("\r\n".join(codifica_riga(*r) for r in righe), encoding="ascii")
    return f


def test_codifica_e_decodifica():
    testo = "Prova àèìòù 0123456789 |#{}"
    assert decodifica_riga(codifica_riga("it", testo)) == ("it", testo)


def test_formato_nuovo_fino_all_f24(tmp_path):
    f = leggi_amn(scrivi(tmp_path, nuovo(), nuovo(storico_a=3, imposta_netta="222.6")))
    assert confronta(f) == [(D("445.20"), D("445.2")), (D("222.60"), D("222.6"))]
    dati, note = caso_da_amn(f)
    assert dati["anno"] == 2022  # dalle scadenze, non dalla data rimasta nell'immobile
    r = calcola(caso_da_dati(tomllib.loads(in_toml(dati, note), parse_float=D)))
    assert r.f24[0].annua == D("667.80")
    assert r.caso.contribuente["nome"] == 'Nicolò "Nino"'


def test_formato_vecchio_con_due_periodi(tmp_path):
    # Primo periodo 50% per 6 mesi = 222,60. Secondo periodo 100% per 6 mesi = 445,20.
    f = leggi_amn(scrivi(tmp_path, vecchio("6", imposta="667.8", secondo=("500", "100", "6")), anno=2019))
    assert confronta(f) == [(D("667.80"), D("667.8"))]
    with pytest.raises(ErroreCaso, match="--anno"):
        caso_da_amn(f)
    dati, note = caso_da_amn(f, 2027)
    assert len(dati["immobili"]) == 1 and dati["immobili"][0]["quota"] == 100
    assert "aliquota" not in dati["immobili"][0] and any("visura" in n for n in note)


def test_mesi_incompleti_da_completare(tmp_path):
    dati, note = caso_da_amn(leggi_amn(scrivi(tmp_path, nuovo(mesi_possesso_a=8, imposta_netta="296.8"))))
    with pytest.raises(ErroreCaso, match="dal"):
        caso_da_dati(tomllib.loads(in_toml(dati, note), parse_float=D))


@pytest.mark.parametrize("contenuto", [b"", b"\x00\x00\x00", b"zzqqqqqqq", "zzàà".encode(), b"itzz!!"])
def test_file_danneggiati(tmp_path, contenuto):
    f = tmp_path / "rotto.amn"
    f.write_bytes(contenuto)
    with pytest.raises(ErroreCaso):
        leggi_amn(f)


def test_importa_non_tocca_l_originale_e_non_sovrascrive(tmp_path, capsys):
    f = scrivi(tmp_path, nuovo())
    prima, uscita = f.read_bytes(), tmp_path / "caso.toml"
    assert main(["importa", str(f), "-o", str(uscita), "--anno", "2027"]) == 0
    testo = uscita.read_text(encoding="utf-8")
    assert main(["importa", str(f), "-o", str(uscita)]) == 2
    assert uscita.read_text(encoding="utf-8") == testo and f.read_bytes() == prima


def test_verifica_archivio_senza_nomi(tmp_path, capsys):
    scrivi(tmp_path, nuovo(imposta_netta="1"))
    assert main(["verifica-archivio", str(tmp_path)]) == 0
    uscita = capsys.readouterr().out
    assert "diversi" in uscita and "prova.amn" not in uscita
