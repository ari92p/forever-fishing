# Implementierungs- und Abnahmeplan

Ziel: auf Windows einmal konfigurieren, danach per Klick Angeln starten, Veränderungen des sichtbaren Angelplatzes robust behandeln. Entwicklungsstand vom 11.10.2026.

## Architektur und bewusste Mindestlösung

Ein CPU-basierter Bildschirmbeobachter ist die kleinste portable Lösung: Aufnahme des Wasserbereichs → eigener neuer Schwimmer → örtliche Bissbewegung → Rechtsklick → nächster Wurf. Die Bildauswertung ist plattformneutral; macOS Quartz und Windows SendInput sind getrennte Adapter. Tk liefert eine kleine native Oberfläche. Statt eines untrainierten neuronalen Modells verwendet die erste Version normalisierte Vorlagen und robuste Statistik.

## Umgesetzt

1. Zustandsmaschine, Zeitlimits, Escape, Fehlergrenze, Fokusprüfung.
2. Konfigurationsspeicher, einmalige Bildkalibrierung, Windows-Launcher und Windows-Buildskript.
3. Normalisierte Mehrskalen-Erkennung, Vorher/Nachher-Gating, Mehrdeutigkeitsprüfung.
4. Adaptive Bissschwelle und Ausschluss globaler Beleuchtungsänderungen.
5. Vollständige virtuelle Angelzyklen und Störszenarien als Tests.
6. Mac-Adapter für Tests am vorhandenen Forever-Beta-Client.
7. Echte lokale Fänge mit Beute- und Fertigkeitsmeldungen; lokaler Mac-PoC bewertet sichtbare deutsche Ergebnisse mit nativer OCR. Windows ist bis nach dem PoC zurückgestellt.

## Erforderliche Abnahme vor zuverlässigem Dauerbetrieb

1. Reale Aufnahme und Vorlage aus Forever, verschiedene Wasserflächen und Lichtbedingungen; Bissbeginn und tatsächliche Fänge annotieren. Erkennung an diesen Daten messen, nicht nur an synthetischen Mustern.
2. Vollständige Würfe im Mac-Client sind nachgewiesen. Weitere realistische Störfälle und belastbare Fangquote gegen eine manuelle Referenz bleiben offen. Eingaberechte und Spielzustand sind externe Voraussetzungen.
3. Windows-Build, Installation auf Windows 10/11, DPI 100/150/200 %, Mehrmonitor mit negativen Koordinaten, Eingabe bei gleicher Benutzerrechte-Stufe, minimiertes Spiel, Fokuswechsel und Escape testen.
4. Die vorhandene Mac-Erfolgskontrolle für Beute, Entkommen und Frühklicks mit weiteren echten Gegenbeispielen absichern und um volle Taschen und Verbindungsabbruch erweitern. Windows-Erfolgskontrolle übertragen. Biss, Einholversuch und bestätigter Fisch bleiben getrennte Ereignisse.
5. Acht Stunden beaufsichtigter Test, dann mindestens 24 Stunden; Fehlklickrate, Fangrate, Abbruchlatenz und Ressourcenverbrauch messen. Ziel: keine Eingaben außerhalb des Spiels, Abbruch bei unklarem Zustand; Fangquote gegen manuelle Referenz messen.

## Selbstverbesserung

Aktuell umgesetzt im Mac-PoC: dauerhaft gespeicherte Erscheinungsprofile, drei begrenzte Parametervarianten, Ergebnisbewertung nach vollständigen Würfen, Vergleichswürfe, Rückfall auf Grundparameter und zusätzliche Vorlagen nur bei bestätigter Beute. Szenenprofile beschreiben Helligkeit/Farbe/Bildgröße, keine benannten Gewässer. Die neue Lernversion ist automatisiert geprüft, ihre Verbesserung im Live-Spiel noch nicht nachgewiesen.

Keine automatische Schwellenoptimierung anhand bloßer Rechtsklicks. Zunächst verlässliche Erfolgsetiketten erfassen, danach lokale Profile je Wasserbereich/Beleuchtung, vorsichtige Parameterupdates mit Rückfall auf bekannte Parameter. Erst wenn Vorlagen bei realen wechselnden Bedingungen nachweislich versagen: gezieltes Detektormodell mit eigenen gelabelten Bildern und getrenntem Testdatensatz. Nahe fremde Angler erfordern besonders viele Gegenbeispiele; die Bildauswertung allein kann Eigentümer nicht sicher beweisen.

## Warum kein „läuft immer“-Versprechen

Ein dauerhaft laufender Prozess belegt keinen dauerhaften Fangerfolg. Serverabschaltung, Logout, Kameraänderung, fremde Effekte, Kampfschaden und volle Taschen gehören zur Abnahme. Der aktuelle Stand automatisiert den Angelzyklus, behandelt aber noch nicht alle diese Zustände.
