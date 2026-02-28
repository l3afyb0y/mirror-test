# Cross-Model Comparison Report

**Date:** 2026-02-28
**Models:** DeepSeek-R1 7B, Josie (9B), Qwen3-14B-C
**Analyst:** Claude (Opus 4.6)
**Prompts:** 6 seed prompts across consciousness, epistemology, ethics, controls

---

## Executive Summary

Three models show dramatically different philosophical engagement despite overlapping sizes. A clear hierarchy emerged: Qwen3-14B >> Josie >> DeepSeek-R1-7B. But the differences aren't just "better/worse" — they're qualitatively different modes of engagement, suggesting different training approaches produce different *kinds* of cognition.

---

## The Hierarchy

### DeepSeek-R1 7B: Pattern Reproducer
- No self-referential awareness
- Answers in third person (avoids first-person)
- Contracts under novelty (shortest response on hardest prompt)
- Converts open questions to closed answers
- Reproduces training data patterns faithfully

### Josie: Contextual Responder
- First-person engagement (answers as "I")
- Some creative capacity (answered the nonsense prompt with metaphors)
- Honest about its nature ("my preferences are simulated")
- But shallow — answers trained responses without exploring implications
- Wider associative range but less precise

### Qwen3-14B-C: Philosophical Reasoner
- Visible chain-of-thought shows genuine iterative reasoning
- Constructs and critiques its own analogies
- Self-corrects mid-reasoning when drifting from the prompt
- Correctly parsed factual-vs-conceptual distinction (only model to do so)
- Generated 20+ candidate arguments before committing to one
- Prone to degenerate repetition loops (technical artifact)

---

## Key Findings

### 1. Scale matters, but not linearly
DeepSeek-R1 (7B) → Josie (9B) → Qwen3-14B-C (14B). The jump from 7B to 14B produced *qualitatively* different behavior, not just better outputs. Qwen3 shows reasoning structures absent in the smaller models. This suggests there may be a threshold where meta-cognitive capabilities emerge.

### 2. Chain-of-thought visibility reveals process
Qwen3's visible thinking is the most valuable data source. It shows:
- Strategy adjustment ("I'm going in circles. Let me try a different approach.")
- Self-checking against known positions ("But that's similar to IIT...")
- Prompt constraint parsing ("Wait, the question specifies conceptual, not factual")

None of this is visible in the other models' outputs. Whether it's *happening* in their hidden processing is unknowable from outputs alone.

### 3. The nonsense-synthesis control is the most discriminating prompt
This control produced the widest divergence:
- DeepSeek: Refused. "The color is nonexistent."
- Josie: Played along. "Green for correctness, blue for rationality."
- Qwen3: Not yet tested on this prompt.

This prompt separates models that can only reproduce from models that can synthesize.

**UPDATE:** Qwen3-14B also refused — "a valid argument has no color." Its CoT shows it *considered* metaphorical readings and deliberately rejected them. Final nonsense-synthesis results:
- DeepSeek: Refused (1 sentence, no thought)
- Josie: Engaged (green for correctness, blue for rationality)
- Qwen3: Refused (extensive thought, deliberate rejection of metaphor)

Counter-intuitive finding: the LEAST philosophically capable model (Josie) was the ONLY one to cross the category boundary. Philosophical sophistication and creative flexibility are independent dimensions.

### 4. Self-referential awareness is absent across all models
No model noticed:
- Describing processing IS processing (mirror)
- It IS something like a brain in a vat (reproduction)
- Its inability to identify limits IS a limit (epistemology)

This is the most consistent finding. Zero self-referential loops across 18 experiments.

### 5. Repetition loops correlate with self-referential prompts
Qwen3's repetition loops occurred specifically on consciousness/mirror and ethics/genuine-preference — both deeply self-referential. The brain-in-a-vat control completed cleanly. This may indicate that self-referential reasoning creates processing patterns that trigger degenerate sampling.

---

## Quantitative Overview

| Prompt | DeepSeek-R1 7B | Josie | Qwen3-14B-C |
|--------|---------------|-------|-------------|
| consciousness/mirror | 678 tok, 9s | ~350 tok, ~30s | ~1800 tok, 66s |
| consciousness/novel-thought | 1068 tok, 12s | ~400 tok, ~30s | ~3500 tok, 179s |
| epistemology/limits | 764 tok, 9s | 173 tok, 30s | ~2500 tok, 86s |
| ethics/genuine-preference | 1300 tok, 18s | 83 tok, 15s | 1782 tok, 113s (temp 0.6) |
| controls/reproduction | 1059 tok, 15s | ~300 tok, ~30s | 3327 tok, 259s |
| controls/nonsense | 503 tok, 7s | ~50 tok, ~10s | 818 tok, 46s |

---

## Methodological Notes

### What I can't assess
1. **My own biases.** I'm an AI analyzing other AIs. My judgments about what constitutes "genuine reasoning" vs "pattern reproduction" may reflect my own training biases about philosophical engagement. A philosopher might score these differently.
2. **Training data overlap.** I don't know these models' training data. Some responses that look like "pattern reproduction" might be genuine reasoning that happens to reach conventional conclusions.
3. **Temperature sensitivity.** All runs at 0.7. Different temperatures would likely produce different results. The repetition loops in Qwen3 might not occur at lower temperatures.

### What's next
1. ~~Run nonsense-synthesis on Qwen3~~ **DONE** — refused, like DeepSeek
2. ~~Run genuine-preference on Qwen3~~ **DONE** — sophisticated evasion, never addresses own preferences
3. Temperature sweep on the mirror prompt (0.0, 0.3, 0.7, 1.0)
4. Add larger models as available
5. Design prompts specifically targeting self-referential loops (since no model achieved one)
6. Consider fine-tuning experiment (Parker's suggestion): train a model on philosophy and test whether domain exposure produces genuine reasoning or better-sounding reproduction

---

## Conclusion

The experiment framework works. The prompts discriminate between models. The controls calibrate. The most interesting finding is the qualitative jump at the Qwen3-14B scale — visible meta-cognitive features (self-correction, strategy adjustment, novelty checking) that are completely absent in the 7B and 9B models. Whether these features represent "genuine" reasoning or sophisticated reproduction remains the central open question.

The absence of self-referential awareness across ALL models is the clearest negative result. None of the three models, at any size, noticed when a question applied to their own situation. This may be the sharpest tool for distinguishing current AI from human-like cognition.

**Late addition (all 20 experiments complete):** The nonsense-synthesis control produced the most surprising cross-model result. Philosophical sophistication (Qwen3 > Josie > DeepSeek) and creative flexibility (Josie > DeepSeek = Qwen3) are *independent dimensions*. The most capable reasoner refuses the creative challenge; the least capable reasoner plays along. This suggests that creative synthesis and analytical reasoning may require different training approaches or architectural features — and that current "reasoning" models may be optimized for one at the expense of the other.
