# Fishing-Bots: Markt- und Projektprüfung

Recherche am 11.10.2026 anhand der jeweiligen Anbieter-/Projektseiten. Angaben beschreiben den dokumentierten Ansatz; die Programme wurden nicht installiert und ihre Fangquote oder Forever-Kompatibilität nicht unabhängig bestätigt. Keines liefert hier einen belastbaren Nachweis eines störungsfreien 24/7-Betriebs auf Forever 1.60.1.70338.

| Projekt | Dokumentierter Ansatz | Einrichtungsaufwand / Relevanz |
|---|---|---|
| [FishingFun](https://github.com/julianperrott/FishingFun) | C#/WPF, Farbklassifikation und vertikale Schwimmerbewegung | Visual Studio/.NET; Farbschwellen können bei Abendlicht angepasst werden müssen; nützliche Referenz für Zustandsmaschine |
| [Serlopal/wow_fishing_bot](https://github.com/Serlopal/wow_fishing_bot) | Python/PyQt, Cursor-basierte Suche, statistische Erkennung von Bildänderungen | Mehrere Python-Bibliotheken und UI-Einstellungen; adaptive Statistik interessant, Cursor-Suche aufwendiger |
| [RomainGiraud/fisher](https://github.com/RomainGiraud/fisher) | OpenCV-Vorlagen oder YOLO, auswählbare Suchregion | Für eigenes YOLO-Modell verlangt die Anleitung mindestens 100 Rohbilder plus Labeling; größerer Aufwand als Vorlage |
| [nanidev/wowfishbot](https://github.com/nanidev/wowfishbot) | Windows/.NET, Schwimmermuster und aufgenommener Biss-Sound, optional Interact-Modus | Klangaufnahme/Kalibrierung; README bestätigt 1.12.1, andere Versionen nicht gleichermaßen; keine bestätigte Forever-Abnahme |
| [FishBot.org](https://fishbot.org/) | Frühere Seiten bewerben externe Screen-/Input-Automation | Aktuelle Startseite meldet ausdrücklich deaktiviert/nicht mehr verfügbar. Ältere Suchtreffer mit Download- und Preisangaben sind kein Verfügbarkeitsnachweis |

Folgerung für die eigene Implementierung: zuerst eine kleine, nachvollziehbare CPU-Lösung mit Einrichtung in der Oberfläche, dann an realen Daten verbessern. Sound kann ein späteres zweites Signal sein; fremde Angelgeräusche allein sind kein zuverlässiger Fangindikator. Anbieterbehauptungen wie „undetected“ sind keine technische Garantie und wurden nicht übernommen.
