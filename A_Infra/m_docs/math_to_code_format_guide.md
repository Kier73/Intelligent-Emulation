# Math-to-Code Format Guide
> A format specification for translating mathematical notation into runnable code.
> This document is also a prompt — paste it directly to instruct an AI to produce output in this style.

---

## Purpose

This format bridges the gap between a math paper and working code.
The goal is not to explain mathematics — it is to make mathematical notation **immediately legible** to someone who can read code but not notation.

Every entry answers exactly one question:
**"I see this symbol or expression. What do I write?"**

---

## Document Structure

A Math-to-Code document has two parts:

1. **The Reference Table** — a quick-lookup mapping of notation to code.
2. **The Example Blocks** — extended worked implementations with context, analogy, and progressively cleaner versions.

Both parts use the same target language throughout (e.g. GLSL, Python, C, NumPy). State the target language once at the top.

---

## Part 1 — The Reference Table

### Column Definitions

| Column | Label | Content Rule |
|--------|-------|--------------|
| Left | **Meaning** | Plain-English category name. One to four words. Green text in rendered form. No jargon beyond what the reader would already know. |
| Middle | **Expression** | The mathematical notation exactly as it appears in papers. Use LaTeX. Do not simplify or paraphrase the notation. |
| Right | **Equivalent (LANG)** | Literal, copy-pasteable code. No ellipsis unless the pattern is genuinely too long to fit — and if so, expand it in an Example Block instead. |

### Table Rules

- **One row per distinct notation form.** If a symbol has two common forms, give two rows.
- **Grey footnote text** is allowed in the code column for a single-line caveat (e.g. `// column-major`, `// simulated`, `// tolerance check`). It is not a substitute for an Example Block.
- **No prose in the table.** If you need more than one sentence to explain the code, it belongs in an Example Block, not the table.
- **Group rows by concept family** with a blank row or italic label row: *Logic*, *Sets*, *Misc*, etc.
- **Math notation is never approximated in the Expression column.** If you cannot render it exactly in LaTeX, leave the cell blank and handle it in an Example Block.
- **Code in the Equivalent column must compile or run as written**, or be trivially embedded into a function body. No pseudocode.

### Table Template

```markdown
| Meaning | Expression | Equivalent (LANG) |
|:-------:|:----------:|:-----------------:|
| Category name | $notation$ | `code` |
```

---

## Part 2 — The Example Blocks

Example blocks are invoked when:

- The table entry required an ellipsis or loop skeleton.
- The concept needs an analogy to become intuitive.
- Multiple implementations exist with meaningfully different trade-offs.
- A concept builds on a previous one (derivation chain).

### Block Structure

Each block has this exact structure — no sections are optional except Analogy:

```
#### [Symbol or Name]
[One sentence: what this is used for in practice.]
[Optional: Analogy paragraph. Plain language, concrete. No metaphors about metaphors.]

$$
[LaTeX expression, exactly as in a paper]
$$

```lang
[Code implementation. Commented inline.]
```
```

### Block Rules

- **The opening sentence names a real use case**, not a definition.
  ✓ `Needed, for example, to find the gradient (direction of steepest ascent).`
  ✗ `The derivative is the rate of change of a function.`

- **Analogies are spatial or physical.** The reader can run them in their head.
  ✓ *"Extend your right foot (+ε) and your left foot (−ε). The height difference is the derivative."*
  ✗ *"Think of it like the slope of a graph."*

- **Inline comments in code are mandatory** for any variable whose name does not self-document.
  Comment once per variable on introduction. Do not re-comment.

- **Multiple implementations are shown as a progression**, not alternatives.
  Label them `// v1`, `// v2 (short)`, `// v3 (optimized)` etc.
  Each version must be shorter, faster, or clearer than the one before.
  Explain the transformation between versions in one sentence between the code blocks.

- **Derivation chains** link blocks explicitly.
  If Block B uses a result from Block A, reference it:
  `// Uses fact() from Factorial block above`

- **The LaTeX in the block must match the table entry exactly** if that entry exists.
  If the block introduces new notation not in the table, add it to the table first.

---

## Formatting Conventions

| Element | Rule |
|---------|------|
| Category labels | Green text (`#00b050`) in rendered Markdown; plain bold in plain text |
| Footnote/caveat text | Grey text (`#7f7f7f`) in rendered Markdown; italics or `//` comment in plain text |
| LaTeX | Always inline `$...$` for expressions, display `$$...$$` for standalone equations |
| Code blocks | Always fenced with language tag. Use the document's target language. |
| Hashtag anchors | Add `#concept-name` at the end of any table row that has a corresponding Example Block |

---

## What Belongs in This Document vs. Elsewhere

| Belongs here | Does not belong here |
|---|---|
| Symbol → code mapping | Proofs or derivations |
| Literal runnable code | Algorithm design rationale |
| Intuition analogies | Performance benchmarks |
| Equivalent built-in functions | Architecture decisions |
| Multiple implementations of the same expression | Anything requiring more than one input parameter of external context |

---

## Prompt Form

> When used as a prompt, prepend the following instruction block:

---

**Instruction:**
Produce a Math-to-Code reference document for `[TARGET LANGUAGE]` covering `[TOPIC OR PAPER]`.

Follow this format exactly:

1. Open with a Reference Table using three columns: Meaning | Expression | Equivalent (`[LANG]`).
2. Group rows by concept family. Use blank rows between groups.
3. For any notation requiring a loop, approximation, or multi-step translation, add a corresponding Example Block after the table.
4. Each Example Block must include: one practical use-case sentence, optional physical analogy, the LaTeX expression as it appears in the source, and commented runnable code.
5. If multiple implementations exist, show them as a numbered progression (v1 → v2), with one sentence explaining the transformation.
6. All code must be literal and runnable — no pseudocode, no ellipsis without expansion.
7. Math notation in the Expression column must be exact — do not paraphrase or simplify the source notation.

Target language: `[LANG]`
Source material: `[PASTE PAPER EXCERPT OR DESCRIBE TOPIC]`

---

## Minimal Worked Example

**Target language:** Python / NumPy

| Meaning | Expression | Equivalent (Python) |
|:---:|:---:|:---:|
| **Vector norm** | $\|\mathbf{v}\|$ | `np.linalg.norm(v)` |
| **Normalized vector** | $\hat{\mathbf{v}} = \frac{\mathbf{v}}{\|\mathbf{v}\|}$ | `v / np.linalg.norm(v)` |
| **Sum of elements** | $\sum_{i=0}^{n} x_i$ | `np.sum(x)` [Sigma ∑](#sigma) |
| **Dot product** | $\mathbf{a} \cdot \mathbf{b}$ | `np.dot(a, b)` |

---

#### Sigma ∑
Used whenever a paper accumulates a quantity over a dataset — loss functions, attention scores, normalizers.

$$
\sum_{i=0}^{n} x_i
$$

```python
# v1 — explicit loop (mirrors the notation directly)
total = 0.0
for i in range(n + 1):
    total += x[i]

# v2 — vectorized (idiomatic NumPy)
total = np.sum(x)
```

v1 makes the correspondence to the sigma symbol exact.
v2 is what you actually write; the loop is implicit inside the NumPy kernel.
