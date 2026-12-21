# SPDX-License-Identifier: Apache-2.0
"""Shared identity of the synthetic observation replay report schema.

The replay report schema name is referenced both by the replay executor
(observation_replay) and by the regression link that digest-binds a replay to
its reproduction export (incident_reproduction). Hosting the constant here
keeps one identity for the schema and avoids an import cycle between the two
modules: the documented package model states module-level imports are acyclic.
The constant is a schema name, not a claim of execution, qualification or
acceptance; both consumers keep reporting those limbs as NOT RUN.
"""

SCENARIO = "zarc.synthetic-observation-replay/1"
