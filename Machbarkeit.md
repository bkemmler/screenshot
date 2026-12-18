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
drei Testläufe am 2026-12-18 (drei Steps-Aufzeichnungen mit zusammen 17 Klicks).

| Prüfpunkt | Ergebnis | Beleg |
|---|---|---|
| Globale Shortcuts lösen aus | ja, in allen Läufen ohne Aussetzer | Logdatei |
| Regionsaufnahme | ja, zwei Bilder, scharf, in der gewählten Größe | Logdatei, Bilder |
| Abbruch der Auswahl | ja | Logdatei |
| Steps: ein Bild je Klick, eigener Unterordner | ja, je Aufzeichnung ein Ordner mit `001.png` … plus Schlussbild | Logdatei, Bilder |
| Ring und Schrittnummer im Bild | ja, Ring sitzt auf dem angeklickten Element; Schlussbild ohne Markierung | Bilder |
| Roter Rahmen nicht im Bild | ja | Bilder |
| Anwendung in der Region bleibt bedienbar | ja, Menüs ließen sich während der Aufzeichnung öffnen | Bilder |
| Bild zeigt den Zustand vor der Reaktion auf den Klick | ja, in allen sechs geprüften Bildern: beim Klick auf die Menü-Schaltfläche ist das Menü noch zu, beim Klick auf einen Menüpunkt dessen Untermenü noch nicht offen | Bilder |
| Verzögerung zwischen Klick und Bild | 2 bis 3 ms bei 434×175, 7 bis 9 ms bei 1038×754, 11 bis 19 ms bei 1411×876 | Logdatei |

## Was der Test nicht gezeigt hat

- **Rahmen sichtbar:** nur durch Beobachtung zu klären, noch nicht zurückgemeldet.
- **Klicks außerhalb der Region:** aus Log und Bildern nicht ablesbar, ob im echten Test
  welche vorkamen; geprüft nur im Ablauftest ohne Display.
- **Sehr große Regionen:** Die Verzögerung wächst mit der Fläche. Ein ganzer 4K-Bildschirm
  wurde nicht getestet und kann über einem Bildaufbau (rund 17 ms bei 60 Hz) liegen.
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
2. **Das Step-Bild entsteht kurz nach dem Klick, nicht davor.** In den Tests reichte das:
   Alle geprüften Bilder zeigen den Zustand vor der Reaktion. Die Verzögerung wächst aber
   mit der Fläche der Region. Die Ausweichlösung für sehr große Regionen oder langsame
   Rechner ist ein laufend aktualisiertes Bild der Region, aus dem beim Klick das letzte
   genommen wird; sie wird nur gebaut, wenn das Problem tatsächlich auftritt.
3. **Die Regionsauswahl arbeitet auf einem eingefrorenen Bild des Bildschirms.** Das hat
   funktioniert und braucht keinen Compositor.
4. **Der Rahmen um die Step-Region ist ein eigenes Fenster außerhalb der Region.** Dadurch
   ist er ohne Sonderbehandlung nie im Bild.
5. **Ring und Nummer verdecken kleine Ziele.** Bei Menüpunkten überdeckt die Markierung
   einen Teil der Beschriftung. Die Markierung sollte kleiner oder halbtransparent sein und
   die Nummer weiter vom Klickpunkt entfernt sitzen.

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

Mit dem Pflichtenheft fortfahren. Den ersten Mac- und Windows-Build früh einplanen, noch vor
dem Editor, weil dort die größten ungeprüften Risiken liegen.
