# Live Studio projection

The existing read-only Studio serves deterministic isometric projections of
completed observation frames at `/scene/<index>`. The frame slider and follow
mode select the image for that frame. All 21 illustrative ECU positions are
shared with the evidence-bound glTF exporter; headlamp and brake lamp colors
follow the frame's observer signals. Missing frames return 404. The Studio's
existing provisional/final status remains authoritative. No new control route,
external asset or real vehicle connection is provided.

Run `PYTHONPATH=src:. python -m engineering.simulation.reference_studio`.
Projection geometry is illustrative, not CAD, actual vehicle pose, or a
native target digital twin. No production, wire or acceptance claim. C0.
