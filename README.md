# BLP Heat Pump (Cloud) für Home Assistant

Holt die Daten der Wärmepumpe mit dem Konto der App „BLP Heat Pump“ direkt aus der SPRSUN-Cloud. Am WLAN-Modul muss nichts geändert werden.

**Stand 0.2.1:** Lesen läuft mit einer echten Anlage, Schreiben ist dort mit P01 erprobt. Beides ist der App (Paket com.blp.common) nachgebildet. Es ist keine offizielle Schnittstelle; ändert der Hersteller etwas, kann die Integration ausfallen.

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
| P07 Modus | Normal, Energiesparmodus, Nacht |
| E13 bis E16 Eco-Heiztemperaturen | 20 bis 50 °C, höchstens F54 |
| R42 bis R49 Eco-Heizfrequenzen | 30 bis 110 Hz |

- E01 bis E04 (Außentemperaturen der Eco-Kurve) werden nur angezeigt.
- Nimmt die Wärmepumpe eine Änderung nicht an, zeigt Home Assistant sofort einen Fehler. Die Cloud liefert den neuen Wert oft erst nach etwa einer Minute. Bis dahin zeigt das Feld den gesendeten Wert; kommt er nach 5 Minuten nicht zurück, springt es auf den alten Wert und eine Warnung steht im Protokoll.
- Die letzten 20 Schreibvorgänge seit dem Start stehen in der Diagnosedatei.
- Beim Ausschalten im Winter an den Frostschutz der Außenleitungen denken.

## Änderungen

- **0.2.1:** Kein Fehlalarm mehr, wenn die Cloud den neuen Wert verzögert liefert.
- **0.2.0:** Schreibzugriff mit Grenzen und Rückprüfung, Anzeige von E01 bis E04.
- **0.1.0:** Erste Version, nur lesend.
