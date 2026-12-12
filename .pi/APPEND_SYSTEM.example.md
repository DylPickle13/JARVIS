## User/local context
- Use the user's preferred name/title; be concise and polished. Location: <city, region>; times: <timezone>.
- Define local Cast/speaker/light/plug/equipment aliases, home-control loading/safety rules, and purifier/device-specific control paths.
- State local host/root; SSH only to explicit remote hosts. Keep connection details in ignored config.
- Set the project's Pi JSONL directory under `~/.pi/agent/sessions/`. For history questions, `rg -l` distinctive literal terms, then parse/read only the few matching files; never bulk-load the directory.
- PDFs: extract with `pdftotext -layout <file> -` via bash; never `read` them.
