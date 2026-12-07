# Linux 10BASE-T1S PLCA management provider

Trace: ZARC-ADOPT-016.

Reads selected PHY configuration and beacon status through fixed ethtool GET commands and compares configuration before and after the status read. The coordinator's node count and each node identity, transmit opportunity timer, enablement and disabled-burst profile must match the admitted allocation. Follower node count is not interpreted as actual segment size. Missing or inconsistent coordinator data invalidates the segment.

Only allocated local interfaces are queried; there is no register or configuration write. Availability means the local PHY reports beacon status, not proof of all remote peers. The parser is scoped to the ethtool 6.3-style management output; unsupported output fails closed. Tests use synthetic command responses. No physical segment, coexistence, PHY identity, timing or independent conformance evidence. Acceptance NOT RUN.

Public references: https://man7.org/linux/man-pages/man8/ethtool.8.html and https://kernel.org/doc/html/v6.13/networking/ethtool-netlink.html
