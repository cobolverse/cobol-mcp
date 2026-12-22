---
id: NAME              # folder name, lowercase-with-dashes
title: One line, what it does
status: proposed      # proposed -> approved -> implemented
owner: "@handle"      # who answers questions about it
approved_by: ""       # the human who approved it (required to implement)
interfaces: []        # project.yaml interfaces this adds or changes
---

# Title

## Problem

Who needs this and why. One paragraph.

## Behaviour

What it does, precisely enough that two people would build the same thing.
Inputs, outputs, every error and what the caller sees for it.

## Compatibility

Which existing behaviour changes. A change to a `stable` interface in
`project.yaml` is breaking: say so, and why it's worth it.

## Non-goals

What this deliberately doesn't do.
