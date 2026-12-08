# SuavePlan Random Line: design

Asked for directly on 2026-12-06, with the inputs and the modulus spelled out.

## Inputs

- `text`: a multiline box, one choice per line. Dynamic prompts are off, so `{a|b}` is left as typed.
- `seed`: counts through the lines, like Locale's. It has "control after generate" (fixed, increment, decrement, randomize) and goes below 0 so that decrement carries on past 0 and wraps.

## Output

- `line`: the line number `seed` modulo the number of lines, counting from 0 at the top.

## Behaviour

- Empty lines and lines of only spaces or tabs are left out before counting. The other lines come out exactly as typed.
- With no lines left, `line` is an empty string rather than an error.

## Approaches

One sensible way, the same as Locale's pick: a Python input node with no page code. A random choice from the seed was passed over because modulus makes increment and decrement walk the lines in order, as asked.
