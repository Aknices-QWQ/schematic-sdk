# Windows build and development

1. Install Python 3.11+, Astral `uv`, and JLCEDA Pro desktop (adapter verified on 4.1.128.eafc08c8).
2. Run `uv sync --extra build` to create the development/build environment.
3. Run `uv run python -m unittest discover -s tests -v`.
4. Run `powershell -ExecutionPolicy Bypass -File .\build.ps1`.
5. Verify `dist/schematic.exe --help` and `dist/schematic.exe inspect <eprj3>`.
6. Use `uv build --wheel` to build the installable Python package.

`build.ps1` targets the current Windows architecture and packages the verified CLI bridge JavaScript as a PyInstaller resource. It does not embed the EDA executable, which remains a prerequisite installed by the user.

Set `LCEDA_PRO` to the full executable path when the desktop client is installed outside its default path. A script run with `--trusted` executes in its own Python context. This is not an OS-level sandbox; the CLI refuses to run without the explicit trust flag.

`doc/VERIFIED.md` records the installed client version and interfaces checked on that version. Always query `lceda-pro --help` and `lceda-pro doc api` again when the client version changes.
