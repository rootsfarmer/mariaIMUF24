"""Le prove non devono leggere né cambiare l'archivio vero di chi le esegue."""
import pytest

from mariaimuf24 import archivio


@pytest.fixture(autouse=True)
def impostazioni_di_prova(tmp_path_factory, monkeypatch):
    monkeypatch.setattr(archivio, "IMPOSTAZIONI", tmp_path_factory.mktemp("impostazioni") / "prova.toml")
