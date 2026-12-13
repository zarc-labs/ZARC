# Recorded vehicle session (candidate)

IDC-06 and IDC-08: a bounded, single-owner lifecycle over the existing recorded four-ECU fixture. Configure validates the topology and coverage, selects the existing variant, parses every retained UART file and compares its digest with an explicitly supplied expected digest. A digest supplied by the same caller is not an independent trust channel.

The API has configure, start, step, stop, reset and observe operations. Start admits a configured or stopped session; step emits the next logical sequence frame; the third frame completes this fixture. Stop pauses replay and reset clears the cursor without changing the configured observations. Observe returns a copy. Invalid transitions are refused. Failed configuration preserves the previous session. The campaign helper runs a fresh configuration and binds the report to its canonical digest.

Logical grouping by sequence does not establish common native clock time. Original device uptime values remain separate. No live simulator, physical device, firmware build, real-time scheduling, or new native execution is controlled by this adapter. It is not the final multi-provider API.

Tests: python -m unittest tests.simulation.test_topology tests.simulation.test_replay_session

Local isolated verification used the exact existing provider and serialization blobs, the exact coverage matrix and topology fixture, and the staged source/test bytes. Nineteen unit tests passed with no retained artifact of that run recorded in-tree. Four retained native capture sets from run 47590997082 (artifact IDs 15962219899 and 15962851812, a and b each) also replayed successfully; the source revision that run executed was not recorded here, so this reference is not an evidence binding and no retained artifact of it exists in-tree: see `simulation/evidence-claims.json`. Reset and repeat produced identical reports within each variant. This is historical native-observation replay, not execution on the new commit. Full checkout regression and native CI remain pending; product acceptance NOT RUN, C0.
