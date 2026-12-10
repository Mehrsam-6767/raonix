# Model files

The GGUF weights are **not stored in Git**. The recommended file is 16.2 GB,
which is above GitHub's 100 MB per-file limit and its 2 GB release-asset limit.

Raonix can fetch the model for you:

- Open the app and click **Download model** on the first launch, or
- run `../scripts/download-model.sh` from a terminal, or
- download the nine split parts from the latest release and run
  `../scripts/join-model.sh <folder-with-parts>`.

Recommended file:

```text
raon-1-mini-IQ4_XS.gguf
SHA-256 15d2fca1851f66296d29f2d0db39d9a09762c78a76209cd28c4f4e9ce29e38ff
```

Source: <https://huggingface.co/KRAFTON/Raon-1-mini-gguf>

Any Raon-1 mini GGUF works. Put it here and pick it in **Settings**.
