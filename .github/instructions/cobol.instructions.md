---
applyTo: "examples/**"
---

# COBOL examples

- Fixed format: indicator in column 7, code in columns 8-72, nothing past 72.
  UPPERCASE COBOL words; lowercase only inside literals and comments.
- Start each program with a comment that says what it does.
- The end-to-end tests and the website use exact line numbers and output from
  these programs. Run `make e2e` after any change.
