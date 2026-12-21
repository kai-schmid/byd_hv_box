"""Read the legacy BYD Battery-Box HV web interface."""

from datetime import timedelta
import logging
from math import isfinite
import re

from bs4 import BeautifulSoup
import requests
from requests.auth import HTTPBasicAuth
import voluptuous as vol

from homeassistant.components.sensor import (
    PLATFORM_SCHEMA as SENSOR_PLATFORM_SCHEMA,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import SOURCE_IMPORT
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_USERNAME,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfRatio,
    UnitOfTemperature,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

from .const import CONF_CELL_VOLTAGES, CONF_ID_PREFIX, DOMAIN

_LOGGER = logging.getLogger(__name__)
UPDATE_INTERVAL = timedelta(seconds=60)
HTTP_TIMEOUT = (3, 4)  # Connect and read timeouts, in seconds.
RUN_PAGE = "RunData.asp"
STATISTICS_PAGE = "StatisticInformation.asp"
CELL_DATA = CONF_CELL_VOLTAGES
HOST = re.compile(r"[A-Za-z0-9._:\[\]-]+")
CELL_LABEL = re.compile(r"(CellVol|CellTemp)\[([1-9][0-9]*)\]:?", re.I)
CELL_VOLTAGE_KEY = re.compile(r"cell_([0-9]+)_voltage")
MODULE_VOLTAGE_KEY = re.compile(r"(array_[0-9]+_module_[0-9]+)_voltage")

PLATFORM_SCHEMA = SENSOR_PLATFORM_SCHEMA.extend(
    {
        vol.Required(CONF_HOST): cv.string,
        vol.Required(CONF_USERNAME): cv.string,
        vol.Required(CONF_PASSWORD): cv.string,
        vol.Optional(CONF_CELL_VOLTAGES, default=False): cv.boolean,
    }
)


def _sensor(
    key, name, unit=None, device_class=None, state_class=SensorStateClass.MEASUREMENT
):
    return SensorEntityDescription(
        key=key,
        name=f"BYD HV {name}",
        native_unit_of_measurement=unit,
        device_class=device_class,
        state_class=state_class,
    )


RUN_SENSORS = (
    _sensor("arrayvoltage", "Array Voltage", UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE),
    _sensor("packvoltage", "Pack Voltage", UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE),
    _sensor("current", "Current", UnitOfElectricCurrent.AMPERE, SensorDeviceClass.CURRENT),
    _sensor("soc", "State of Charge", UnitOfRatio.PERCENTAGE, SensorDeviceClass.BATTERY),
    _sensor("sysTemp", "System Temperature", UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE),
    _sensor("maxcellvol", "Max Cell Voltage", UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE),
    _sensor("mincellvol", "Min Cell Voltage", UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE),
    _sensor("maxcelltemp", "Max Cell Temperature", UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE),
    _sensor("mincelltemp", "Min Cell Temperature", UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE),
    _sensor("maxvolpos", "Max Voltage Position", state_class=None),
    _sensor("minvolpos", "Min Voltage Position", state_class=None),
    _sensor("maxtemppos", "Max Temperature Position", state_class=None),
    _sensor("mintemppos", "Min Temperature Position", state_class=None),
    _sensor("power", "Power", UnitOfPower.WATT, SensorDeviceClass.POWER),
)
STATISTICS_SENSORS = (
    _sensor(
        "Total_Charge_Energy", "Total Charge Energy", UnitOfEnergy.KILO_WATT_HOUR,
        SensorDeviceClass.ENERGY, SensorStateClass.TOTAL_INCREASING,
    ),
    _sensor(
        "Total_Discharge_Energy", "Total Discharge Energy", UnitOfEnergy.KILO_WATT_HOUR,
        SensorDeviceClass.ENERGY, SensorStateClass.TOTAL_INCREASING,
    ),
    _sensor("Total_Cycle_Counts", "Total Cycle Counts", state_class=SensorStateClass.TOTAL_INCREASING),
)
POSITION_KEYS = {"maxvolpos", "minvolpos", "maxtemppos", "mintemppos"}
COUNT_KEYS = POSITION_KEYS | {"Total_Cycle_Counts"}
TOTAL_KEYS = {description.key for description in STATISTICS_SENSORS}
NUMBER = re.compile(r"([+-]?(?:[0-9]+(?:[.,][0-9]+)?|[.,][0-9]+))\s*([^\d\s]*)")


def _label(text):
    """Normalize field names and visible labels without using input positions."""
    return re.sub(r"[^a-z0-9]", "", text.casefold())


RUN_FIELDS = {
    _label(label): description
    for description in RUN_SENSORS
    for label in (description.key, description.name.removeprefix("BYD HV "))
}
STATISTICS_FIELDS = {
    _label(description.key): description for description in STATISTICS_SENSORS
}


def _unit(text):
    return text.strip().casefold().replace("℃", "°c")


def _number(raw, description, row_unit=""):
    """Parse a single value, keeping the original native units."""
    match = NUMBER.fullmatch(raw.strip().replace("−", "-"))
    if match is None:
        return None

    number, suffix = match.groups()
    unit = _unit(suffix or row_unit)
    expected_unit = _unit(description.native_unit_of_measurement or "")
    value = float(number.replace(",", "."))
    key = description.key

    if key == "power":
        if unit == "kw":
            value *= 1000
        elif unit != expected_unit:
            return None
    elif key in TOTAL_KEYS and expected_unit == "kwh" and unit == "wh":
        value /= 1000
    elif unit and unit != expected_unit:
        return None

    if not isfinite(value) or (key in TOTAL_KEYS and value < 0):
        return None
    if key in COUNT_KEYS:
        return int(value) if value >= 0 and value.is_integer() else None
    return value


def _parse_run_data(html):
    soup = BeautifulSoup(html, "html.parser")
    # As in the original integration, read the first Run Data form table.
    table = soup.select_one("form table")
    if table is None:
        return {}

    data = {}
    for row in table.find_all("tr"):
        cells = row.find_all(["td", "th"], recursive=False)
        for index, cell in enumerate(cells):
            field = cell.find("input", attrs={"type": re.compile("^text$", re.I)})
            if field is None:
                continue
            # The label may be in the value cell or in the preceding cell.
            cell_text = cell.get_text(" ", strip=True)
            description = RUN_FIELDS.get(_label(cell_text))
            row_unit = "" if description is not None else cell_text
            if description is None and index:
                description = RUN_FIELDS.get(_label(cells[index - 1].get_text(" ", strip=True)))
            if description is None:
                description = RUN_FIELDS.get(_label(field.get("name", "")))
            if description is None:
                description = RUN_FIELDS.get(_label(field.get("id", "")))
            if description is None:
                continue
            unit_cell = cell.find_next_sibling(["td", "th"])
            if not row_unit and unit_cell is not None and unit_cell.find("input") is None:
                row_unit = unit_cell.get_text(" ", strip=True)
                if _label(row_unit) in RUN_FIELDS:
                    row_unit = ""
            value = _number(field.get("value", ""), description, row_unit)
            if value is not None:
                data.setdefault(description.key, value)

    # Use contemporaneous DC measurements if the reported power has no unit.
    if "power" not in data and "packvoltage" in data and "current" in data:
        power = data["packvoltage"] * data["current"]
        if isfinite(power):
            data["power"] = round(power, 1)
    return data


def _selection(form, name):
    select = form.find("select", attrs={"name": name})
    if select is None:
        return None, []
    options = select.find_all("option", value=re.compile(r"^[1-9][0-9]*$"))
    selected = next((option for option in options if option.has_attr("selected")), None)
    values = list(dict.fromkeys(option["value"] for option in options))
    return selected["value"] if selected is not None else None, values


MODULE_FIELDS = {
    "battvol": "voltage",
    "cellvoldiff": "cell_voltage_delta",
    "serialnumber": "serial_number",
}


def _balance_readings(cell):
    """Expose the checkbox states using the cell numbers shown by the BMS."""
    readings = {}
    for field in cell.find_all("input", attrs={"type": "checkbox"}):
        match = re.fullmatch(r"\s*([1-9][0-9]*)\s*:\s*", str(field.previous_sibling))
        if match is not None:
            key = f"cell_{int(match[1]):02d}_balance_ctrl"
            readings[key] = "checked" if field.has_attr("checked") else "unchecked"
    return readings


def _module_data(html):
    """Read the selected module, available module IDs and module measurements."""
    soup = BeautifulSoup(html, "html.parser")
    form = soup.find("form", id="RunData", action="/goform/SetRunData")
    if form is None:
        return None, None, [], {}
    array, _ = _selection(form, "ArrayNum")
    module, modules = _selection(form, "SeriesBatteryNum")
    readings = {}
    for cell in form.find_all("td"):
        label = cell.get_text(" ", strip=True)
        field_label = _label(label)
        if field_label == "balancectrl":
            if value_cell := cell.find_next_sibling("td"):
                readings.update(_balance_readings(value_cell))
            continue
        key = MODULE_FIELDS.get(field_label)
        description = RUN_FIELDS["maxcellvol"]
        if match := CELL_LABEL.fullmatch(label):
            index = int(match[2])
            if match[1].lower() == "celltemp":
                key = f"temperature_sensor_{index:02d}"
                description = RUN_FIELDS["maxcelltemp"]
            else:
                key = f"cell_{index:02d}_voltage"
        if key is None:
            continue
        value_cell = cell.find_next_sibling("td")
        field = value_cell.find("input", attrs={"type": "text"}) if value_cell else None
        if field is None:
            continue
        raw = field.get("value", "")
        if key == "serial_number":
            parts = raw.split(maxsplit=1)
            if parts:
                readings[key] = parts[0]
            continue
        value = _number(raw, description, value_cell.get_text(" ", strip=True))
        if value is not None:
            readings[key] = value
    readings.update(_voltage_extremes(readings))
    return array, module, modules, readings


def _voltage_extremes(readings):
    """Name the cells with the highest and lowest voltage of one module.

    Report the cell numbers and their voltages. If several cells share an
    extreme, the lowest cell number is reported.
    """
    cells = {
        int(match[1]): value
        for key, value in readings.items()
        if (match := CELL_VOLTAGE_KEY.fullmatch(key))
    }
    if not cells:
        return {}
    highest = max(cells, key=lambda cell: (cells[cell], -cell))
    lowest = min(cells, key=lambda cell: (cells[cell], cell))
    return {
        "max_voltage_cell_number": highest,
        "min_voltage_cell_number": lowest,
        "max_cell_voltage": cells[highest],
        "min_cell_voltage": cells[lowest],
    }


def _module_values(array, module, readings):
    prefix = f"array_{int(array):02d}_module_{int(module):02d}"
    return {f"{prefix}_{key}": value for key, value in readings.items()}


def _module_power(values, current):
    """Estimate each module's power as module voltage times the system current.

    The battery reports no current per module. The modules of an array are
    connected in series, so the same current flows through each of them.
    """
    if current is None:
        return {}
    return {
        f"{match[1]}_power": round(value * current, 1) + 0.0  # + 0.0 turns -0.0 into 0.0
        for key, value in values.items()
        if (match := MODULE_VOLTAGE_KEY.fullmatch(key))
    }


def _module_sensor(key):
    name = key.replace("_", " ").title()
    if key.endswith(("_max_voltage_cell_number", "_min_voltage_cell_number", "_serial_number", "_balance_ctrl")):
        return _sensor(key, name, state_class=None)
    if key.endswith("_power"):
        return _sensor(key, name, UnitOfPower.WATT, SensorDeviceClass.POWER)
    if "_temperature_sensor_" in key:
        return _sensor(key, name, UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE)
    return _sensor(key, name, UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE)


def _parse_statistics(html):
    soup = BeautifulSoup(html, "html.parser")
    data = {}
    for cell in soup.find_all(["td", "th"]):
        description = STATISTICS_FIELDS.get(_label(cell.get_text(" ", strip=True)))
        if description is None:
            continue
        value_cell = cell.find_next_sibling(["td", "th"])
        if value_cell is None:
            continue
        value = _number(value_cell.get_text(" ", strip=True), description)
        if value is not None:
            data.setdefault(description.key, value)
    return data


class BydCoordinator(DataUpdateCoordinator[dict[str, dict[str, float | int | str]]]):
    """Share one refresh of the system and optional cell readings."""

    def __init__(
        self, hass, host, username, password, add_cell_entities=None, config_entry=None
    ):
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"BYD HV BOX ({host})",
            update_interval=UPDATE_INTERVAL,
            always_update=False,
        )
        self._base_url = f"http://{host}/asp/"
        self._selection_url = f"http://{host}/goform/SetRunData"
        self._auth = HTTPBasicAuth(username, password)
        self._last_errors = {}
        self._add_cell_entities = add_cell_entities
        self._known_cells = set()

    def _select_module(self, session, array, module):
        response = session.post(
            self._selection_url,
            data={"ArrayNum": array, "SeriesBatteryNum": module},
            timeout=HTTP_TIMEOUT,
            allow_redirects=False,
        )
        if response.status_code in (301, 302, 303):
            # Fetch the known read page instead of following an arbitrary redirect.
            response = session.get(
                self._base_url + RUN_PAGE, timeout=HTTP_TIMEOUT, allow_redirects=False
            )
        if response.status_code != 200:
            raise UpdateFailed(f"HTTP {response.status_code} beim Auswählen von Modul {module}")
        actual_array, actual_module, _, readings = _module_data(response.text)
        if (actual_array, actual_module) != (array, module):
            raise UpdateFailed(f"Antwort bestätigt Modul {module} in Array {array} nicht")
        return readings

    def _read_cells(self, session, html, errors):
        array, selected, modules, readings = _module_data(html)
        if array is None or selected is None:
            errors[CELL_DATA] = "Keine unterstützte Modulauswahl in Run Data gefunden"
            return {}

        values = _module_values(array, selected, readings)
        attempted_selection = False
        try:
            for module in modules:
                if module == selected:
                    continue
                attempted_selection = True
                readings = self._select_module(session, array, module)
                if not readings:
                    raise UpdateFailed(f"Modul {module} liefert keine Modulmesswerte")
                values.update(_module_values(array, module, readings))
        except (requests.RequestException, UpdateFailed) as err:
            errors[CELL_DATA] = str(err) if isinstance(err, UpdateFailed) else type(err).__name__
        finally:
            if attempted_selection:
                try:
                    self._select_module(session, array, selected)
                except (requests.RequestException, UpdateFailed) as err:
                    detail = str(err) if isinstance(err, UpdateFailed) else type(err).__name__
                    errors["Modulauswahl"] = f"Ausgangsauswahl konnte nicht bestätigt werden ({detail})"
        if not values:
            errors.setdefault(CELL_DATA, "Keine Modulmesswerte gefunden")
        return values

    def _read_pages(self):
        data = {}
        errors = {}
        run_html = None
        # Reuse one session for the entire refresh, including module selection.
        with requests.Session() as session:
            session.auth = self._auth
            for page, parser in (
                (RUN_PAGE, _parse_run_data),
                (STATISTICS_PAGE, _parse_statistics),
            ):
                try:
                    response = session.get(
                        self._base_url + page, timeout=HTTP_TIMEOUT, allow_redirects=False
                    )
                except requests.Timeout:
                    errors[page] = "Zeitüberschreitung beim Verbindungsaufbau oder Lesen"
                    continue
                except requests.RequestException as err:
                    errors[page] = f"HTTP-Anfrage fehlgeschlagen ({type(err).__name__})"
                    continue

                if response.status_code == 401:
                    challenge = response.headers.get("WWW-Authenticate", "")
                    schemes = sorted(set(re.findall(
                        r"(?:^|,)\s*(Basic|Digest|Bearer|Negotiate|NTLM)\b",
                        challenge,
                        re.I,
                    )))
                    advertised = ", ".join(schemes) if schemes else "kein bekanntes Verfahren"
                    errors[page] = (
                        f"HTTP 401 bei Basic-Authentifizierung "
                        f"(WWW-Authenticate: {advertised})"
                    )
                elif response.status_code != 200:
                    errors[page] = f"HTTP {response.status_code}"
                elif page_data := parser(response.text):
                    data[page] = page_data
                    if page == RUN_PAGE:
                        run_html = response.text
                else:
                    errors[page] = "HTTP 200 ohne erkennbare BYD-Messwerte (HTML oder Anmeldung prüfen)"
            if self._add_cell_entities is not None and run_html is not None:
                if cell_data := self._read_cells(session, run_html, errors):
                    cell_data.update(
                        _module_power(cell_data, data[RUN_PAGE].get("current"))
                    )
                    data[CELL_DATA] = cell_data
        return data, errors

    def _async_refresh_finished(self):
        if self._add_cell_entities is None or not self.last_update_success:
            return
        new_keys = (self.data or {}).get(CELL_DATA, {}).keys() - self._known_cells
        if new_keys:
            self._known_cells.update(new_keys)
            self._add_cell_entities(sorted(new_keys))

    async def _async_update_data(self):
        data, errors = await self.hass.async_add_executor_job(self._read_pages)
        for page, error in errors.items():
            # HA logs the first total failure. Also report a new 401 if it is
            # already offline and therefore suppressing repeat update failures.
            if self._last_errors.get(page) != error and (
                data or (not self.last_update_success and error.startswith("HTTP 401"))
            ):
                _LOGGER.warning("%s: %s: %s", self.name, page, error)
        self._last_errors = errors
        if not data and errors and all(e.startswith("HTTP 401") for e in errors.values()):
            # Starts the re-authentication flow in the user interface.
            raise ConfigEntryAuthFailed("Benutzername oder Passwort wurden abgelehnt")
        if not data:
            raise UpdateFailed("; ".join(f"{page}: {error}" for page, error in errors.items()))
        return data


def validate_connection(host, username, password):
    """Check host, login and Run Data page. Return "ok" or a config flow error key."""
    if not HOST.fullmatch(host):
        return "invalid_host"
    try:
        response = requests.get(
            f"http://{host}/asp/{RUN_PAGE}",
            auth=HTTPBasicAuth(username, password),
            timeout=HTTP_TIMEOUT,
            allow_redirects=False,
        )
    except requests.RequestException:
        return "cannot_connect"
    if response.status_code == 401:
        return "invalid_auth"
    if response.status_code != 200:
        return "cannot_connect"
    return "ok" if _parse_run_data(response.text) else "no_data"


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    """Hand an existing YAML configuration over to a config entry."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        "deprecated_yaml",
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="deprecated_yaml",
    )
    hass.async_create_task(
        hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_IMPORT}, data=dict(config)
        ),
        f"{DOMAIN} YAML import",
    )


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up the sensors of one config entry."""
    host = entry.data[CONF_HOST]
    id_prefix = entry.data.get(CONF_ID_PREFIX, host)
    cell_voltages = entry.options.get(
        CONF_CELL_VOLTAGES, entry.data.get(CONF_CELL_VOLTAGES, False)
    )

    def add_cell_entities(keys):
        async_add_entities(
            BydHvBoxSensor(
                coordinator, host, CELL_DATA,
                _module_sensor(key), id_prefix,
            )
            for key in keys
        )

    coordinator = BydCoordinator(
        hass, host, entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD],
        add_cell_entities if cell_voltages else None,
        config_entry=entry,
    )
    # Raises ConfigEntryNotReady if the battery cannot be read, so HA retries.
    await coordinator.async_config_entry_first_refresh()
    async_add_entities(
        BydHvBoxSensor(coordinator, host, page, description, id_prefix)
        for page, descriptions in ((RUN_PAGE, RUN_SENSORS), (STATISTICS_PAGE, STATISTICS_SENSORS))
        for description in descriptions
    )


class BydHvBoxSensor(CoordinatorEntity[BydCoordinator], SensorEntity):
    """Expose one field from the shared snapshot."""

    def __init__(self, coordinator, host, page, description, id_prefix=None):
        super().__init__(coordinator)
        self._page = page
        self.entity_description = description
        # Unique IDs follow the address the entry was first set up with, so a
        # new address later does not create new entities.
        id_prefix = id_prefix or host
        self._attr_unique_id = f"{id_prefix}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, id_prefix)},
            name=f"BYD Battery-Box HV ({host})",
            manufacturer="BYD",
            model="Battery-Box HV",
            configuration_url=f"http://{host}/",
        )
        if description.native_unit_of_measurement in (
            UnitOfElectricPotential.VOLT,
            UnitOfElectricCurrent.AMPERE,
            UnitOfEnergy.KILO_WATT_HOUR,
        ):
            self._attr_suggested_display_precision = 3

    @property
    def available(self):
        if not super().available:
            return False
        page = (self.coordinator.data or {}).get(self._page)
        return page is not None and (
            self._page != CELL_DATA or self.entity_description.key in page
        )

    @property
    def native_value(self):
        if self.available:
            return self.coordinator.data[self._page].get(self.entity_description.key)
        return None

