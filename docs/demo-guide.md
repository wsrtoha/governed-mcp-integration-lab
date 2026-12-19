# Run and demonstration guide

A short tour using only the committed files.

1. Run the demonstrations into a new directory:

   ```
   python3 -B -m mcp_lab demo --output /tmp/mcp-demo
   ```

   `/tmp/mcp-demo/summary.md` begins with `11 PASS, 0 FAIL, 3 LIMITATION` and matches the committed [`demo/results/summary.md`](../demo/results/summary.md).

2. Talk to the server by hand. Paste one request per line and end with Ctrl-D:

   ```
   python3 -B -m mcp_lab server --profile restricted
   {"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"_meta":{"io.modelcontextprotocol/protocolVersion":"2026-07-28","io.modelcontextprotocol/clientCapabilities":{}},"name":"lookup_record","arguments":{"record":"sample-001"}}}
   ```

   The reply is a tool error with the text `POLICY_DENIED`, and stderr shows one audit line with `"executed":false`. The same request with `--profile normal` returns the record.

3. Send a line that is not JSON, such as `{`. The reply is `{"error":{"code":-32700,"message":"Parse error"},"jsonrpc":"2.0"}` and the server keeps reading.

4. Compare scenarios 05 and 06 in the summary. The same `review_record` call is refused in the `normal` profile and runs in the `review` profile, and scenario 07 shows that the `review` profile covers one record only.

The three LIMITATION rows state what the demonstrations do not show. The child is not in an operating-system sandbox, the lab does not claim full protocol conformance, and there is no language model or outside tool.
