# VDC Linux virtual CAN fixture

IDC-11 / WP06. The module implements the Linux SocketCAN classical and CAN FD
ABI for one fixed synthetic standard identifier. It checks frame structure,
length and the selected flags. The optional kernel exchange uses two sockets
bound exclusively to the dedicated, already provisioned `vcan-zarc` virtual
interface. Admission checks the link type, interface identity, UP state and
72-byte MTU. No physical bus, external vehicle, interface creation or network
configuration is part of the implementation. The fixture assumes a trusted,
isolated host where interfaces are not concurrently reconfigured.

Run the communication test discovery command with a dedicated virtual interface
provisioned separately. The actual kernel test skips when the interface is
unavailable. The ABI tests are not evidence of physical timing, arbitration,
CAN XL, electrical behavior or independent automotive conformance.

Source: https://docs.kernel.org/networking/can.html
