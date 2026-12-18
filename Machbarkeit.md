# Machbarkeitsbericht `screenshot`

Stand: 2026-12-18

## Ergebnis

Unter Linux/X11 ist das Vorhaben machbar: Der Prototyp hat Regionsaufnahme, globale Shortcuts
und Steps per Mausklick auf einem echten Desktop fehlerfrei vorgeführt. Der gewählte Stack
(Python, Qt6, `pynput`) trägt diese drei Teile.

Für macOS und Windows gibt es weiterhin nur eine Einschätzung aus Recherche und Vorwissen,
keinen Test.

## Was der Prototyp bewiesen hat

Testumgebung: Debian 13, Cinnamon 6.4.10 unter X11, Python 3.13, PyQt6 6.9.0, pynput 1.8.1,
ein Testlauf am 2026-12-18.

| Prüfpunkt | Ergebnis | Beleg |
|---|---|---|
| Globale Shortcuts lösen aus | ja, fünfmal ohne Aussetzer | Logdatei |
| Regionsaufnahme | ja, zwei Bilder, scharf, in der gewählten Größe | Logdatei, Bilder |
| Abbruch der Auswahl | ja | Logdatei |
| Steps: ein Bild je Klick, eigener Unterordner | ja, vier Klicks ergaben `001.png` bis `004.png` plus Schlussbild `005.png` | Logdatei, Bilder |
| Ring und Schrittnummer im Bild | ja, Schlussbild ohne Markierung | Bilder |
| Roter Rahmen nicht im Bild | ja | Bilder |
| Bild entsteht nahe am Klick | 7 bis 9 ms nach dem Klick | Logdatei |

## Was der Test nicht gezeigt hat

- **Zustand vor der Reaktion auf den Klick:** Im Test wurde auf eine leere Fläche geklickt,
  die Bilder unterscheiden sich daher nicht. 7 bis 9 ms liegen unter einem Bildaufbau bei
  60 Hz (rund 17 ms), das spricht dafür, ist aber kein Nachweis. Offen ist ein Test mit
  Klicks auf Schaltflächen oder Menüs.
- **Rahmen sichtbar, Anwendung darin bedienbar:** nur durch Beobachtung zu klären, noch
  nicht zurückgemeldet.
- **Klicks außerhalb der Region:** im echten Test nicht ausgeführt, nur im Ablauftest ohne
  Display.
- **Skalierte Bildschirme und mehrere Monitore:** nicht getestet. Der Prototyp rechnet mit
  einem Skalierungsfaktor für den ganzen Desktop.
- **Fenster- und Fullscreen-Modus, Editor, PySide6, Verpackung mit PyInstaller:** nicht Teil
  des Prototyps.

## Befunde für das Pflichtenheft

1. **Shortcuts werden mit `pynput` nur mitgehört, nicht reserviert.** Die Tastenkombination
   erreicht zusätzlich das Programm im Vordergrund, und ein Konflikt mit einem anderen
   Programm ist nicht erkennbar. Die gewünschte Fehlermeldung bei belegten Kombinationen
   braucht je Plattform eine echte Reservierung (X11: `XGrabKey`, Windows: `RegisterHotKey`,
   macOS: `RegisterEventHotKey`). `pynput` bleibt für den Klick-Mitschnitt geeignet.
2. **Das Step-Bild entsteht kurz nach dem Klick, nicht davor.** Falls der offene Test zeigt,
   dass Anwendungen schneller reagieren, ist die Ausweichlösung ein laufend aktualisiertes
   Bild der Region, aus dem beim Klick das letzte genommen wird.
3. **Die Regionsauswahl arbeitet auf einem eingefrorenen Bild des Bildschirms.** Das hat
   funktioniert und braucht keinen Compositor.
4. **Der Rahmen um die Step-Region ist ein eigenes Fenster außerhalb der Region.** Dadurch
   ist er ohne Sonderbehandlung nie im Bild.

## Einstufung je Plattform

Linux/X11 für Region, Shortcuts und Steps: getestet. Alles andere: Recherche vom 2026-12-18
aus Suchtreffern und Vorwissen, ohne praktischen Test.

| Funktion | Linux X11 | macOS | Windows |
|---|---|---|---|
| Region, Fenster, Fullscreen | Region getestet, Rest machbar | machbar | machbar |
| Globale Shortcuts je Modus | getestet (ohne Reservierung) | machbar | machbar |
| Steps | getestet | eingeschränkt: braucht Bedienungshilfen-Erlaubnis | machbar |
| Scrolling | machbar | eingeschränkt | machbar |
| Video | machbar (ffmpeg) | machbar | machbar |
| Editor, Speichern | machbar | machbar | machbar |

Linux/Wayland ist ausgeschlossen: Mausklicks lassen sich dort nicht global mitlesen.

## Offene Risiken

| Risiko | Auswirkung | Klärung |
|---|---|---|
| macOS: monatliche Nachfrage zur Bildschirmaufnahme, Erlaubnisse können bei neuem Build verfallen | lästig, kein Ausschluss | erster Mac-Build |
| macOS 26: ein Bericht über Aufnahmen ohne Fensterinhalt | könnte die Aufnahme dort verhindern | erster Mac-Build; macOS-Versionen der Nutzer noch unbekannt |
| Firmenverwaltete Rechner sperren unsignierte Programme | Kollegen könnten das Tool nicht starten | erster Windows-Build auf einem solchen Gerät |
| Mac und Windows sind vom Entwicklungsrechner aus nicht testbar | Fehler fallen erst beim Nutzer auf | Builds über GitHub Actions, Tests durch den Auftraggeber |
| Scrolling: fixe Kopfzeilen, nachladende Seiten | unsaubere Bilder | eigener Prototyp vor der Umsetzung |

## Empfehlung

Mit dem Pflichtenheft fortfahren. Vorher den offenen Steps-Test (Klicks auf Schaltflächen,
Klicks außerhalb der Region, Rahmen) nachholen, weil er Befund 2 entscheidet. Den ersten Mac-
und Windows-Build früh einplanen, noch vor dem Editor, weil dort die größten ungeprüften
Risiken liegen.
