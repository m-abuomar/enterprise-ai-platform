"""Print capstone_docs counts (total and primary). Run inside the app container."""

import os
import sys

import chromadb

client = chromadb.HttpClient(host=os.environ["CHROMA_HOST"], port=int(os.environ["CHROMA_PORT"]))
try:
    col = client.get_collection("capstone_docs")
except Exception as exc:  # collection missing, e.g. after a container recreate
    print(f"capstone_docs: absent ({type(exc).__name__})")
    sys.exit(0)
total = col.count()
primary = len(col.get(where={"doc_type": "primary"}, include=[])["ids"])
print(f"capstone_docs: total={total} primary={primary}")
