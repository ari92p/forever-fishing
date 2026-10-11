# Forever Fishing

Eigenständige Bildschirm-Automatisierung für WoW Forever. **Aktueller Schwerpunkt: real getesteter Mac-Proof-of-Concept.** Automatisches Auswerfen, Erkennen des eigenen Schwimmers, Reaktion auf Bisse und Einholen wurden am Forever-Beta-Client getestet; echte Beute und Fertigkeitsanstiege wurden im Spielbild bestätigt. Noch kein getestetes 24/7-Produkt. Windows-Paketierung ist auf Wunsch zurückgestellt.

## Mac-Proof-of-Concept

**Fertige Mac-App:** `dist/ForeverFishing.app` doppelklicken. Nach drei Sekunden startet sie im bereits laufenden Spiel und angelt bis Escape, Fokusverlust oder Fehlergrenze. Das Spiel wird nicht gestartet. Der Countdown kann im Startfenster abgebrochen werden. macOS benötigt Bildschirmaufnahme und Bedienungshilfen für **ForeverFishing** selbst; Freigaben für ChatGPT/Codex werden nicht automatisch übernommen. Nach einer neu erteilten Freigabe die App erneut öffnen. Voraussetzung für das mitgelieferte Profil: Fenstergröße 1280 × 748 logische Pixel und ein sichtbarer Schwimmer im Wasserbereich.

Die App speichert lokale Lerndaten unter `~/Library/Application Support/ForeverFishing/artifacts/live/poc-state/learning/`. Sie unterscheidet Erscheinungsprofile nach Bildgröße, dominanter Farbe und Helligkeit; das sind keine erkannten Spielgebiete. Nach jedem abgeschlossenen Wurf werden begrenzte Ergebnisstatistiken gespeichert. Drei Varianten verändern Vorlagenschwelle um höchstens 0,02 und Bewegungsschwelle um höchstens 10 %. Regelmäßige Vergleichswürfe erlauben Anpassung; bestätigte Beute belohnt eine Variante, verpasste Würfe und Einholen ohne aktiven Biss senken ihre Bewertung. Entkommen und unlesbare Ergebnisse erhalten keine positive oder negative Bewertung. Nach Einholen ohne aktiven Biss folgen zwei Würfe mit Grundparametern. Nur bestätigte Fänge liefern zusätzliche Schwimmeransichten, maximal vier je Profil und 24 Bilddateien insgesamt. Lernen garantiert keine stetig steigende Fangquote und ersetzt fehlende Kontraste oder Sichtbarkeit nicht.

Der kontinuierliche App-Lauf speichert kein endloses Video; die Ereignishistorie ist auf 500 Einträge begrenzt. Der begrenzte Diagnose-Launcher unten zeichnet weiterhin Video und Einzelbilder auf. Ein Live-Nachweis der neuen Lernversion steht noch aus; nach dem Benutzer-Stopp wurde kein weiterer Live-Test gestartet. Windows bleibt zurückgestellt.

Die lokale Installation ist bereits kalibriert: `Start-PoC.command` startet fünf begrenzte automatische Würfe im vorhandenen Spiel. Kein Spielstart, keine Anpassung der Aktionsleisten: der PoC verwendet den lokalen Zauberbefehl `/cast Angeln`. Escape beendet den Lauf; Fokusverlust und Fensteränderungen stoppen automatisch. Clientfenster 1280 × 748 logische Pixel, Kamera am getesteten Angelplatz. Das vorbereitete Profil mit echten Schwimmeransichten liegt in `artifacts/live/poc-state/`. Der letzte vollständige Live-Test bestätigte sechs Fänge bei zehn Würfen; drei Fische entkamen, einmal meldete das Spiel keinen aktiven Biss. Das ist eine kleine Stichprobe an einem Angelplatz.

`Start-Observer.command` öffnet den rein lesenden Wasserbeobachter. Die allgemeine Oberfläche bleibt unter `run.py` verfügbar. macOS muss Bildschirmaufnahme und Bedienungshilfen für die jeweils startende App erlauben; diese Rechte werden vom Betriebssystem verwaltet. Die aktuelle Entwicklungsumgebung verwendet die bereits eingerichtete `.venv312`.

Der PoC erkennt sowohl lokale Splash-Bewegung als auch deutliches Absinken des roten/orangen Korks. Der aktivierte Farbfallback ist auf den am echten Client geprüften Schwimmertyp und Wasserbereich zugeschnitten. Er erweitert die Vorlagen bei gedrehten oder teilweise untergetauchten Schwimmern. Keine universelle Farbklassifikation für sämtliche Angelplätze.

Die aktuellen Diagnoseaufnahmen sind verlustfrei und enthalten Bildzeitstempel sowie Klickkoordinaten. Einholversuche und bestätigte Fänge werden getrennt ausgewertet; gemessene Quoten je Entwicklungsstand stehen im Testprotokoll.

## Start auf Windows

`Start-Fishing.cmd` doppelklicken. Für den Quellcode-Start benötigt der Rechner **Python 3.11 oder 3.12 inklusive Tk**; die isolierte Umgebung und die Bibliotheken werden beim ersten Start automatisch eingerichtet. Internet nur für diese Einrichtung. Danach offline lauffähig.

Ein Windows-EXE-Paket kann über `scripts/build-windows.ps1` oder den GitHub-Actions-Workflow gebaut werden. Das gesamte Verzeichnis `ForeverFishing` zusammenhalten und `ForeverFishing.exe` öffnen. Dieses Paket enthält Python und die Bibliotheken. Build-Ausführung und reale Windows-Client-Tests müssen getrennt bestätigt werden.

## Einmalige Einrichtung

1. Spiel im Fenster oder randlosen Fenster öffnen, Charakter ans Wasser stellen, Angel ausrüsten. Angelfähigkeit auf eine einzelne Taste legen, z. B. `1`. Autoloot einschalten, Click-to-move ausschalten.
2. Einen Schwimmer sichtbar auswerfen. Im Tool den eindeutigen Spielfenstertitel und die Angeltaste eintragen. **Einmalig einrichten** drücken und binnen fünf Sekunden zum Spiel wechseln.
3. Im aufgenommenen Spielbild erst den Wasserbereich, dann den eigenen Schwimmer eng markieren. Die Auswahl wird gespeichert.
4. **Start** drücken und binnen fünf Sekunden zum Spiel wechseln. Das Spiel muss sichtbar und im Vordergrund bleiben. **Escape** oder **Stopp** beendet die Automatisierung.

Die Einrichtung ist eine notwendige visuelle Kalibrierung, keine manuelle Prüfung des Codes. Bei geänderter Auflösung, UI-Skalierung, Kameraentfernung oder völlig anderem Schwimmer ist eine neue Vorlage nötig. Eine laufende vorherige Angel kann den ersten Wurf beeinflussen; der Bot lässt erfolglose Kanäle auslaufen.

## Was umgesetzt ist

- Drei Vorlagengrößen, helligkeitsnormalisierte Schwimmererkennung.
- Abgleich mit dem Bild vor dem Wurf; vorhandene fremde Schwimmer werden ausgeschlossen. Mehrdeutige Treffer werden verworfen.
- Stabile Erkennung über mehrere Bilder vor der Bissüberwachung.
- Bissschwelle aus gleitendem Median und robuster Streuung lokaler Bewegung, mit Vergleich zur Hintergrundbewegung. Globale Lichtwechsel und großflächige Bewegung werden unterdrückt. Zusätzlich robuste Überwachung der vertikalen Korkposition.
- Begrenzte Wiederholungen, Zeitlimits, jederzeit abbrechbare Wartezeiten, Fokus- und Fensterprüfung vor Eingaben.
- Einstellungen und Schwimmer-Vorlage werden lokal gespeichert; begrenzte Loggröße (vier Dateien à 1 MB), begrenzte Bildhistorie und Ereigniswarteschlange.
- Keine Spielprozess-Speicherzugriffe, keine Client-Modifikationen, keine Kontodaten.

## Mindestanforderungen und Grenzen

Windows 10/11 x64, sichtbares Spielfenster, aktiver entsperrter Desktop, passende Berechtigungsstufe zwischen Spiel und Tool, vorhandene Angelfähigkeit/Ausrüstung und freie Taschen. Keine zusätzliche GPU, kein Cloudkonto, kein Mikrofon nötig. HDR und exklusive Vollbilddarstellung können Bildschirmaufnahme erschweren; zunächst SDR/Fenstermodus verwenden. Dauerbetrieb setzt einen wachen Rechner und eine bestehende Spielverbindung voraus.

**Einholversuch ist kein bestätigter Fisch.** Der Mac-PoC prüft sichtbare deutsche Spielmeldungen lokal mit Apple Vision: neue Beute, entkommener Fisch oder Einholen ohne aktiven Biss. Die letzte Meldung beweist keinen Frühklick; auch verspätetes Einholen ist möglich. Unlesbare Meldungen bleiben ausdrücklich unbestätigt. Die allgemeine Oberfläche zählt weiterhin Einholversuche. Volle Taschen und fehlende Fertigkeit sind noch nicht vollständig abgedeckt. Keine automatische Wiederanmeldung, Navigation, Ködererneuerung oder Kampferkennung. Der Bot endet nach fünf aufeinanderfolgenden Fehlversuchen ohne erkannten oder aktiven Biss. Stark bewegte fremde Schwimmer, zeitgleich fremde Würfe und nahe Effekte können die Erkennung täuschen. Bildschirmmuster können keine sichere Eigentümerzuordnung beweisen.

Die adaptive Schwelle lernt den Bewegungsgrundpegel innerhalb des aktuellen Wurfs. Der Mac-PoC ergänzt dauerhaftes Lernen zwischen Würfen durch Ergebnisstatistik, begrenzte Parameterwahl und bestätigte Vorlagen. Er trainiert kein neuronales Modell. Wasserfarbe, Reflexionen und Tageslicht wirken auf die Bildauswertung; eine spielinterne „Wasserqualität“ wird nicht gemessen. Die allgemeine Windows-Oberfläche verwendet diese Lernlogik noch nicht, da ihr eine bestätigte Ergebniserkennung fehlt.

macOS dient zusätzlich zum lokalen Debugging. Bildschirmaufnahme ist für Bilder erforderlich, Bedienungshilfen nur für simulierte Eingaben. `scripts/diagnose-mac.py` ist lesend und startet das Spiel nie. Ein Retina-Bild wird für die Eingabekoordinaten auf logische Fensterpixel zurückgerechnet.

Blizzards [Nutzungsbedingungen](https://www.blizzard.com/en-gb/legal/08b946df-660a-40e4-a072-1fbde65173b1/blizzard-end-user-license-agreement) untersagen nicht autorisierte Spielautomation auch ohne Gewinnabsicht. Externe Bildauswertung hebt diese Regel nicht auf.

## Verifikation

`python -m unittest discover -s tests -v` prüft den vollständigen Zustandsablauf mit virtueller Zeit, Abbruch vor Eingaben, Fehlergrenzen und künstliche Bildfolgen. Ergebnisse und noch fehlende Nachweise: [docs/VALIDATION.md](docs/VALIDATION.md).

Plan und Marktvergleich: [docs/PLAN.md](docs/PLAN.md), [docs/MARKET.md](docs/MARKET.md).
