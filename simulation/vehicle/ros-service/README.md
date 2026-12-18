# Native ROS 2 / micro-ROS service candidates

Selected Jazzy host profile; exact installed SDK, RMW, generated type-support,
Agent/client revisions and licensing must be recorded before verification.
The Python provider uses the common bounded registry through a generated
Exchange service. The C peer uses actual rclc and rmw_microxrcedds with a
local Agent; it registers a fixture service and verifies an echo response.
No physical MCU, real-time guarantees or micro-ROS resource qualification.

Build the interface package in a sourced Jazzy colcon workspace. Include
zarc_micro_service_peer only in the separately provisioned micro-ROS host
workspace with XRCE UDP support, rclc and matching generated interfaces. The
package maintainer address is a reserved placeholder requiring owner review.
Use an isolated network namespace or dedicated virtual host for the Agent;
its UDP listener may bind more than loopback. Native builds and execution
NOT RUN: no Jazzy or micro-ROS SDK/Agent in the current environment.

    colcon build --base-paths simulation/vehicle/ros-service/zarc_service_fixture_interfaces
    . install/setup.sh
    ZARC_REQUIRE_NATIVE=1 PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p test_service_ros.py -v

For the micro-ROS test, set ZARC_MICRO_ROS_AGENT and ZARC_MICRO_ROS_PEER to
the exact approved executables, built in their corresponding workspaces.
The peer requires a host-sized 8192-byte bounded response buffer. The fixture
uses a randomly selected local domain and service; no external discovery,
vehicle authority, native timing or full ROS graph/resource claim.
The test launch reserves then releases an ephemeral UDP port; run in isolation.
Native failures are not accepted as mocked successes.
