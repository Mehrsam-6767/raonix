<p align="center">
  <img src="assets/wordmark.png" alt="Raonix" width="420">
</p>

<p align="center">
  <a href="https://github.com/Mehrsam-6767/raonix/actions/workflows/ci.yml"><img src="https://github.com/Mehrsam-6767/raonix/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/Mehrsam-6767/raonix/releases/latest"><img src="https://img.shields.io/github/v/release/Mehrsam-6767/raonix?color=0f766e" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0f766e.svg" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-0f766e" alt="Platforms">
</p>

<p align="center">
  <strong>A private, local AI workspace for your desktop.</strong><br>
  Version 2 brings a polished, familiar chat UI — Chat and Work modes, shared memory, six reasoning levels. No cloud, no account, no data leaving your machine.
</p>

<p align="center">
  <a href="https://github.com/Mehrsam-6767/raonix/releases/latest"><strong>Download the latest release</strong></a>
  ·
  <a href="#quick-start">Build from source</a>
  ·
  <a href="#modes">Modes</a>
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
- **Agent mode that asks first** — in Work mode, Raonix can inspect files, write and
  edit, create folders, search, and run commands inside a workspace you choose.
  It is off by default, and it asks for your OK before every file change,
  deletion, or command. Every tool call is shown with a ✓ or ✗ result,
  destructive commands are blocked, and paths are locked inside the workspace.
- **Saved conversations with AI names** — every chat is stored automatically in
  the sidebar. The local model gives each session a short title after the first
  reply. Search, rename and delete are built in.
- **Rendered answers** — headings, bold/italic, lists, quotes, links, fenced code
  with a language label, inline code, and pipe tables are formatted automatically.
  Bare code is detected and fenced even when the model forgets.
- **First-run tour** — a short guided walkthrough explains the app on first
  launch (model setup, Chat vs Work, everyday tips). It appears once and can be
  reopened anytime from Help → Guided tour.
- **Reasoning you can dial** — `None`, `Low`, `Medium`, `High`, `XHigh` or `Max`,
  applied per message using Raon's reasoning-effort steering.
- **Zero setup in the UI** — sampling values from the model card are applied
  automatically. You pick a mode; Raonix handles temperature, top-p, top-k and
  presence penalty.
- **Local and private** — conversations, settings and memory stay on your computer.
  They are stored as plain files (unencrypted), so on a shared computer anyone
  signed in to the same account could read them. Raonix asks before
  remembering personal details, and shows an Undo button when it saves one.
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

For GPU offload on integrated Intel/AMD graphics, also install OpenCL:

```bash
sudo apt install ocl-icd-libopencl1-dev pocl-opencl-icd
```

### Install

Prebuilt desktop installers are attached to the
[latest release](https://github.com/Mehrsam-6767/raonix/releases/latest):

| Platform | File | Install |
| --- | --- | --- |
| **Linux** (Debian/Ubuntu) | `Raonix-<version>-amd64.deb` | `sudo apt install ./Raonix-<version>-amd64.deb` |
| **macOS** (Apple silicon) | `Raonix-<version>.dmg` | Open the DMG, drag **Raonix** to Applications |
| **Windows** (64-bit) | `Raonix-<version>-Setup.exe` | Run the installer |

Each installer bundles a `llama-server` built natively for that platform. On macOS
the app is currently ad-hoc signed, so the first launch may need right-click →
**Open** (Gatekeeper shows this for any unnotarised app — a release build should
be Developer-ID signed and notarised with `xcrun notarytool`; until then, verify
the download against the `SHA256SUMS` on the release page). On Windows, an
unsigned installer may trigger SmartScreen ("Unknown publisher") for the same
reason; release builds should be signed with `signtool` and a code-signing
certificate. The 16 GB GGUF is not inside the installer; Raonix downloads it on
first launch from the setup bar below the message box (with a progress bar,
cancel, a free-space check, and resume), or you can place it in `models/`
yourself (see [The model](#the-model)).

## The model

The IQ4_XS weights are 16.2 GB, which is far above GitHub's 100 MB file limit and
its 2 GB release-asset limit. The repository therefore does not store the GGUF
directly. There are two supported paths:

1. **Let Raonix fetch it.** On first launch, click **Download model**. The download
   resumes if interrupted and is verified against the SHA-256 below.
2. **Use the release parts.** The latest release includes the GGUF split into
   nine `< 2 GB` assets plus `SHA256SUMS` and `MODEL.sha256`. Download them into
   one folder, then run:

   ```bash
   ./scripts/join-model.sh ~/Downloads/model-parts
   ```

   The script checks every part and the final file before moving it into `models/`.
3. **Place it yourself.** Download `raon-1-mini-IQ4_XS.gguf` from the official
   Hugging Face repository, put it in `models/`, and choose it in **Settings**.

The weights come from
[KRAFTON/Raon-1-mini-gguf](https://huggingface.co/KRAFTON/Raon-1-mini-gguf). The
release stores them as parts because GitHub limits a single asset to 2 GB.
`./scripts/split-model.sh` recreates the parts for an offline mirror.

```text
raon-1-mini-IQ4_XS.gguf
SHA-256 15d2fca1851f66296d29f2d0db39d9a09762c78a76209cd28c4f4e9ce29e38ff
```

You can also mirror the file yourself: put any Raon-1 mini GGUF in `models/` and
choose it in **Settings**.

## Build from source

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
| **Work** | Code, math, analysis, writing, planning, agent tasks | `0` |

Mode is saved and applies immediately. You can switch Chat ↔ Work at any time;
if the conversation already has messages, Raonix asks whether to continue it in
the new mode or start a fresh chat there.

### Agent mode (Work)

Agent mode is **off by default**. Turning it on (checkbox above the composer)
lets Raonix act inside a workspace folder you choose with the **Workspace**
link, and it asks for your OK before every change. Ask for an outcome:

> *"Create a small Flask app in `app.py`, add a requirements file, and run it once to check it starts."*

Raonix will list and read files, write or append, create folders, move and delete,
search with globs or regex, and run shell commands — pausing for your approval
(with a preview of the file, deletion, or exact command) before anything
mutating or executable runs. Each step is shown in the chat. Safety rails:

- All paths are relative to the workspace and cannot escape it.
- Dangerous commands (`sudo`, `mkfs`, `dd if=`, `rm -rf .`, piping the internet into
  a shell, `git reset --hard`, and similar) are blocked.
- Command output and file reads are capped before they go back to the model.
- Agent mode can be turned off with the checkbox above the composer, and shell
  commands can be disabled entirely in Settings → Advanced.

## Sessions

Every conversation is saved under `~/.config/raonix/sessions/`. The sidebar lists
recent chats grouped by date (Today / Yesterday / Earlier). Click a row to
reopen it, type in the search box to search titles and message text, and use
the **⋯** menu on a row (or right-click) for **Rename** or **Delete**. A chat
only appears in the list once it has its first message. After the first reply
the local model suggests a short title; the fallback is derived from your
first message, so you never see an untitled chat.

## Rendered replies

Assistant messages are rendered as Markdown: headings, emphasis, lists, quotes,
links (clickable, they open in your browser), fenced code blocks with a language
label and a **Copy code** action, inline code, and pipe tables. Tables wrap
long cell text instead of cutting it off. If a reply is entirely code but the
model forgot the fence, Raonix detects it and formats it as code. Each reply
also has Copy and Retry actions underneath it, so answers read like a modern
chat app rather than a terminal dump.

## Shared memory

Raonix stores durable facts locally in `~/.config/raonix/memory.json` and injects
them into every request, in both modes and across sessions.

- Mention something naturally: *"I'm a Python developer in Tehran and I prefer concise answers."*
  The first time, Raonix shows you exactly what it would save and asks first;
  after that, a notice with an **Undo** button appears when it saves a detail.
- Or right-click any message and choose **Remember selection**.
- Open **Memory** to review, add or forget entries, or turn automatic learning off.

Memory never leaves the machine. It is stored unencrypted, so anyone signed in
to the same computer account could read it. Clearing it removes the facts from
future conversations; exported chats are plain files you control, and the
export asks before including thinking text (answers-only by default).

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
| Context window | `64000` tokens |
| Max answer tokens | `4000` (Chat) / `64000` (Work) |
| Threads | `8` |
| GPU layers | `999` (offload everything to GPU) |
| Host / port | `127.0.0.1:8099` |
| Sampling | temperature `1.0`, top-p `0.95`, top-k `20` (automatic) |

Server-related changes (model, host, port, context, threads, GPU layers, extra
args) offer to restart the server.

## Project layout

```
raonix/
├── raonix.py                 # the app (stdlib + Tkinter)
├── raonix_theme.py           # design tokens + ttk styling (v2 UI)
├── raonix_eye.py             # draggable Work-mode Eye overlay
├── raonix_web.py             # built-in DuckDuckGo lookup
├── raonix_reasoning.py       # automatic reasoning level
├── raonix_tray.py            # system tray (keeps model loaded)
├── raonix_widgets.py         # rounded pill buttons
├── raonix_rtl.py             # Arabic/Persian shaping + bidi helpers
├── raonix_sessions.py        # saved conversations + AI titles
├── raonix_agent.py           # workspace tools for Agent mode
├── raonix_markdown.py        # Markdown/code/table renderer
├── raonix_download.py        # resumable, checksum-verified GGUF download
├── raonix.sh                 # launcher
├── raonix.desktop            # shortcut template
├── assets/                   # icon, mark, wordmark, screenshot
├── models/                   # GGUF weights (ignored by git)
├── runtime/                  # llama.cpp checkout / build (ignored by git)
├── packaging/                # installable-app builders (deb, dmg, exe)
├── tests/                    # headless unit tests
├── scripts/
│   ├── setup.sh              # one-time setup
│   ├── download-model.sh     # resumable, checksum-verified download
│   ├── split-model.sh        # split the GGUF for release assets
│   ├── join-model.sh         # verify and reassemble release parts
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
# macOS (Apple/Intel Mac GPU):
cmake -B build -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF -DLLAMA_METAL=ON
# Linux/Windows (Intel/AMD integrated GPU):
cmake -B build -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF -DLLAMA_OPENCL=ON
# Or use ./scripts/build-server.sh which picks the backend for your platform.
cmake --build build -j --target llama-server
```

Then run Raonix: it discovers `runtime/llama.cpp/build/bin/llama-server`, or you
can choose the binary in **Settings**.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `unknown model architecture: raon1` | You are using upstream llama.cpp. Run `./scripts/build-server.sh`, or Settings → Model & server → **Build…**. |
| Model never becomes ready | Open the Server menu → **Model activity log**. Loading a 16 GB file from disk is slow; the setup bar shows progress. |
| `failed to allocate` / out of memory | Lower **Context size** in Settings → Advanced and restart the model. |
| Empty answer / `finish_reason: length` | Raise **Max answer tokens** in Settings → Advanced; thinking counts toward it. |
| Very slow replies | Close apps, lower context, or use a smaller quant. |
| Port already in use | Raonix tells you and automatically picks a nearby free port. |
| Desktop icon does nothing | Run `./scripts/install-desktop.sh`, or right-click it and choose **Allow Launching**. |
| Model download is slow | Re-run the download script; it resumes. |

## Hardware notes

### GPU offload (integrated Intel/AMD/Apple GPUs supported)

`llama-server` is built with a GPU backend matched to your platform:

- **macOS** — Metal (`-DLLAMA_METAL=ON`), works on Apple Silicon and Intel Macs
- **Linux** — OpenCL (`-DLLAMA_OPENCL=ON`), works on Intel and AMD integrated GPUs
- **Windows** — OpenCL (`-DLLAMA_OPENCL=ON`), works on Intel and AMD integrated GPUs

Raonix always passes `-ngl 999` (offload every layer to the GPU), so the server
uses your integrated GPU automatically when it is built with the matching backend.
No CUDA or NVIDIA card is required — the app falls back to CPU if no GPU backend
is present. The active backend is recorded in the Model activity log
(Server menu).

The default IQ4_XS model is 16.2 GB. On machines with less RAM, llama.cpp
memory-maps it and reads missing pages from disk: it works, but generation is
slow. A Q2/IQ2 quant (~11 GB) fits in RAM and is faster. GPU offload dramatically
improves generation speed on integrated graphics.

## Privacy

- No telemetry, no analytics, no accounts.
- Prompts, responses and memory stay on your computer. They are stored as
  plain, unencrypted files — on a shared machine, anyone signed in to the
  same account could read them.
- The only network access is the one-time model download and the optional
  `git clone` during setup, plus links you click in replies.
- Exported chats are written wherever you choose; thinking text is only
  included if you ask for it.
- Agent mode (off by default) asks before every file change or command.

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
