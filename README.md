<p align="center">
  <img src="assets/wordmark.png" alt="Raonix" width="420">
</p>

<p align="center">
  <strong>A private, local AI workspace for your desktop.</strong><br>
  Chat and Work modes. Shared memory. Six reasoning levels. No cloud, no account, no data leaving your machine.
</p>

<p align="center">
  <img src="assets/screenshot.png" alt="Raonix screenshot" width="900">
</p>

Raonix is a friendly Python/Tkinter client for **Raon-1 mini**, KRAFTON AI's
open-weight model. It runs the model locally through a `llama-server` built from
KRAFTON's llama.cpp fork, then talks to it over the OpenAI-compatible API.

- **Two modes, one memory** — *Chat* for conversation and everyday questions,
  *Work* for code, analysis, writing and planning. Both share the same persistent
  memory, so Raonix remembers your name, preferences and projects after you close it.
- **Reasoning you can dial** — `None`, `Low`, `Medium`, `High`, `XHigh` or `Max`,
  applied per message using Raon's reasoning-effort steering.
- **Zero setup in the UI** — sampling values from the model card are applied
  automatically. You pick a mode; Raonix handles temperature, top-p, top-k and
  presence penalty.
- **Local and private** — conversations, settings and memory stay on your computer.
- **Persian and Arabic, done right** — chat and input text is shaped and
  reordered for correct RTL display, while the model still receives logical
  Unicode. Mixed English/Persian messages work too.
- **No pip dependencies** — Python standard library plus Tkinter only.

---

## Quick start

### Requirements

- Linux desktop with Python **3.10+** and **Tkinter**
- `git`, `cmake` and a C++ compiler (for the one-time server build)
- ~17 GB free disk for the default model
- 16 GB RAM or more recommended (the IQ4_XS model is 16.2 GB; CPU works, but is slow)

On Debian/Ubuntu:

```bash
sudo apt install python3 python3-tk git cmake build-essential curl
```

### Install

```bash
git clone https://github.com/Mehrsam-6767/raonix.git
cd raonix
./scripts/setup.sh --desktop
```

`setup.sh` checks Python/Tkinter, downloads the IQ4_XS GGUF into `models/`, builds
`llama-server` from the KRAFTON fork into `runtime/llama.cpp/`, and optionally
installs desktop shortcuts.

If the model download needs a Hugging Face token:

```bash
HF_TOKEN=... ./scripts/setup.sh --desktop
```

### Launch

Click **Raonix** on your desktop / applications menu, or run:

```bash
./raonix.sh
```

The first start loads a 16 GB model, so give it time. The status dot turns green
when the server is ready.

---

## Modes

| Mode | Best for | Presence penalty |
| --- | --- | --- |
| **Chat** | Conversation, ideas, explanations, everyday questions | `1.5` |
| **Work** | Code, math, analysis, writing, planning | `0` |

Mode is saved and applies immediately. Conversations are kept per mode for the
session; **New chat** clears the visible conversation in the current mode but
keeps shared memory.

## Shared memory

Raonix stores durable facts locally in `~/.config/raonix/memory.json` and injects
them into every request, in both modes and across sessions.

- Mention something naturally: *"I'm a Python developer in Tehran and I prefer concise answers."*
- Or right-click any message and choose **Remember selection**.
- Open **Memory** to review, add or forget entries, or turn automatic learning off.

Memory never leaves the machine. Clearing it removes the facts from future
conversations; exported chats are plain files you control.

## Reasoning effort

Pick a level before sending:

| Level | Meaning |
| --- | --- |
| `None` | Thinking disabled, fastest |
| `Low` | Short reasoning |
| `Medium` | Balanced |
| `High` | Model default |
| `XHigh` | More thinking |
| `Max` | Longest reasoning |

Raon-1 mini implements this with activation steering at specific layers, not just
a prompt hint. Changing the level clears the server's prompt cache for that slot.
Thinking streams into the grey block; toggle **Show thinking** to hide it.

## Configuration

Settings are stored in `~/.config/raonix/config.json`.

Useful defaults:

| Setting | Default |
| --- | --- |
| Context window | `24000` tokens |
| Max answer tokens | `4096` (includes thinking) |
| Threads | `8` |
| GPU layers | `0` |
| Host / port | `127.0.0.1:8099` |
| Sampling | temperature `1.0`, top-p `0.95`, top-k `20` (automatic) |

Server-related changes (model, host, port, context, threads, GPU layers, extra
args) offer to restart the server.

## Project layout

```
raonix/
├── raonix.py                 # the app (stdlib + Tkinter)
├── raonix_rtl.py             # Arabic/Persian shaping + bidi helpers
├── raonix.sh                 # launcher
├── raonix.desktop            # shortcut template
├── assets/                   # icon, mark, wordmark, screenshot
├── models/                   # GGUF weights (ignored by git)
├── runtime/                  # llama.cpp checkout / build (ignored by git)
├── scripts/
│   ├── setup.sh              # one-time setup
│   ├── download-model.sh     # resumable, checksum-verified download
│   ├── build-server.sh       # build KRAFTON llama.cpp fork
│   └── install-desktop.sh    # desktop shortcut installer
├── LICENSE
└── THIRD_PARTY_NOTICES.md
```

## Why a custom server?

Raon-1 mini uses KRAFTON's custom `raon1` architecture (hybrid RDA + gated MLA,
Raon-mHC residual streams, sparse 128-expert MoE). Upstream llama.cpp, Ollama and
LM Studio cannot load it. Raonix builds and runs `llama-server` from the
[KRAFTON fork](https://github.com/krafton-ai/llama.cpp/tree/raon-1-mini), which
implements the model and its reasoning-effort steering.

Manual build:

```bash
git clone --branch raon-1-mini --depth 1 https://github.com/krafton-ai/llama.cpp
cd llama.cpp
cmake -B build -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF
cmake --build build -j --target llama-server
```

Then run Raonix: it discovers `runtime/llama.cpp/build/bin/llama-server`, or you
can choose the binary in **Settings**.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `unknown model architecture: raon1` | You are using upstream llama.cpp. Run `./scripts/build-server.sh`. |
| Server never turns green | Check **Server log**. Loading a 16 GB file from disk is slow. |
| `failed to allocate` / out of memory | Lower context size in Settings and restart. |
| Empty answer / `finish_reason: length` | Raise **Max answer tokens**; thinking counts toward it. |
| Very slow replies | Close apps, lower context, or use a smaller quant. |
| Port already in use | Raonix automatically picks a nearby free port. |
| Desktop icon does nothing | Run `./scripts/install-desktop.sh`, or right-click it and choose **Allow Launching**. |
| Model download is slow | Re-run the download script; it resumes. |

## Hardware notes

The default IQ4_XS model is 16.2 GB. On machines with less RAM, llama.cpp
memory-maps it and reads missing pages from disk: it works, but generation is
slow. A Q2/IQ2 quant (~11 GB) fits in RAM and is faster. There is no GPU
requirement; GPU offload is available through **Settings → GPU layers** when the
server is built with CUDA/Vulkan support.

## Privacy

- No telemetry, no analytics, no accounts.
- Prompts, responses and memory stay on your computer.
- The only network access is the one-time model download and the optional
  `git clone` during setup.
- Exported chats are written wherever you choose.

## License and disclaimer

Copyright (c) 2026 **Mehrsam Jafarian** (GitHub: [Mehrsam-6767](https://github.com/Mehrsam-6767)).

Raonix is released under the [MIT License](LICENSE).

Raonix is an **independent, unofficial client**. It is **not affiliated with,
endorsed by, or sponsored by KRAFTON, Inc.** "Raon", "Raon-1" and "Raon-1 mini"
are products of KRAFTON AI. Raon-1 mini is used under the Apache License 2.0.
See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Links

- Model: <https://huggingface.co/KRAFTON/Raon-1-mini-gguf>
- KRAFTON llama.cpp fork: <https://github.com/krafton-ai/llama.cpp/tree/raon-1-mini>
- Reasoning docs: <https://raon.krafton.ai/en/docs/reasoning>
