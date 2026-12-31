# BLP Heat Pump (Cloud) für Home Assistant

Holt die Daten der Wärmepumpe mit dem Konto der App „BLP Heat Pump“ aus der SPRSUN-Cloud oder ab 0.4.0 direkt vom WLAN-Modul im eigenen Netz. Für den Cloud-Betrieb muss am Modul nichts geändert werden, für den lokalen Betrieb eine Adresse (siehe [Lokaler Betrieb](#lokaler-betrieb-ab-040)).

**Stand 0.4.1:** Lesen über die Cloud läuft mit einer echten Anlage, Schreiben ist dort mit P01 erprobt. Der lokale Betrieb ist mit einem Mitschnitt dieser Anlage und einem nachgebildeten Modul getestet. Die Warmwasser-Einstellungen sind nur simuliert getestet. Beides ist der App (Paket com.blp.common) nachgebildet. Es ist keine offizielle Schnittstelle; ändert der Hersteller etwas, kann die Integration ausfallen.

## Installation

1. `custom_components/blp_heatpump_cloud` nach `/config/custom_components/` kopieren, Home Assistant neu starten.
2. Einstellungen > Geräte & Dienste > Integration hinzufügen > „BLP Heat Pump (Cloud)“.
3. Mit den Zugangsdaten der App anmelden.

## Lokaler Betrieb (ab 0.4.0)

Am Gerät gibt es die Auswahl „Datenquelle“:

| Datenquelle | Internetverkehr | App „BLP Heat Pump“ |
|---|---|---|
| Cloud | je nach Abfrageintervall, siehe [Datenvolumen](#datenvolumen-ab-031) | funktioniert |
| Lokal mit App | gering: Lebenszeichen des Moduls und was die App abruft | funktioniert |
| Nur lokal | keiner für die Messwerte und Einstellungen | ohne Funktion |

Lokal kommen etwa alle 30 Sekunden neue Werte. Sensoren, Schalter und Verlauf bleiben beim Umstellen dieselben. Nur für den SPRSUN-eigenen Regler mit WLAN-Modul Elfin EW11/EW11A.

### Vorbereitung

1. Home Assistant im Router eine feste IP-Adresse geben.
2. Die Integration einmal in der Cloud-Einstellung starten, bis Werte da sind. Sie merkt sich dabei das Gerät.
3. Am Gerät „Datenquelle“ auf „Lokal mit App“ oder „Nur lokal“ stellen. Home Assistant wartet jetzt auf Port 1886 auf das Modul.

### WLAN-Modul umstellen

1. Im Browser die IP-Adresse des Moduls öffnen (steht im Router) und anmelden.
2. In den Kommunikationseinstellungen den Eintrag `netp` öffnen und die bisherigen Werte notieren.
3. Nur die Serveradresse ändern:

   | Feld in `netp` | vorher | nachher |
   |---|---|---|
   | Server | `m2m.sprsun.com` | IP-Adresse von Home Assistant, z. B. `192.168.0.148` |
   | Port | `1886` | `1886` (bleibt) |

4. Speichern und das Modul neu starten.
5. Nach ein bis zwei Minuten steht „Verbindung“ am Gerät auf verbunden.

Nicht ändern: Registrierungscode (`TCP-REG-…`), Heartbeat (`TCP-PING`), den Eintrag `ota` und die seriellen Einstellungen. Ein zusätzlicher Eintrag (Socket) ist nicht nötig. Port 1886 nicht im Router nach außen freigeben.

### Zurück zur Cloud

1. Im Modul bei `netp` wieder `m2m.sprsun.com` eintragen, speichern, Modul neu starten.
2. „Datenquelle“ auf „Cloud“ stellen.

Beides gehört zusammen: Zeigt `netp` noch auf Home Assistant und steht die Datenquelle auf „Cloud“, kommen weder hier noch in der App Werte an.

### Wenn keine Werte kommen

- „Lokal mit App“ und „Nur lokal“ brauchen Port 1886 für sich allein. Eine andere Integration auf diesem Port vorher entfernen.
- Ist Home Assistant aus, läuft die Wärmepumpe mit ihren Einstellungen weiter. Nur Fernzugriff und App fehlen so lange.
- Ist die Cloud nicht erreichbar, arbeitet „Lokal mit App“ lokal weiter.
- Die Diagnosedatei enthält die letzten Telegramme.

## Gut zu wissen

- Das Passwort liegt wie bei anderen Integrationen in der Konfiguration von Home Assistant. An die Cloud geht es wie bei der App als MD5-Hash über HTTPS.
- Meldet die Cloud die Sitzung kurz nach der Anmeldung ab (z. B. durch die App), wartet die Integration 10 Minuten. Passiert das regelmäßig, ein eigenes Konto für Home Assistant verwenden.
- Weitere Messwerte sind angelegt, aber deaktiviert.
- Bei Problemen: Integration > drei Punkte > Diagnose herunterladen. Zugangsdaten, Token, MAC und Geräteschlüssel sind nicht enthalten.

## Einstellen (ab 0.2.0)

Nur für den SPRSUN-eigenen Regler. Andere Parameter sind nicht schreibbar.

| Einstellung | Bereich |
|---|---|
| Ein/Aus | |
| P01 Heizsollwert | 20 bis 50 °C, höchstens F54 |
| P03 Schaltdifferenz | 2 bis 10 K |
| P04 Warmwassersollwert | 20 bis 55 °C, höchstens F54 |
| P05 Schaltdifferenz Warmwasser | 2 bis 10 K |
| P06 Heizmodus | Heizung, Heizung und Warmwasser, Nur Warmwasser |
| P07 Modus | Normal, Energiesparmodus, Nacht |
| E01 bis E04 Eco-Außentemperaturen (Heizung) | -25 bis 20 °C, aufsteigend |
| E13 bis E16 Eco-Heiztemperaturen | 20 bis 50 °C, höchstens F54 |
| R42 bis R49 Eco-Heizfrequenzen | 30 bis 110 Hz |
| E17 bis E20 Eco-Warmwassertemperaturen | 20 bis 55 °C, höchstens F54 |
| R00 bis R03, R30 bis R33 Warmwasserfrequenzen (Normal) | 30 bis 110 Hz |
| R34 bis R41 Eco-Warmwasserfrequenzen | 30 bis 110 Hz |

- E01 bis E04 gehören paarweise zu E13 bis E16: Bei Außentemperatur E01 gilt Heiztemperatur E13 und so weiter. Beim Verschieben auf die Reihenfolge achten, jeder Wert muss wärmer sein als der vorige.
- E05 bis E08 (Außentemperaturen der Eco-Warmwasserkurve) werden nur angezeigt.
- Einen Heizmodus mit Warmwasser erst wählen, wenn der Warmwasserkreis angeschlossen und der Speicherfühler gesetzt ist.
- SG-Ready (nur neuere Regler): Die beiden Signale sind Kontakte an der Wärmepumpe und werden nur angezeigt. Die Funktion selbst lässt sich mit dem standardmäßig deaktivierten Schalter „SG-Ready-Funktion“ freigeben.
- Nimmt die Wärmepumpe eine Änderung nicht an, zeigt Home Assistant sofort einen Fehler. Die Cloud liefert den neuen Wert oft erst nach etwa einer Minute. Bis dahin zeigt das Feld den gesendeten Wert; kommt er nach 5 Minuten nicht zurück, springt es auf den alten Wert und eine Warnung steht im Protokoll.
- Die letzten 20 Schreibvorgänge seit dem Start stehen in der Diagnosedatei.
- Beim Ausschalten im Winter an den Frostschutz der Außenleitungen denken.

## Datenvolumen (ab 0.3.1)

Am wenigsten Verkehr entsteht mit der Datenquelle „Nur lokal“: Dann spricht weder die Integration noch der `netp`-Eintrag des Moduls mit der Cloud. Nur die Gerätebeschreibung (etwa 350 KB) wird beim Start neu geladen, wenn sie älter als 30 Tage ist. Der Eintrag `ota` für Firmware-Updates bleibt davon unberührt.

Mit der Datenquelle „Cloud“ fragt die Integration die Cloud standardmäßig alle 5 Minuten ab und trennt sich dazwischen. Mit dem Schieberegler „Abfrageintervall“ am Gerät (oder dem Zahnrad der Integration) sind 1 bis 15 Minuten möglich, 0 hält die Verbindung dauerhaft offen (etwa alle 10 Sekunden neue Werte). Einstellungen werden immer sofort gesendet.

Geschätzt je Monat: 100 bis 200 MB bei 5 Minuten, 35 bis 70 MB bei 15 Minuten, 0,5 bis 2 GB bei Dauerverbindung. Der Sensor „Datenvolumen geschätzt“ zählt mit. Der Verkehr des WLAN-Moduls der Wärmepumpe ist darin nicht enthalten.

## Änderungen

- **0.4.1:** E01 bis E04 (Außentemperaturen der Eco-Heizkurve) einstellbar.
- **0.4.0:** Lokaler Betrieb ohne Cloud oder parallel zur App, Auswahl „Datenquelle“.
- **0.3.2:** Schieberegler „Abfrageintervall“ am Gerät.
- **0.3.1:** Einstellbares Abfrageintervall und Sensor für das Datenvolumen.
- **0.3.0:** Heizmodus P06, Warmwasser-Einstellungen und -Frequenzen, Anzeige der SG-Ready-Signale.
- **0.2.1:** Kein Fehlalarm mehr, wenn die Cloud den neuen Wert verzögert liefert.
- **0.2.0:** Schreibzugriff mit Grenzen und Rückprüfung, Anzeige von E01 bis E04.
- **0.1.0:** Erste Version, nur lesend.
