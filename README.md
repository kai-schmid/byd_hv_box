# BYD Battery-Box HV for Home Assistant

[Deutsch](#deutsch) · [English](#english)

## Deutsch

Überwache eine ältere BYD Battery-Box HV über ihre lokale Weboberfläche. Die Integration stellt 17 Standard-Sensoren bereit und kann optional einzelne Zellspannungen und Modul-Diagnosewerte in Home Assistant bereitstellen.

### Funktionen

- **Gemeinsame Abfrage** — Ein einziger Daten-Coordinator von Home Assistant aktualisiert die Messwerte alle 60 Sekunden. Alle Sensoren nutzen dieselben Ergebnisse. Die Netzwerkanfragen laufen im Hintergrund, mit Zeitlimits für Verbindungsaufbau und Lesen.
- **Optionale Zell- und Modulüberwachung** — Mit der Option **Zellen und Module überwachen** (`cell_voltages`) liest die Integration einzelne Zellspannungen, Modul-Seriennummern, Modulspannungen, Zellspannungsdifferenzen, Temperaturmessungen und den bei jeder Zelle angezeigten `BalanceCtrl`-Zustand. Die Nummern der Module, Zellen und Temperatursensoren ermittelt die Integration aus den Daten, die der Akku meldet.
- **Leistung in Watt** — Die Integration rechnet Leistung, die in Kilowatt gemeldet wird, in Watt um. Hat das Leistungsfeld keine erkannte Einheit, nutzt sie Pack-Spannung mal Strom, sofern beide Werte vorliegen.
- **Anzeigegenauigkeit** — Spannungs-, Strom- und Energiesensoren zeigen standardmäßig drei Nachkommastellen. Die Anzeigeeinstellungen pro Entität in Home Assistant haben Vorrang.

Die Überwachung einzelner Zellspannungen wurde an einer älteren BYD Battery-Box HV 10.2 mit Firmware **V3.013C** getestet. Das System meldete **128 Zellspannungen** in acht B-Plus-H-1.28-Modulen. Welche Diagnosewerte verfügbar sind, hängt von den Feldern ab, die die Weboberfläche des Akkus bereitstellt.

### Voraussetzungen

- Home Assistant 2026.7 oder neuer. Die Integration nutzt `UnitOfRatio`, das Home Assistant mit dieser Version eingeführt hat. Ältere Versionen kennen es nicht, die Integration lädt dort deshalb nicht.
- Eine ältere BYD Battery-Box HV, die Home Assistant über ihre lokale Weboberfläche erreichen kann.

### Installation

1. Installiere die Integration über den Marketplace (**Einstellungen → Marketplace**), indem du `https://github.com/ToniBecause/byd_hv_box` als benutzerdefiniertes Repository hinzufügst. Manuell kopierst du den Ordner `custom_components/byd_hv_box/` aus diesem Repository in den Ordner `custom_components/` deines Home-Assistant-Konfigurationsordners.
2. Starte Home Assistant neu.
3. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und wähle **BYD HV BOX**.
4. Gib die lokale Adresse deines Akkus und die Zugangsdaten seiner Weboberfläche ein. Mit **Zellen und Module überwachen** schaltest du die einzelnen Zellspannungen und die Modul-Diagnosewerte ein. Beim Speichern prüft die Integration, ob sie den Akku erreicht und die Anmeldung akzeptiert wird.

Die Einstellung **Zellen und Module überwachen** änderst du später unter **Einstellungen → Geräte & Dienste → BYD HV BOX → Konfigurieren**. Die Integration lädt sich danach selbst neu.

Ändert sich die Adresse oder das Passwort des Akkus, öffnest du unter **Einstellungen → Geräte & Dienste → BYD HV BOX** das Menü (⋮) des Eintrags und wählst **Neu konfigurieren**. Deine Sensoren und ihr Verlauf bleiben dabei erhalten, auch wenn sich die Adresse ändert. Lehnt der Akku die gespeicherten Zugangsdaten ab, zeigt Home Assistant selbst eine Meldung an, über die du die neuen Zugangsdaten eingibst.

Die Integration spricht mit dem Akku über unverschlüsseltes `http://`. Benutzername und Passwort laufen daher unverschlüsselt durch dein lokales Netzwerk. Nutze sie nur in einem Netzwerk, dem du vertraust.

#### Update von der YAML-Konfiguration

Bisher hast du die Integration in der `configuration.yaml` eingetragen. Dieser Eintrag funktioniert weiter: Home Assistant übernimmt `host`, `username`, `password` und `cell_voltages` beim Start in einen Konfigurationseintrag und zeigt eine Reparaturmeldung an. Die Übernahme prüft die Verbindung nicht. Danach entfernst du den Eintrag `platform: byd_hv_box` aus deiner `sensor:`-Konfiguration und startest Home Assistant neu. Die eindeutigen IDs der Sensoren bleiben gleich, sodass Home Assistant ihre registrierten Entitäts-IDs weiterverwenden kann.

```yaml
sensor:
  - platform: byd_hv_box
    host: YOUR_BYD_BOX_IP
    username: !secret byd_username
    password: !secret byd_password
    cell_voltages: true
```

### Standard-Sensoren

| Gruppe | Messwerte |
| --- | --- |
| Elektrisch | Array-Spannung, Pack-Spannung, Strom, Leistung und Ladestand |
| Temperatur | Systemtemperatur sowie minimale und maximale Zelltemperatur |
| Zell-Extremwerte | Minimale und maximale Zellspannung sowie die gemeldeten Positionen der Spannungs- und Temperatur-Extremwerte |
| Gesamtwerte (Lebensdauer) | Gesamte Lade-Energie, gesamte Entlade-Energie und Gesamtzahl der Zyklen |

### Optionale Zell- und Modulsensoren

| Messwert | Bezug | Beispiel-Entitäts-ID |
| --- | --- | --- |
| Zellspannung | Pro Zelle, in V | `sensor.byd_hv_array_01_module_07_cell_01_voltage` |
| Seriennummer | Pro Modul | `sensor.byd_hv_array_01_module_07_serial_number` |
| Modulspannung (`BattVol`) | Pro Modul, in V | `sensor.byd_hv_array_01_module_07_voltage` |
| Zellspannungsdifferenz (`CellVolDiff`) | Pro Modul, in V | `sensor.byd_hv_array_01_module_07_cell_voltage_delta` |
| Temperatur (`CellTemp[…]`) | Pro gemeldetem Temperaturmesspunkt, in °C | `sensor.byd_hv_array_01_module_07_temperature_sensor_01` |
| `BalanceCtrl` | Pro gemeldeter Zelle, als `checked` oder `unchecked` | `sensor.byd_hv_array_01_module_07_cell_01_balance_ctrl` |
| Zelle mit der höchsten Spannung (`max_voltage_cell_number`) | Pro Modul, als Zellnummer | `sensor.byd_hv_array_01_module_07_max_voltage_cell_number` |
| Zelle mit der niedrigsten Spannung (`min_voltage_cell_number`) | Pro Modul, als Zellnummer | `sensor.byd_hv_array_01_module_07_min_voltage_cell_number` |
| Höchste Zellspannung (`max_cell_voltage`) | Pro Modul, in V | `sensor.byd_hv_array_01_module_07_max_cell_voltage` |
| Niedrigste Zellspannung (`min_cell_voltage`) | Pro Modul, in V | `sensor.byd_hv_array_01_module_07_min_cell_voltage` |
| Modulleistung (Schätzwert) | Pro Modul, in W | `sensor.byd_hv_array_01_module_07_power` |

`CellVolDiff` ist der Unterschied zwischen der höchsten und der niedrigsten Zellspannung, die für ein Modul gemeldet wird. Beispiel: 0,002 V entsprechen 2 mV. Der `BalanceCtrl`-Sensor spiegelt das Kontrollkästchen auf der **Run Data**-Seite. Wie die Firmware dieses Kästchen auslegt, ist nicht geprüft.

`max_voltage_cell_number` und `min_voltage_cell_number` enthalten die Nummer der Zelle mit der höchsten und der niedrigsten Spannung in diesem Modul, so nummeriert, wie der Akku sie meldet. `max_cell_voltage` und `min_cell_voltage` zeigen die Spannung dieser beiden Zellen. Haben mehrere Zellen denselben Extremwert, wird die niedrigste Zellnummer angezeigt.

Die Modulleistung ist ein Schätzwert: Modulspannung (`BattVol`) mal Systemstrom von der **Run Data**-Seite. Der Akku meldet keinen Strom pro Modul. Die Module eines Arrays sind in Reihe geschaltet, deshalb fließt durch alle derselbe Strom. Bei mehreren parallelen Arrays kann der Systemstrom aber vom Strom eines einzelnen Arrays abweichen. Spannung und Strom werden nicht im selben Moment gelesen, weil die Integration die Module nacheinander abfragt. Das Vorzeichen folgt dem Vorzeichen des Stroms, den der Akku meldet. Keiner dieser Sensoren braucht zusätzliche HTTP-Anfragen.

Das Update behält die eindeutigen IDs der vorhandenen Standard- und Zellspannungssensoren bei, sodass Home Assistant ihre registrierten Entitäts-IDs weiterverwenden kann.

### So funktioniert die Modulabfrage

Die **Run Data**-Seite zeigt die Messwerte immer nur für ein ausgewähltes Modul. Mit aktiviertem `cell_voltages` geht die Integration die Module des aktuell ausgewählten Arrays nacheinander durch, prüft in jeder Antwort Array und Modul und versucht danach, die ursprüngliche Auswahl wiederherzustellen. Die in der Weboberfläche des Akkus angezeigte Auswahl kann sich während einer Aktualisierung kurz ändern.

Die Modul-Diagnosewerte stammen aus denselben Antworten wie die einzelnen Zellspannungen. Sie brauchen keine zusätzlichen HTTP-Anfragen über die hinaus, die für die Zellüberwachung ohnehin nötig sind.

### Fehlerbehebung

- **Keine BYD-Messwerte** — Prüfe, ob Home Assistant die Weboberfläche des Akkus erreicht. Schau in den Home-Assistant-Logs nach Zeitüberschreitungen oder HTTP-Fehlern. HTTP 401 bedeutet, dass der Akku die Anmeldung der Anfrage abgelehnt hat.
- **Keine Zell- oder Modulsensoren** — Prüfe unter **Einstellungen → Geräte & Dienste → BYD HV BOX → Konfigurieren**, ob **Zellen und Module überwachen** eingeschaltet ist.
- **Nur ein Modul erscheint** — Schau in den Logs nach Fehlern bei der Modulauswahl. Um die anderen Module zu lesen, muss die Firmware die Anfrage zur Modulauswahl akzeptieren.
- **Ein Diagnosesensor fehlt** — Prüfe, ob das passende Feld auf der **Run Data**-Seite für dieses Modul vorhanden ist. Die Integration erkennt Sensoren anhand der Felder, die sie lesen kann.
- **Werte wirken gerundet** — Prüfe die Anzeigegenauigkeit der Entität in Home Assistant. Eine manuelle Einstellung hat Vorrang vor dem Standard der Integration.
- **Änderungen erscheinen nicht, nachdem du Dateien ersetzt hast** — Starte Home Assistant neu, damit der aktualisierte Python-Code geladen wird.

### Entwicklung

Die Parser-Tests laufen ohne Akku und ohne Home Assistant. Ist Home Assistant nicht installiert, nutzen die Tests einfache Ersatz-Module dafür. Sie brauchen `beautifulsoup4` und `requests`:

```bash
python3 tests/test_parsing.py
```

### Danksagung

Dieses Projekt führt die [ursprüngliche Home-Assistant-Integration von Kai Schmid](https://github.com/kai-schmid/byd_hv_box) weiter, die auf [Kilian Knolls ursprünglichem Skript](https://www.photovoltaikforum.com/thread/129771-byd-batteriespeicher-daten-programmatisch-auslesen/) beruht.

### Lizenz und Haftungsausschluss

Dieses Projekt steht unter der GNU General Public License, Version 3 oder – nach deiner Wahl – jeder späteren Version. Den vollständigen Text findest du in der Datei [LICENSE](LICENSE). Die Software wird ohne Gewährleistung bereitgestellt. Die Nutzung erfolgt auf eigenes Risiko.

---

## English

Monitor a legacy BYD Battery-Box HV through its local web interface. The integration provides 17 standard sensors and can optionally expose individual cell voltages and module diagnostics in Home Assistant.

### Features

- **Shared polling** — A single Home Assistant data coordinator refreshes the readings every 60 seconds. Sensors share the results. Network requests run in the background with connection and read timeouts.
- **Optional cell and module monitoring** — Enable **Monitor cells and modules** (`cell_voltages`) to read individual cell voltages, module serial numbers, module voltages, cell voltage differences, temperature measurements, and the `BalanceCtrl` state shown for each cell. The integration discovers module, cell, and temperature sensor numbers from the data reported by the battery.
- **Power in watts** — The integration converts power reported in kilowatts to watts. If the power field has no recognized unit, it uses pack voltage multiplied by current when both readings are available.
- **Display precision** — Voltage, current, and energy sensors default to three decimal places. Home Assistant’s per-entity display settings take precedence.

Individual cell voltage monitoring was tested on a legacy BYD Battery-Box HV 10.2 running firmware **V3.013C**. The system reported **128 cell voltages** across eight B-Plus H 1.28 modules. The available diagnostics depend on the fields exposed by the battery’s web interface.

### Requirements

- Home Assistant 2026.7 or newer. The integration uses `UnitOfRatio`, which Home Assistant introduced in that release, so older versions do not provide it and the integration will not load there.
- A legacy BYD Battery-Box HV that Home Assistant can reach through its local web interface.

### Installation

1. Install the integration through the Marketplace (**Settings → Marketplace**) by adding `https://github.com/ToniBecause/byd_hv_box` as a custom repository. To install manually, copy the `custom_components/byd_hv_box/` folder from this repository into the `custom_components/` folder of your Home Assistant configuration directory.
2. Restart Home Assistant.
3. Open **Settings → Devices & services → Add integration** and choose **BYD HV BOX**.
4. Enter your battery’s local address and the credentials of its web interface. **Monitor cells and modules** switches on the individual cell voltages and the module diagnostics. When you submit the form, the integration checks that it can reach the battery and that the login is accepted.

You can change **Monitor cells and modules** later under **Settings → Devices & services → BYD HV BOX → Configure**. The integration reloads itself afterwards.

If the address or the password of the battery changes, open the menu (⋮) of the entry under **Settings → Devices & services → BYD HV BOX** and choose **Reconfigure**. Your sensors and their history stay the same, even if the address changes. If the battery rejects the stored credentials, Home Assistant shows a notice itself, and you enter the new credentials there.

The integration talks to the battery over plain `http://`, so the username and password cross your local network unencrypted. Use it only on a network you trust.

#### Updating from the YAML configuration

Earlier versions were configured in `configuration.yaml`. That entry keeps working: at startup, Home Assistant imports `host`, `username`, `password`, and `cell_voltages` into a config entry and shows a repair notice. The import does not test the connection. Afterwards, remove the `platform: byd_hv_box` entry from your `sensor:` configuration and restart Home Assistant. The sensors keep their unique IDs, so Home Assistant can reuse their registered entity IDs.

```yaml
sensor:
  - platform: byd_hv_box
    host: YOUR_BYD_BOX_IP
    username: !secret byd_username
    password: !secret byd_password
    cell_voltages: true
```

### Standard sensors

| Group | Readings |
| --- | --- |
| Electrical | Array voltage, pack voltage, current, power, and state of charge |
| Temperature | System temperature and minimum and maximum cell temperatures |
| Cell extremes | Minimum and maximum cell voltages, plus the reported positions of the voltage and temperature extremes |
| Lifetime totals | Total charge energy, total discharge energy, and total cycle count |

### Optional cell and module sensors

| Reading | Scope | Example entity ID |
| --- | --- | --- |
| Cell voltage | Per cell, in V | `sensor.byd_hv_array_01_module_07_cell_01_voltage` |
| Serial number | Per module | `sensor.byd_hv_array_01_module_07_serial_number` |
| Module voltage (`BattVol`) | Per module, in V | `sensor.byd_hv_array_01_module_07_voltage` |
| Cell voltage difference (`CellVolDiff`) | Per module, in V | `sensor.byd_hv_array_01_module_07_cell_voltage_delta` |
| Temperature (`CellTemp[…]`) | Per reported temperature measurement point, in °C | `sensor.byd_hv_array_01_module_07_temperature_sensor_01` |
| `BalanceCtrl` | Per reported cell, as `checked` or `unchecked` | `sensor.byd_hv_array_01_module_07_cell_01_balance_ctrl` |
| Cell with the highest voltage (`max_voltage_cell_number`) | Per module, as the cell number | `sensor.byd_hv_array_01_module_07_max_voltage_cell_number` |
| Cell with the lowest voltage (`min_voltage_cell_number`) | Per module, as the cell number | `sensor.byd_hv_array_01_module_07_min_voltage_cell_number` |
| Highest cell voltage (`max_cell_voltage`) | Per module, in V | `sensor.byd_hv_array_01_module_07_max_cell_voltage` |
| Lowest cell voltage (`min_cell_voltage`) | Per module, in V | `sensor.byd_hv_array_01_module_07_min_cell_voltage` |
| Module power (estimate) | Per module, in W | `sensor.byd_hv_array_01_module_07_power` |

`CellVolDiff` is the difference between the highest and lowest cell voltage reported for a module. For example, `0.002 V` equals `2 mV`. The `BalanceCtrl` sensor mirrors the checkbox shown on the **Run Data** page. The firmware’s interpretation of that checkbox is unverified.

`max_voltage_cell_number` and `min_voltage_cell_number` hold the number of the cell with the highest and the lowest voltage in that module, numbered as the battery reports them. `max_cell_voltage` and `min_cell_voltage` show the voltage of those two cells. If several cells share the extreme value, the lowest cell number is shown.

The module power is an estimate: module voltage (`BattVol`) times the system current from the **Run Data** page. The battery reports no current per module. The modules of an array are connected in series, so the same current flows through each of them, but with several arrays in parallel the system current may differ from the current of a single array. The voltage and the current are not read at the same instant, because the integration steps through the modules one after another. The sign follows the sign of the current reported by the battery. None of these sensors needs additional HTTP requests.

The update preserves the unique IDs of existing standard and cell voltage sensors, so Home Assistant can reuse their registered entity IDs.

### How module polling works

The **Run Data** page shows readings for one selected module at a time. With `cell_voltages` enabled, the integration steps through the modules in the currently selected array, verifies the array and module in each response, and attempts to restore the original selection afterward. The selection displayed in the battery’s web interface may briefly change during a refresh.

Module diagnostics are read from the same responses as the individual cell voltages. They require no additional HTTP requests beyond those already used for cell monitoring.

### Troubleshooting

- **No BYD readings** — Check that Home Assistant can reach the battery’s web interface. Check the Home Assistant logs for timeouts or HTTP errors. HTTP 401 indicates that the battery rejected the request’s authentication.
- **No cell or module sensors** — Check under **Settings → Devices & services → BYD HV BOX → Configure** that **Monitor cells and modules** is switched on.
- **Only one module appears** — Check the logs for module selection errors. Reading the other modules requires the firmware to accept the module selection request.
- **A diagnostic sensor is missing** — Check whether the corresponding field is present on the **Run Data** page for that module. The integration discovers sensors from the fields it can read.
- **Values look rounded** — Check the entity’s display precision in Home Assistant. A manual setting overrides the integration’s default.
- **Changes do not appear after replacing files** — Restart Home Assistant to load the updated Python code.

### Development

The parser tests run without a battery and without Home Assistant. If Home Assistant is not installed, the tests use minimal stand-ins for it. They need `beautifulsoup4` and `requests`:

```bash
python3 tests/test_parsing.py
```

### Credits

This project continues the [original Home Assistant integration by Kai Schmid](https://github.com/kai-schmid/byd_hv_box), which is based on [Kilian Knoll’s original script](https://www.photovoltaikforum.com/thread/129771-byd-batteriespeicher-daten-programmatisch-auslesen/).

### License and disclaimer

This project is licensed under the GNU General Public License, version 3 or, at your option, any later version. See [LICENSE](LICENSE) for the full terms. The software is provided without warranty. Use it at your own risk.
