<!-- SPDX-License-Identifier: Apache-2.0 -->
# Offline ROS 2 primitive schema inventory

This increment provides a bounded descriptive subset for WP17 and WP19,
based on the ROS 2 legacy interface-definition design article (last modified
2021-02): https://design.ros2.org/articles/legacy_interface_definition.html .
It does not qualify a ROS distribution, wire representation or operational
integration.

`virtual_engineering_ros_schema.import_msg_schema` accepts UTF-8 primitive
field-only `.msg` declarations, including scalar fields, fixed arrays,
bounded and unbounded array declarations, and bounded strings. It retains
declaration order, field names, primitive identities and explicit bounds in a
ZARC-local normalized document. `export_msg_schema` renders the same admitted
fields; comments and whitespace are normalized. The subset refuses duplicate
names, named external types, constants, defaults, services, actions, wide
strings and other unsupported constructs. No message value, runtime entity,
binding or wire representation is produced. `compare_msg_schemas` describes
added, removed and changed fields and order, not peer compatibility.

The compatibility and technology catalogues now record the precisely scoped
local subset. Independent peer verification is NOT RUN. The frozen OAIF
contract and controlled acceptance records are unchanged.

Staged local regression tests: 34 virtual engineering tests and 25 existing
OAIF native tests passed on Python 3.14.10. Three new tests cover round trip,
boundary/refusal cases and descriptive comparison. Consolidated hosted
verification remains outstanding.
