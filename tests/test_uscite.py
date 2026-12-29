"""Riga di comando, resoconti anonimi e server per le IA."""
import json
from pathlib import Path

import pytest

from mariaimuf24.cli import main

ESEMPI = sorted((Path(__file__).parent.parent / "esempi").glob("[!f]*.toml"))


@pytest.mark.parametrize("esempio", ESEMPI, ids=lambda p: p.name)
def test_esempi_e_dedica(esempio, capsys):
    assert main(["calcola", str(esempio)]) == 0
    testo = capsys.readouterr().out
    assert testo.count("dedicato a Maria Linciano") == 2 and "ESEMPIO" in testo


def test_anonimo(capsys):
    for formato in ([], ["--json"]):
        assert main(["calcola", str(ESEMPI[0]), "--anonimo", *formato]) == 0
        testo = capsys.readouterr().out
        assert "ESEMPIO" not in testo and "Garage" not in testo and "F604" in testo


def test_salva_senza_sovrascrivere(tmp_path, capsys):
    f = tmp_path / "calcolo.json"
    assert main(["calcola", str(ESEMPI[0]), "--salva", str(f)]) == 0
    assert json.loads(f.read_text(encoding="utf-8"))["anno"] == 2022
    assert main(["calcola", str(ESEMPI[0]), "--salva", str(f)]) == 2


def test_errore_anonimo_senza_percorso(tmp_path, capsys):
    assert main(["calcola", str(tmp_path / "ROSSI_MARIO.toml"), "--anonimo"]) == 2
    assert "ROSSI" not in capsys.readouterr().err


def test_server_per_le_ia(tmp_path):
    pytest.importorskip("mcp")
    from mariaimuf24.server_mcp import calcola_imu

    r = json.loads(calcola_imu(str(ESEMPI[0])))
    assert r["contribuente"] is None and r["f24"]
    assert "ROSSI" not in calcola_imu(str(tmp_path / "ROSSI.toml"))
