"""Crea il file .msi per installare mariaIMUF24 su un altro PC Windows, senza Python e senza essere amministratore.

    python -m venv ambiente
    ambiente\\Scripts\\python -m pip install "cx_Freeze>=8" ".[pdf,gui]"
    ambiente\\Scripts\\python installatore\\crea_msi.py CARTELLA_DI_USCITA

L'installazione è per il solo utente, in %LOCALAPPDATA%\\Programs\\mariaIMUF24, con le icone sul desktop e nel menu Start.
Una versione nuova sostituisce la vecchia. Togliendo il programma l'archivio dei clienti resta dov'è.
"""
import os
import sys
import tempfile
from pathlib import Path

from cx_Freeze import Executable, setup
from cx_Freeze.command.bdist_msi import bdist_msi

from mariaimuf24 import NOME, __version__

RADICE = Path(__file__).resolve().parents[1]
ICONA = RADICE / "src" / "mariaimuf24" / "dati" / "icona.ico"
CODICE = "{6F3B1C52-8E0D-4B7A-9A64-2D7C5E1F0A93}"   # riconosce le versioni precedenti: non cambiarlo mai
DIALOGHI = ("PrepareDlg", "SelectDirectoryDlg", "LicenseAgreementDlg", "MaintenanceTypeDlg", "ProgressDlg")


class InstallatoreSemplice(bdist_msi):
    """Nessuna domanda: Windows mostra la barra di avanzamento nella sua lingua, poi si apre il programma."""

    def add_ui(self):
        pass

    def add_config(self):
        super().add_config()
        for nome in DIALOGHI:
            self._sql(f"DELETE FROM `InstallUISequence` WHERE `Action`='{nome}'")
        self._sql("DELETE FROM `Property` WHERE `Property`='ErrorDialog'")
        # 34 + 64 + 128: avvia un programma dalla sua cartella senza aspettare che finisca.
        self._sql(f"INSERT INTO `CustomAction` (`Action`,`Type`,`Source`,`Target`) "
                  f"VALUES ('A_APRI', 226, 'TARGETDIR', '\"[TARGETDIR]{NOME}.exe\"')")
        self._sql("INSERT INTO `InstallUISequence` (`Action`,`Condition`,`Sequence`) VALUES ('A_APRI', 'NOT Installed', 1301)")

    def _sql(self, testo):
        vista = self.db.OpenView(testo)
        vista.Execute(None)
        vista.Close()


def main() -> int:
    uscita = Path(sys.argv[1] if len(sys.argv) > 1 else RADICE / "dist").resolve()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as lavoro:
        lavoro = Path(lavoro)
        (lavoro / "avvio_finestra.py").write_text("from mariaimuf24.finestra import main\nraise SystemExit(main())\n", "utf-8")
        (lavoro / "avvio_comandi.py").write_text("from mariaimuf24.cli import main\nraise SystemExit(main())\n", "utf-8")
        os.chdir(lavoro)  # così non si legge pyproject.toml
        finestra = f"[TARGETDIR]{NOME}.exe"
        icone = [(f"S_{dove}", dove, NOME, "TARGETDIR", finestra, None, None, None, None, None, None, "TARGETDIR")
                 for dove in ("DesktopFolder", "ProgramMenuFolder")]
        setup(
            name=NOME, version=__version__, description="Calcolo dell'IMU e stampa dell'F24", author="Riccardo Centonze",
            url="https://github.com/rootsfarmer/mariaIMUF24", script_args=["bdist_msi"],
            cmdclass={"bdist_msi": InstallatoreSemplice},
            executables=[
                Executable("avvio_finestra.py", base="gui", target_name=NOME, icon=str(ICONA)),
                Executable("avvio_comandi.py", target_name="mariaimuf24-comandi", icon=str(ICONA)),
            ],
            options={
                "build_exe": {
                    "build_exe": str(lavoro / "programma"), "packages": ["mariaimuf24", "reportlab.pdfbase", "reportlab.platypus", "reportlab.lib"],
                    "excludes": ["tkinter", "unittest", "test", "mcp", "pytest", "setuptools", "pip"],
                    "include_files": [(str(RADICE / n), n) for n in ("LICENSE", "AUTORI.md", "README.md")],
                    "include_msvcr": True, "optimize": 0},
                "bdist_msi": {
                    "bdist_dir": str(lavoro / "msi"), "dist_dir": str(uscita), "output_name": f"Installa {NOME} {__version__}.msi",
                    "upgrade_code": CODICE, "all_users": False, "install_icon": str(ICONA),
                    "initial_target_dir": rf"[LocalAppDataFolder]Programs\{NOME}", "data": {"Shortcut": icone},
                    "summary_data": {"author": "Riccardo Centonze", "comments": "Programma libero, GPL-3.0"}},
            })
        os.chdir(RADICE)
    print(f"Creato: {uscita / f'Installa {NOME} {__version__}.msi'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
