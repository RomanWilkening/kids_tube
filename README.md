# Kids Tube

Eine werbefreie Videothek fürs Heimnetz. Erwachsene fügen einzelne YouTube-Links hinzu. Kinder sehen die fertigen Videos als große Kacheln und kommen nach der Wiedergabe automatisch zur Übersicht zurück.

## Mit Docker Compose starten

1. Lade [compose.yaml](https://raw.githubusercontent.com/RomanWilkening/kids_tube/main/compose.yaml) und [.env.example](https://raw.githubusercontent.com/RomanWilkening/kids_tube/main/.env.example) auf deinen Docker-Host.
2. Kopiere `.env.example` nach `.env` und setze `ADMIN_PASSWORD`. Verwende bei einem Passwort mit Dollarzeichen in der `.env` einfache Anführungszeichen.
3. Starte im selben Verzeichnis:

   ```sh
   docker compose up -d
   ```

Die Seite ist im Heimnetz über `http://IP-DES-DOCKER-HOSTS:3000` erreichbar. Der Host-Port lässt sich mit `KIDS_TUBE_PORT` ändern. Für einen HTTPS-Reverse-Proxy setze `COOKIE_SECURE=1`. Das Standard-Setup überträgt das Admin-Passwort über HTTP und ist für ein vertrauenswürdiges Heimnetz gedacht.

Das Image `ghcr.io/romanwilkening/kids_tube:latest` wird per GitHub Actions für Linux auf x86-64 und ARM64 gebaut. Falls das GHCR-Paket privat ist, melde den Docker-Host mit einem GitHub-PAT mit `read:packages` über `docker login ghcr.io` an. Die Paket-Sichtbarkeit lässt sich auf GitHub in den Package settings ändern.

## Videos verwalten

Öffne **Für Erwachsene**, melde dich an und füge einen YouTube-Link ein. Der Import läuft im Hintergrund. Nach Download und Aufbereitung erscheint das Video in der Kinderübersicht. Die Verwaltung zeigt auch Fehler an und erlaubt erneute Versuche oder das Entfernen eines Videos.

Der Import verwendet die beste verfügbare Video- und Audiospur. Für die Wiedergabe wird das Video in voller Auflösung als H.264/AAC-MP4 abgelegt. Wenn die Videospur schon kompatibel ist, wird sie direkt übernommen. Die Umwandlung von hochauflösenden Videos kann je nach Host länger dauern und benötigt vorübergehend Platz für Quelle und Zieldatei. Die Wiedergabe erfolgt lokal ohne Kontakt zu YouTube. Geschützte Inhalte und laufende Livestreams werden nicht importiert. Lade nur Videos herunter, für die du die Erlaubnis hast.

## Daten und Updates

Das Volume `kids-tube-data` enthält Videos, Vorschaubilder und die SQLite-Datenbank. Sichere es bei gestopptem Container. Betreibe eine Instanz pro Volume. Zum Aktualisieren:

```sh
docker compose pull
docker compose up -d
```

Für einen lokalen Image-Build kannst du `docker build -t ghcr.io/romanwilkening/kids_tube:latest .` verwenden.

### SQLite kann die Datenbank nicht öffnen

Der Webdienst verwendet UID und GID `10001`. Die aktuelle Compose-Datei korrigiert beim Initialisieren die Eigentümer im dedizierten Datenvolume. Bei `sqlite3.OperationalError: unable to open database file` übernimm die aktuelle [compose.yaml](https://raw.githubusercontent.com/RomanWilkening/kids_tube/main/compose.yaml) in dein bestehendes Compose-Projekt und führe im selben Verzeichnis aus:

```sh
docker compose stop kids-tube
docker compose run --rm kids-tube-data-init
docker compose up -d
```

Verwende denselben Compose-Projektnamen, damit die vorhandene Mediathek eingebunden bleibt. Bei einem eigenen Bind-Mount braucht die Webanwendung Schreibzugriff auf das Datenverzeichnis und die SQLite-Datei. Prüfe bei einem Fehlschlag des Initialisierungsschritts, ob der Mount schreibgeschützt ist oder das Dateisystem Eigentümerwechsel verbietet.

## Als App installieren

Rufe Kids Tube über eine HTTPS-Adresse mit gültigem Zertifikat auf, z. B. hinter einem Reverse-Proxy. `http://localhost` funktioniert ebenfalls auf dem Gerät, auf dem der Dienst läuft. Eine LAN-IP über HTTP ermöglicht die Nutzung im Browser, bietet aber keine vollständige PWA-Unterstützung.

Wenn der Browser die Installation anbietet, erscheint **Installieren** in der Übersicht. Auf iPhone und iPad wähle in Safari **Teilen → Zum Home-Bildschirm**. Die App spielt Videos vom eigenen Kids-Tube-Server ab und braucht eine Verbindung zu diesem Server.

Unter **Für Erwachsene → Bearbeiten** kannst du den Titel ändern und im Video zum gewünschten Bild spulen. Wähle **Aktuelles Bild übernehmen** und dann **Speichern**.

Ziehe in der Verwaltung ein Video am Griff an seine neue Position. Die Reihenfolge wird beim Loslassen gespeichert. Mit der Tastatur wählst du den Griff per Leertaste, verschiebst das Video mit den Pfeiltasten und legst es mit Eingabe ab. Sobald du eine Reihenfolge festlegst, erscheinen neu importierte Videos am Ende.
