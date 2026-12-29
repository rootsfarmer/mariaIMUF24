"""Com'è fatto ogni modello F24: caselle misurate sul PDF ufficiale, in punti dall'alto a sinistra.

Le stesse misure servono alla stampa (`compila.py`) e alla finestra, che mostra il modello da riempire a video.
"""
from __future__ import annotations

from dataclasses import dataclass

from .norme import CARTELLA


@dataclass(frozen=True)
class Campo:
    nome: str
    x: float
    destra: float
    modo: str = "centro"     # centro, celle (una lettera per casella), testo, importo, spunta, periodo (mm aaaa)
    celle: int = 0
    aiuto: str = ""


@dataclass(frozen=True)
class Riquadro:
    """Un campo che nel modello compare una volta sola."""
    campo: Campo
    y: float
    alto: float = 14.4


@dataclass(frozen=True)
class Sezione:
    nome: str
    titolo: str
    y: float                 # bordo alto della prima riga
    righe: int
    campi: tuple[Campo, ...]
    obbligatori: tuple[str, ...]
    totali: float | None = None   # bordo alto dei totali di sezione, solo nell'ordinario


@dataclass(frozen=True)
class Modello:
    nome: str
    titolo: str
    pdf: str
    altezza: float
    copie: tuple[float, ...]      # di quanto è spostata ogni copia sulla stessa pagina
    alto_video: float             # quanta parte della pagina serve a video
    testata: tuple[Riquadro, ...]
    sezioni: tuple[Sezione, ...]
    totale: tuple[float, float, float]   # x, destra, y del saldo finale

    @property
    def percorso(self):
        return CARTELLA / self.pdf

    @property
    def immagine(self):
        return CARTELLA / f"f24_{self.nome}.png"

    def sezione(self, nome: str) -> Sezione:
        return next(s for s in self.sezioni if s.nome == nome)


PASSO = 12
SCADENZA = (400, 30)     # dove finisce il promemoria della scadenza: spazio bianco in alto, uguale nei tre modelli
TRIBUTO = "Quattro caratteri, dalla comunicazione ricevuta o dalle tabelle dell'Agenzia"
RATA = "Rata e numero di rate, es. 0101 se si paga tutto insieme; oppure il mese, es. 0011"
ANNO = "Anno con quattro cifre"
MESE = "Mese e anno, es. 01/2026"


def _persona(dx: float, dy: float, domicilio: bool) -> tuple[Riquadro, ...]:
    """Contribuente dell'ordinario; l'ELIDE è uguale, spostato di poco."""
    def r(nome, x, destra, y, *altro):
        return Riquadro(Campo("contribuente." + nome, x + dx, destra + dx, *altro), y + dy)
    caselle = (r("codice_fiscale", 113.4, 343.8, 105.6, "celle", 16), r("cognome", 113.4, 408.6, 129.6, "testo"),
               r("nome", 415.8, 567, 129.6, "testo"), r("data_nascita", 113.4, 228.6, 153.6, "celle", 8, "gg/mm/aaaa"),
               r("sesso", 243.1, 257.5, 153.6), r("comune_nascita", 271.8, 530.1, 153.6, "testo"),
               r("provincia_nascita", 538, 566.8, 153.6, "celle", 2),
               r("comune_domicilio", 113.4, 322.2, 177.6, "testo"), r("provincia_domicilio", 329.4, 358.2, 177.6, "celle", 2),
               r("indirizzo_domicilio", 365.4, 567, 177.6, "testo"),
               r("coobbligato", 185.4, 415.8, 201.6, "celle", 16),
               r("codice_coobbligato", 538, 566.8, 201.6, "celle", 2, "Per esempio 07 erede, 63 controparte"))
    return caselle if domicilio else tuple(c for c in caselle if "_domicilio" not in c.campo.nome)


DEBITO, CREDITO = Campo("debito", 322.2, 401.4, "importo"), Campo("credito", 408.6, 487.8, "importo")
_RATEAZIONE = Campo("rateazione", 221.4, 264.6, "centro", 0, RATA)
_ANNO = Campo("anno", 271.8, 315, "centro", 0, ANNO)
_TRIBUTO = Campo("tributo", 156.6, 214.2, "centro", 0, TRIBUTO)
_DA, _A = Campo("da", 221.4, 264.6, "periodo", 0, MESE), Campo("a", 271.8, 315, "periodo", 0, MESE)

ORDINARIO = Modello(
    "ordinario", "F24 ordinario", "f24_ordinario.pdf", 841.89, (0,), 730,
    (*_persona(0, 0, True),
     Riquadro(Campo("contribuente.anno_a_cavallo", 552.6, 567, "spunta", 0, "Anno d'imposta diverso dall'anno solare"), 108, 12),
     Riquadro(Campo("ufficio", 19.8, 63, "celle", 3, "Solo se scritto sull'atto da pagare"), 312.5, 12),
     Riquadro(Campo("atto", 77.4, 236.3, "celle", 11, "Solo se scritto sull'atto da pagare"), 312.5, 12),
     Riquadro(Campo("identificativo_operazione", 314.7, 574.3, "celle", 18, "Solo se lo ha comunicato il Comune"), 493, 11)),
    (Sezione("erario", "Erario", 240, 6, (_TRIBUTO, _RATEAZIONE, _ANNO, DEBITO, CREDITO), ("tributo", "anno"), 312),
     Sezione("inps", "INPS", 348.3, 4,
             (Campo("sede", 19.8, 48.6, "centro", 0, "Codice della sede INPS, 4 cifre"), Campo("causale", 55.8, 84.6),
              Campo("matricola", 91.8, 214.2, "centro", 0, "Matricola, codice INPS o filiale azienda"), _DA, _A, DEBITO, CREDITO),
             ("sede", "causale"), 396.3),
     Sezione("regioni", "Regioni", 432, 4,
             (Campo("regione", 19.9, 48.7, "celle", 2, "Codice della regione, 2 cifre"), _TRIBUTO, _RATEAZIONE, _ANNO, DEBITO, CREDITO),
             ("regione", "tributo", "anno"), 480),
     Sezione("locali", "IMU e altri tributi locali", 516, 4,
             (Campo("ente", 20.3, 63.5, "celle", 4, "Codice catastale del comune, es. F604"),
              Campo("ravvedimento", 73.6, 83, "spunta", 0, "Ravvedimento"), Campo("variati", 87.6, 97, "spunta", 0, "Immobili variati"),
              Campo("acconto", 102, 111.4, "spunta", 0, "Acconto"), Campo("saldo", 116.1, 125.4, "spunta", 0, "Saldo"),
              Campo("immobili", 131.1, 145.5, "centro", 0, "Numero degli immobili"), _TRIBUTO, _RATEAZIONE, _ANNO, DEBITO, CREDITO),
             ("ente", "tributo", "anno"), 564),
     Sezione("inail", "INAIL", 600, 3,
             (Campo("sede", 99, 135), Campo("ditta", 142.2, 199.8), Campo("controllo", 207, 221.4, "centro", 0, "Codice di controllo"),
              Campo("riferimento", 236, 279.2, "centro", 0, "Numero di riferimento"), Campo("causale", 286.2, 300.6), DEBITO, CREDITO),
             ("sede", "ditta"), 636),
     Sezione("altri_enti", "Altri enti previdenziali", 660, 2,
             (Campo("ente", 19.8, 63, "celle", 4, "Codice dell'ente, uguale nelle due righe"), Campo("sede", 63, 99),
              Campo("causale", 106.2, 135), Campo("posizione", 142.2, 214.2), _DA, _A, DEBITO, CREDITO),
             ("ente", "causale"), 684)),
    (494.9, 574.3, 708))
DETRAZIONE = Riquadro(Campo("detrazione", 73.6, 152.8, "importo"), 564.6, 12)   # una sola nell'ordinario, per tutta la sezione


def _semplificato(nome, x, destra, y, *altro):
    return Riquadro(Campo(nome, x, destra, *altro), y)


SEMPLIFICATO = Modello(
    "semplificato", "F24 semplificato", "f24_semplificato.pdf", 841.89, (0, 408), 340,
    (_semplificato("contribuente.codice_fiscale", 113.3, 343.7, 92.4, "celle", 16),
     Riquadro(Campo("ufficio", 354.8, 398, "celle", 3, "Solo se scritto sull'atto da pagare"), 96.5, 12),
     Riquadro(Campo("atto", 408.2, 567, "celle", 11, "Solo se scritto sull'atto da pagare"), 96.5, 12),
     _semplificato("contribuente.cognome", 113.4, 408.6, 116.6, "testo"),
     _semplificato("contribuente.nome", 415.8, 567, 116.6, "testo"),
     _semplificato("contribuente.data_nascita", 113.4, 228.6, 140.6, "celle", 8, "gg/mm/aaaa"),
     _semplificato("contribuente.sesso", 243, 257.5, 140.6),
     _semplificato("contribuente.comune_nascita", 271.8, 530, 140.6, "testo"),
     _semplificato("contribuente.provincia_nascita", 538, 566.8, 140.6, "celle", 2),
     _semplificato("contribuente.coobbligato", 185.3, 415.7, 164.2, "celle", 16),
     _semplificato("contribuente.codice_coobbligato", 537.8, 566.6, 164.2, "celle", 2, "Per esempio 07 erede"),
     Riquadro(Campo("identificativo_operazione", 314.8, 574.4, "celle", 18, "Solo se lo ha comunicato il Comune"), 179, 11)),
    (Sezione("righe", "Motivo del pagamento", 203.9, 10,
             (Campo("sezione", 30.8, 66.8, "celle", 2, "ER erario, RG regione, EL ente locale"), Campo("tributo", 77.4, 113.4, "centro", 0, TRIBUTO),
              Campo("ente", 117.7, 160.9, "celle", 4, "Codice catastale del comune, o codice della regione"),
              Campo("ravvedimento", 167.6, 180.6, "spunta", 0, "Ravvedimento"), Campo("variati", 187.8, 200.6, "spunta", 0, "Immobili variati"),
              Campo("acconto", 207.6, 220.5, "spunta", 0, "Acconto"), Campo("saldo", 227.1, 240.1, "spunta", 0, "Saldo"),
              Campo("immobili", 245.7, 263.7, "centro", 0, "Numero degli immobili"), Campo("rateazione", 268.2, 304.2, "centro", 0, RATA),
              Campo("anno", 308.3, 344.3, "centro", 0, ANNO), Campo("detrazione", 349.3, 399.7, "importo"),
              Campo("debito", 405, 484.3, "importo"), Campo("credito", 487.5, 567, "importo")),
             ("sezione", "tributo", "anno")),),
    (487.5, 567, 324.4))

ELIDE = Modello(
    "elide", "F24 ELIDE", "f24_elide.pdf", 842, (0,), 720,
    (*_persona(2, -0.2, True),
     Riquadro(Campo("ufficio", 32.1, 75.3, "celle", 3, "Solo se scritto sull'atto da pagare"), 264.4, 12),
     Riquadro(Campo("atto", 87.2, 246.1, "celle", 11, "Solo se scritto sull'atto da pagare"), 264.4, 12)),
    (Sezione("versamenti", "Erario ed altro", 312.1, 28,
             (Campo("tipo", 32.5, 46.9, "centro", 0, "F registro (affitti), A auto, M moto, R altro"),
              Campo("elementi", 57.7, 302.5, "celle", 17, "Per gli affitti il codice del contratto, 17 caratteri. Se manca: ufficio/anno/serie/numero, es. TMD/2013/3/10725"),
              Campo("codice", 309.7, 352.9, "centro", 0, TRIBUTO), Campo("anno", 360.1, 403.3, "centro", 0, ANNO),
              Campo("debito", 410.5, 576.1, "importo")),
             ("tipo", "codice", "anno")),),
    (410.5, 576.1, 696.1))

MODELLI = {m.nome: m for m in (ORDINARIO, SEMPLIFICATO, ELIDE)}
