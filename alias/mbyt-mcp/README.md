# mbyt-mcp

The [Model Context Protocol](https://modelcontextprotocol.io) server of
[measure-before-you-train](https://pypi.org/project/measure-before-you-train/). This distribution contains no code:
it installs `measure-before-you-train[mcp]` at the same version and gives the server its own name.

```bash
uvx mbyt-mcp                # start the stdio server without installing
pip install mbyt-mcp        # same as: pip install "measure-before-you-train[mcp]"
```

Tools: `measure`, `baseline`, `judge_check`, `compare`. Arguments are local file paths, read-only; no network.
Documentation: https://federicolucca.github.io/measure-before-you-train/mcp/
Source and issues: https://github.com/federicolucca/measure-before-you-train

<!-- mcp-name: io.github.federicolucca/mbyt-mcp -->
