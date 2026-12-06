"""Selected read-only mobility formats; no wire protocol or control authority."""
from datetime import datetime
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re


def inspect_charging_status(raw):
    """OCPP 1.6J StatusNotification subset; optional vendor fields unsupported."""
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= 4096:
        raise ValueError("invalid message size")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate message field")
            result[key] = value
        return result

    try:
        frame = json.loads(raw, object_pairs_hook=unique)
    except (UnicodeError, RecursionError) as error:
        raise ValueError("invalid JSON") from error
    if (not isinstance(frame, list) or len(frame) != 4 or type(frame[0]) is not int
            or frame[0] != 2 or frame[2] != "StatusNotification"):
        raise ValueError("unsupported message")
    identity, payload = frame[1], frame[3]
    if not isinstance(identity, str) or not 1 <= len(identity) <= 36:
        raise ValueError("invalid message identity")
    required = {"connectorId", "errorCode", "status"}
    if not isinstance(payload, dict) or not required <= set(payload) <= required | {"timestamp"}:
        raise ValueError("unsupported status fields")
    connector, status, error = payload["connectorId"], payload["status"], payload["errorCode"]
    if type(connector) is not int or not 0 <= connector <= 255:
        raise ValueError("connector outside selected range")
    if status not in ("Available", "Preparing", "Charging", "SuspendedEV", "SuspendedEVSE",
                      "Finishing", "Reserved", "Unavailable", "Faulted"):
        raise ValueError("unsupported status")
    if connector == 0 and status not in ("Available", "Unavailable", "Faulted"):
        raise ValueError("unsupported station status")
    if error not in ("NoError", "OtherError"):
        raise ValueError("error code outside selected subset")
    if "timestamp" in payload:
        timestamp = payload["timestamp"]
        if not isinstance(timestamp, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z", timestamp):
            raise ValueError("timestamp outside UTC subset")
        datetime.fromisoformat(timestamp[:-1] + "+00:00")
    return {"format": "OCPP 1.6J StatusNotification subset", "message_id": identity,
            "connector_id": connector, "status": status, "error_code": error,
            "timestamp": payload.get("timestamp"), "source_sha256": hashlib.sha256(raw).hexdigest(),
            "protocol_conformance": "NOT RUN", "control_authority": False}


def inspect_position(sentence):
    """NMEA-style RMC subset: checksum and valid position, not authenticated GNSS."""
    if not isinstance(sentence, str) or not 1 <= len(sentence) <= 128 or not sentence.isascii():
        raise ValueError("invalid sentence size or encoding")
    match = re.fullmatch(r"\$([^*$\r\n]+)\*([0-9A-Fa-f]{2})(?:\r\n)?", sentence)
    if not match:
        raise ValueError("invalid sentence structure")
    body, supplied = match.groups()
    checksum = 0
    for char in body:
        checksum ^= ord(char)
    if checksum != int(supplied, 16):
        raise ValueError("checksum mismatch")
    fields = body.split(",")
    if len(fields) not in (12, 13) or fields[0] not in ("GPRMC", "GNRMC") or fields[2] not in ("A", "V"):
        raise ValueError("unsupported RMC subset")
    if not re.fullmatch(r"\d{6}(?:\.\d{1,3})?", fields[1]) or not re.fullmatch(r"\d{6}", fields[9]):
        raise ValueError("invalid time or date fields")
    datetime.strptime(fields[9] + fields[1][:6], "%d%m%y%H%M%S")
    if len(fields) == 13 and fields[12] not in ("A", "D", "N", "E", "M", "S"):
        raise ValueError("unsupported mode")

    def coordinate(value, direction, width, limit, positive, negative):
        if direction not in (positive, negative) or not re.fullmatch(r"\d{" + str(width + 2) + r"}\.\d{1,6}", value):
            raise ValueError("invalid coordinate")
        try:
            degrees, minutes = int(value[:width]), Decimal(value[width:])
            magnitude = Decimal(degrees) + minutes / 60
        except InvalidOperation as error:
            raise ValueError("invalid coordinate") from error
        if minutes >= 60 or magnitude > limit:
            raise ValueError("coordinate outside range")
        scaled = int(round(magnitude * 10**7))
        return -scaled if direction == negative else scaled

    available = fields[2] == "A" and (len(fields) == 12 or fields[12] in ("A", "D"))
    latitude = coordinate(fields[3], fields[4], 2, 90, "N", "S") if available else None
    longitude = coordinate(fields[5], fields[6], 3, 180, "E", "W") if available else None
    return {"format": "NMEA-style RMC subset", "available": available, "latitude_e7": latitude,
            "longitude_e7": longitude, "utc_time": fields[1], "date_ddmmyy": fields[9],
            "source_sha256": hashlib.sha256(sentence.encode("ascii")).hexdigest(),
            "checksum": "PASS", "position_authenticity": "NOT RUN", "control_authority": False}
