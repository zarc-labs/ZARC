"""Read-only local projection of selected Android 14 r11 VHAL FLOAT properties."""
import math

AOSP_TAG = "android-14.0.0_r11"
SOURCE = "https://android.googlesource.com/platform/hardware/interfaces/+/refs/tags/android-14.0.0_r11/automotive/vehicle/aidl_property/android/hardware/automotive/vehicle/VehicleProperty.aidl"
PROPERTIES = {
    0x11600207: ("PERF_VEHICLE_SPEED", "m/s"),
    0x11600204: ("PERF_ODOMETER", "km"),
    0x11600104: ("INFO_FUEL_CAPACITY", "mL"),
    0x11600106: ("INFO_EV_BATTERY_CAPACITY", "Wh"),
    0x11600307: ("FUEL_LEVEL", "mL"),
    0x11600309: ("EV_BATTERY_LEVEL", "Wh"),
    0x1160030D: ("EV_CURRENT_BATTERY_CAPACITY", "Wh"),
    0x1160030C: ("EV_BATTERY_INSTANTANEOUS_CHARGE_RATE", "mW"),
    0x11600703: ("ENV_OUTSIDE_TEMPERATURE", "degC"),
}
NONNEGATIVE = frozenset((0x11600204, 0x11600104, 0x11600106,
                         0x11600307, 0x11600309, 0x1160030D))


def inspect_observation(record, *, release):
    if release != AOSP_TAG:
        raise ValueError("unsupported property definition release")
    if not isinstance(record, dict) or set(record) != {"prop", "area_id", "timestamp_ns", "status", "float_values"}:
        raise ValueError("unsupported local property record")
    prop = record["prop"]
    if type(prop) is not int or prop not in PROPERTIES:
        raise ValueError("unsupported property")
    if type(record["area_id"]) is not int or record["area_id"] != 0:
        raise ValueError("expected global property")
    timestamp = record["timestamp_ns"]
    if type(timestamp) is not int or not 0 <= timestamp < 2**63:
        raise ValueError("invalid elapsed time")
    status = record["status"]
    if status not in ("AVAILABLE", "UNAVAILABLE", "ERROR"):
        raise ValueError("unsupported property status")
    values = record["float_values"]
    if not isinstance(values, list):
        raise ValueError("invalid property value container")
    value = None
    if status == "AVAILABLE":
        if len(values) != 1 or type(values[0]) not in (int, float) or not -3.4e38 <= values[0] <= 3.4e38 or not math.isfinite(values[0]):
            raise ValueError("invalid property value")
        value = values[0]
        if prop in NONNEGATIVE and value < 0:
            raise ValueError("negative value outside selected property semantics")
    elif values:
        raise ValueError("unavailable local record must not contain a value")
    name, unit = PROPERTIES[prop]
    return {"property": name, "property_id": prop, "value": value, "unit": unit,
            "status": status, "timestamp_ns": timestamp, "clock": "local elapsed realtime",
            "release": release, "source": SOURCE, "access": "read only", "control_authority": False,
            "scope": "local property projection; not Binder serialization", "native_interoperability": "NOT RUN"}
