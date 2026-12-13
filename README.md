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
  <strong>Your private AI workspace — on your desktop, not in the cloud.</strong><br>
  Chat and Work with Raon-1 mini. Memory that persists. Web lookup when answers need to be fresh.<br>
  No account. No subscription. Your data stays on your machine.
</p>

<p align="center">
  <a href="https://github.com/Mehrsam-6767/raonix/releases/latest"><strong>Download Raonix</strong></a>
  &nbsp;·&nbsp;
  <a href="#quick-start">Quick start</a>
  &nbsp;·&nbsp;
  <a href="#highlights">What's inside</a>
  &nbsp;·&nbsp;
  <a href="#screenshot">Screenshot</a>
</p>

<p align="center">
  <img src="assets/screenshot.png" alt="Raonix — Chat and Work in one polished desktop app" width="900">
</p>

Raonix is a desktop client for **[Raon-1 mini](https://huggingface.co/KRAFTON/Raon-1-mini-gguf)** by KRAFTON AI. It runs the model locally through `llama-server` from [KRAFTON's llama.cpp fork](https://github.com/krafton-ai/llama.cpp/tree/raon-1-mini) and talks to it over the OpenAI-compatible API.

Built with **Python and Tkinter only** — no `pip install`, no Electron, no background phone-home.

---

## Highlights

<a id="highlights"></a>

| | |
| --- | --- |
| **Chat & Work** | Two modes, one shared memory. Switch anytime; Raonix asks before mixing modes mid-conversation. |
| **Modern UI (v2)** | Familiar chat layout, pill buttons, sidebar sessions, setup bar, and a guided first-run tour. |
| **Automatic reasoning** | Raonix picks thinking depth from your message (`low` … `max`) — no manual dial. Toggle **Show thinking** to see it stream. |
| **Web lookup** | For timely questions (weather, news, prices, “latest”, dates, or “search the web”), Raonix queries **DuckDuckGo Lite**, pulls excerpts, and cites sources in the prompt. Stdlib only. |
| **Agent mode (Work)** | Off by default. With your OK before every change, it can read/write files and run commands inside a workspace you choose. |
| **Sessions** | Auto-saved chats, AI-generated titles, search, rename, delete — grouped by Today / Yesterday / Earlier. |
| **Rendered replies** | Markdown, code blocks with **Copy**, tables, links — not a terminal dump. |
| **Eye (Work)** | Optional draggable anime **Eye** on your desktop (boy or girl style). Stays visible when you minimize Raonix. |
| **Tray-friendly** | Close the window to the tray and **keep the model loaded**; reopen without a full reload. **File → Quit completely** stops the server. |
| **RTL done right** | Persian and Arabic display correctly in the UI; the model still gets logical Unicode. |
| **Private by design** | No telemetry or accounts. Chats and memory are local files under `~/.config/raonix/` (unencrypted on your account). |

---

## Quick start

### Requirements

- **Python 3.10+** with **Tkinter**
- `git`, `cmake`, and a C++ compiler (one-time server build)
- ~17 GB disk for the default model
- **16 GB RAM** recommended (IQ4_XS is ~16.2 GB; CPU works but is slow)

**Debian / Ubuntu**

```bash
sudo apt install python3 python3-tk git cmake build-essential curl
# Optional: integrated Intel/AMD GPU via OpenCL
sudo apt install ocl-icd-libopencl1-dev pocl-opencl-icd
# Optional: system tray icon on Linux (Ayatana AppIndicator)
sudo apt install gir1.2-ayatanaappindicator3-0.1 python3-gi
```

### Install a release

Prebuilt installers are on the **[latest release](https://github.com/Mehrsam-6767/raonix/releases/latest)** page:

| Platform | Artifact | How |
| --- | --- | --- |
| Linux (Debian/Ubuntu) | `Raonix-<version>-amd64.deb` | `sudo apt install ./Raonix-<version>-amd64.deb` |
| macOS (Apple silicon) | `Raonix-<version>.dmg` | Open DMG → drag **Raonix** to Applications |
| Windows | `Raonix-<version>-Setup.exe` | Run the installer |

Installers bundle `llama-server` for your OS. The **16 GB GGUF is not inside the installer** — use **Download model** on first launch (resumable, checksum-verified), or place weights in `models/` yourself ([The model](#the-model)).

macOS may need right-click → **Open** the first time (unsigned build). Windows may show SmartScreen for the same reason. Verify downloads with `SHA256SUMS` on the release page.

### Build from source

```bash
git clone https://github.com/Mehrsam-6767/raonix.git
cd raonix
./scripts/setup.sh --desktop
./raonix.sh
```

With a Hugging Face token for the model download:

```bash
HF_TOKEN=... ./scripts/setup.sh --desktop
```

The first launch loads a large model — wait until the status pill shows **Ready**.

---

<a id="screenshot"></a>

## Modes

| Mode | Best for | Notes |
| --- | --- | --- |
| **Chat** | Conversation, ideas, explanations | Higher presence penalty → more varied wording |
| **Work** | Code, analysis, writing, planning, agent tasks | Agent tools and **Eye** are Work-only |

**Agent mode** (checkbox above the composer): chooses a **Workspace** folder, then can list/read/write files, search, and run shell commands — **only after you approve** each step. Destructive patterns (`sudo`, `rm -rf .`, etc.) are blocked; paths cannot escape the workspace.

Example:

> *Create a small Flask app in `app.py`, add `requirements.txt`, and run it once to confirm it starts.*

---

## Web lookup

Raonix includes a built-in plugin (`raonix_web.py`) that runs in **Chat and Work**:

1. Your message is scanned for freshness signals (“today”, “latest”, “weather”, “news”, years `2024`–`2039`, “search the web”, and similar).
2. If needed, Raonix posts to **DuckDuckGo Lite**, parses titles, URLs, and **result snippets**, and optionally opens one page when the snippet is too short.
3. That context is added to the system prompt; the model answers with citations when it uses it.

**Network use:** only this lookup (and URLs you click in replies), plus the one-time model download / setup `git clone`. There is no analytics SDK.

---

## Eye & tray

**Settings → Eye (Work mode companion)**

- Enable **Eye** and pick **Boy's eye** or **Girl's eye** — preview updates live.
- Drag the floating window anywhere; position is saved.
- Still visible when Raonix is minimized (separate overlay thread).

**Close window vs quit**

- **X** (default): hide to tray, **model keeps running** — reopen from the tray or taskbar.
- **File → Quit completely**: stop the server and exit.

On Linux without AppIndicator, the window still hides and the model stays up; use the taskbar to restore if needed.

---

## Sessions, memory, export

- **Sessions:** `~/.config/raonix/sessions/` — sidebar search, rename (**⋯** or right-click), delete.
- **Memory:** `~/.config/raonix/memory.json` — shared across modes; Raonix **asks** before saving personal facts the first time; **Undo** on notices; **Remember selection** on right-click.
- **Export:** File → Export chat (thinking optional).

---

## Automatic reasoning

Raon-1 mini supports reasoning-effort steering in the server. Raonix sets `none` / `low` / `medium` / `high` / `xhigh` / `max` **per message** from length and intent (greetings → fast, deep debug → `max`). The toolbar shows the chosen level (e.g. `Reasoning: high`).

Use **Show thinking** to stream the grey thinking block; turn it off for a cleaner transcript.

---

## The model

GitHub cannot host the 16 GB GGUF in one file. Supported paths:

1. **In-app download** — **Download model** on the setup bar (resume + SHA-256 verify).
2. **Release parts** — split `< 2 GB` assets + `SHA256SUMS` on the release; then `./scripts/join-model.sh ~/Downloads/model-parts`.
3. **Manual** — download from [KRAFTON/Raon-1-mini-gguf](https://huggingface.co/KRAFTON/Raon-1-mini-gguf), place in `models/`, pick in **Settings**.

```text
raon-1-mini-IQ4_XS.gguf
SHA-256 15d2fca1851f66296d29f2d0db39d9a09762c78a76209cd28c4f4e9ce29e38ff
```

---

## Configuration

`~/.config/raonix/config.json` — notable defaults:

| Setting | Default |
| --- | --- |
| Context | `64000` tokens |
| Max answer tokens | `4000` (Chat) / `64000` (Work) |
| Threads | `8` |
| GPU layers | `999` (offload all layers when backend supports it) |
| Host / port | `127.0.0.1:8099` |
| Tray on close | on (`minimize_to_tray`) |

Changing model, port, context, or GPU layers can prompt to restart the local server.

---

## Project layout

```
raonix/
├── raonix.py              # Main app
├── raonix_theme.py        # v2 design tokens
├── raonix_eye.py          # Draggable Eye overlay
├── raonix_web.py          # DuckDuckGo web lookup
├── raonix_reasoning.py    # Auto reasoning level
├── raonix_tray.py         # System tray integration
├── raonix_widgets.py      # Pill buttons
├── raonix_agent.py        # Work-mode tools
├── raonix_sessions.py     # Conversations + titles
├── raonix_markdown.py     # Rendered replies
├── raonix_rtl.py          # Persian / Arabic UI
├── raonix_download.py     # GGUF download
├── raonix.sh              # Launcher
├── scripts/               # setup, model join/split, server build
├── packaging/             # .deb, .dmg, .exe
├── tests/                 # Headless unit tests
└── assets/                # Icons, wordmark, screenshot
```

---

## Why a custom server?

Raon-1 mini uses architecture `raon1` (not in upstream Ollama / stock llama.cpp). Raonix builds **`llama-server`** from the [KRAFTON `raon-1-mini` branch](https://github.com/krafton-ai/llama.cpp/tree/raon-1-mini).

```bash
./scripts/build-server.sh
# or Settings → Model & server → Build…
```

GPU backends: **Metal** (macOS), **OpenCL** (Linux/Windows integrated Intel/AMD). NVIDIA CUDA is not required.

---

## Troubleshooting

| Symptom | What to try |
| --- | --- |
| `unknown model architecture: raon1` | Build the KRAFTON fork — not upstream llama.cpp. |
| Model never **Ready** | Server menu → **Model activity log**; first load is slow. |
| Out of memory | Lower **Context size** in Settings → Advanced. |
| Empty / cut-off reply | Raise **Max answer tokens**; thinking counts toward the limit. |
| Web answers feel stale | Phrase the question with time cues (“today”, “latest”) or say “search the web”. |
| No tray icon (Linux) | Install `gir1.2-ayatanaappindicator3-0.1` and `python3-gi`; tray-less hide still keeps the model. |
| Port in use | Raonix picks a nearby free port and saves it. |
| Desktop shortcut does nothing | `./scripts/install-desktop.sh` or Allow Launching (Linux). |

---

## Privacy

- **No** telemetry, accounts, or cloud inference.
- Chats, settings, and memory are **local plain files** on your user account.
- **Web lookup** sends your query to DuckDuckGo and may fetch public result pages when snippets are short — only when Raonix decides the question needs fresh information.
- Otherwise, network use is: model download, optional `git clone` at setup, and links you open from answers.
- Agent mode is off by default and requires approval per action.

---

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for release notes.

---

## License & disclaimer

Copyright (c) 2026 **Mehrsam Jafarian** — [Mehrsam-6767](https://github.com/Mehrsam-6767).

[MIT License](LICENSE).

Raonix is an **independent, unofficial** client — **not** affiliated with KRAFTON, Inc. Raon-1 mini is by KRAFTON AI (Apache 2.0). See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Links

- **Releases:** <https://github.com/Mehrsam-6767/raonix/releases>
- **Model:** <https://huggingface.co/KRAFTON/Raon-1-mini-gguf>
- **Server fork:** <https://github.com/krafton-ai/llama.cpp/tree/raon-1-mini>
- **Reasoning:** <https://raon.krafton.ai/en/docs/reasoning>