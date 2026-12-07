# Host network and energy observations

ZARC-SVC-029 and ZARC-ENG-028 candidate measurement support. Select a Linux
interface and/or a named Linux powercap energy domain. The read-only collector
captures counter samples before and after a trusted synchronous local workload.
It records bytes, packets, drops and errors for the entire interface, and
energy in microjoules for the selected entire power domain. The power bound
is externally declared in microwatts. Average power bounds account for the
outer and inner counter sampling interval. A decreasing counter, changed
identity, unavailable file, ambiguous rollover interval or violated declared
bound produces unavailable data with a reason; no zero is substituted.

Interface counters include other traffic. Power-domain counters include other
activity and do not establish vehicle energy or per-process attribution.
Sampling is sequential and does not exclude undetected driver resets. Neither
instrument calibration nor the maximum power declaration is independently
verified. Results from a failed workload are still retained. The regression
uses real Linux loopback traffic where available and synthetic temporary files
only for the counter boundary checks. It does not claim measured physical
power. Independent baseline comparison and actual target instrumentation
remain required; acceptance remains NOT RUN.
