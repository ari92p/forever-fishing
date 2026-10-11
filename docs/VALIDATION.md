# Verifikation am 11.10.2026

## Lernversion und Mac-Build

41 automatisierte Tests bestanden. Neue Prüfungen belegen dauerhafte Speicherung und Neustart, ausschließlich bestätigte Vorlagen, neutrale Behandlung unklarer/entkommener Ergebnisse, Rückfall nach ungültigem Einholen, begrenzte Historie/Bilddateien, Auswahl der in der Simulation erfolgreicheren Variante und tatsächliche Einbindung in vier vollständige Engine-Zyklen. Das ist ein Nachweis der Lernmechanik, kein Beleg höherer Live-Fangquote.

Der erste Übertragbarkeitstest am Kristallsee mit unverändertem früherem Profil ergab vor dem Benutzer-Stopp einen bestätigten Fang und drei Würfe ohne sichere Schwimmererkennung. Der fünfte Wurf wurde abgebrochen und erhält keine Erfolgs- oder Fehlerwertung. Dieser Lauf `run-20261011-162130` verwendet noch keine Lernlogik. Die neue Version muss weiterhin gegen reale wechselnde Gewässer und Lichtlagen validiert werden.

Mac-Build `dist/ForeverFishing.app`: PyInstaller-Build erfolgreich, eingebettete Python-/Tk-Laufzeit und persistenter Lernspeicher aus dem fertigen App-Binary geprüft; Selbsttest meldet PASS und null Spieleingaben. Der GUI-Selbsttest benötigte Ausführung außerhalb der Sandbox, im gesperrten Kontext wurde er abgebrochen. Das Startfenster wurde im Vorschau-Modus sichtbar gerendert und geprüft (`artifacts/mac-app-preview.png`); dieser Modus startet keinen Bot. Ad-hoc-Signatur mit `codesign --verify --deep --strict` erfolgreich geprüft. Bibliotheken ohne defekte Abhängigkeiten, Quellen kompilieren. App-ZIP unter `artifacts/ForeverFishing-Mac.zip`. Keine notarierte Distribution und kein Windows-Build. Der normale Countdown-/Spielablauf aus der verpackten App wurde nach dem Benutzer-Stopp nicht erneut ausgeführt.

## PASS: automatisierte Kernprüfungen

34 Tests mit Python 3.12: vollständiger Zustandsablauf, 120 virtuelle Angelzyklen, Abbruch vor Eingaben, Fehlergrenzen, Deadline-Rennen, Konfigurationsspeicher, Beleuchtungsänderungen, Wasserrauschen, fremde und mehrdeutige Schwimmer, Nachverfolgung der aktuellen Position, Untertauchen ohne helle Splash-Animation, Farbfallback und getrennte Ergebniszählung. Drei zusätzliche OCR-Regressionstests prüfen wiederholte identische Beute, vorhandene alte Beute und den Vorrang von Fehlermeldungen. Vier Regressionstests verwenden echte Wasser-/Korkausschnitte und prüfen kurze Bisse, die Nachverfolgung des gekippten Korks, zwei schwache Bisse aus verlustfreien Aufnahmen sowie einen Biss mit fehlender Korkfarbe. Ein weiterer Test verwirft einen seitlichen Farbtreffer. Alle Tests bestanden; `pip check` meldet keine defekten Abhängigkeiten, die Python-Dateien kompilieren erfolgreich.

Die allgemeine Oberfläche wurde tatsächlich geöffnet, sichtbar gerendert, aufgenommen und wieder geschlossen: `artifacts/gui-preview.png`, 660 × 440 logische Pixel. Eine erste leere Aufnahme wurde verworfen und nach expliziter App-Aktivierung erneut geprüft.

## PASS: echte Clientaufnahme

Installierter lokaler Forever-Beta-Client: 1.60.1, Build 70338, native ARM64/x86_64-App. Das Spiel wurde vom Benutzer gestartet. Keine weiteren Spielstarts durch das Tool.

Aufnahme des bestehenden Fensters in den Kanälen von Sturmwind, Wasserbereich ohne Chat/Quests/Aktionsleisten. 117 Bilder in 15,03 Sekunden, 95. Perzentil der Aufnahmezeit 40,31 ms. An drei Testpunkten kein Bewegungstrigger auf dieser negativen Wasserfolge. Das ist kein Fangquoten-Nachweis.

## PASS: echter automatischer Angelzyklus

Nach Freigabe und Neustart der startenden App meldete macOS Bildschirmaufnahme und Eingabesimulation als erlaubt. Der Bot fokussierte den vorhandenen Client und warf über `/cast Angeln` aus. Eigener neuer Schwimmer und bereits vorhandener fremder Schwimmer waren räumlich getrennt.

Mindestens zwei echte Fänge sind visuell durch Spielmeldungen belegt:

- `artifacts/live/poc-final.png`: Angeln steigt auf 20; Beute „Roher Stoppelfühlerwels“.
- `artifacts/live/run-20261011-145231/poc-final.png`: Angeln steigt auf 21; Beute „Roher langzahniger Matschschnapper“.

Die frühen Läufe hatten auch verpasste Würfe. Daraus entstanden zusätzliche echte Schwimmeransichten, längeres Bisszeitlimit, aktuelle Klickposition, Kork-Nachverfolgung und Erkennung des Untertauchens. Ein zufällig negativer Sleep nahe einer Deadline wurde am echten Lauf gefunden, behoben und mit einem gezielten Regressionstest abgesichert. Jeder weitere Lauf schreibt getrennte Screenshots, Video und `poc-run.json` unter `artifacts/live/run-*`.

Der Lauf `run-20261011-151116` erkannte alle fünf Schwimmer und führte fünf Einholversuche aus, ohne verpassten Wurf. Vier Fänge und ein entkommener Fisch wurden in den Spielbildern geprüft. Die damalige OCR bestätigte davon nur einen Fang automatisch und ließ drei unbestätigt; die Statistik ist deshalb ausdrücklich keine vollständige Fangzählung. `result-008.png` zeigt Beute und Fertigkeitsanstieg auf 26. Danach wurde der Vergleich wiederholter Beutenamen auf Häufigkeiten umgestellt und eine zweite Prüfung nach 0,6 Sekunden ergänzt.

Der nächste Lauf `run-20261011-151510` erkannte beide Würfe und beide Bisse. Beide Ergebnisse wurden automatisch mit „Euer Fisch ist entkommen!“ erkannt und als entkommen gezählt. Es gab keine verpassten Würfe oder bestätigten Frühklicks; dieser Lauf lieferte keine neue Beute.

Der anschließende Lauf `run-20261011-151903` zeigte eine Regression: drei Würfe, ein Einholversuch ohne bestätigte Beute und zwei verpasste Würfe. Das Bild nach dem Einholversuch zeigt weiterhin einen aktiven Angelkanal; ein Klick allein belegt daher auch hier keinen Erfolg. Zusammen liefern diese drei Testläufe zehn Würfe mit vier visuell bestätigten Fängen (40 %), drei explizit entkommenen Fischen, zwei verpassten Würfen und einem unbestätigten Einholversuch. Die 80 % des ersten Fünferlaufs sind keine belastbare allgemeine Erfolgsquote. Frühe Entwicklungsversuche sind in dieser Stichprobe nicht enthalten. Vor unbeaufsichtigtem Betrieb müssen die unzuverlässigen Biss-/Klicksituationen anhand der gespeicherten Bildfolgen behoben werden.

## Eingabe- und Bisskorrekturen

Die Enter-Eingaben beim Zauberbefehl hatten keine Haltezeit. Sie werden jetzt jeweils 80 ms gehalten; nach Mausbewegung wartet das Tool 120 ms auf die Aktualisierung des vom Spiel erkannten Objekts. Der isolierte Eingabetest `run-20261011-152250` führte fünf Würfe aus: zwei automatisch bestätigte Fänge, ein entkommener Fisch, zwei verpasste Bisse. Bei den verpassten Bissen meldete die Nachverfolgung teilweise einen unsicheren Schwimmer. Das zeigt, dass die Eingabekorrektur allein nicht ausreicht.

Die Aufnahme des kurzen Bisses zeigt zwei Ursachen in der Bildauswertung: Der gekippte Kork zerfällt in mehrere Farbkomponenten und passt teilweise nicht mehr in den kleinen Analysebereich. Der Korkbereich wurde erweitert; die Nachverfolgung verwendet die eindeutig nächste Komponente mit Mindestabstand zum zweiten Kandidaten. Ein kurzer Biss darf nur bei gleichzeitig deutlicher vertikaler Verschiebung und starker lokaler Bewegung in einem Bild auslösen. Andere Bisse benötigen weiterhin zwei Bilder. Die echte zuvor übersehene Aufnahme wird jetzt erkannt und verfolgt; der anschließende Live-Test prüft die praktische Wirkung.

`run-20261011-152545`: zehn Würfe in 231,46 Sekunden, neun Einholversuche, ein bestätigter Fang, acht explizit entkommene Fische, ein verpasster Biss. Keine Frühklickmeldung. Das entspricht 90 % Würfen mit erkannter und ausgeführter Interaktion, aber nur 10 % bestätigter Fangquote in dieser Stichprobe. Die Fertigkeitsübersicht wurde anschließend sichtbar geöffnet und wieder geschlossen: `fishing-skills.png` zeigt Angeln 30/75. Eine kausale Zuordnung der Entkommen-Meldungen zu Fertigkeit oder Klickzeitpunkt ist nicht nachgewiesen.

Danach wurde die Abtastung auf feste Bildintervalle umgestellt, sodass Verarbeitungszeit nicht zusätzlich zur Wartezeit aufaddiert wird. Kurze deutliche Korkbewegungen verwenden eine zusätzliche niedrigere Bewegungsschwelle relativ zum lokalen Grundpegel. Neue PoC-Läufe zeichnen FFV1 statt MJPEG auf; ein unabhängiger Pixelvergleich bestätigt die verlustfreie Speicherung. `frames.jsonl` ordnet jedes Videobild einem tatsächlichen Zeitpunkt zu, Einholereignisse enthalten die verwendeten Klickkoordinaten. Dadurch lassen sich Fehler anhand derselben unveränderten Farbpixel und der realen Zeitfolge untersuchen.

`run-20261011-153431`: zehn Würfe in 235,63 Sekunden, acht Einholversuche, fünf automatisch bestätigte Fänge, drei entkommene Fische, zwei verpasste Bisse, keine Frühklickmeldung. Somit 50 % bestätigte Fangquote und 80 % Würfe mit Interaktion in diesem Lauf. Die Fertigkeitsmeldungen steigen von 30 auf 35. Zwischen aufgezeichneten Bildern lagen typisch 120 ms; die eingestellten 12 FPS sind keine Garantie einer tatsächlich erreichten Bildrate.

Die verlustfreie Auswertung der beiden verpassten Bisse zeigt einen nur kurz erfassten Ausschlag von sieben Pixeln bei 24,732 Sekunden beziehungsweise sechs Pixeln bei 215,007 Sekunden. Beide hatten gleichzeitig erhöhte lokale Bewegung, erfüllten aber weder die damalige strenge Einbildschwelle noch die Zweibildregel. Die zusätzliche Einbildregel verwendet jetzt mindestens fünf Pixel Absinken, weiterhin relativ zur Korkstreuung, und eine gleichzeitig erhöhte lokale Bewegung. Die unveränderten Ausschnitte beider Folgen liegen unter `tests/fixtures/`; die Tests verlangen genau am annotierten Bissbild einen Treffer und keinen vorherigen Treffer.

`run-20261011-154021`: zehn Würfe in 251,47 Sekunden, neun Einholversuche, drei bestätigte Fänge, vier entkommene Fische, ein verpasster Biss und zwei unbestätigte Einholversuche. Die beiden unbestätigten Bilder zeigen weiterhin aktive Angelkanäle; die damaligen Farbtreffer verschoben sich seitlich zum Schwimmer und waren keine erfolgreichen Interaktionen. Deshalb sind neun Klicks ausdrücklich kein 90-%-Funktionsnachweis.

Daraufhin wurden seitliche Korkkomponenten jenseits von 14 Pixeln zur bekannten Schwimmerposition verworfen. Bei der Klicknachverfolgung hat ein sicherer Vorlagentreffer jetzt Vorrang vor einem bloßen Farbtreffer. Der allgemeine Bewegungsdetektor mit Zweibildregel ist wieder gemeinsam mit der Korkprüfung aktiv: Der echte übersehene Biss bei 100,853 Sekunden hatte ein klares Bewegungssignal, aber keine zuverlässig segmentierte Korkfarbe. Offline wurden beide verlustfreien Zehnerläufe erneut ausgewertet: Im ersten werden jetzt alle zehn Bissfolgen erkannt; im zweiten wird der zuvor übersehene echte Biss erkannt und die zwei Reflexionsauslöser werden verworfen. Das ist eine Auswertung bekannter Entwicklungsdaten, kein unabhängiger Live-Nachweis der neuen Version.

## Aktueller Live-Stand und Lichtempfindlichkeit

Nach Begrenzung der Nachverfolgung, stärkerer Gewichtung kleiner lokaler Bewegungen und Korrektur der Bildintervalle wurde die Kamera am gleichen Angelplatz angepasst und das bestehende Fenster auf 1280 × 748 logische Pixel vergrößert. Das Profil wurde passend skaliert. Neue Läufe speichern das verwendete Profil mit und prüfen die Fenstergröße vor Eingaben.

`run-20261011-160435`: zehn vollständige Würfe in 214,21 Sekunden, zehn Einholversuche, sechs automatisch bestätigte Fänge, drei explizit entkommene Fische und einmal „Es hat kein Fisch angebissen.“ Keine Würfe ohne Einholversuch. Die bestätigte Fangquote beträgt **60 % für diese kleine Stichprobe**. Beute und Fertigkeitsmeldungen von 48 bis 53 belegen die sechs Fänge. Die Meldung ohne aktiven Biss beweist keinen Frühklick: Bei diesem Wurf lag der Klick über vier Sekunden nach der ersten unsicheren Bissbewegung. Ob diese Bewegung der tatsächliche Bissbeginn war, ist damit noch nicht bewiesen. Vorher abgebrochene Tests werden nicht in diese Quote eingerechnet. Ein tatsächlicher Escape-Abbruch wurde ebenfalls geprüft.

`scripts/check-lighting.py` prüft drei bekannte echte Bissfolgen mit sieben Bildvarianten: 55/75/100/125/150 % Helligkeit sowie warmem und kühlem Farbstich. Ergebnisse: `artifacts/lighting-check.json`. In allen 21 Varianten gibt es einen Trigger, aber nur 15 lösen zuerst genau am annotierten Bissbild aus. Fünf lösen vorher aus, eine erst ein Bild später. Bei 125 und 150 % Helligkeit lösen alle drei Folgen am annotierten Bild aus. Abdunklung und Farbstiche zeigen dagegen Fehler. Das sind künstlich veränderte bekannte Entwicklungsbilder, keine echten Nachtaufnahmen, keine neuen Gewässer und kein Test der vollständigen Schwimmererkennung oder Klickinteraktion. Alle Varianten enthalten denselben Bildinhalt; unterschiedliche Reflexionen, Texturen und Schatten werden dadurch nicht simuliert.

Die adaptive Bissschwelle allein reicht deshalb nicht als Nachweis universeller Anpassung. Vorlagen und Farbbereich bleiben an den bisherigen Schwimmertyp gebunden. Als nächster Schritt sind reale Aufnahmen anderer Gewässer und Lichtlagen sowie getrennte Profile mit Rückfall auf bewährte Einstellungen vorgesehen. Solche Profile und dauerhaftes Lernen sind noch nicht implementiert.

## Noch offene Grenzen

- Der Mac-PoC prüft sichtbare deutsche Meldungen mit lokaler Apple-Vision-Texterkennung. Neue Beute wird getrennt von Entkommen und Frühklicks gezählt. Bei unlesbarer Meldung bleibt das Ergebnis unbestätigt. Eine echte Beutemeldung und eine Entkommen-Meldung wurden auch während des laufenden Bots automatisch erkannt; weitere Fangbelege wurden zusätzlich durch den Agenten im Spielbild geprüft.
- Erfolgreiche Fänge beweisen keine universelle Trefferquote. Erste Vorlagen allein erfassten nicht jede Rotation; reiner Bewegungsvergleich verpasste schwache Splash-Effekte.
- Das vorbereitete Profil ist für den sichtbaren lokalen Angelplatz kalibriert; die angepasste Kamera wurde dort live getestet. Tests gegen andere Gewässer, echtes Nachtlicht und nahe zeitgleiche fremde Würfe fehlen.
- Kein acht- oder 24-stündiger Lauf, keine bestätigte Windows-Abnahme. Windows-Build ist zurückgestellt; vorhandenes Buildskript wurde nicht als erfolgreicher EXE-Build ausgegeben.
- Die startende App benötigt macOS-Rechte. Berechtigungen der Entwicklungs-App gelten nicht automatisch für jede anders gestartete Terminal-/App-Version.

## Berechtigung nach Neubuild

Das macOS-TCC-Protokoll belegt am aktuellen App-Prozess eine nicht passende gespeicherte Code-Anforderung für Bedienungshilfen: die bestehende Freigabe verwendet den Hash der früheren App-Version, der aktuelle Ad-hoc-Build einen anderen Hash. Der sichtbare Schalter allein belegt daher keine gültige Freigabe des neuen Builds. Die aktuelle Version wird für die erneute Freigabe unverändert gelassen; Einstellungsseite und App im Finder wurden geöffnet und die betroffene Instanz beendet. Die geschützte Freigabe muss durch den Benutzer erneuert werden. Keine automatische Bearbeitung der TCC-Datenbank und kein Bot-Neustart. Künftige Ad-hoc-Neubuilds können erneut eine Freigabe erfordern; für stabile Updates wird eine konsistente Codesign-Identität benötigt.
