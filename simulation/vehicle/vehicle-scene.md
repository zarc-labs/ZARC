# Portable vehicle scene export

This is a candidate development-only visualization of the existing four-ECU light fixture, not a CAD model or vehicle dynamics simulation. It consumes the same verified envelope as the offline vehicle presentation. It has no network or reverse command authority.

After obtaining a verified envelope and a trusted expected digest:

    PYTHONPATH=src:. python -m engineering.simulation.vehicle_scene --bundle build/vehicle-exchange --expected-digest "$RENODE_DIGEST" --variant revised --run first --output build/vehicle-revised.gltf

Open the self-contained glTF 2.0 scene with a compatible local viewer and select the recorded logical command animation. Geometry and ECU placement are illustrative. The animation uses display seconds indexed by sequence, not synchronized simulator or device time. The lamp indicator represents the recorded command only; no physical light output or power is inferred. The extras contain normalized capture-scoped observations, units, command/observation quality, historical freshness, provider source commit and capture digest, including the candidate VSS projection. There is no physical or independent acceptance.

Candidate requirement context: ZARC-ADOPT-019, ZARC-ADOPT-046, ZARC-ADOPT-047 and ZARC-ENG-011; this sub-behavior is not full satisfaction of any of them. Unit tests use synthetic fixture data and must not be presented as native simulation evidence. The final consolidated CI candidate should validate the native envelope-derived scene and a compatible viewer. Do not trigger intermediate CI for this increment.
