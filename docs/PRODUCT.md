# Product

## The problem

A model writes COBOL that looks right. Whether it compiles, prints the right
cents, or means what the comment says is a guess unless something runs it.
COBOL compilers and tools exist, but a model's client has no way to them, and
their output is made for people at terminals.

## What it is for

Letting a model check instead of guess. In order of importance:

1. **Answers are facts.** Everything comes from a compiler, a run or a parse.
   When a tool couldn't look, the answer says so.
2. **Answers are short and exact.** Line numbers, the source line, the first
   difference. Not a log to read.
3. **It is safe to leave on.** Your files are never changed, and nothing it
   starts outlives the call.

## Who uses it

- People working on COBOL with Claude Code, Claude Desktop or another client.
- Compiler authors, who compare compilers and reduce what they find.

## Out of scope

Editing files: the client does that. A build system or package manager: that
is corn and cobpkg. IBM and Micro Focus compilers. Being a sandbox.
