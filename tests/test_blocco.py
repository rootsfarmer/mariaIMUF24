"""Anno nuovo per tutti i clienti insieme. Solo dati inventati."""
import csv
import os

import pytest
from test_amn import TESTA, nuovo, scrivi

from mariaimuf24 import archivio as arch
from mariaimuf24.blocco import CREATO, DA_COMPLETARE, PRESENTE, clienti_per_anno, rifai_per_anno
from mariaimuf24.cli import main
from mariaimuf24.errori import ErroreCaso


@pytest.fixture
def studio(tmp_path, monkeypatch):
    """Quattro clienti: due con un calcolo del 2026, uno fermo al 2025 e uno al 2022. Più un file rovinato."""
    monkeypatch.setattr(arch, "IMPOSTAZIONI", tmp_path / "impostazioni.toml")
    vecchi, clienti = tmp_path / "vecchi", tmp_path / "clienti"
    clienti.mkdir()
    for n, (nome, anno) in enumerate((("ALFA", 2024), ("ALFA", 2026), ("BETA", 2026), ("GAMMA", 2025), ("DELTA", 2022))):
        (vecchi / f"{n}").mkdir(parents=True)
        scrivi(vecchi / f"{n}", nuovo(), anno=anno, testa=TESTA.replace("ESEMPIO", nome))
    (vecchi / "rovinato.amn").write_text("non è un file del sito", encoding="utf-8")
    return vecchi, clienti


def foto(cartella):
    return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in cartella.rglob("*") if p.is_file()}


def test_quanti_clienti_per_anno(studio):
    vecchi, clienti = studio
    assert clienti_per_anno(clienti, 2027, vecchi) == {2026: 2, 2025: 1, 2022: 1}
    assert clienti_per_anno(clienti, 2026, vecchi) == {2025: 1, 2024: 1, 2022: 1}   # conta solo gli anni prima
    assert not list(clienti.iterdir())                                             # per contare non copia niente
    arch.importa_archivio(vecchi, clienti)
    assert clienti_per_anno(clienti, 2027, vecchi) == clienti_per_anno(clienti, 2027) == {2026: 2, 2025: 1, 2022: 1}


def test_tutti_in_una_volta(studio):
    vecchi, clienti = studio
    prima = foto(vecchi)
    b = rifai_per_anno(clienti, 2027, 2026, vecchi)
    assert foto(vecchi) == prima
    assert [r.cliente.nome.split()[0] for r in b.righe] == ["ALFA", "BETA"] and b.nuovi() == 2 and len(b.non_letti) == 1
    assert [c.nome.split()[0] for c in arch.cerca_clienti(clienti)] == ["ALFA", "BETA"]   # gli altri non si importano
    for r in b.righe:
        assert r.esito == CREATO and r.provvisorio and r.acconto and r.saldo and r.percorso.name == "2027.toml"
        assert sorted(d.tipo for d in r.cliente.documenti() if d.anno == 2027) == ["amn", "calcolo", "caso"]
    righe = list(csv.reader(b.elenco.open(encoding="utf-8-sig", newline=""), delimiter=";"))
    assert len(righe) == 4 and righe[1][2:6] == ["Creato", str(b.righe[0].acconto), str(b.righe[0].saldo), "sì"]
    assert righe[3][2] == "Vecchio file non letto"

    fatti = foto(clienti)
    ancora = rifai_per_anno(clienti, 2027, 2025, vecchi, amn=False)
    assert [r.esito for r in ancora.righe] == [CREATO, PRESENTE, PRESENTE] and ancora.nuovi() == 1
    assert {p: x for p, x in foto(clienti).items() if p in fatti} == fatti                # niente sovrascritto
    assert {d.tipo for d in ancora.righe[0].cliente.documenti() if d.anno == 2027} == {"caso", "calcolo"}


def test_aliquota_che_manca(studio):
    """Comune fuori tabella: vale l'aliquota del vecchio file se è dell'anno prima, altrimenti il caso resta da completare."""
    vecchi, clienti = studio
    for n, (nome, anno) in enumerate((("ALFA", 2024), ("ALFA", 2026), ("BETA", 2026), ("GAMMA", 2025))):
        scrivi(vecchi / f"{n}", nuovo(cod_cat_munic="A001"), anno=anno, testa=TESTA.replace("ESEMPIO", nome))
    b = rifai_per_anno(clienti, 2027, 2025, vecchi)
    assert [(r.cliente.nome.split()[0], r.esito) for r in b.righe] == [("GAMMA", DA_COMPLETARE), ("ALFA", CREATO), ("BETA", CREATO)]
    assert "manca l'aliquota" in b.righe[0].note[0] and b.righe[0].percorso.exists() and b.righe[0].acconto is None
    assert any("ripresa dal vecchio calcolo" in n for n in b.righe[1].note)


def test_un_errore_non_ferma_gli_altri(studio):
    vecchi, clienti = studio
    arch.importa_archivio(vecchi, clienti)
    (arch.cerca_clienti(clienti, "alfa")[0].cartella / "2027.toml").write_text("rotto = [", encoding="utf-8")
    b = rifai_per_anno(clienti, 2027, 2026)
    assert [r.esito for r in b.righe] == [DA_COMPLETARE, CREATO]
    with pytest.raises(ErroreCaso, match="dopo"):
        rifai_per_anno(clienti, 2027, 2027)
    assert not rifai_per_anno(clienti, 2020, 2019).righe


def test_cartella_ricordata(studio):
    vecchi, clienti = studio
    assert arch.vecchi_ricordati() is None
    arch.scegli_archivio(clienti)
    arch.ricorda_vecchi(vecchi)
    arch.scegli_archivio(clienti)
    assert arch.vecchi_ricordati() == vecchi.resolve() and arch.archivio_scelto() == clienti.resolve()
    os.rename(vecchi, vecchi.with_name("spostata"))
    assert arch.vecchi_ricordati() is None


def test_comando_e_strumento_senza_nomi(studio, capsys):
    vecchi, clienti = studio
    assert main(["clienti", "--archivio", str(clienti), "rifai-tutti", "2027", "--da", str(vecchi)]) == 0
    testo = capsys.readouterr().out
    assert "creati adesso: 2" in testo and "ALFA" not in testo
    pytest.importorskip("mcp")
    from mariaimuf24.server_mcp import prepara_tutti
    assert prepara_tutti(2027).startswith("Errore")
    arch.scegli_archivio(clienti)
    testo = prepara_tutti(2027, 2022, str(vecchi))
    assert "creati adesso: 2" in testo and "C'era già: 2" in testo and "DELTA" not in testo
