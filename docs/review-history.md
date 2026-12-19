# Review history

## v0.1.0, first candidate

The acceptance oracle of 66 wire cases was prepared before implementation and was not changed. All 66 cases passed on the first run of the implementation.

The author found four defects before recording any result, three in the client and one in a test fixture:

- An error reply without an ID was accepted as the answer to a request that had an ID. The client now requires the ID whenever the request had one.
- When a reply line had no line feed within the size cap, the client's reader drained the stream before signaling. The session then waited for its deadline instead of stopping at once. The reader now signals the overflow first.
- At close, the client checked audit lines before checking for overflow, so a flooded stderr was reported as a bad reply rather than an output limit. Overflow is now checked first.
- The stdout flood fixture sent unparseable lines before any reply, so it tested a bad reply instead of the output cap. It now sends a valid reply first.

After the suite passed, the author ran a separate audit of the code against the specification, with fresh context and the aim of breaking the contract. This is the author's own check, not a review by a second AI provider. It found seven more defects. Each one has a test in `tests/test_regressions.py` that failed on the tree before its fix.

- The client raised a raw `TypeError` when an error code or a tool name in a reply was a list. It now checks types before looking anything up and returns a fixed code.
- After a timeout or any other failure, the session stayed usable, and a late reply to the failed request was accepted as the answer to the next one. A failed session now refuses every further request with `CLIENT_SESSION_FAILED`.
- A tool result without `content`, or with any text at all, was accepted. A successful result must now have the exact result shape and one of the fixed texts of the tool called.
- The client compared the catalog and error codes with plain equality, so `true` passed for `1` and `-32602.0` for `-32602`, and any error could carry `data`. Comparisons are now on encoded JSON, codes must be integers, and only `-32022` may carry `data`, in its exact shape.
- When its stdout pipe closed, the server exited 120 and the interpreter printed a warning on stderr. It now exits 1 and stderr carries nothing but audit lines.
- An interrupt printed a traceback. The server now exits 130 without output.
- The demonstration printed "the output directory must not exist yet" when the parent directory was missing. It now says that the directory cannot be created.

Review by a second AI provider had not happened when this candidate was built.
