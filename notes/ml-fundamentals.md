# ML Fundamentals — Consolidated Notes

## Supervised vs. Unsupervised Learning

**Supervised learning** trains on labeled data — the model sees both
inputs and correct answers, and adjusts itself to minimize the gap
between its predictions and those known answers. Example: training a
`DecisionTreeClassifier` on the Iris dataset, where each flower's
measurements come with a known species label. Success is measurable —
accuracy, confusion matrix — because there's ground truth to check
against.

**Unsupervised learning** gets no labels at all — it only sees the raw
data and has to find structure on its own, typically by grouping similar
points together. Example: `KMeans` clustering on the same Iris data,
which found the setosa species perfectly on its own, but blurred
versicolor and virginica together somewhat, since those two genuinely
overlap in feature space. There's no "correct answer" to grade
against during training — success (if you even have labels to check
afterward) means the discovered groups line up with something
meaningful.

**Where this connects to LLMs:** the underlying training of a large
language model is closer to unsupervised/self-supervised learning at
massive scale — it learns patterns in text without explicit human-
labeled "correct" answers for most of its training, then gets refined
further with more targeted supervised/human-feedback steps. But by the
time we use a model like llama3.1, none of that training is something
we do ourselves — see the inference section below.

## What a Transformer Roughly Does

A transformer processes a sequence of tokens (words/sub-words) and, for
each position, decides how much "attention" to pay to every other token
in the sequence when building its understanding of that position. This
self-attention mechanism lets the model weigh relevant context regardless
of how far apart words are in the sentence — unlike older architectures
that processed text strictly left-to-right and struggled with long-range
relationships.

Stacked across many layers, this lets the model build up increasingly
rich representations of meaning, and ultimately predict the most likely
next token given everything that came before. That next-token prediction,
repeated over and over, is what generates an LLM's output one piece at a
time.

## How Local LLM Inference Differs from Classical ML

With the scikit-learn models in this repo, **we did the training
ourselves** — a fast, cheap process on a small dataset, producing a model
that only became useful after that training step completed.

With `llama3.1` running locally via Ollama, **we never train anything at
all** — the model's parameters were already fixed by Meta during a
training process at a scale we couldn't reproduce. All we do is
**inference**: send a prompt, and the model predicts likely next tokens
based on patterns already baked in. No dataset, no fitting step, no
gradient updates on our end.

This distinction has two big practical consequences:

1. **Non-determinism.** Classical models like our Decision Tree give the
   same prediction every time for the same input. LLM output varies
   depending on `temperature` — low temperature is close to
   deterministic, high temperature introduces real randomness. There's
   no single "correct" output to check predictions against the way there
   is with a labeled classifier.

2. **RAG exists because we can't retrain.** Since we can't practically
   retrain an LLM to know our own documents, Retrieval-Augmented
   Generation instead retrieves relevant text at request time and stuffs
   it into the prompt as context — letting the already-trained model
   reason over content it never saw during training. This is why RAG
   evaluation is also harder than classical ML evaluation: instead of a
   single accuracy number, you're often checking whether the right
   information was retrieved and used, not just whether an exact answer
   matches.

## Summary Table

| | Classical ML (scikit-learn) | Local LLM (Ollama) |
|---|---|---|
| Training | We do it ourselves, cheap/fast | Already done, at massive scale, by someone else |
| Our role | Train + evaluate | Inference only |
| Determinism | Same input → same output | Varies with temperature |
| Evaluation | Accuracy, confusion matrix | Harder — no single "correct" output |
| Adapting to new data | Retrain the model | RAG — retrieve context at request time |