# Glossary

**88-level.** A named condition on a field: `88 PAID VALUE "Y"` allows `IF PAID`.

**CARS.** The cobolverse AI Repository Standard (`STANDARD.md`).

**cobc.** The GnuCOBOL compiler. It translates COBOL to C and calls a C compiler.

**COMP-3.** Packed decimal: two digits a byte, the sign in the last half byte.

**Copybook.** A file of COBOL source pulled in with `COPY NAME.`

**corn.** The cobolverse command line; its `corn.py` fetches the tools here too.

**Diagnostic.** One error, warning or note from a compiler, with its line.

**Era.** Which style of MCP a request uses: with a handshake (before
2026-07-28) or without one.

**Fall through.** Control running from the end of one paragraph into the next,
because nothing performed the first and it doesn't stop.

**Fixed format.** Code in columns 8 to 72, as on a punched card.

**MCP.** The Model Context Protocol: how a model's client calls tools.

**Reduce.** Remove parts of a program for as long as it still shows a problem.

**REDEFINES.** Two descriptions of the same bytes.

**Root.** A directory whose files the tools may read by `path`.

**Spec / test case ID.** A spec lists cases like `TC-MCP-007`; the test that
proves one names it.

**Suite.** A `.cut` file: unit tests that cutlass merges into a program.
