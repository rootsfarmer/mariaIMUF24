#!/usr/bin/env bash
# Avvio su Linux. I percorsi letti da tastiera sono dati, mai comandi.
set -u
base=$(cd -- "$(dirname -- "$0")" && pwd) || exit 1
programma="$base/.venv/bin/mariaimuf24"
[[ -x "$programma" ]] || programma="$HOME/venv-mariaimuf24/bin/mariaimuf24"
[[ -x "$programma" ]] || programma=$(command -v mariaimuf24)
if [[ ! -x "$programma" ]]; then
    printf '%s\n' "Programma non installato. Seguire Installazione nel README." >&2
    exit 2
fi

# Con argomenti funziona come la riga di comando, senza menu.
if (( $# )); then
    exec "$programma" "$@"
fi

# Se la finestra è installata e c'è uno schermo si apre quella. Con MARIAIMUF24_TESTO=1 si resta nel terminale.
finestra="$(dirname -- "$programma")/mariaimuf24-finestra"
if [[ -z "${MARIAIMUF24_TESTO:-}" && -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" && -x "$finestra" ]] \
    && "$(dirname -- "$programma")/python" -c "import PySide6.QtWidgets" 2>/dev/null; then
    exec "$finestra"
fi

leggi() {
    IFS= read -r -p "$1" risposta || return 1
    case "$risposta" in
        \"*\") risposta=${risposta:1:-1} ;;
        \'*\') risposta=${risposta:1:-1} ;;
    esac
    [[ -n "$risposta" ]]
}

printf '%s\n' "mariaIMUF24 · dedicato a Maria Linciano" \
    "File .toml: calcola. Vecchio file .amn: crea il .toml. E per un esempio, Invio per uscire."
while leggi "File: "; do
    file=$risposta
    [[ "$file" == [Ee] ]] && file="$base/esempi/casa_e_terreno.toml"
    if [[ "${file,,}" == *.amn ]]; then
        anno=()
        leggi "Anno nuovo, es. 2027 (Invio: anno del file): " && anno=("--anno=$risposta")
        leggi "Nuovo file .toml (Invio annulla): " || continue
        "$programma" importa "${anno[@]}" -o "$risposta" -- "$file"
    else
        "$programma" calcola -- "$file" || continue
        leggi "Stampare l'F24 in PDF? A acconto, S saldo, U tutto insieme, Invio no: " || continue
        case "$risposta" in
            [Aa]) rata=acconto ;;
            [Ss]) rata=saldo ;;
            [Uu]) rata=unica ;;
            *) continue ;;
        esac
        "$programma" f24 --rata "$rata" -- "$file"
    fi
done
