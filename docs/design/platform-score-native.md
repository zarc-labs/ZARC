<!-- SPDX-License-Identifier: Apache-2.0 -->
# Native S-CORE selected profile

The ZARC probe links SCRAMPLE commit 09bad40e9337ce04bee7bcb5753cd6def6f03964 (score_communication 0.1.1) and uses the typed LoLa local IPC service. Each direction is checked against an independent upstream process. Only sequence and successor-array integrity are in scope; no network binding, timing qualification, full map semantics or acceptance claim. Run the Native Eclipse S-CORE peer GitHub Actions workflow. Upstream: https://github.com/eclipse-score/scrample

The separate manual native campaign is not included in the repository's consolidated gate verdict. The pinned earlier upstream revision requires the standard algorithm header supplied by the compiler during the upstream build.
