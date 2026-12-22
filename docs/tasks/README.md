# Task records

In a managed project, use the manager's assignment and handoff. Link to a public issue here only if the project needs a public view. Keep private records outside the checkout.

For a project without a manager, copy these prompts into one file per substantive task. Use the task ID as its filename. A small fix can use the same fields in the issue or change description.

- Which requirement and starting revision are you checking? What should happen and what must be refused?
- What already works? Record the reproduction, observed results and any unknowns.
- Who designs, implements and verifies? List the editable paths, inspection-only paths, protected records and required evidence. Record any change to that scope and its reason.
- What changed, if anything? Include the candidate revision, exact commands, results and failed attempts.
- Which decisions remain open? How can someone reproduce the current result and recover the previous version?

## Practice assignment

Use [REQ-001](../requirements.md) to check whether the example already leaves the program alone when all cases pass. Inspect the example and its tests. Run the [owner's commands](../../README.md) twice in a fresh copy. Compare the files before and after. If both runs match the expected result and the files are unchanged, report that evidence and finish without an edit. An unavailable interpreter leaves the task unverified.
