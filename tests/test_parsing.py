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

import dataclasses
import importlib.util
import math
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SENSOR_PATH = Path(__file__).resolve().parents[1] / "sensor.py"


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

_spec = importlib.util.spec_from_file_location("byd_sensor", SENSOR_PATH)
sensor = importlib.util.module_from_spec(_spec)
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


if __name__ == "__main__":
    unittest.main()
