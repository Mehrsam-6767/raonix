# Contributing to Raonix

Thanks for taking a look. Raonix is a small, dependency-free desktop app, and
contributions are welcome.

## Ground rules

- Keep the app **standard-library only** (Tkinter + `urllib`). No pip packages.
- Keep it local-first: no telemetry, analytics or cloud calls.
- Do not commit model weights, build output or personal config.
- Be respectful and assume good intent.

## Development

```bash
git clone https://github.com/Mehrsam-6767/raonix.git
cd raonix
python3 -m py_compile raonix.py
./raonix.sh
```

To test without rebuilding the model runtime, point **Settings → llama-server**
at an existing `llama-server` built from the KRAFTON `raon-1-mini` branch.

## Pull requests

1. Keep changes focused and describe the user-visible effect.
2. Run `make check`.
3. Include a screenshot for UI changes.
4. Update `README.md` if behaviour or setup changes.

## Reporting issues

Please include:

- Your OS and Python/Tk version
- Whether you use a bundled or external `llama-server`
- The **Server log** text if the model failed to start
- Steps to reproduce

Do not paste private conversation content or memory files.
