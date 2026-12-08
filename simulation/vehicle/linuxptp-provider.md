# Local LinuxPTP provider

Trace: ZARC-ADOPT-014, ZARC-CON-014.

The selected follower adapter uses the upstream LinuxPTP pmc client over a caller-allocated local Unix management socket. Only GET PORT_DATA_SET and GET TIME_STATUS_NP are sent. There is no clock, daemon, network or PHY configuration. It checks a single matching response per query and the follower state, grandmaster presence and identity. Missing or malformed responses invalidate quality. ClockQuality now accounts for the externally supplied measurement age rather than treating an old sample as fresh for an entire new interval.

The management fields alone do not prove synchronization accuracy or freshness. Uncertainty and measurement age must come from trusted independent evidence; absent values return unavailable. The adapter does not implement the PTP engine or establish an approved IEEE 802.1AS profile. Unit tests use synthetic management output and a mocked native command, not actual daemon or hardware evidence. Acceptance remains NOT RUN.

References: https://www.linuxptp.org/documentation/pmc/ and https://docs.oracle.com/en/operating-systems/oracle-linux/8/network/network-AboutPTP.html
