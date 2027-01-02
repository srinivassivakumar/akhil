1. A fix must come with a test that fails before the fix and passes after it.
2. A gate that passes while a step crashed is not a pass. Every step must print PASS or FAIL.
3. Keep one change small and the identity of the product unchanged.
4. Prove a fix by running it, not only by reading it: use the facts AKHIL measured, and reject only for a concrete failure you can point to or a specific rule that was broken. Missing evidence that AKHIL already measured is not a reason to reject. Style or size concerns never outweigh passing behaviour checks.
