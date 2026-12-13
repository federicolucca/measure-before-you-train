# mbyt-mcp: the kit as an MCP server

Lets an assistant (Claude Desktop, or any MCP client) measure your agent's results from the files on your disk. Stdio only: the client starts the server as a child process. No network, no accounts.

## Install

```
pip install "measure-before-you-train[mcp]"
```

or run it without installing, with [uv](https://docs.astral.sh/uv/):

```
uvx --from 'measure-before-you-train[mcp]' mbyt-mcp
```

Without the extra, `mbyt-mcp` stops with a message that says what to install. The core kit (`mbyt`) keeps no dependencies.

## Claude Desktop

Add this to `claude_desktop_config.json` (Settings, Developer, Edit Config), then restart Claude Desktop.

Installed with pip:

```json
{
  "mcpServers": {
    "mbyt": {
      "command": "mbyt-mcp"
    }
  }
}
```

Without installing, through uvx:

```json
{
  "mcpServers": {
    "mbyt": {
      "command": "uvx",
      "args": ["--from", "measure-before-you-train[mcp]", "mbyt-mcp"]
    }
  }
}
```

If Claude Desktop cannot find `mbyt-mcp` or `uvx`, use the full path (`which mbyt-mcp`).

## Tools

Every argument that names a file is a local path. The server resolves it and refuses anything that is not an existing regular file.

| Tool | Arguments | Returns |
|---|---|---|
| `measure` | `sheet_path`, `expectations_path`?, `system`?, `vs`?, `by`?, `out_path`? | `page` (the one-page markdown result), `result` (the results JSON), `written_to` |
| `baseline` | `sheet_path`, `key`?, `out_path`? | accuracy of the do-nothing competitors (`dumb_majority`, `dumb_random`, and `dumb_memory` with `key`); TF-IDF + logistic regression only if scikit-learn is importable, and `tfidf` says whether it ran |
| `judge_check` | `labels_path`, `system`, `apply_path`?, `out_path`? | true positive and true negative rates of the judge column `pred.<system>` with intervals; with `apply_path`, the corrected failure rate |
| `compare` | `old_results_path`, `new_results_path`, `out_path`? | same sample or not, and what changed per system |

`measure`, `judge_check` and `compare` give the same numbers as `mbyt measure`, `mbyt judge` and `mbyt compare`.

## What it never does

- It opens your files read-only.
- It writes nothing unless you pass `out_path`, and then only a new file: it refuses to overwrite and does not create folders.
- It makes no network calls.

## Try it

Ask the assistant: "Use mbyt to measure `/path/to/examples/tickets/labels.csv` with expectations `/path/to/examples/tickets/expectations.json`, system keyword."

`server.json` is a draft for the official MCP registry. It is not submitted. Before submitting, check it against the registry's current schema: the package name (`measure-before-you-train`) differs from the console script (`mbyt-mcp`), so the registry's `uvx` hint may need an explicit `--from` argument.
