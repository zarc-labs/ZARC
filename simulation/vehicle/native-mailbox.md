# Native shared-memory mailbox integration

Trace: ZARC-NET-006, ZARC-NET-002.

The optional host fixture uses a private 64-byte shared mapping and two inherited pipe notification handles. A native C++ process uses the existing RequestLink and C request codec; the independently authored Python peer supplies fixed synthetic requests. The parent owns the request slot until notification, the child owns the response slot until acknowledgement, and only one exchange is outstanding. Each exchange uses generation and sequence validation and bounded notification waits. New process generations receive new mappings and handles; stale slot or wire generations are refused.

No PCIe BAR, DMA, hardware mailbox, vendor SDK, cross-core cache-coherence or hardware timing claim. This is a separate host executable and does not add a dependency to the mandatory core. Acceptance NOT RUN.
