# NetDoctor

An agentic AI assistant that diagnoses network problems on Windows by running
read-only diagnostic commands and reasoning over their real outputs.
SE421 Prompt Engineering, term project, Mehmed Salih Hakyemez.

## How it works

```
user complaint ──► LLM (system prompt = one of 4 variants)
                     │  calls a tool             ▲ tool output
                     ▼                           │
            ipconfig_all · wlan_interfaces · ping · nslookup · tracert · test_netconnection
                     │  (live Windows PC  OR  simulated scenario)
                     ▼
            submit_diagnosis {category, evidence, explanation, suggested_fix, confidence}
```

* **Safety:** only six read-only commands are allowed, arguments are validated
  (hostname/IP regex, port range), and commands run without a shell.
* **Simulator:** each of the 12 test scenarios (`scenarios.json`) describes a broken
  network state (DHCP failure, wrong gateway, DNS failure, ISP outage, ...). The
  simulator produces realistic Windows command outputs for it, so every prompt
  variant is tested on exactly the same machine.
* **Prompt variants** (`netdoctor/prompts.py`): `zero_shot`, `few_shot`,
  `five_step` (course framework), `refined`.
* **Metrics** (`netdoctor/metrics.py`): diagnosis accuracy, number of tool calls,
  and unsupported evidence. Unsupported evidence is evidence that cites a tool that
  never ran, or values that do not appear in the tool's output. It is used as a
  proxy for hallucination.
* **Baseline** (`netdoctor/baseline.py`): a hand-written decision tree. It checks
  that every scenario can be diagnosed from the tool outputs, and it is a reference
  point for the LLM agent.

## Setup (Windows)

```powershell
pip install -r requirements.txt
```

Any OpenAI-compatible API works. Set three environment variables, for example:

```powershell
# Google Gemini (API key from Google AI Studio)
$env:LLM_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
$env:LLM_API_KEY  = "your-key"
$env:LLM_MODEL    = "gemini-2.5-flash"     # any current Gemini model name

# or OpenAI: leave LLM_BASE_URL empty, set LLM_API_KEY and e.g. LLM_MODEL = "gpt-4o-mini"
```

## Usage

```powershell
python evaluate.py --agent baseline        # sanity check, no API key needed
python tests/test_agent_loop.py            # offline test of the agent loop

python main.py --scenario S06              # demo on a simulated broken network
python main.py                             # live: diagnose THIS computer

python evaluate.py --runs 3 --delay 4      # full experiment: 4 variants x 12 scenarios x 3 runs
```

`evaluate.py` writes `results/<time>/summary.md`, `results.csv` and `traces.jsonl`
(the full tool-by-tool trace of every run, useful for the error analysis).

Note: on a Turkish-language Windows, live command outputs are in Turkish. The model
can read them, but the simulator always produces English outputs.

## One-time API key setup (Windows)

Run this once in PowerShell. It asks for the key (hidden while you type) and saves it,
together with the URL and model, as Windows user environment variables. The key is not
stored in the project folder, so it is never uploaded to GitHub.

```powershell
[Environment]::SetEnvironmentVariable("LLM_API_KEY", [System.Net.NetworkCredential]::new("", (Read-Host "API key" -AsSecureString)).Password, "User")
[Environment]::SetEnvironmentVariable("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/", "User")
[Environment]::SetEnvironmentVariable("LLM_MODEL", "gemini-3.5-flash-lite", "User")
```

Open a new PowerShell window afterwards (old windows do not see the new values).
To remove the key later: `[Environment]::SetEnvironmentVariable("LLM_API_KEY", $null, "User")`.
Then double-click `run_experiments.bat` to run the experiments.
