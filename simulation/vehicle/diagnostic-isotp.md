# Native ISO-TP / UDS integration

Trace: ZARC-CON-019, ZARC-ADOPT-017.

Reuses the merged Linux ISO-TP kernel transport and read-only synthetic UDS catalog rather than implementing a second transport or service. The tester and endpoint exchange a fixed 64-byte data record (67-byte segmented positive response), unknown identifier, absent diagnostic authority and unsupported write service over the dedicated virtual CAN interface. The fixture supplies authority out of band. Dedicated ISO-TP CI runs both transport and service integration tests with missing native prerequisites treated as failure.

No physical bus, arbitrary service transmission, write authority, external tester, DTC catalog or approved protocol edition claim. Acceptance remains NOT RUN.
