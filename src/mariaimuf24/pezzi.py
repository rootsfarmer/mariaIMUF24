"""Colori, stile e piccoli pezzi usati da tutte le schede della finestra."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from .norme import CARTELLA

BLU, NOTTE, ARANCIO, GIALLO, CREMA, GHIACCIO = "#1C3768", "#13284E", "#E8811A", "#F5B731", "#FFF4DC", "#EDF1F7"
TESTO, TENUE, LINEA, ROSSO = "#1D2433", "#525D73", "#CBD3E1", "#A32020"
SPUNTA = (CARTELLA / "spunta.png").as_posix()
STILE = f"""
* {{ font-size: 14px; color: {TESTO}; }}
QMainWindow, QDialog, #pagina, QScrollArea, #modulo {{ background: #F8F9FD; }}
#testata {{ background: {BLU}; }}
#testata QPushButton {{ background: transparent; color: white; border: 2px solid transparent; border-radius: 8px;
    padding: 9px 18px; font-size: 16px; font-weight: 600; }}
#testata QPushButton:hover, #testata QPushButton:focus {{ border-color: {GIALLO}; }}
#testata QPushButton:checked {{ background: {GIALLO}; color: {NOTTE}; }}
#titolo {{ font-size: 20px; font-weight: 700; color: {BLU}; }}
#sezione {{ font-size: 15px; font-weight: 700; color: {BLU}; }}
#tenue {{ color: {TENUE}; }} #errore {{ color: {ROSSO}; font-weight: 600; }}
#crema {{ background: {CREMA}; border-radius: 12px; }} #crema QScrollArea, #crema QLabel {{ background: {CREMA}; }}
#totale {{ font-size: 32px; font-weight: 800; color: {BLU}; }}
#note {{ background: {GHIACCIO}; border-radius: 8px; }} #note QScrollArea, #note QLabel {{ background: {GHIACCIO}; }}
QPushButton {{ background: white; border: 1px solid {LINEA}; border-radius: 7px; padding: 7px 14px; }}
QPushButton:hover, QPushButton:focus {{ border-color: {BLU}; }}
QPushButton:disabled {{ color: #8A93A5; background: {GHIACCIO}; }}
QPushButton#principale {{ background: {ARANCIO}; border-color: {ARANCIO}; color: {NOTTE}; font-weight: 700; font-size: 16px;
    padding: 10px 22px; }}
QPushButton#principale:hover, QPushButton#principale:focus {{ border: 2px solid {NOTTE}; padding: 9px 21px; }}
QPushButton#principale:disabled {{ background: {LINEA}; border-color: {LINEA}; color: {TENUE}; }}
QLineEdit {{ background: white; border: 1px solid {LINEA}; border-radius: 6px; padding: 6px; min-height: 18px; }}
QLineEdit:focus {{ border: 2px solid {BLU}; padding: 5px; }}
QComboBox, QSpinBox {{ min-height: 30px; }} QComboBox QLineEdit, QSpinBox QLineEdit {{ border: 0; padding: 0; }}
QListWidget, QTableWidget {{ background: white; border: 1px solid {LINEA}; border-radius: 8px; outline: 0; gridline-color: {GHIACCIO}; }}
QListWidget::item {{ padding: 9px 8px; border-bottom: 1px solid {GHIACCIO}; }}
QListWidget::item:selected {{ background: {GHIACCIO}; color: {TESTO}; border-left: 4px solid {ARANCIO}; }}
QTableWidget::item {{ padding: 5px; }} QTableWidget::item:selected {{ background: {GHIACCIO}; color: {TESTO}; }}
QHeaderView::section {{ background: {GHIACCIO}; color: {TENUE}; border: 0; padding: 7px; }}
QStatusBar QLabel {{ color: {TENUE}; padding-right: 12px; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {TENUE}; border-radius: 3px; background: white; }}
QCheckBox::indicator:checked {{ background: {BLU}; image: url("{SPUNTA}"); }}
QLineEdit#casella {{ border: 0; border-radius: 0; padding: 0; min-height: 0; background: #FFFDF5; }}
QLineEdit#casella:focus, QPushButton#casella:focus {{ background: {CREMA}; border: 1px solid {ARANCIO}; }}
QPushButton#casella {{ border: 0; border-radius: 0; padding: 0; background: #FFFDF5; font-weight: 700; }}
QLabel#somma {{ color: {BLU}; font-weight: 700; background: white; }}
QCheckBox::indicator:focus {{ border: 2px solid {BLU}; }}
"""


def etichetta(testo="", nome="") -> QLabel:
    e = QLabel(testo, objectName=nome)
    e.setTextFormat(Qt.TextFormat.PlainText)
    e.setWordWrap(True)
    e.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return e


def pulsante(testo, azione, spiegazione="", principale=False) -> QPushButton:
    b = QPushButton(testo, objectName="principale" if principale else "")
    b.clicked.connect(lambda: azione())
    b.setToolTip(spiegazione)
    return b


def riga(*parti, fine=True) -> QHBoxLayout:
    r = QHBoxLayout()
    for p in parti:
        r.addWidget(p)
    if fine:
        r.addStretch()
    return r
