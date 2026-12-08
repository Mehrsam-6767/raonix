# Third-party notices

Raonix is an independent desktop client. It is **not** affiliated with,
endorsed by, or sponsored by KRAFTON, Inc.

## Raon-1 mini (model)

- Project: <https://huggingface.co/KRAFTON/Raon-1-mini-gguf>
- Author: KRAFTON AI
- Licence: Apache License 2.0
- The model weights are **not** part of this repository. `scripts/download-model.sh`
  downloads them from Hugging Face under KRAFTON's terms.

"Raon", "Raon-1", and "Raon-1 mini" are names/products of KRAFTON, Inc.
Raonix uses the model, but is not a KRAFTON product.

## llama.cpp (runtime)

- Project: <https://github.com/krafton-ai/llama.cpp> (branch `raon-1-mini`)
- Upstream: <https://github.com/ggml-org/llama.cpp>
- Licence: MIT
- `scripts/build-server.sh` clones and builds the KRAFTON fork locally. The
  compiled server and shared libraries are not committed to this repository.

## Python / Tkinter

Raonix uses only the Python standard library (Tkinter, urllib, json, threading).
Python is distributed under the Python Software Foundation License.

## Fonts and icons

The Raonix icon and wordmark in `assets/` are original artwork created for this
project. They are covered by the project's MIT licence. System fonts are not
redistributed.
