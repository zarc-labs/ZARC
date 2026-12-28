<!-- SPDX-License-Identifier: Apache-2.0 -->
# Native ASAM XIL model access

Selected Typhoon HIL XIL 2.1 Python.NET read-only virtual-model profile. Provide the licensed installed assemblies and a dedicated Windows runner labeled xil-vhil. Set ZARC_XIL_ASSEMBLY_ROOT, ZARC_XIL_VHIL_CONFIGURATION (exact XML root with absolute .tse schematic_path, vhil_device true and debug false), ZARC_XIL_VARIABLE and ZARC_XIL_EXPECTED in the runner environment. Use the vendor then provision a stable expected signal in a dedicated VHIL model. Run the ASAM XIL native MAPort workflow on main. Hosted unit tests do not count as native execution. No physical HIL, write, capture or broad vendor conformance. Vendor guide: https://www.typhoon-hil.com/documentation/typhoon-hil-software-manual/concepts/asam_xil_api_python_guide.html

This separate manual-only campaign is not included in the repository's consolidated gate verdict.
