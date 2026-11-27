# Research Scout

In the MCP 2025\-06\-18 specification, is outputSchema mandatory for tools, what must clients and servers do with structured tool output when a schema is supplied, and how should a tool signal an execution error? Distinguish protocol errors and check exceptions\.

Run: 2026-11-27T19:02:43.203148+00:00 · complete · v0.2.0

## Supported by retrieved evidence

Each claim passed a separate model review and exact-quote checks. This is not independent proof of the underlying facts.

- In MCP 2025\-06\-18, \`outputSchema\` is optional in a tool definition\. [S1]
  - Verification: The 2025\-06\-18 tool definition explicitly marks \`outputSchema\` as optional\.
- When a tool provides an \`outputSchema\`, the server MUST provide a conforming JSON object in the result’s \`structuredContent\` field, and the client SHOULD validate it against that schema\. [S1]
  - Verification: The specification places structured results in \`structuredContent\` as JSON objects and requires server conformance when a schema is supplied\. Client validation is a SHOULD\.
- For backwards compatibility, a tool that returns structured content SHOULD also return the serialized JSON in a \`TextContent\` block\. [S1]
  - Verification: The specification explicitly gives this SHOULD recommendation for backwards compatibility\.
- The 2025\-06\-18 tools section lists unknown tools, invalid arguments, and server errors as standard JSON\-RPC protocol errors\. The schema commentary also identifies failure to find a tool and lack of server support for tool calls as exceptions to the tool\-result guidance\. [S1, S2]
  - Verification: The versioned tools section lists all three protocol\-error examples\. The schema commentary expressly singles out tool lookup failures and servers that lack tool\-call support as exceptions\.
- The TypeScript SDK v2 documents an exemption from \`outputSchema\` validation for tool results with \`isError\` set to \`true\`\. [S6]
  - Verification: The TypeScript SDK v2 server API defines \`ToolErrorResult\` with \`isError: true\` and explicitly exempts it from \`outputSchema\` validation\.

## Claims not accepted

- **insufficient**: Errors originating from the tool SHOULD be reported inside the tool result with \`isError\` set to \`true\`\. Examples include API failures, invalid input data, and business logic errors\. An omitted \`isError\` is treated as \`false\`\.
  - Evidence validation failed: the verifier&\#x27;s quote or passage reference did not match the fetched source\.

## Sources

### S1: modelcontextprotocol/docs/specification/2025\-06\-18/server/tools\.mdx at main · modelcontextprotocol/modelcontextprotocol · GitHub

[Original source](<https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2025-06-18/server/tools.mdx>) · publication date unknown

Date evidence: publication date unavailable. Retrieved: 2026-11-27T19:02:43.203148+00:00.

> \`outputSchema\`: Optional JSON Schema defining expected output structure

### S2: modelcontextprotocol/schema/2025\-06\-18/schema\.ts at main · modelcontextprotocol/modelcontextprotocol · GitHub

[Original source](<https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/schema/2025-06-18/schema.ts>) · publication date unknown

Date evidence: publication date unavailable. Retrieved: 2026-11-27T19:02:43.203148+00:00.

> However, any errors in \_finding\_ the tool, an error indicating that the \* server does not support tool calls

### S3: SEP\-1303: Input Validation Errors as Tool Execution Errors · Issue \#1303 · modelcontextprotocol/modelcontextprotocol · GitHub

[Original source](<https://github.com/modelcontextprotocol/modelcontextprotocol/issues/1303>) · 2025-08-05

Date evidence: JSON\-LD datePublished. Retrieved: 2026-11-27T19:02:43.203148+00:00.

### S4: modelcontextprotocol/docs/specification/2025\-06\-18/schema\.mdx at main · modelcontextprotocol/modelcontextprotocol · GitHub

[Original source](<https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2025-06-18/schema.mdx>) · publication date unknown

Date evidence: publication date unavailable. Retrieved: 2026-11-27T19:02:43.203148+00:00.

### S5: Missing or wrong structuredContent blocks tools from reporting error · Issue \#654 · modelcontextprotocol/typescript\-sdk · GitHub

[Original source](<https://github.com/modelcontextprotocol/typescript-sdk/issues/654>) · 2025-06-18

Date evidence: JSON\-LD datePublished. Retrieved: 2026-11-27T19:02:43.203148+00:00.

### S6: server/mcp \| MCP TypeScript SDK

[Original source](<https://ts.sdk.modelcontextprotocol.io/v2/api/%40modelcontextprotocol/server/server/mcp.html>) · publication date unknown

Date evidence: publication date unavailable. Retrieved: 2026-11-27T19:02:43.203148+00:00.

> A tool error result\. Exempt from outputSchema validation, so structuredContent is unconstrained\. Type Declaration ​isError ​ isError: true

### S7: SEP\-2140: Standardize \`tools/call\` Failure Reporting \(Tool Resolution \+ Output Validation\) · Issue \#2140 · modelcontextprotocol/modelcontextprotocol · GitHub

[Original source](<https://github.com/modelcontextprotocol/modelcontextprotocol/issues/2140>) · 2026-01-23

Date evidence: JSON\-LD datePublished. Retrieved: 2026-11-27T19:02:43.203148+00:00.

## Follow-up research

- Round 1: site:modelcontextprotocol\.io/specification/2025\-06\-18/server/tools outputSchema structuredContent MUST SHOULD backwards compatibility
- Round 1: site:modelcontextprotocol\.io/specification/2025\-06\-18/server/tools isError tool execution error protocol error exceptions
- Round 2: MCP 2025\-06\-18 schema\.ts CallToolResult &quot;or any other&quot; &quot;support tool calls&quot; invalid arguments invalid input data
- Round 2: MCP 2025\-06\-18 CallToolResult isError true outputSchema structuredContent omitted error result schema validation specification clarification

## Not verified

- The supplied 2025\-06\-18 specification excerpts do not explicitly say whether \`isError: true\` exempts a result from \`outputSchema\` validation\.
- The excerpts do not fully define the boundary between protocol\-level invalid arguments and tool\-level invalid input data, or specify how to classify a disabled tool or missing or nonconforming \`structuredContent\`\.
- Supported means a separate model judged the claim entailed by retrieved passages and its evidence quotes matched\. It is not independent real\-world proof\.
- Search coverage is bounded\. Sources can be wrong or stale, and the verifier can make mistakes\.
- Publication dates come from source metadata; an unknown date stays unknown\. No date is inferred from a URL\.

Stopped: round budget reached. Model calls: 10. Source read attempts: 7.
