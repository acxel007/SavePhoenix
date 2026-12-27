# SavePhoenix · Beta privada - Rescate 01 · Kurzanleitung

**Rescate 01.** Nach der Zustimmung kannst du im ersten Schritt einen Namen eingeben und weitergehen oder das Feld leer lassen. Öffne den Avatar → **Aktueller Benutzer → Namen ändern**. Dort kannst du auch Google verbinden. Der lokale Modus und jedes Konto haben auf diesem PC eigene Namen. Verwende einen Spitznamen wie Luna. Er erscheint im Ordner künftiger USB-Exporte. Vorhandene Sicherungen bleiben an ihrem Platz. Bei der ersten manuellen Google-Verbindung kannst du den lokalen Vorschlag ändern und **Namen speichern** oder **Überspringen** wählen. Die Entscheidung bleibt für dieses Konto auf diesem PC. Nach dem Überspringen erscheint die Frage nicht erneut.

Lies vor der Zustimmung die Entwürfe der privaten Beta (beta-2). In den Einstellungen kannst du sie erneut lesen. Schließe das Tutorial vor dem Spielen, da Erkennung und Synchronisierung pausieren. Manuelles Sichern ist ohne .exe möglich. Der lokale Verlauf wird automatisch angelegt. Enthält er bereits Sicherungen, erscheint vor der Dateiauswahl beim PG-Import ein Hinweis. Nutze **Gewählte Version wiederherstellen** für vorhandene Sicherungen. Leere den Verlauf nie für einen Import.

PG-Sicherungen im ZIP-Format erlauben nur unverschlüsselte Einträge vom Typ STORED oder DEFLATED. Die Prüfung lässt vorhandene Sicherungen unverändert und führt keine neue Größenbegrenzung für Spielstände ein.

**Freiwillige** — Sichere lokal oder auf USB, ohne Google zu verbinden. Fordere keine OAuth-JSON-Dateien, Tokens oder Zugangsdaten an und gib sie nicht weiter.

**Nur für die autorisierte Projektleitung** — Fehlt der Client, wähle **Einstellungen → Google Drive → Google OAuth-Client importieren** und öffne die ursprüngliche JSON-Datei des Desktop-Clients, ohne sie umzubenennen. Sie gehört in kein Paket für Dritte. Beim Update unter demselben Windows-Konto bleiben Profile und der importierte Client erhalten. Autorisiere nach einem Clientwechsel dasselbe Google-Konto erneut und prüfe das Ziel.

[Español](GUIA.md) · [English](GUIDE.en.md) · [Português](../README.pt.md) · [Français](GUIDE.fr.md) · [简体中文](GUIDE.zh-CN.md) · [日本語](GUIDE.ja.md)

**Spielstände schützen.** Beim Importieren und Wiederherstellen lehnt SavePhoenix beschädigte oder doppelte PG-Indizes und mehrdeutige Pfade ab. Die Grenze von 16 MiB gilt nur für `index.json`. Nach einer unterbrochenen Wiederherstellung an mehreren Speicherorten prüft SavePhoenix das Protokoll, alle Ziele und die vorherigen Kopien, bevor es Dateien verschiebt. Schlägt die Prüfung fehl, lassen Sie das Spiel geschlossen, behalten Sie die Dateien und das Protokoll und stellen Sie vor einem erneuten Versuch den Zugriff auf alle Speicherorte wieder her.

Diese private Beta unterstützt sieben Sprachen. Español · English · Português (Brasil) · Français · Deutsch · 简体中文 · 日本語. Tests auf Windows-PC und Legion Go mit echtem USB-Laufwerk und Google-Konto stehen aus. Google-Test ist ausschließlich für autorisierte Tests durch die Projektleitung bestimmt. Gib diese Variante nicht weiter.

Der Katalog von Rescate 01 umfasst Stardew Valley, Factorio, Cyberpunk 2077, The Witcher 3, Hades II und Fallout 4. Als weitere Titel kommen Baldur's Gate 3 (Public), Skyrim (2011), Hades und Transistor hinzu. Wähle für andere Spiele die Dateien oder Ordner selbst aus. Steam ist optional.

Entpacke das Paket in einen neuen Ordner und folge der Startanleitung in ABRIR.txt. Wähle im Sprachmenü **Deutsch**. SavePhoenix merkt sich die Auswahl. Für den ersten Test brauchst du kein Google-Konto.

## Einen Spielstand sichern und wiederherstellen

1. Erstelle einen eigenen Testordner mit der Datei `test.sav` und dem Inhalt „Stand A“. Schließe den Editor.
2. Wähle **Hinzufügen**. Gib einen Testnamen ein und wähle über **+ Ordner** den Testordner. Bei einem echten Spiel gehört hier der Ordner mit deinem Fortschritt hin. Vermeide den Installationsordner und das Ziel der Sicherungen.
3. Wähle **Nur auf diesem PC** und **Per Klick auf „Jetzt sichern“**. Für diesen Test bleibt die Startdatei leer. Klicke auf **Einstellungen speichern**.
4. Klicke auf **Jetzt sichern**. Ändere die Datei auf „Stand B“, schließe den Editor und sichere erneut.
5. Wähle im **Verlauf** die erste Version und **Gewählte Version wiederherstellen**. Brich zuerst ab und prüfe, ob B erhalten bleibt. Wiederhole den Schritt, prüfe den Zielpfad und bestätige bei beendetem Spiel. Die Datei sollte wieder „Stand A“ enthalten.

Für **Automatisch beim Beenden** brauchst du die tatsächliche .exe des Spiels. Aktiviere die Hintergrundüberwachung, wenn du über Steam oder eine Verknüpfung startest. Lass SavePhoenix geöffnet. Wann eine Sicherung entsteht und ob sie synchronisiert wird, legst du getrennt fest.

**Bekannte Spielstände suchen** öffnet ein Menü, ohne Steam abzufragen. Wir empfehlen die Auswahl nach Titel. Mit **Ohne Steam nach Titel wählen** prüfst du den Standardordner eines einzelnen Titels, ohne die Installation zu prüfen. Kontrolliere Quelle und Pfad vor der Übernahme. Bei Hades, Hades II und Transistor kann der Ordner auch Einstellungen und Protokolle enthalten. Wähle im Editor direkt **+ Ordner** oder **+ Dateien** für eine manuelle Auswahl. **Installierte Steam-Spiele suchen (optional)** prüft die Installation der Katalogtitel. **Lokale Ordner und Steam durchsuchen (erweitert)** bietet die bisherige Suche in lokalen Ordnern und der Steam-Hauptbibliothek.

## Anwendungen und Dokumente

Bestehende Profile für Anwendungen und Dokumente bleiben verfügbar. **Hinzufügen** öffnet direkt das Spielformular. Lass Browserprofile, Passwörter und Schlüssel weg. Der Filter erkennt nicht alle vertraulichen Daten. Schließe die Anwendung vor Sicherung und Wiederherstellung. Diese Profile arbeiten manuell und lokal, ohne Prozessüberwachung, Drive oder automatische USB-Kopie.

## USB und ZIP

- Wähle im Verlauf eine Version. **Wiederherstellung und USB → Sicherung exportieren** kopiert die gewählte Version auf ein Laufwerk. Das ZIP ist unverschlüsselt. Richte auf dem Zielgerät ein gleichnamiges manuelles lokales Profil mit leerem Verlauf, denselben Speicherort-IDs und den dortigen Pfaden ein. Wähle **SavePhoenix-ZIP importieren**. Prüfe danach den Verlauf und stelle die gewünschte Version ausdrücklich wieder her.
- Für ältere Spielstände ohne SavePhoenix-Archiv nutze **Spielstand importieren**. Das Spiel darf nur einen Speicherort haben. Prüfe Quelle und Ziel. Die lokale Kopie bleibt separat. Mit **Import wiederherstellen** kannst du sie bei beendetem Spiel übernehmen.
- Für eine automatische Kopie aktiviere **Automatik → Externe Sicherung beim Beenden**. Bei ausstehender Sicherung schließe das ursprünglich gewählte Laufwerk an. Derselbe Laufwerksbuchstabe reicht nicht. Warte vor dem Entfernen auf die Bestätigung.

## Google Drive auf PC und Legion Go

Die Standardversion enthält keine Google-Zugangsdaten. Fehlt die Einrichtung, frage das Testteam oder arbeite lokal weiter.

1. Wähle **Mit Google verbinden**, erteile die Berechtigung im Browser und prüfe das Konto in SavePhoenix. Wähle **SavePhoenix erstellen oder verwenden** oder gehe zu **Einstellungen → Google Drive → Ordner ändern**.
2. Wähle im Spielprofil **Sicherungen synchronisieren** und **Auf diesem PC + Google Drive**. Sichere bei beendetem Spiel und wähle **Verlauf synchronisieren und aktualisieren**. Prüfe vor dem Gerätewechsel, ob der Upload abgeschlossen ist.
3. Verwende auf dem zweiten Gerät dasselbe Konto und denselben Drive-Ordner. Wähle in der **Drive-Bibliothek** bei Bedarf **Spiel verknüpfen**. Gib die lokale Startdatei und die dortigen Speicherorte an. Prüfe die IDs.
4. Markiere nur bereite Spiele, beende sie und prüfe die Zusammenfassung vor **Auswahl wiederherstellen**. Bei Konflikten beide Versionen behalten und zuerst vergleichen. Öffne das Spiel anschließend und prüfe den Fortschritt.

Bei Google OAuth im Modus External/Testing mit der Berechtigung drive.file läuft das Aktualisierungstoken nach sieben Tagen ab. Autorisiere dasselbe Konto erneut. Bei abgelaufenem oder widerrufenem Zugriff pausieren die Verbindungsversuche dieser Sitzung. Wähle **Mit Google verbinden** und prüfe vor der Synchronisierung den Ordner. Die lokale Sicherung bleibt erhalten. Prüfe sie im Verlauf.

## Datenschutz und Hilfe

**Lokale Statistiken** sind freiwillig und gelten nur für die aktuelle Sitzung. **Deaktivieren und löschen** entfernt die Zähler im Arbeitsspeicher. Bereits exportierte Dateien bleiben erhalten.

Nach einer möglichen Unterbrechung kannst du den Kurzbericht prüfen, dich später erinnern lassen oder den Hinweis verwerfen. Die Ursache ist unbekannt. Angezeigt wird die aktuelle Programmversion.

Unter **Problem melden → Prüfen und exportieren** siehst du den Bericht vor dem Speichern. Für die JSON-Statistik und Originalfotos ist jeweils eine eigene Zustimmung nötig. Prüfe Kommentare, sichtbare Bildinhalte und EXIF-Metadaten einschließlich GPS-Standort.

Wähle einen lokalen, nicht synchronisierten Ordner außerhalb von Spielständen, Importen und Sicherungszielen. Ist ein eingerichtetes externes Laufwerk nicht überprüfbar, schließe es an oder prüfe die Zieleinstellungen. SavePhoenix erkennt nicht jeden Synchronisierungsdienst. Es gibt keinen automatischen Versand und keine voreingestellte Empfängeradresse. Hänge die geprüfte Datei bei Bedarf selbst an. GitHub-Issues sind öffentlich.

Unter Linux lag die mittlere CPU-Last bei simuliertem Spielbetrieb je nach Profilanzahl bei 0,29–0,72 % eines Kerns. Der residente Speicher betrug etwa 33 MiB. Bei laufendem Spiel oder unklarem Status gab es keine ZIP-, Sicherungs-, Kopier-, Synchronisierungs- oder Netzwerkvorgänge. Das sind keine Windows-Messwerte. Abbildungen können ältere Versionen zeigen.

Mit Google verbunden? Öffne die Drive-Bibliothek und wähle **Bibliothek auf USB exportieren**. Bestätige einen privaten Ordner. Alle überprüfbaren Versionen in Drive werden kopiert, auch für Spiele ohne lokales Profil. Die ZIP-Dateien sind unverschlüsselt. Warte vor dem Abziehen auf das Ergebnis. Fehlt der Index oder ist `complete` falsch, ist der Export unvollständig.
