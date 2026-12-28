"""Archivio dei clienti: importazione, ricerca, anno nuovo, versioni. Solo dati inventati."""
import os
import tomllib
from datetime import date
from decimal import Decimal as D

import pytest
from test_amn import TESTA, nuovo, scrivi

from mariaimuf24 import archivio as arch
from mariaimuf24.calcolo import calcola
from mariaimuf24.caso import leggi_caso, porta_ad_anno
from mariaimuf24.cli import main
from mariaimuf24.errori import ErroreCaso

PARTITA_IVA = "01234567897"


@pytest.fixture
def studio(tmp_path):
    """Vecchia cartella con tre calcoli di due clienti e un file rovinato; archivio nuovo vuoto."""
    vecchi, clienti = tmp_path / "vecchi", tmp_path / "clienti"
    clienti.mkdir()
    for nome, anno, testa in (("a", 2022, TESTA), ("b", 2024, TESTA),
                              ("c", 2023, TESTA.replace("CODICEFINTO", PARTITA_IVA).replace("ESEMPIO", "D'ESEMPIO"))):
        (vecchi / nome).mkdir(parents=True)
        os.utime(scrivi(vecchi / nome, nuovo(), anno=anno, testa=testa), (1_600_000_000, 1_600_000_000))
    (vecchi / "rovinato.amn").write_text("non è un file del sito", encoding="utf-8")
    return vecchi, clienti


def test_importa_senza_toccare_gli_originali(studio):
    vecchi, clienti = studio
    prima = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in vecchi.rglob("*.amn")}
    esito = arch.importa_archivio(vecchi, clienti)
    assert (esito.copiati, esito.presenti, len(esito.non_letti)) == (3, 0, 1)
    assert prima == {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in vecchi.rglob("*.amn")}
    primo, secondo = arch.cerca_clienti(clienti)
    assert (primo.nome, primo.codice_fiscale) == ("D'ESEMPIO NICOLÒ NINO", PARTITA_IVA)
    assert (secondo.nome, secondo.codice_fiscale) == ("ESEMPIO NICOLÒ NINO", "")
    assert [(d.anno, d.tipo) for d in secondo.documenti()] == [(2024, "vecchio sito"), (2022, "vecchio sito")]
    assert secondo.documenti()[0].percorso.stat().st_mtime == 1_600_000_000
    esito = arch.importa_archivio(vecchi, clienti)
    assert (esito.copiati, esito.presenti) == (0, 3)


def test_calcolo_senza_nome_sotto_la_sua_cartella(studio):
    vecchi, clienti = studio
    (vecchi / "Verdi casa al mare").mkdir()
    scrivi(vecchi / "Verdi casa al mare", nuovo(), testa="1|0|amministrazionicomunali.it|||||||||")
    assert arch.importa_archivio(vecchi, clienti).copiati == 4
    assert [c.nome for c in arch.cerca_clienti(clienti, "verdi")] == ["VERDI CASA AL MARE"]


def test_importa_solo_da_cartelle_separate(studio):
    vecchi, _ = studio
    with pytest.raises(ErroreCaso, match="separati"):
        arch.importa_archivio(vecchi, vecchi / "a")
    with pytest.raises(ErroreCaso, match="separati"):
        arch.importa_archivio(vecchi / "a", vecchi)


def test_ricerca_senza_accenti_e_per_codice(studio):
    vecchi, clienti = studio
    arch.importa_archivio(vecchi, clienti)
    (clienti / "_aliquote").mkdir()
    assert len(arch.cerca_clienti(clienti)) == 2
    assert len(arch.cerca_clienti(clienti, "nicolo esempio")) == 2
    assert [c.codice_fiscale for c in arch.cerca_clienti(clienti, "01234")] == [PARTITA_IVA]


def test_stesso_codice_fiscale_stesso_cliente(tmp_path):
    a = arch.cartella_cliente(tmp_path, {"cognome": "ROSSI", "nome": "ANNA", "codice_fiscale": PARTITA_IVA})
    b = arch.cartella_cliente(tmp_path, {"cognome": "Rossi", "nome": "Anna Maria", "codice_fiscale": f" {PARTITA_IVA}"})
    c = arch.cartella_cliente(tmp_path, {"cognome": "Rossi", "nome": "Anna"})
    assert a == b != c and len(arch.cerca_clienti(tmp_path)) == 2
    assert arch.cartella_cliente(tmp_path, {"cognome": "../..\\x:*?"}).cartella.parent == tmp_path
    with pytest.raises(ErroreCaso, match="cognome"):
        arch.cartella_cliente(tmp_path, {})


def test_anno_nuovo_dal_vecchio_file_e_poi_dal_caso(studio):
    vecchi, clienti = studio
    arch.importa_archivio(vecchi, clienti)
    cliente = arch.cerca_clienti(clienti)[1]
    percorso, note = arch.anno_nuovo(cliente, 2027)
    dati, lette = arch.leggi_dati(percorso)
    assert percorso.name == "2027.toml" and dati["anno"] == 2027 and "aliquota" not in dati["immobili"][0]
    assert lette == [" ".join(n.split()) for n in note]
    with pytest.raises(ErroreCaso, match="c'è già"):
        arch.anno_nuovo(cliente, 2027)
    dati["immobili"][0] |= {"categoria": "A/3", "aliquota": D("10.6")}
    arch.salva_caso(percorso, dati, [], percorso.stat().st_mtime_ns)
    dopo, _ = arch.leggi_dati(arch.anno_nuovo(cliente, 2028)[0])
    assert dopo["immobili"][0]["categoria"] == "A/3" and dopo["immobili"][0]["aliquota_acconto"] == D("10.6")
    with pytest.raises(ErroreCaso, match="nessun calcolo"):
        arch.anno_nuovo(cliente, 2021)


def test_avvisa_se_ci_sono_piu_file_dello_stesso_anno(tmp_path):
    vecchi, clienti = tmp_path / "v", tmp_path / "c"
    for nome, rendita in (("a", "500"), ("b", "600")):
        (vecchi / nome).mkdir(parents=True)
        scrivi(vecchi / nome, nuovo(rendita_a=rendita))
    clienti.mkdir()
    arch.importa_archivio(vecchi, clienti)
    _, note = arch.anno_nuovo(arch.cerca_clienti(clienti)[0], 2027)
    assert "2 file dello stesso anno" in note[0]


CASA = {"comune": "F604", "categoria": "A/3", "rendita": D(500), "descrizione": "Casa"}


@pytest.mark.parametrize("periodo, riportato", [
    ({}, True), ({"dal": date(2026, 5, 1)}, True), ({"al": date(2026, 12, 31)}, True), ({"al": date(2026, 9, 30)}, False),
    ({"mesi_acconto": 6, "mesi_saldo": 0}, False), ({"mesi_acconto": 0, "mesi_saldo": 4}, True)])
def test_porta_ad_anno_solo_cio_che_resta(periodo, riportato):
    dati = {"schema": 1, "anno": 2026, "immobili": [CASA | periodo, CASA | {"descrizione": "Altra"}]}
    dopo, note = porta_ad_anno(dati, 2027)
    assert [i["descrizione"] for i in dopo["immobili"]] == (["Casa", "Altra"] if riportato else ["Altra"])
    assert not {"dal", "al", "mesi_acconto", "mesi_saldo"} & set(dopo["immobili"][0])
    assert any("Casa" in n for n in note) != riportato


def test_porta_ad_anno_ultimo_periodo_e_aliquote():
    righe = [CASA | {"quota": D(50), "al": date(2026, 4, 30), "aliquota": D(9)},
             CASA | {"quota": D(100), "dal": date(2026, 5, 1), "stesso_immobile": True, "aliquota": D(9)}]
    dati = {"schema": 1, "anno": 2026, "immobili": righe}
    dopo, _ = porta_ad_anno(dati, 2027)
    assert dopo["immobili"] == [CASA | {"quota": D(100), "aliquota_acconto": D(9)}]
    assert "aliquota_acconto" not in porta_ad_anno(dati, 2028)[0]["immobili"][0]
    assert righe[1]["aliquota"] == D(9)  # i dati di partenza non cambiano
    with pytest.raises(ErroreCaso, match="nessun immobile"):
        porta_ad_anno({"schema": 1, "anno": 2026, "immobili": righe[:1]}, 2027)
    with pytest.raises(ErroreCaso, match="dopo"):
        porta_ad_anno(dati, 2026)


def test_salva_conserva_la_versione_di_prima(tmp_path):
    dati = {"schema": 1, "anno": 2027, "contribuente": {"cognome": "ESEMPIO"}, "immobili": [CASA]}
    f = tmp_path / "2027.toml"
    ora = arch.salva_caso(f, dati, ["una nota"])
    prima = f.read_bytes()
    assert arch.salva_caso(f, dati, ["una nota"], ora) == ora and not (tmp_path / "versioni").exists()
    with pytest.raises(ErroreCaso, match="esiste già"):
        arch.salva_caso(f, dati)
    dati["immobili"] = [CASA | {"rendita": D(700)}]
    arch.salva_caso(f, dati, [], ora)
    assert tomllib.loads(f.read_text(encoding="utf-8"))["immobili"][0]["rendita"] == 700
    assert [p.read_bytes() for p in (tmp_path / "versioni").iterdir()] == [prima]
    os.utime(f, ns=(1, 1))
    with pytest.raises(ErroreCaso, match="altro computer"):
        arch.salva_caso(f, dati, [], ora)
    dati["immobili"] = [CASA | {"rendita": -1}]
    with pytest.raises(ErroreCaso):
        arch.salva_caso(f, dati, [], f.stat().st_mtime_ns)
    assert not list(tmp_path.glob(".*.tmp"))


def test_comandi_e_calcoli_conservati(studio, capsys):
    pytest.importorskip("reportlab")
    vecchi, clienti = studio
    assert main(["clienti", "cerca"]) == 2  # archivio non ancora scelto
    assert main(["clienti", "scegli", str(clienti)]) == 0
    assert main(["clienti", "importa", str(vecchi)]) == 0
    assert main(["clienti", "anno-nuovo", "2027", "nicolò"]) == 2  # sono due clienti
    assert main(["clienti", "anno-nuovo", "2027", PARTITA_IVA]) == 0
    capsys.readouterr()
    cliente = arch.cerca_clienti(clienti, PARTITA_IVA)[0]
    caso = cliente.cartella / "2027.toml"
    (clienti / "_aliquote").mkdir()
    (clienti / "_aliquote" / "F604.toml").write_text('[2026]\nfonte = "inventata"\naltri_fabbricati = 9\n', encoding="utf-8")
    assert calcola(leggi_caso(caso), arch.aliquote_dello_studio()).righe[0].aliquota.per_mille == 9
    assert main(["calcola", str(caso)]) == main(["calcola", str(caso)]) == 0
    assert [d.tipo for d in cliente.documenti()].count("calcolo") == 1  # il secondo è identico
    assert main(["f24", str(caso), "--rata", "acconto", "--pagamento", "16/06/2027"]) == 0
    assert [d.tipo for d in cliente.documenti()] == ["caso", "calcolo", "F24", "vecchio sito"]


def test_archivio_fuori_dal_programma(tmp_path):
    with pytest.raises(ErroreCaso, match="fuori"):
        arch.scegli_archivio(arch.Path(arch.__file__).parents[2] / "clienti_di_prova")
    scelto = arch.scegli_archivio(tmp_path / "l'archivio nuovo")
    assert arch.archivio_scelto() == scelto and scelto.is_dir()


def test_strumenti_per_le_ia(studio):
    pytest.importorskip("mcp")
    from mariaimuf24.server_mcp import cerca_cliente, prepara_anno

    vecchi, clienti = studio
    assert cerca_cliente("esempio").startswith("Errore")
    arch.scegli_archivio(clienti)
    arch.importa_archivio(vecchi, clienti)
    assert "Clienti trovati: 2" in cerca_cliente("esempio") and cerca_cliente("es").startswith("Errore")
    assert prepara_anno("esempio", 2027).startswith("Errore") and "2027.toml" in prepara_anno(PARTITA_IVA, 2027)
