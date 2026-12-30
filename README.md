# Papers, Please – Controllo documenti

Una finestrella per Windows che legge i documenti sul banco di *Papers, Please* e segnala le discrepanze.
Guarda solo lo schermo: non modifica il gioco, i salvataggi o la memoria.

*Unofficial screen-reading helper for the Italian version of Papers, Please (Windows).*

## Cosa serve

- Windows 10 o 11
- Papers, Please su Steam, **in italiano** e **in finestra** (a schermo intero la finestrella resta nascosta)
- [Python 3.12](https://www.python.org/downloads/) a 64 bit (con le versioni più nuove la libreria OCR non si installa)

## Installazione

1. Su questa pagina premi **Code → Download ZIP** ed estrai la cartella in un percorso corto (per esempio `C:\Giochi\`): se è troppo lungo Windows dà errore.
2. Apri `installa.bat` e aspetta la fine (serve internet, solo la prima volta).
3. Apri il gioco, poi `avvia.bat`.

## I verdetti

| Verdetto | Significato |
|---|---|
| **NEGA** | Ha trovato almeno una discrepanza |
| **CONTROLLA** | Una lettura è incerta o manca qualcosa: guarda tu |
| **APPROVA** | Nessun problema in ciò che ha letto. Non è una garanzia |

Controlla: scadenze, città di emissione, nome e numero di passaporto fra i documenti, peso sulla bilancia.

## Limiti

- **Non** controlla le regole del giorno, i sigilli, i timbri, le foto e il sesso.
- L'OCR confonde lettere simili (K/H/N/M, V/U/P...), che nel confronto dei nomi sono trattate come uguali: un nome falso che cambia solo quelle può sfuggire.
- Carta d'identità, vaccinazione, asilo e documenti diplomatici non sono mai stati provati.
- Provato su un solo PC, a 1920x1080. Tieni i documenti separati sul banco.
- All'inizio è più lento: ricorda le scritte già viste in `textcache.json`, sul tuo PC.

Se si chiude da solo, l'errore è in `errori.log`.

## File

- `helper.py`: la finestrella
- `reader.py`: lettura e controlli
- `ppcore.py`: cattura della finestra e caratteri
- `font.json`, `font_build.py`: forme delle lettere e script per impararle da schermate proprie

## Nota

Progetto amatoriale, non affiliato a Lucas Pope o 3909 LLC. Non contiene file del gioco.

## Licenza

[MIT](LICENSE)
