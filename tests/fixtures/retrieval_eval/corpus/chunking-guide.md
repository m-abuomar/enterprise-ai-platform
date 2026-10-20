# Chunking guide

Documents are split into chunks before they are embedded. Smaller chunks give more precise matches but lose surrounding context; larger chunks keep context but dilute the embedding with unrelated text.

Chunk overlap repeats the last part of one chunk at the start of the next. Overlap stops a sentence that straddles a boundary from being cut in half and lost to both chunks.

A recursive splitter tries paragraph breaks first, then line breaks, then spaces, so chunks tend to end at natural boundaries.
