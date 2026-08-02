"""First programmatic LLM call using a local Ollama model.

Inference-only vs. training from scratch
-----------------------------------------
The scikit-learn pipeline (src/ml_pipeline.py) trains a model from raw
data: it sees labeled examples, adjusts internal parameters (the decision
tree's splits) to fit that data, and only becomes useful *after* training
completes. Training is fast and cheap there because the dataset and model
are tiny.

Here, llama3.1 is already fully trained — its billions of parameters were
fixed during a training process we have no part in and could not
realistically reproduce ourselves. We're doing inference only: sending a
prompt and reading its next-token predictions based on knowledge already
baked into the model. No gradient updates, no dataset, no "fitting" step
on our end at all.

This distinction matters directly for RAG: since we can't retrain the
model to know our own documents, RAG instead retrieves relevant text at
request time and stuffs it into the prompt as context, letting the
already-trained model reason over content it never saw during training.
"""

import ollama


def get_completion(prompt: str, model: str = "llama3.1") -> str:
    """Send a prompt to a local Ollama model and return the completion text."""
    response = ollama.chat(
        model=model,
        messages=[{"role": "user", "content": prompt}],
    )
    return response["message"]["content"]


if __name__ == "__main__":
    prompt = "In one sentence, what is the difference between supervised and unsupervised learning?"
    result = get_completion(prompt)
    print(f"Prompt: {prompt}\n")
    print(f"Response: {result}")
