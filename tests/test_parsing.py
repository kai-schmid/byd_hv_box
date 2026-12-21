"""Parser tests for the BYD HV BOX sensor platform.

The tests run without a battery and without network access. If Home Assistant
or voluptuous is not installed, minimal stand-ins are used so that
``sensor.py`` can be imported. Run them with:

    python3 tests/test_parsing.py

The HTML samples below follow the structure that ``sensor.py`` expects from
the battery's Run Data and Statistic Information pages. They are not copies of
a real page, so they protect the parsing logic against regressions but do not
prove that a given firmware still produces this structure.
"""

import ast
import asyncio
import dataclasses
import importlib.util
import json
import math
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SENSOR_PATH = (
    Path(__file__).resolve().parents[1] / "custom_components" / "byd_hv_box" / "sensor.py"
)


def _module(name, **attrs):
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules[name] = module
    return module


def _install_voluptuous_stub():
    _module(
        "voluptuous",
        Required=lambda key: key,
        Optional=lambda key, default=None: key,
    )


def _install_homeassistant_stub():
    class _Schema:
        def extend(self, _fields):
            return self

    class _Generic:
        def __class_getitem__(cls, _item):
            return cls

    class SensorDeviceClass:
        VOLTAGE = "voltage"
        CURRENT = "current"
        BATTERY = "battery"
        TEMPERATURE = "temperature"
        POWER = "power"
        ENERGY = "energy"

    class SensorStateClass:
        MEASUREMENT = "measurement"
        TOTAL_INCREASING = "total_increasing"

    @dataclasses.dataclass
    class SensorEntityDescription:
        key: str
        name: str = None
        native_unit_of_measurement: str = None
        device_class: str = None
        state_class: str = None

    class SensorEntity:
        pass

    class DataUpdateCoordinator(_Generic):
        def __init__(self, *args, **kwargs):
            self.name = kwargs.get("name")

    class CoordinatorEntity(_Generic):
        def __init__(self, coordinator, context=None):
            self.coordinator = coordinator

    class UpdateFailed(Exception):
        pass

    class UnitOfElectricCurrent:
        AMPERE = "A"

    class UnitOfElectricPotential:
        VOLT = "V"

    class UnitOfEnergy:
        KILO_WATT_HOUR = "kWh"

    class UnitOfPower:
        WATT = "W"

    class UnitOfRatio:
        PERCENTAGE = "%"

    class UnitOfTemperature:
        CELSIUS = "°C"

    homeassistant = _module("homeassistant")
    components = _module("homeassistant.components")
    sensor = _module(
        "homeassistant.components.sensor",
        PLATFORM_SCHEMA=_Schema(),
        SensorDeviceClass=SensorDeviceClass,
        SensorEntity=SensorEntity,
        SensorEntityDescription=SensorEntityDescription,
        SensorStateClass=SensorStateClass,
    )
    const = _module(
        "homeassistant.const",
        CONF_HOST="host",
        CONF_PASSWORD="password",
        CONF_USERNAME="username",
        UnitOfElectricCurrent=UnitOfElectricCurrent,
        UnitOfElectricPotential=UnitOfElectricPotential,
        UnitOfEnergy=UnitOfEnergy,
        UnitOfPower=UnitOfPower,
        UnitOfRatio=UnitOfRatio,
        UnitOfTemperature=UnitOfTemperature,
    )
    helpers = _module("homeassistant.helpers")
    config_validation = _module(
        "homeassistant.helpers.config_validation", string=str, boolean=bool
    )
    update_coordinator = _module(
        "homeassistant.helpers.update_coordinator",
        CoordinatorEntity=CoordinatorEntity,
        DataUpdateCoordinator=DataUpdateCoordinator,
        UpdateFailed=UpdateFailed,
    )
    config_entries = _module("homeassistant.config_entries", SOURCE_IMPORT="import")
    issue_registry = _module(
        "homeassistant.helpers.issue_registry",
        async_create_issue=lambda *args, **kwargs: None,
        IssueSeverity=SimpleNamespace(WARNING="warning"),
    )
    device_registry = _module("homeassistant.helpers.device_registry", DeviceInfo=dict)
    exceptions = _module(
        "homeassistant.exceptions", ConfigEntryAuthFailed=type("ConfigEntryAuthFailed", (Exception,), {})
    )
    homeassistant.config_entries = config_entries
    homeassistant.exceptions = exceptions
    helpers.issue_registry = issue_registry
    helpers.device_registry = device_registry
    homeassistant.components = components
    components.sensor = sensor
    homeassistant.const = const
    homeassistant.helpers = helpers
    helpers.config_validation = config_validation
    helpers.update_coordinator = update_coordinator


try:
    import voluptuous  # noqa: F401
except ImportError:
    _install_voluptuous_stub()
try:
    import homeassistant.components.sensor  # noqa: F401
except ImportError:
    _install_homeassistant_stub()

# ``sensor.py`` uses relative imports. Register the package folder without
# running its ``__init__.py`` so that ``from .const import ...`` works.
_package = types.ModuleType("byd_hv_box")
_package.__path__ = [str(SENSOR_PATH.parent)]
sys.modules["byd_hv_box"] = _package
_spec = importlib.util.spec_from_file_location("byd_hv_box.sensor", SENSOR_PATH)
sensor = importlib.util.module_from_spec(_spec)
sys.modules["byd_hv_box.sensor"] = sensor
_spec.loader.exec_module(sensor)


RUN_HTML = """
<html><body>
<form id="RunData" action="/goform/SetRunData"><table>
<tr><td>Array Voltage</td><td><input type="text" value="819.2"></td><td>V</td></tr>
<tr><td>Pack Voltage</td><td><input type="text" value="818.9"></td><td>V</td></tr>
<tr><td>Current</td><td><input type="text" value="-12.5"></td><td>A</td></tr>
<tr><td>Power</td><td><input type="text" value="10.2"></td><td>kW</td></tr>
<tr><td>SOC</td><td><input type="text" value="55.5"></td><td>%</td></tr>
<tr><td>SysTemp</td><td><input type="text" value="25.5"></td><td>&#8451;</td></tr>
<tr><td>MaxCellVol</td><td><input type="text" value="3.301"></td><td>V</td></tr>
<tr><td>MinCellVol</td><td><input type="text" value="3.298"></td><td>V</td></tr>
<tr><td>MaxCellTemp</td><td><input type="text" value="26.0"></td><td>&#8451;</td></tr>
<tr><td>MinCellTemp</td><td><input type="text" value="24.0"></td><td>&#8451;</td></tr>
<tr><td>MaxVolPos</td><td><input type="text" value="12"></td><td></td></tr>
<tr><td>MinVolPos</td><td><input type="text" value="97"></td><td></td></tr>
<tr><td>MaxTempPos</td><td><input type="text" value="3"></td><td></td></tr>
<tr><td>MinTempPos</td><td><input type="text" value="5"></td><td></td></tr>
</table></form>
</body></html>
"""

RUN_HTML_WITHOUT_POWER = """
<form><table>
<tr><td>Pack Voltage</td><td><input type="text" value="800.0"></td><td>V</td></tr>
<tr><td>Current</td><td><input type="text" value="10.0"></td><td>A</td></tr>
</table></form>
"""

STATISTICS_HTML = """
<table>
<tr><td>Total_Charge_Energy</td><td>1234.5 kWh</td></tr>
<tr><td>Total_Discharge_Energy</td><td>900 Wh</td></tr>
<tr><td>Total_Cycle_Counts</td><td>42</td></tr>
</table>
"""


def module_page(
    array="1", module="1", modules=("1", "2", "3"), cells=("3.301", "3.302"), extra=""
):
    """Build a Run Data page that shows one selected module.

    ``extra`` is added as further table rows, for example a system-wide field.
    """
    options = "".join(
        '<option value="%s"%s>%s</option>' % (m, " selected" if m == module else "", m)
        for m in modules
    )
    rows = [
        "<tr><td>SerialNumber</td><td><input type='text' value='SN0001 extra'></td></tr>",
        "<tr><td>BattVol</td><td><input type='text' value='52.8'></td></tr>",
        "<tr><td>CellVolDiff</td><td><input type='text' value='0.002'></td></tr>",
    ]
    for index, value in enumerate(cells, 1):
        rows.append(
            "<tr><td>CellVol[%d]:</td><td><input type='text' value='%s'></td></tr>"
            % (index, value)
        )
    rows.append(
        "<tr><td>CellTemp[1]:</td><td><input type='text' value='25.0'></td></tr>"
    )
    rows.append(
        "<tr><td>BalanceCtrl</td><td>1:<input type='checkbox' checked>"
        "2:<input type='checkbox'></td></tr>"
    )
    return (
        '<form id="RunData" action="/goform/SetRunData">'
        '<select name="ArrayNum"><option value="%s" selected>%s</option></select>'
        '<select name="SeriesBatteryNum">%s</select>'
        "<table>%s</table></form>" % (array, array, options, "".join(rows) + extra)
    )


class FakeResponse:
    def __init__(self, text="", status_code=200):
        self.text = text
        self.status_code = status_code


class FakeSession:
    """Answer module selections like the battery: with the page of that module."""

    def __init__(self, pages, failing=(), wrong=None):
        self.pages = pages
        self.failing = set(failing)
        self.wrong = wrong or {}
        self.selected = []

    def post(self, url, data, timeout, allow_redirects):
        module = data["SeriesBatteryNum"]
        self.selected.append(module)
        if module in self.failing:
            return FakeResponse(status_code=500)
        return FakeResponse(self.pages[self.wrong.get(module, module)])

    def get(self, *args, **kwargs):
        raise AssertionError("no redirect expected")


class PollSession(FakeSession):
    """A whole refresh: the system pages plus the module selection."""

    def __init__(self, pages, run_page):
        super().__init__(pages)
        self.run_page = run_page
        self.auth = None

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def get(self, url, timeout, allow_redirects):
        if url.endswith(sensor.RUN_PAGE):
            return FakeResponse(self.run_page)
        if url.endswith(sensor.STATISTICS_PAGE):
            return FakeResponse(STATISTICS_HTML)
        raise AssertionError("unexpected page: " + url)


def make_coordinator():
    # Skip the Home Assistant base class: only the URLs are needed here.
    coordinator = object.__new__(sensor.BydCoordinator)
    coordinator._base_url = "http://192.0.2.1/asp/"
    coordinator._selection_url = "http://192.0.2.1/goform/SetRunData"
    return coordinator


class NumberTests(unittest.TestCase):
    def check(self, cases, fields):
        for label, raw, row_unit, expected in cases:
            with self.subTest(label=label, raw=raw, row_unit=row_unit):
                result = sensor._number(raw, fields[label], row_unit)
                if expected is None:
                    self.assertIsNone(result)
                else:
                    self.assertAlmostEqual(result, expected)

    def test_run_values_and_units(self):
        self.check(
            [
                ("packvoltage", "819.2", "", 819.2),
                ("packvoltage", "819,2", "", 819.2),
                ("packvoltage", "819.2 V", "", 819.2),
                ("packvoltage", "819.2", "V", 819.2),
                ("packvoltage", "819.2 mV", "", None),
                ("packvoltage", "abc", "", None),
                ("packvoltage", "", "", None),
                ("current", "-12.5 A", "", -12.5),
                ("current", "\u221212.5", "A", -12.5),
                ("systemp", "25.5 \u2103", "", 25.5),
                ("systemp", "25.5 \u00b0C", "", 25.5),
                ("systemp", "25.5 F", "", None),
            ],
            sensor.RUN_FIELDS,
        )

    def test_power_is_converted_to_watts(self):
        self.check(
            [
                ("power", "1.5 kW", "", 1500.0),
                ("power", "1500 W", "", 1500.0),
                ("power", "1.5", "kW", 1500.0),
                ("power", "1.5", "", None),
                ("power", "1.5 VA", "", None),
            ],
            sensor.RUN_FIELDS,
        )

    def test_lifetime_totals(self):
        self.check(
            [
                ("totalchargeenergy", "500 Wh", "", 0.5),
                ("totalchargeenergy", "1.5 kWh", "", 1.5),
                ("totalchargeenergy", "-1 kWh", "", None),
                ("totalchargeenergy", "1.5 MWh", "", None),
                ("totalcyclecounts", "42", "", 42),
                ("totalcyclecounts", "-3", "", None),
            ],
            sensor.STATISTICS_FIELDS,
        )

    def test_positions_are_whole_numbers(self):
        description = sensor.RUN_FIELDS["maxvolpos"]
        value = sensor._number("12", description)
        self.assertEqual(value, 12)
        self.assertIsInstance(value, int)
        for raw in ("12.5", "-1", "12 x", ""):
            with self.subTest(raw=raw):
                self.assertIsNone(sensor._number(raw, description))


class RunDataTests(unittest.TestCase):
    def test_standard_sensors(self):
        data = sensor._parse_run_data(RUN_HTML)
        expected = {
            "arrayvoltage": 819.2,
            "packvoltage": 818.9,
            "current": -12.5,
            "power": 10200.0,
            "soc": 55.5,
            "sysTemp": 25.5,
            "maxcellvol": 3.301,
            "mincellvol": 3.298,
            "maxcelltemp": 26.0,
            "mincelltemp": 24.0,
            "maxvolpos": 12,
            "minvolpos": 97,
            "maxtemppos": 3,
            "mintemppos": 5,
        }
        self.assertEqual(set(data), set(expected))
        for key, value in expected.items():
            with self.subTest(key=key):
                self.assertAlmostEqual(data[key], value)

    def test_power_falls_back_to_voltage_times_current(self):
        data = sensor._parse_run_data(RUN_HTML_WITHOUT_POWER)
        self.assertAlmostEqual(data["power"], 8000.0)

    def test_page_without_table_gives_no_data(self):
        self.assertEqual(sensor._parse_run_data("<html><body>Login</body></html>"), {})

    def test_statistics(self):
        data = sensor._parse_statistics(STATISTICS_HTML)
        self.assertAlmostEqual(data["Total_Charge_Energy"], 1234.5)
        self.assertAlmostEqual(data["Total_Discharge_Energy"], 0.9)
        self.assertEqual(data["Total_Cycle_Counts"], 42)

    def test_readme_sensor_count(self):
        self.assertEqual(len(sensor.RUN_SENSORS) + len(sensor.STATISTICS_SENSORS), 17)


class ModuleDataTests(unittest.TestCase):
    def test_selected_module_and_readings(self):
        array, module, modules, readings = sensor._module_data(module_page())
        self.assertEqual((array, module, modules), ("1", "1", ["1", "2", "3"]))
        self.assertEqual(
            set(readings),
            {
                "serial_number",
                "voltage",
                "cell_voltage_delta",
                "cell_01_voltage",
                "cell_02_voltage",
                "max_voltage_cell_number",
                "min_voltage_cell_number",
                "max_cell_voltage",
                "min_cell_voltage",
                "temperature_sensor_01",
                "cell_01_balance_ctrl",
                "cell_02_balance_ctrl",
            },
        )
        self.assertEqual(readings["max_voltage_cell_number"], 2)
        self.assertEqual(readings["min_voltage_cell_number"], 1)
        self.assertAlmostEqual(readings["max_cell_voltage"], 3.302)
        self.assertAlmostEqual(readings["min_cell_voltage"], 3.301)
        self.assertEqual(readings["serial_number"], "SN0001")
        self.assertAlmostEqual(readings["voltage"], 52.8)
        self.assertAlmostEqual(readings["cell_voltage_delta"], 0.002)
        self.assertAlmostEqual(readings["cell_01_voltage"], 3.301)
        self.assertAlmostEqual(readings["cell_02_voltage"], 3.302)
        self.assertAlmostEqual(readings["temperature_sensor_01"], 25.0)
        self.assertEqual(readings["cell_01_balance_ctrl"], "checked")
        self.assertEqual(readings["cell_02_balance_ctrl"], "unchecked")

    def test_page_without_run_data_form(self):
        self.assertEqual(sensor._module_data("<html></html>"), (None, None, [], {}))

    def test_module_values_get_array_and_module_prefix(self):
        values = sensor._module_values("1", "7", {"voltage": 52.8})
        self.assertEqual(values, {"array_01_module_07_voltage": 52.8})

    def test_module_sensor_descriptions(self):
        serial = sensor._module_sensor("array_01_module_07_serial_number")
        self.assertIsNone(serial.state_class)
        self.assertIsNone(serial.device_class)
        temperature = sensor._module_sensor("array_01_module_07_temperature_sensor_01")
        self.assertEqual(temperature.device_class, sensor.SensorDeviceClass.TEMPERATURE)
        voltage = sensor._module_sensor("array_01_module_07_cell_01_voltage")
        self.assertEqual(voltage.device_class, sensor.SensorDeviceClass.VOLTAGE)
        self.assertEqual(
            voltage.native_unit_of_measurement, sensor.UnitOfElectricPotential.VOLT
        )
        # The entity ID in the README is derived from this name.
        self.assertEqual(voltage.name, "BYD HV Array 01 Module 07 Cell 01 Voltage")


class VoltageExtremesTests(unittest.TestCase):
    def extremes(self, cells):
        readings = sensor._module_data(module_page(cells=cells))[3]
        return readings.get("max_voltage_cell_number"), readings.get("min_voltage_cell_number")

    def test_names_the_highest_and_lowest_cell(self):
        self.assertEqual(self.extremes(("3.301", "3.305", "3.299", "3.302")), (2, 3))

    def test_cell_numbers_are_the_numbers_shown_by_the_battery(self):
        cells = tuple("3.300" for _ in range(11)) + ("3.320",)
        self.assertEqual(self.extremes(cells), (12, 1))

    def test_a_tie_reports_the_lowest_cell_number(self):
        self.assertEqual(self.extremes(("3.300", "3.310", "3.310", "3.300")), (2, 1))

    def test_module_without_cell_voltages_has_no_extremes(self):
        self.assertEqual(self.extremes(()), (None, None))
        readings = sensor._module_data(module_page(cells=()))[3]
        self.assertNotIn("max_cell_voltage", readings)
        self.assertNotIn("min_cell_voltage", readings)

    def test_voltages_belong_to_the_named_cells(self):
        readings = sensor._module_data(
            module_page(cells=("3.301", "3.305", "3.299", "3.302"))
        )[3]
        self.assertAlmostEqual(readings["max_cell_voltage"], 3.305)
        self.assertAlmostEqual(readings["min_cell_voltage"], 3.299)
        self.assertAlmostEqual(readings["cell_02_voltage"], readings["max_cell_voltage"])
        self.assertAlmostEqual(readings["cell_03_voltage"], readings["min_cell_voltage"])

    def test_voltage_sensor_descriptions(self):
        for key in ("max_cell_voltage", "min_cell_voltage"):
            with self.subTest(key=key):
                description = sensor._module_sensor("array_01_module_07_" + key)
                self.assertEqual(
                    description.native_unit_of_measurement,
                    sensor.UnitOfElectricPotential.VOLT,
                )
                self.assertEqual(description.device_class, sensor.SensorDeviceClass.VOLTAGE)
        self.assertEqual(
            sensor._module_sensor("array_01_module_07_max_cell_voltage").name,
            "BYD HV Array 01 Module 07 Max Cell Voltage",
        )

    def test_sensor_descriptions(self):
        for key in ("max_voltage_cell_number", "min_voltage_cell_number"):
            with self.subTest(key=key):
                description = sensor._module_sensor("array_01_module_07_" + key)
                self.assertIsNone(description.state_class)
                self.assertIsNone(description.device_class)
                self.assertIsNone(description.native_unit_of_measurement)
        self.assertEqual(
            sensor._module_sensor("array_01_module_07_max_voltage_cell_number").name,
            "BYD HV Array 01 Module 07 Max Voltage Cell Number",
        )


class ModulePowerTests(unittest.TestCase):
    VOLTAGES = {
        "array_01_module_01_voltage": 52.8,
        "array_01_module_01_cell_01_voltage": 3.3,
        "array_01_module_02_voltage": 52.0,
        "array_01_module_02_cell_voltage_delta": 0.002,
    }

    def test_power_is_module_voltage_times_system_current(self):
        self.assertEqual(
            sensor._module_power(self.VOLTAGES, 10.0),
            {"array_01_module_01_power": 528.0, "array_01_module_02_power": 520.0},
        )

    def test_charging_and_discharging_follow_the_sign_of_the_current(self):
        power = sensor._module_power(self.VOLTAGES, -12.5)
        self.assertAlmostEqual(power["array_01_module_01_power"], -660.0)
        self.assertAlmostEqual(power["array_01_module_02_power"], -650.0)

    def test_zero_current_gives_plain_zero(self):
        power = sensor._module_power(self.VOLTAGES, -0.0)
        self.assertEqual(power["array_01_module_01_power"], 0.0)
        self.assertEqual(math.copysign(1, power["array_01_module_01_power"]), 1.0)

    def test_without_a_current_there_is_no_module_power(self):
        self.assertEqual(sensor._module_power(self.VOLTAGES, None), {})

    def test_sensor_description(self):
        description = sensor._module_sensor("array_01_module_07_power")
        self.assertEqual(description.native_unit_of_measurement, sensor.UnitOfPower.WATT)
        self.assertEqual(description.device_class, sensor.SensorDeviceClass.POWER)
        self.assertEqual(description.state_class, sensor.SensorStateClass.MEASUREMENT)

    def test_full_refresh_adds_power_for_every_module(self):
        pages = {m: module_page(module=m) for m in "123"}
        run_page = module_page(
            extra="<tr><td>Current</td><td><input type='text' value='-12.5'></td>"
            "<td>A</td></tr>"
        )
        coordinator = make_coordinator()
        coordinator._auth = None
        coordinator._add_cell_entities = lambda keys: None
        session = PollSession(pages, run_page)
        with mock.patch.object(sensor.requests, "Session", return_value=session):
            data, errors = coordinator._read_pages()
        self.assertEqual(errors, {})
        cells = data[sensor.CELL_DATA]
        for module in ("01", "02", "03"):
            with self.subTest(module=module):
                self.assertAlmostEqual(
                    cells["array_%s_module_%s_power" % ("01", module)], -660.0
                )
                self.assertEqual(cells["array_01_module_%s_max_voltage_cell_number" % module], 2)
        # The system current itself stays a normal system sensor.
        self.assertEqual(data[sensor.RUN_PAGE]["current"], -12.5)


class ReadCellsTests(unittest.TestCase):
    def setUp(self):
        self.pages = {m: module_page(module=m, cells=("3.30" + m,)) for m in "123"}
        self.coordinator = make_coordinator()

    def test_reads_every_module_and_restores_the_selection(self):
        session = FakeSession(self.pages)
        errors = {}
        values = self.coordinator._read_cells(session, self.pages["1"], errors)
        self.assertEqual(errors, {})
        self.assertEqual(session.selected, ["2", "3", "1"])
        for module, voltage in (("01", 3.301), ("02", 3.302), ("03", 3.303)):
            with self.subTest(module=module):
                key = "array_01_module_%s_cell_01_voltage" % module
                self.assertAlmostEqual(values[key], voltage)

    def test_failed_selection_keeps_the_modules_read_so_far(self):
        session = FakeSession(self.pages, failing={"2"})
        errors = {}
        values = self.coordinator._read_cells(session, self.pages["1"], errors)
        self.assertIn("HTTP 500", errors[sensor.CELL_DATA])
        self.assertIn("array_01_module_01_cell_01_voltage", values)
        self.assertNotIn("array_01_module_02_cell_01_voltage", values)
        # The original selection is still restored after the failure.
        self.assertEqual(session.selected, ["2", "1"])
        self.assertNotIn("Modulauswahl", errors)

    def test_unconfirmed_restore_is_reported(self):
        session = FakeSession(self.pages, failing={"2", "1"})
        errors = {}
        self.coordinator._read_cells(session, self.pages["1"], errors)
        self.assertIn("Modulauswahl", errors)

    def test_response_for_the_wrong_module_is_rejected(self):
        session = FakeSession(self.pages, wrong={"2": "3"})
        errors = {}
        values = self.coordinator._read_cells(session, self.pages["1"], errors)
        self.assertIn("Modul 2", errors[sensor.CELL_DATA])
        self.assertNotIn("array_01_module_02_cell_01_voltage", values)
        self.assertNotIn("array_01_module_03_cell_01_voltage", values)

    def test_page_without_module_selection(self):
        session = FakeSession(self.pages)
        errors = {}
        values = self.coordinator._read_cells(session, "<html></html>", errors)
        self.assertEqual(values, {})
        self.assertIn(sensor.CELL_DATA, errors)
        self.assertEqual(session.selected, [])


class EntityTests(unittest.TestCase):
    def test_unique_ids_stay_stable(self):
        # The README promises that existing entity IDs keep working.
        coordinator = SimpleNamespace(data={})
        standard = sensor.BydHvBoxSensor(
            coordinator, "192.0.2.1", sensor.RUN_PAGE, sensor.RUN_SENSORS[0]
        )
        self.assertEqual(standard._attr_unique_id, "192.0.2.1_arrayvoltage")
        cell = sensor.BydHvBoxSensor(
            coordinator,
            "192.0.2.1",
            sensor.CELL_DATA,
            sensor._module_sensor("array_01_module_07_cell_01_voltage"),
        )
        self.assertEqual(
            cell._attr_unique_id, "192.0.2.1_array_01_module_07_cell_01_voltage"
        )

    def test_entities_belong_to_one_device_per_host(self):
        coordinator = SimpleNamespace(data={})
        entity = sensor.BydHvBoxSensor(
            coordinator, "192.0.2.1", sensor.RUN_PAGE, sensor.RUN_SENSORS[0]
        )
        self.assertEqual(
            entity._attr_device_info["identifiers"], {("byd_hv_box", "192.0.2.1")}
        )


class ValidateConnectionTests(unittest.TestCase):
    def check(self, expected, response=None, error=None, host="192.0.2.1"):
        get = mock.Mock(return_value=response, side_effect=error)
        with mock.patch.object(sensor.requests, "get", get):
            self.assertEqual(sensor.validate_connection(host, "user", "pw"), expected)
        return get

    def test_valid_page(self):
        get = self.check("ok", FakeResponse(RUN_HTML))
        self.assertEqual(get.call_args.args[0], "http://192.0.2.1/asp/RunData.asp")
        self.assertFalse(get.call_args.kwargs["allow_redirects"])

    def test_wrong_credentials(self):
        self.check("invalid_auth", FakeResponse(status_code=401))

    def test_unreachable_battery(self):
        self.check("cannot_connect", error=sensor.requests.ConnectionError())
        self.check("cannot_connect", error=sensor.requests.Timeout())

    def test_other_http_status(self):
        self.check("cannot_connect", FakeResponse(status_code=500))
        self.check("cannot_connect", FakeResponse(status_code=302))

    def test_page_without_readings(self):
        self.check("no_data", FakeResponse("<html><body>Login</body></html>"))

    def test_host_must_be_a_plain_address(self):
        for host in ("", "evil.example/x", "user@host", "http://192.0.2.1", "a b"):
            with self.subTest(host=host):
                get = self.check("invalid_host", host=host)
                get.assert_not_called()
        for host in ("192.0.2.1", "byd-box.local", "fe80::1", "[fe80::1]"):
            with self.subTest(host=host):
                self.check("ok", FakeResponse(RUN_HTML), host=host)


class FakeHass:
    def __init__(self):
        self.tasks = []
        self.flows = []

        async def async_init(domain, context, data):
            self.flows.append((domain, context, data))

        self.config_entries = SimpleNamespace(flow=SimpleNamespace(async_init=async_init))

    def async_create_task(self, coro, name=None):
        self.tasks.append(coro)


class SetupTests(unittest.TestCase):
    def test_yaml_is_handed_over_to_an_import_flow(self):
        hass = FakeHass()
        config = {
            "platform": "byd_hv_box",
            "host": "192.0.2.1",
            "username": "user",
            "password": "pw",
            "cell_voltages": True,
        }
        added = []
        with mock.patch.object(sensor, "ir") as ir:
            asyncio.run(sensor.async_setup_platform(hass, config, added.extend))
            self.assertEqual(ir.async_create_issue.call_args.args[1:3], ("byd_hv_box", "deprecated_yaml"))
        for task in hass.tasks:
            asyncio.run(task)
        self.assertEqual(added, [])  # the entry creates the entities, not the YAML
        self.assertEqual(
            hass.flows,
            [("byd_hv_box", {"source": sensor.SOURCE_IMPORT}, config)],
        )

    def setup_entry(self, data, options):
        created = []

        class FakeCoordinator:
            def __init__(self, hass, host, username, password, add_cells, config_entry):
                created.append((host, username, password, add_cells, config_entry))
                self.data = {}

            async def async_config_entry_first_refresh(self):
                created.append("refreshed")

        entry = SimpleNamespace(data=data, options=options)
        entities = []
        with mock.patch.object(sensor, "BydCoordinator", FakeCoordinator):
            asyncio.run(sensor.async_setup_entry(None, entry, entities.extend))
        return created, entities, entry

    BASE = {"host": "192.0.2.1", "username": "user", "password": "pw"}

    def test_entry_creates_all_standard_sensors_after_the_first_refresh(self):
        created, entities, entry = self.setup_entry(dict(self.BASE), {})
        self.assertEqual(created[0][:3], ("192.0.2.1", "user", "pw"))
        self.assertIsNone(created[0][3])
        self.assertIs(created[0][4], entry)
        self.assertEqual(created[1], "refreshed")
        self.assertEqual(len(entities), 17)

    def test_cell_monitoring_follows_data_and_options(self):
        cases = [
            ({}, {}, False),
            ({"cell_voltages": True}, {}, True),
            ({"cell_voltages": False}, {"cell_voltages": True}, True),
            ({"cell_voltages": True}, {"cell_voltages": False}, False),
        ]
        for extra, options, enabled in cases:
            with self.subTest(extra=extra, options=options):
                created, _, _ = self.setup_entry({**self.BASE, **extra}, options)
                self.assertEqual(created[0][3] is not None, enabled)

    def test_cell_callback_adds_one_entity_per_new_key(self):
        created, entities, _ = self.setup_entry({**self.BASE, "cell_voltages": True}, {})
        before = len(entities)
        created[0][3](["array_01_module_01_voltage", "array_01_module_01_power"])
        added = entities[before:]
        self.assertEqual(
            [entity.entity_description.key for entity in added],
            ["array_01_module_01_voltage", "array_01_module_01_power"],
        )
        self.assertTrue(all(entity._page == sensor.CELL_DATA for entity in added))


class AuthFailureTests(unittest.TestCase):
    def update(self, errors, data=None):
        async def run_in_executor(func):
            return data or {}, errors

        coordinator = make_coordinator()
        coordinator.hass = SimpleNamespace(async_add_executor_job=run_in_executor)
        coordinator.name = "BYD"
        coordinator.last_update_success = True
        coordinator._last_errors = {}
        return asyncio.run(coordinator._async_update_data())

    def test_rejected_login_starts_reauthentication(self):
        with self.assertRaises(sensor.ConfigEntryAuthFailed):
            self.update({sensor.RUN_PAGE: "HTTP 401 bei Basic-Authentifizierung (x)",
                         sensor.STATISTICS_PAGE: "HTTP 401 bei Basic-Authentifizierung (x)"})

    def test_other_failures_stay_plain_update_failures(self):
        for errors in (
            {sensor.RUN_PAGE: "HTTP 500"},
            {sensor.RUN_PAGE: "HTTP 401 bei Basic-Authentifizierung (x)", sensor.STATISTICS_PAGE: "HTTP 500"},
        ):
            with self.subTest(errors=errors):
                with self.assertRaises(sensor.UpdateFailed):
                    self.update(errors)

    def test_partial_401_with_data_is_no_reauthentication(self):
        data = self.update(
            {sensor.STATISTICS_PAGE: "HTTP 401 bei Basic-Authentifizierung (x)"},
            data={sensor.RUN_PAGE: {"current": 1.0}},
        )
        self.assertEqual(data, {sensor.RUN_PAGE: {"current": 1.0}})


class StableIdTests(unittest.TestCase):
    def test_unique_id_and_device_follow_the_first_address(self):
        coordinator = SimpleNamespace(data={})
        entity = sensor.BydHvBoxSensor(
            coordinator, "192.0.2.99", sensor.RUN_PAGE, sensor.RUN_SENSORS[0], "192.0.2.1"
        )
        self.assertEqual(entity._attr_unique_id, "192.0.2.1_arrayvoltage")
        self.assertEqual(entity._attr_device_info["identifiers"], {("byd_hv_box", "192.0.2.1")})
        self.assertEqual(entity._attr_device_info["configuration_url"], "http://192.0.2.99/")

    def entities(self, data):
        created = []

        class FakeCoordinator:
            def __init__(self, hass, host, username, password, add_cells, config_entry):
                self.data = {}

            async def async_config_entry_first_refresh(self):
                pass

        entities = []
        entry = SimpleNamespace(data=data, options={})
        with mock.patch.object(sensor, "BydCoordinator", FakeCoordinator):
            asyncio.run(sensor.async_setup_entry(None, entry, entities.extend))
        return entities

    def test_entry_with_a_new_address_keeps_the_old_ids(self):
        entities = self.entities(
            {"host": "192.0.2.99", "id_prefix": "192.0.2.1", "username": "u", "password": "p"}
        )
        self.assertTrue(all(e._attr_unique_id.startswith("192.0.2.1_") for e in entities))

    def test_entry_without_prefix_uses_the_host_like_before(self):
        entities = self.entities({"host": "192.0.2.1", "username": "u", "password": "p"})
        self.assertTrue(all(e._attr_unique_id.startswith("192.0.2.1_") for e in entities))


class PackageFileTests(unittest.TestCase):
    PACKAGE = SENSOR_PATH.parent

    def flatten(self, data, prefix=""):
        for key, value in data.items():
            if isinstance(value, dict):
                yield from self.flatten(value, prefix + key + ".")
            else:
                yield prefix + key

    def test_manifest(self):
        manifest = json.loads((self.PACKAGE / "manifest.json").read_text())
        self.assertEqual(manifest["domain"], "byd_hv_box")
        self.assertIs(manifest["config_flow"], True)
        for key in ("name", "version", "documentation", "issue_tracker", "codeowners"):
            self.assertIn(key, manifest)
        # hassfest wants "domain" and "name" first, the rest sorted.
        keys = list(manifest)
        self.assertEqual(keys[:2], ["domain", "name"])
        self.assertEqual(keys[2:], sorted(keys[2:]))

    def test_german_and_english_translations_have_the_same_keys(self):
        files = {
            language: json.loads(
                (self.PACKAGE / "translations" / f"{language}.json").read_text()
            )
            for language in ("en", "de")
        }
        self.assertEqual(
            set(self.flatten(files["en"])), set(self.flatten(files["de"]))
        )

    def test_every_error_the_check_can_return_is_translated(self):
        errors = json.loads((self.PACKAGE / "translations" / "en.json").read_text())[
            "config"
        ]["error"]
        scenarios = [
            ("bad host!", {}),
            ("192.0.2.1", {"error": sensor.requests.ConnectionError()}),
            ("192.0.2.1", {"response": FakeResponse(status_code=401)}),
            ("192.0.2.1", {"response": FakeResponse("<html></html>")}),
        ]
        returned = set()
        for host, outcome in scenarios:
            get = mock.Mock(
                return_value=outcome.get("response"), side_effect=outcome.get("error")
            )
            with mock.patch.object(sensor.requests, "get", get):
                returned.add(sensor.validate_connection(host, "user", "pw"))
        self.assertEqual(
            returned, {"invalid_host", "cannot_connect", "invalid_auth", "no_data"}
        )
        self.assertEqual(returned, set(errors))

    def test_every_flow_step_is_translated(self):
        translations = json.loads((self.PACKAGE / "translations" / "en.json").read_text())
        known = set(translations["config"]["step"]) | set(translations["options"]["step"])
        tree = ast.parse((self.PACKAGE / "config_flow.py").read_text())
        used = {
            node.value.value
            for node in ast.walk(tree)
            if isinstance(node, ast.keyword)
            and node.arg == "step_id"
            and isinstance(node.value, ast.Constant)
        }
        self.assertEqual(used, {"user", "reconfigure", "reauth_confirm", "init"})
        self.assertLessEqual(used, known)
        for reason in ("reauth_successful", "reconfigure_successful", "already_configured"):
            self.assertIn(reason, translations["config"]["abort"])

    def test_deprecated_yaml_issue_is_translated(self):
        issues = json.loads((self.PACKAGE / "translations" / "en.json").read_text())[
            "issues"
        ]
        self.assertIn("deprecated_yaml", issues)


if __name__ == "__main__":
    unittest.main()
