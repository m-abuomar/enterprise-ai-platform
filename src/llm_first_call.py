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

Temperature and non-determinism
--------------------------------
Unlike the scikit-learn models above, which give the same prediction every
time for the same input, LLM output varies run to run depending on the
`temperature` setting. Lower temperature (e.g. 0.0) makes the model pick
the most likely next token every time — closer to deterministic. Higher
temperature (e.g. 1.5) makes it sample more randomly among likely tokens,
producing more varied (and sometimes less coherent) output. This
non-determinism is exactly why evaluating RAG/LLM systems is harder than
evaluating a classifier: there's no single "correct" output to check
predictions against.
"""

import os

import ollama

OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
_client = ollama.Client(host=OLLAMA_HOST)


def get_completion(prompt: str, model: str = "llama3.1") -> str:
    """Send a prompt to a local Ollama model and return the completion text."""
    response = _client.chat(
        model=model,
        messages=[{"role": "user", "content": prompt}],
    )
    return response["message"]["content"]


def get_completion_with_temperature(
    prompt: str, temperature: float, model: str = "llama3.1"
) -> str:
    """Send a prompt at a specific temperature and return the completion text."""
    response = _client.chat(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        options={"temperature": temperature},
    )
    return response["message"]["content"]


def compare_temperatures(prompt: str, model: str = "llama3.1"):
    """Run the same prompt at several temperatures to observe output variation."""
    temperatures = [0.0, 0.7, 1.5]
    results = {}

    for temp in temperatures:
        output = get_completion_with_temperature(prompt, temperature=temp, model=model)
        results[temp] = output
        print(f"\n--- Temperature {temp} ---")
        print(output)

    return results


if __name__ == "__main__":
    prompt = "In one sentence, what is the difference between supervised and unsupervised learning?"
    result = get_completion(prompt)
    print(f"Prompt: {prompt}\n")
    print(f"Response: {result}")

    print("\n\n=== Temperature comparison ===")
    creative_prompt = "Write a one-sentence description of a sunset."
    compare_temperatures(creative_prompt)
