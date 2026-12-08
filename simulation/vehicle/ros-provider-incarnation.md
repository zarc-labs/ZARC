# ROS 2 and micro-ROS provider incarnation

Trace: ZARC-CON-012, ZARC-CON-018, ZARC-CON-027.

The ROS 2 Jazzy service uses the same merged incarnation admission as Unix IPC/gRPC. The native micro-ROS C peer now performs the explicit hello exchange, validates the bounded exact fixture response, retains the provider identity and includes it in subsequent register and echo requests. The Python native peer exercises stale reset refusal across independently restarted service processes with the same service name. No implicit retry, production authentication, approved wire contract, external-stack acceptance or physical timing claim. Native tests require the selected SDK/Agent; acceptance NOT RUN.
