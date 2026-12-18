# Pflichtenheft `screenshot`

Stand: 2026-12-18, Version 1 des Dokuments. Grundlage: Abstimmung vom 2026-12-18 (Fragen
Q1 bis Q40) und [Machbarkeitsbericht](Machbarkeit.md).

## 1. Ziel

`screenshot` ist ein Aufnahme-Werkzeug nach dem Vorbild von Snagit mit reduziertem Umfang,
für den Auftraggeber und dessen Kollegen. Ein Eigenbau ist nötig, weil kein bestehendes
Werkzeug einen Schritt-Rekorder bietet und keines Scrolling, Video und Editor auf Linux und
macOS vereint.

## 2. Rahmenbedingungen

| Punkt | Festlegung |
|---|---|
| Plattformen | Linux (nur X11), macOS, Windows |
| Linux unter Wayland | nicht unterstützt; beim Start erscheint eine klare Meldung |
| Auslieferung | portabler Ordner als Zip je Plattform, ohne Installation und ohne Adminrechte |
| Signierung | keine; Nutzer bestätigen die SmartScreen-Warnung (Windows) bzw. geben die App von Hand frei (macOS) |
| Sprache der Oberfläche | Englisch, keine Übersetzungen |
| Dokumentation | `README.md` auf Englisch |

## 3. Funktionale Anforderungen, Version 1

### 3.1 Aufnahme

| Nr. | Anforderung |
|---|---|
| F-01 | **Region:** Der Nutzer zieht ein Rechteck auf. Die Auswahl liegt innerhalb eines Bildschirms. `Esc` oder Rechtsklick bricht ab. |
| F-02 | **Fenster:** Beim Überfahren wird das Fenster unter der Maus hervorgehoben; ein Klick nimmt es mit Titelleiste auf. |
| F-03 | **Fullscreen:** Bei mehreren Bildschirmen wählt der Anwender den Bildschirm per Klick; der Bildschirm unter dem Mauszeiger ist hervorgehoben, Esc oder Rechtsklick bricht ab. Aufgenommen wird der Zustand im Moment des Auslösens. Bei nur einem Bildschirm wird sofort aufgenommen. (Geändert am 2026-12-18 auf Wunsch des Auftraggebers; vorher: Bildschirm unter dem Mauszeiger ohne Klick.) |
| F-04 | Der Mauszeiger ist auf den Bildern nicht zu sehen. |
| F-05 | Nach jeder Aufnahme öffnet sich der Editor mit dem Bild, und das Bild liegt in der Zwischenablage. |

### 3.2 Steps (Schritt-Rekorder)

| Nr. | Anforderung |
|---|---|
| F-10 | Der Steps-Shortcut startet die Regionsauswahl und danach sofort die Aufzeichnung. Derselbe Shortcut oder das Menü im Infobereich beendet sie. |
| F-11 | Solange aufgezeichnet wird, ist die Region sichtbar umrahmt. Der Rahmen erscheint nicht auf den Bildern, und die Anwendung in der Region bleibt bedienbar. |
| F-12 | Jeder Links- oder Rechtsklick innerhalb der Region erzeugt ein Bild der Region. Klicks außerhalb, Tastatureingaben und Scrollen erzeugen keines. |
| F-13 | Das Bild zeigt den Zustand vor der Reaktion der Anwendung auf den Klick. |
| F-14 | Die Klickstelle wird mit einem Ring und der fortlaufenden Schrittnummer markiert. Markierung und Nummer sind in den Einstellungen getrennt abschaltbar. Die Markierung darf das angeklickte Element nicht unlesbar machen. |
| F-15 | Beim Stoppen entsteht ein Schlussbild ohne Markierung. |
| F-16 | Jede Aufzeichnung liegt in einem eigenen Unterordner `JJJJ-MM-TT_HH-MM-SS_steps/` mit `001.png`, `002.png` … |
| F-17 | Nach dem Stoppen öffnet sich der Editor. Die Aufzeichnung erscheint als ein Eintrag, in dem der Nutzer durch die Einzelbilder blättert und jedes einzeln bearbeitet. |

### 3.3 Editor

| Nr. | Anforderung |
|---|---|
| F-20 | Werkzeuge: Rahmen (Rechteck), Pfeil, Beschriftung (Text), Zahl (nummerierter Marker, zählt selbst hoch), Blur, Zuschneiden. |
| F-21 | Blur verpixelt den Bereich grob, statt ihn weichzuzeichnen, damit Text nicht wiederherstellbar ist. |
| F-22 | Anmerkungen bleiben während der Bearbeitung verschiebbar, in der Größe änderbar und löschbar. |
| F-23 | Rückgängig und Wiederholen für alle Bearbeitungsschritte. |
| F-24 | Je Werkzeug: Farbe aus einer festen Palette und Strichstärke bzw. Schriftgröße. Die letzte Wahl wird gemerkt. |
| F-25 | „Copy“ legt das bearbeitete Bild in die Zwischenablage. |
| F-26 | Eine Leiste zeigt die letzten Aufnahmen aus dem Aufnahmeverzeichnis; ein Klick öffnet die Aufnahme. |

### 3.4 Speichern

| Nr. | Anforderung |
|---|---|
| F-30 | Jede Aufnahme wird sofort und unverändert als PNG im Aufnahmeverzeichnis abgelegt: `JJJJ-MM-TT_HH-MM-SS_<modus>.png`. |
| F-31 | Das Aufnahmeverzeichnis ist konfigurierbar. Standard: Unterordner `screenshot` im Bilder-Ordner des Nutzers. |
| F-32 | „Save“ schreibt die bearbeitete Fassung neben das Original: `…_edited.png`. Das Original bleibt unverändert. |
| F-33 | „Save as“ fragt nach Ort und Format (PNG oder JPG). |
| F-34 | Es gibt kein Projektformat. Anmerkungen sind nach dem Schließen nicht mehr einzeln änderbar. |
| F-35 | Es wird nichts automatisch gelöscht. |

### 3.5 Shortcuts und Hintergrundbetrieb

| Nr. | Anforderung |
|---|---|
| F-40 | Je Aufnahmemodus ein eigener globaler Shortcut. Vorbelegung: `Strg+Alt+R` Region, `Strg+Alt+W` Fenster, `Strg+Alt+F` Fullscreen, `Strg+Alt+S` Steps. |
| F-41 | Die Shortcuts sind im Einstellungsdialog änderbar. |
| F-42 | Die Shortcuts werden beim System reserviert. Ist eine Kombination schon vergeben, erscheint eine Fehlermeldung. |
| F-43 | Das Programm läuft als Symbol im Infobereich weiter, wenn der Editor geschlossen ist. Das Menü dort bietet alle Aufnahmemodi, die Einstellungen, die Versionsnummer und Beenden. |
| F-44 | Autostart ist eine Option, standardmäßig aus. |

### 3.6 Einstellungen und Betrieb

| Nr. | Anforderung |
|---|---|
| F-50 | Einstellungen liegen im Benutzerprofil (Linux: `~/.config/screenshot/`), nicht neben dem Programm, und überleben ein Update. |
| F-51 | Einstellungsdialog: Aufnahmeverzeichnis, Shortcuts, Klick-Markierung und Nummer bei Steps, Autostart. |
| F-52 | Eine Logdatei im Einstellungsverzeichnis protokolliert Start, Aufnahmen und alle Fehler mit vollständiger Fehlermeldung. |
| F-53 | Die Versionsnummer steht in der Datei `VERSION` und im Menü des Infobereichs. |

## 4. Nicht Teil von Version 1

Vorgesehen für später, in dieser Reihenfolge noch nicht festgelegt:

- **Scrolling-Aufnahme:** automatisch per Mausrad mit Zusammensetzen, dazu ein manueller
  Modus als Rückfallebene. Vor der Umsetzung ein eigener Prototyp.
- **Video:** Region oder ganzer Bildschirm als MP4, ohne Ton.
- Dateinamen-Schema in den Einstellungen.
- Aufnahme mit Verzögerung.
- Export einer Steps-Aufzeichnung als Anleitung (PDF, Word, HTML).
- Regionen über mehrere Bildschirme.

Ausdrücklich nicht vorgesehen: Webcam, Videoschnitt, Textmarker, Lupe, Bildeffekte,
Vorlagen, Cloud-Upload, freie Farbwahl, Schriftarten, Wayland.

## 5. Technik

| Punkt | Festlegung |
|---|---|
| Sprache | Python 3.11 oder neuer |
| Oberfläche | Qt6 über PySide6 (LGPL, erlaubt die Weitergabe) |
| Klick-Mitschnitt für Steps | `pynput` |
| Shortcuts | echte Reservierung je Plattform: X11 `XGrabKey`, Windows `RegisterHotKey`, macOS siehe O-3 |
| Verpackung | PyInstaller, ein Ordner je Plattform |
| Quellcode | Git, privates GitHub-Repository; Hochladen macht der Auftraggeber |
| Build | GitHub Actions: Ein Versions-Tag (`vX.Y.Z`) baut je ein Zip für Linux, macOS und Windows und legt sie als Release ab |
| Tests | automatische Tests für die Logik ohne Display (Dateinamen, Koordinaten, Zeichnen, Zuschneiden); Aufnahme und Shortcuts werden von Hand geprüft |

Der Prototyp `prototype.py` ist Wegwerf-Code und wird nicht weiterentwickelt. Übernommen
werden seine bewährten Lösungen: Regionsauswahl auf einem eingefrorenen Bildschirmbild und
der Rahmen als eigenes Fenster außerhalb der Region.

## 6. Meilensteine

| Nr. | Inhalt | Abnahme |
|---|---|---|
| M1 | Grundgerüst unter Linux: Infobereich, reservierte Shortcuts, Region, Fullscreen, automatisches Speichern, Logdatei, Einstellungsdatei | Auftraggeber testet unter Cinnamon/X11 |
| M2 | GitHub-Build für alle drei Plattformen mit dem Stand von M1 | Auftraggeber startet die Zips auf Mac und Windows, davon ein firmenverwalteter Windows-Rechner; Aufnahme und Shortcuts funktionieren |
| M3 | Fenster-Modus und Steps | wie M1, danach Mac und Windows |
| M4 | Editor mit allen Werkzeugen, Speichern, Leiste der letzten Aufnahmen | wie M3 |
| M5 | Einstellungsdialog, Autostart, README, Version 1.0.0 | Weitergabe an Kollegen |

M2 liegt bewusst vor dem Editor: Auf Mac und Windows liegen die größten ungeprüften Risiken,
und sie sollen sichtbar werden, bevor der größte Arbeitsanteil entsteht.

## 7. Umsetzung

Alle Meilensteine werden mit dem Modell **Claude Opus 5.5** umgesetzt (Vorgabe des
Auftraggebers vom 2026-12-18). Die Sitzung, die Abstimmung, Prototyp und Pflichtenheft
erstellt hat (Claude Fable 5.2), beauftragt Opus 5.5 je Meilenstein, prüft das Ergebnis
gegen dieses Dokument und übergibt den Abnahmetest. Commits der Umsetzung tragen
`Co-Authored-By: Claude Opus 5.5`.

| Nr. | Umsetzung durch | Status | Version | Commit | Abnahme durch Auftraggeber |
|---|---|---|---|---|---|
| M1 | Claude Opus 5.5 | abgeschlossen | 0.1.0 | `90c2485`, `9dba6b3` (F-03 neu) | abgenommen 2026-12-18 |
| M2 | Claude Opus 5.5 | umgesetzt 2026-12-18, wartet auf Abnahme | 0.2.0 | `95f5a9a`, `d7d3def` (Bundle-ID), `6002e8e` (Workflow: Variable `ZIP` hieß wie die Optionsvariable von `zip`, Linux-Job fand sein Archiv nicht) | offen |
| M3 | Claude Opus 5.5 | offen | | | |
| M4 | Claude Opus 5.5 | offen | | | |
| M5 | Claude Opus 5.5 | offen | 1.0.0 | | |

Ein Meilenstein beginnt erst, wenn der vorige vom Auftraggeber abgenommen ist. Abweichungen
der Umsetzung vom Pflichtenheft werden hier je Meilenstein eingetragen.

### M1: Stand und Abweichungen

Geprüft: 38 automatische Tests grün (`uv run pytest`), Code von Fable 5.2 gegengelesen.
Nicht geprüft, weil die Entwicklungsumgebung keinen Bildschirm hat: echte Reservierung der
Tastenkürzel, Tray-Menü, echte Aufnahme, Zwischenablage, mehrere Bildschirme, HiDPI. Das
deckt der Abnahmetest des Auftraggebers ab.

| Anforderung | Abweichung | Erledigt in |
|---|---|---|
| F-40 | Das Kürzel löst beim Loslassen der Taste aus, nicht beim Drücken; gedrückt halten löst wiederholt aus. Grund: Solange die Taste gedrückt ist, hält die Reservierung die Tastatur, und die Bereichsauswahl bekäme kein Esc. | bleibt, außer es stört |
| F-05 | Statt des Editors öffnet sich ein einfaches Vorschaufenster. | M4 |
| F-43 | Tray-Menü ohne Eintrag „Settings“, Standard-Symbol statt eigenem. | M5 |
| Technik | `PySide6-Essentials` statt des vollen PySide6 (rund 300 MB kleiner, gleiche Lizenz). | bleibt |
| Technik | Die Versionsnummer steht nur in `VERSION`; diese Datei muss in M2 mit ins Paket. | M2 |
| Log | Die Logdatei wächst unbegrenzt, keine Rotation. | offen, bei Bedarf |

### M2: Stand und Abweichungen

Geprüft: 60 automatische Tests grün; die mit PyInstaller gebaute Linux-Fassung startet ohne
Bildschirm und meldet Version 0.2.0 (Ordner 143 MB, Zip rund 87 MB); Workflow und die
Tastenkürzel-Module für Windows und macOS von Fable 5.2 gegengelesen. Nicht geprüft: der Lauf
des Workflows auf GitHub und alles auf Windows und macOS (Tastenkürzel, Auswahl-Overlay,
Aufnahme, Freigabe unsignierter Programme). Das deckt der Abnahmetest des Auftraggebers ab.

Nachtrag 2026-12-18: Der Workflow lief auf GitHub für den Tag `v0.2.0` mit allen vier Jobs
durch (laut Auftraggeber), das Release mit den drei Zips liegt vor. Der erste Anlauf scheiterte
am Linux-Job, siehe `6002e8e`. Weiter offen: die Tests auf Windows und macOS.

| Anforderung | Abweichung | Erledigt in |
|---|---|---|
| O-3 | macOS-Tastenkürzel mit echter Reservierung über Carbon `RegisterEventHotKey`, ohne Bedienungshilfen-Erlaubnis. Erkannt werden nur Kürzel, die ein anderes Programm exklusiv reserviert hat; Systemkürzel nicht. Seit macOS 15 sind Kürzel nur mit Option oder Option+Shift nicht erlaubt. | Bestätigung im Abnahmetest |
| Plattform | Die Mac-Fassung läuft nur auf Apple Silicon ab macOS 14. Intel-Macs bräuchten einen zweiten Build. | Entscheidung nach O-1 |
| Plattform | Die Linux-Fassung wird auf Ubuntu 22.04 gebaut und braucht glibc 2.35 oder neuer. | bleibt |
| F-40 | Auf Windows und macOS löst das Kürzel beim Drücken aus, unter Linux beim Loslassen. | bleibt |
| F-41 | Auf dem Mac bezeichnen Buchstaben Tastenpositionen der US-Belegung (`Y` ist auf deutscher Tastatur die Taste Z). | offen, bei Bedarf |
| Build | Zusätzlich zum Tag gibt es einen manuellen Lauf, der die Zips ohne Release ablegt. Vor jedem Build laufen die Tests und ein Starttest der gebauten Fassung. | bleibt |

## 8. Offene Punkte und Risiken

| Nr. | Punkt | Klärung |
|---|---|---|
| O-1 | macOS-Versionen beim Auftraggeber und bei den Kollegen sind unbekannt. Für macOS 26 gibt es einen Bericht über Aufnahmen ohne Fensterinhalt. | Angabe des Auftraggebers; Test in M2 |
| O-2 | macOS fragt monatlich neu nach der Erlaubnis zur Bildschirmaufnahme; Steps braucht zusätzlich die Bedienungshilfen-Erlaubnis; Erlaubnisse können bei einem neuen Build verfallen. | hingenommen; Ausmaß zeigt M2 |
| O-3 | Die Reservierung von Shortcuts unter macOS aus Python ist ungeprüft. Rückfallebene: Mithören mit `pynput`, dann ohne Konflikterkennung auf dem Mac. | M2 |
| O-4 | Firmenverwaltete Rechner können unsignierte Programme sperren. | M2 auf einem solchen Gerät; bei Sperre Entscheidung über Zertifikate |
| O-5 | Mac und Windows sind vom Entwicklungsrechner aus nicht testbar; Fehler dort findet nur der Auftraggeber. | Logdatei mit vollständigen Fehlermeldungen (F-52) |
| O-6 | F-13 bei sehr großen Regionen: Die Verzögerung zwischen Klick und Bild wächst mit der Fläche (gemessen bis 19 ms bei 1411×876). | Test in M3 auf dem größten vorhandenen Bildschirm; bei Bedarf laufend aktualisiertes Bild der Region |
| O-7 | Skalierte Bildschirme und mehrere Monitore mit unterschiedlicher Skalierung sind ungetestet. | Test in M1, sofern ein solcher Aufbau vorhanden ist |
