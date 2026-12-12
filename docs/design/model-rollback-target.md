# Model rollback target consistency

Candidate implementation of ZARC-ADOPT-062 in the portable native deployment
state machine. A successful forward retarget withdraws the old model and
discards uncommitted staged work before reporting success. Refused retarget
preserves the prior target and its staged/active state. The explicit disabled
state clears active identities; incompatible historical recovery points are
not admitted. A compatible new model must pass normal admission.

The selected host executable `model_deploy` tests configuration, admission,
rollback, interruption, restart and retarget behavior. The updated regression
also checks identity clearing, old staged work withdrawal and disabled fallback
after restart and incompatible rollback.

This is a serialized in-memory candidate contract with numeric identity
inputs. It does not authenticate artifacts cryptographically, stop a real
provider, persist state across power loss, or establish approved product
compatibility or device recovery. Independent and target verification remain
open. Acceptance NOT RUN.
