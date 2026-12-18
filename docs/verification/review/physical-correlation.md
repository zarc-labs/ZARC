# Candidate virtual-to-physical correlation plan — NOT APPROVED


Commit pin: e2039977a777337ab89313eabe991fc6edcfc6aa
Scope: DD-009 candidate STM32H743ZI Nucleo-144 low-voltage bench. No real
vehicle, safety-critical actuator, traction or high-voltage system. Before
physical execution, satisfy every DD-009 entry condition, identify the board
revision, debug probe and measurement equipment, approve the risk assessment,
budget, electrical configuration and operator, and pin the exact build.

| Behavior | Matched logical stimulus | Physical observable | Comparison / disposition |
| --- | --- | --- | --- |
| Boot | same applicable ELF, admitted power/reset sequence | native UART boot marker | exact marker; boot time recorded separately, no SIL timing substitution |
| GPIO | low-voltage input sequence 0,1,0 | independent logic analyzer output | ordered states must match exactly; timing tolerance to be approved before running |
| CAN FD | same declared frame and receiver filter | analyzer and recipient capture | exact ID, DLC, flags and payload; bit timing measured separately |
| ADC | three reviewed, measured voltage points | calibrated source and conversion counts | tolerance must include source uncertainty, ADC reference, resolution and device error; no invented physical count tolerance |
| PWM | same configured period/duty | calibrated logic analyzer edges | measure frequency and duty; numerical acceptance tolerance requires preapproval |
| Watchdog | approved feed/starve scenario | independent reset/boot observation | reset and new boot required; physical timing uses actual oscillator tolerance |
| Flash | dedicated sacrificial partition only | readback and erase evidence | exact payload/erased bytes; explicit erase authorization needed |
| Evidence | same logical capture contract | raw observations and artifact digests | compare provenance and environment class; never rewrite source verdict |

Frozen thresholds in DD-009: 10 ms local task deadline; 24 hours with zero
observed misses; at least 20% RAM and flash headroom; nominal queue occupancy
under 80%. These are target constraints, not measurements. FE-004..006 are
post-approval experiments. Capture per-run source commit, ELF hashes, board
serial/revision, fixture configuration, calibration validity, instruments,
environment and operator. Classify virtual runs SIL and physical runs PHYSICAL.
Record mismatches as unresolved, not as passing through tolerance adjustment.

Pre-approved per-observable uncertainty/tolerance values, admission records,
and independent reviewer signoff remain mandatory and cannot be generated
from emulator runs.
