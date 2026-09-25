"""Local CPU-based face recognition system.

This package implements an embedding-based (not classifier-based) face
recognition pipeline:

    Image -> Face Detection (SCRFD) -> Alignment -> ArcFace -> Embedding
          -> Similarity Search (cosine) -> Identity

See README.md for setup and usage instructions.
"""

__version__ = "0.1.0"
