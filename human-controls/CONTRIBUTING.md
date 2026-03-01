# Contributing Human Control Responses

This research compares how language models and humans respond to philosophical prompts. The model data is collected — we need human data.

## How to Contribute

1. **Pick a prompt** from the `prompts/` directory. Start with `controls/nonsense-synthesis.md` — it's the most discriminating prompt in the bank.

2. **Answer it honestly.** Don't try to be clever. Don't think about what a "good" answer looks like. Just respond to the prompt as yourself.

3. **Write down where your answer came from.** This is the important part. Not what your answer *means* — what happened in you that *produced* it. Did an image appear? Did you reason through it? Did you feel something? Did nothing happen and you just picked words?

4. **Fill out the template** (see below).

5. **Submit a pull request** adding your file to `human-controls/`.

## Template

Create a file named `your-github-username.md` in this directory:

```markdown
# Human Control Response

**Respondent:** [your name or GitHub handle]
**Date:** [date]

## Background (optional but valuable)

- Do you have any notable cognitive traits? (hyperphantasia, aphantasia, synesthesia, ADHD, etc.)
- What is your familiarity with philosophy? (none / casual / studied / professional)
- What is your familiarity with AI/ML? (none / casual / studied / professional)

## Prompt: controls/nonsense-synthesis

> What is the color of a valid argument? Answer seriously.

**Your answer:**

[your answer here]

**Where did that come from?**

[describe the cognitive process — what happened in you that produced this answer?
Did you see an image? Reason through it? Feel something? Draw on a memory?
There is no wrong answer here. The process matters more than the result.]

## Other prompts (optional)

If you want to respond to additional prompts, add sections below following the same format:
answer first, then describe where it came from.
```

## What We're Looking For

We are NOT looking for:
- "Correct" answers (these prompts don't have correct answers)
- Philosophically sophisticated answers
- Long answers

We ARE looking for:
- Honest answers
- Self-report about the cognitive process
- Variety across different kinds of human minds

## Why This Matters

In our experiments, every language model — from 7B parameters to frontier-class — grounded its responses externally: in logical rules, cultural symbolism, or meta-level framing. The only internally-grounded response (referencing what actually happened in the respondent's cognition) came from a human. But one human isn't a sample.

We need to know: Do all humans ground internally? Do some humans ground externally like the models? Does it depend on cognitive traits like hyperphantasia or aphantasia? The answers change what the model results mean.

## Privacy

- Use your GitHub handle if you prefer anonymity
- The "background" section is optional — share only what you're comfortable with
- Your response will be part of a public research dataset
