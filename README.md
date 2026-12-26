# BLP Heat Pump (Cloud) für Home Assistant

Holt die Daten der Wärmepumpe mit dem Konto der App „BLP Heat Pump“ direkt aus der SPRSUN-Cloud. Am WLAN-Modul muss nichts geändert werden.

**Stand 0.3.2:** Lesen läuft mit einer echten Anlage, Schreiben ist dort mit P01 erprobt. Die Warmwasser-Einstellungen sind nur simuliert getestet. Beides ist der App (Paket com.blp.common) nachgebildet. Es ist keine offizielle Schnittstelle; ändert der Hersteller etwas, kann die Integration ausfallen.

## Installation

1. `custom_components/blp_heatpump_cloud` nach `/config/custom_components/` kopieren, Home Assistant neu starten.
2. Einstellungen > Geräte & Dienste > Integration hinzufügen > „BLP Heat Pump (Cloud)“.
3. Mit den Zugangsdaten der App anmelden.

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
| E13 bis E16 Eco-Heiztemperaturen | 20 bis 50 °C, höchstens F54 |
| R42 bis R49 Eco-Heizfrequenzen | 30 bis 110 Hz |
| E17 bis E20 Eco-Warmwassertemperaturen | 20 bis 55 °C, höchstens F54 |
| R00 bis R03, R30 bis R33 Warmwasserfrequenzen (Normal) | 30 bis 110 Hz |
| R34 bis R41 Eco-Warmwasserfrequenzen | 30 bis 110 Hz |

- E01 bis E08 (Außentemperaturen der Eco-Kurven) werden nur angezeigt.
- Einen Heizmodus mit Warmwasser erst wählen, wenn der Warmwasserkreis angeschlossen und der Speicherfühler gesetzt ist.
- SG-Ready (nur neuere Regler): Die beiden Signale sind Kontakte an der Wärmepumpe und werden nur angezeigt. Die Funktion selbst lässt sich mit dem standardmäßig deaktivierten Schalter „SG-Ready-Funktion“ freigeben.
- Nimmt die Wärmepumpe eine Änderung nicht an, zeigt Home Assistant sofort einen Fehler. Die Cloud liefert den neuen Wert oft erst nach etwa einer Minute. Bis dahin zeigt das Feld den gesendeten Wert; kommt er nach 5 Minuten nicht zurück, springt es auf den alten Wert und eine Warnung steht im Protokoll.
- Die letzten 20 Schreibvorgänge seit dem Start stehen in der Diagnosedatei.
- Beim Ausschalten im Winter an den Frostschutz der Außenleitungen denken.

## Datenvolumen (ab 0.3.1)

Die Integration fragt die Cloud standardmäßig alle 5 Minuten ab und trennt sich dazwischen. Mit dem Schieberegler „Abfrageintervall“ am Gerät (oder dem Zahnrad der Integration) sind 1 bis 15 Minuten möglich, 0 hält die Verbindung dauerhaft offen (etwa alle 10 Sekunden neue Werte). Einstellungen werden immer sofort gesendet.

Geschätzt je Monat: 100 bis 200 MB bei 5 Minuten, 35 bis 70 MB bei 15 Minuten, 0,5 bis 2 GB bei Dauerverbindung. Der Sensor „Datenvolumen geschätzt“ zählt mit. Der Verkehr des WLAN-Moduls der Wärmepumpe ist darin nicht enthalten.

## Änderungen

- **0.3.2:** Schieberegler „Abfrageintervall“ am Gerät.
- **0.3.1:** Einstellbares Abfrageintervall und Sensor für das Datenvolumen.
- **0.3.0:** Heizmodus P06, Warmwasser-Einstellungen und -Frequenzen, Anzeige der SG-Ready-Signale.
- **0.2.1:** Kein Fehlalarm mehr, wenn die Cloud den neuen Wert verzögert liefert.
- **0.2.0:** Schreibzugriff mit Grenzen und Rückprüfung, Anzeige von E01 bis E04.
- **0.1.0:** Erste Version, nur lesend.
