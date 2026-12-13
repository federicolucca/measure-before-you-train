# Security policy

## Supported versions

Security fixes go into the latest release of `measure-before-you-train` (and its alias `mbyt`). Before 1.0 there are no back-ports to older 0.x releases.

## Reporting a vulnerability

Please **do not open a public issue** for a security problem.

Use GitHub's private vulnerability reporting: on the repository page, open the **Security** tab and choose **Report a vulnerability** (direct link: <https://github.com/federicolucca/measure-before-you-train/security/advisories/new>). The report is visible only to you and the maintainer.

Include the kit version (`mbyt --version`), what you did, what you expected and what happened. A minimal input file that reproduces the problem helps.

You can expect an acknowledgement within a few days. The maintainer is one person, so there is no service-level guarantee; fixes for confirmed problems are released as a patch version and credited in the changelog unless you prefer otherwise.

## What is in scope

The kit is a command-line tool and a Python library that reads files on your machine and writes files you name. It makes no network calls, and the core has no dependencies. In scope: path handling in the MCP server (`mbyt-mcp`), unsafe parsing of input files, code execution from crafted input, the GitHub Action (`action.yml`) leaking secrets or running untrusted input as code, and the build and release workflows.

Out of scope: the accuracy of the statistics on a sample that is too small (that is what the intervals are for), and vulnerabilities in third-party tools whose output the adapters read.
