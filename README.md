# NetSkyDiver Neve

Versione **1.0.0** — neve sul desktop Linux, con Babbo Natale che passa con slitta e renne.

![Neve e Babbo Natale](screenshots/neve.png)

- La neve cade su tutti i monitor, si accumula in basso e si scioglie lentamente.
- Babbo Natale passa ogni 20–45 secondi con traiettoria casuale, saluta e lascia una scia di stelle; le renne galoppano con i nasi colorati che lampeggiano.
- Resta sopra lo sfondo e sotto le finestre, e non intercetta i clic.

## Installazione (Arch, Slackware, Debian)

> **Stato delle prove:** sviluppato e usato su Debian 12 con XFCE. Su Arch è stata provata una versione preliminare. **Su Slackware non è ancora stato provato.**

```bash
git clone https://github.com/INetSkyDiverI/netskydiver-neve.git
cd netskydiver-neve
./install.sh
```

Lo script installa ciò che manca (Python 3, PyGObject, pycairo, GTK 3) e crea l'icona **Neve** sul desktop. Per Slackware è pensato per un'installazione completa.

Un clic sull'icona accende la neve, un altro la spegne. Da terminale: `python3 neve.py`.

## Requisiti

Una sessione **X11** (provato su XFCE). Con il compositor attivo i bordi sono sfumati; senza compositor funziona lo stesso, con bordi netti.

## Regolazioni

| Cosa | Dove |
| --- | --- |
| Quantità di neve (`FLAKES`), scioglimento (`MELT_SECONDS`), spessore massimo (`MAX_DEPTH`) | inizio di `neve.py` |
| Velocità (`SPEED`), pausa tra i passaggi (`PAUSE`), grandezza (`SCALE`), fotogrammi (`FPS`) di Babbo Natale | inizio di `babbo.py` |

## Licenza

[MIT](LICENSE)
