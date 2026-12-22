# 0001. Keep acceptance outside the checkout

A contributor can change a program, its tests and the workflow that runs them in a single patch. A passing workflow alone cannot establish that the original requirement still holds.

The repository contains ordinary tests. For managed work, the owner supplies a separate manager and a verifier with independent expectations. The manager checks the exact proposed revision against those expectations. The implementer can propose a contract amendment but cannot revise the contract or issue an acceptance decision.

A project without verified write restrictions can still run local checks. It cannot claim mandatory control. Revisit this decision if the owner changes how agents receive access.
