"""The logic behind the GitHub Action (action.yml at the repository root). Private: not part of the public API.

Standard library only, and it never imports the rest of the package at module level: the action runs this file
from its own checkout (``python -I $GITHUB_ACTION_PATH/src/mbyt/_action.py``) and talks to the installed kit
through the ``mbyt`` command, so it also works when ``mbyt-version`` pins another release.

Two steps, so the report can be uploaded as an artifact between them and its link put in the comment:

    measure   convert (when an adapter is named), run ``mbyt measure``, render the report, set the step
              outputs, evaluate the fail-on policy; everything is kept in <out>/state.json
    finish    job summary, the pull request comment (one, updated in place), exit 1 when the gate fails
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import uuid
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

MARKER = "<!-- mbyt-eval-gate -->"
FAIL_ON = ("worse", "not-shown", "costly-miss-limit", "undecided")
ADAPTERS = ("none", "promptfoo", "inspect", "deepeval", "ragas", "jsonl")


class ActionError(Exception):
    """A problem with the inputs or the data: printed as an error annotation, the step fails."""


# ------------------------------------------------------------------ inputs


def _flag(value: str | None, default: bool) -> bool:
    if value is None or not value.strip():
        return default
    v = value.strip().lower()
    if v in ("true", "yes", "1", "on"):
        return True
    if v in ("false", "no", "0", "off"):
        return False
    raise ActionError(f"expected true or false, got '{value}'")


def _list(value: str | None) -> list[str]:
    return [x.strip() for x in (value or "").replace("\n", ",").split(",") if x.strip()]


def parse_fail_on(value: str | None) -> list[str]:
    """Comma list of fail-on conditions. Empty means the default, 'worse'; 'none' means never fail."""
    items = [x.lower() for x in _list(value)]
    if not items:
        return ["worse"]
    if items == ["none"]:
        return []
    unknown = [x for x in items if x not in FAIL_ON]
    if unknown:
        raise ActionError(f"fail-on: unknown value {', '.join(unknown)}. Known: {', '.join(FAIL_ON)} (or none)")
    return list(dict.fromkeys(items))


def parse_limit(value: str | None) -> int | None:
    if value is None or not value.strip():
        return None
    try:
        limit = int(value.strip())
    except ValueError:
        raise ActionError(f"costly-miss-limit: expected a whole number, got '{value}'") from None
    if limit < 0:
        raise ActionError(f"costly-miss-limit: expected 0 or more, got {limit}")
    return limit


def read_inputs(env: Mapping[str, str]) -> dict[str, Any]:
    """The action's inputs, passed by action.yml as MBYT_* environment variables."""

    def get(name: str) -> str:
        return env.get("MBYT_" + name.upper().replace("-", "_"), "").strip()

    labels = get("labels")
    if not labels:
        raise ActionError("the input 'labels' is required: the label sheet (CSV, JSON or JSON Lines) or adapter output")
    adapter = (get("adapter") or "none").lower()
    if adapter not in ADAPTERS:
        raise ActionError(f"adapter: unknown value '{adapter}'. Known: {', '.join(ADAPTERS)}")
    return {
        "labels": labels,
        "expectations": get("expectations") or None,
        "systems": _list(get("systems")),
        "system": get("system") or None,
        "vs": get("vs") or None,
        "adapter": adapter,
        "fail_on": parse_fail_on(get("fail-on")),
        "costly_miss_limit": parse_limit(get("costly-miss-limit")),
        "comment": _flag(get("comment"), True),
        "report": _flag(get("report"), True),
        "card": _flag(get("card"), False),
        "out": get("output-dir") or str(Path(env.get("RUNNER_TEMP") or ".") / "mbyt-gate"),
    }


# ------------------------------------------------------------------ reading the result


def judged_system(result: Mapping[str, Any], system: str | None = None, systems: Sequence[str] = ()) -> str:
    """The system the decision is about: the one the expectations name, else the input, else the first."""
    known = list(result["systems"])
    name = result.get("judged_system") or system or (systems[0] if systems else None) or (known[0] if known else None)
    if name is None:
        raise ActionError("the sheet has no pred.* column: there is no system to judge")
    if name not in result["systems"]:
        raise ActionError(f"system '{name}' is not on the sheet. Known: {', '.join(known)}")
    return str(name)


def _num(x: float) -> str:
    return f"{x:.4f}"


def outputs(result: Mapping[str, Any], name: str) -> dict[str, str]:
    """The step outputs that come from the result (paths and the gate verdict are added by the caller)."""
    e = result["systems"][name]
    decision = result.get("decision")
    costly = e.get("costly")
    return {
        "system": name,
        "decision": decision["code"] if decision else "none",
        "decision-text": decision["outcome"] if decision else "no expectations file: nothing was decided",
        "accuracy": _num(e["accuracy"]),
        "interval": ",".join(_num(x) for x in e["ci95"]),
        "diff": _num(e["diff_vs_baseline"]),
        "diff-interval": ",".join(_num(x) for x in e["diff_ci95"]),
        "costly-misses": str(costly["missed"]) if costly else "",
        "cases-that-matter": str(costly["cases_that_matter"]) if costly else "",
    }


def evaluate(
    result: Mapping[str, Any],
    name: str,
    fail_on: Sequence[str],
    limit: int | None,
) -> list[str]:
    """Why the gate fails: one sentence per fail-on condition that holds. Empty when it passes.

    worse              the whole 95% interval of the difference from the competitor is below zero
    not-shown          not shown to beat the competitor (includes worse)
    costly-miss-limit  more costly misses than the limit (the input, else max_missed_costly); also fails when
                       the misses or the limit are unknown, because a gate that cannot check must not pass
    undecided          the decision is UNDECIDED, or there is no decision (no expectations file)
    """
    e = result["systems"][name]
    decision = result.get("decision")
    code = decision["code"] if decision else None
    low, high = e["diff_ci95"]
    reasons = []
    if "worse" in fail_on and (code == "worse" if code else high < 0):
        reasons.append(f"worse: '{name}' is worse than the competitor (difference interval {low:+.3f} to {high:+.3f}).")
    if "not-shown" in fail_on and (code in ("not_shown", "worse") if code else not e["beats_baseline"]):
        reasons.append(
            f"not-shown: '{name}' is not shown to beat the competitor "
            f"(difference interval {low:+.3f} to {high:+.3f} includes zero or is below it)."
        )
    if "costly-miss-limit" in fail_on:
        costly = e.get("costly")
        if costly is None:
            reasons.append("costly-miss-limit: the sheet has no 'matters' column, so the costly misses are unknown.")
        elif limit is None:
            reasons.append(
                "costly-miss-limit: no limit (no max_missed_costly in the expectations, no costly-miss-limit input)."
            )
        elif costly["missed"] > limit:
            reasons.append(
                f"costly-miss-limit: '{name}' missed {costly['missed']} of {costly['cases_that_matter']} "
                f"cases that matter; the limit is {limit}."
            )
    if "undecided" in fail_on:
        if code is None:
            reasons.append("undecided: no expectations file was given, so nothing was decided.")
        elif code == "undecided":
            reasons.append(f"undecided: {decision['reason'] if decision else ''}".rstrip())
    return reasons


def override_note(limit: int | None, preregistered: int | None) -> str:
    """Printed on the page, the summary and the comment when costly-miss-limit is set in the workflow."""
    if limit is None or limit == preregistered:
        return ""
    before = "none was written down" if preregistered is None else f"the pre-registered limit is {preregistered}"
    return (
        f"> **Costly-miss limit set in the workflow: {limit}** ({before}). "
        "This limit was not written before looking at the results."
    )


# ------------------------------------------------------------------ texts


def table(result: Mapping[str, Any], systems: Sequence[str]) -> str:
    """Markdown table: the competitor and the reported systems."""
    b = result["baseline"]
    rival = f"`{b['system']}`" if b.get("system") else f"always `{b['always_answers']}`"

    def pc(x: float) -> str:
        return f"{100 * x:.1f}%"

    def iv(p: Sequence[float]) -> str:
        return f"[{100 * p[0]:.1f}, {100 * p[1]:.1f}]"

    lines = [
        "| System | Accuracy | 95% interval | vs competitor | 95% interval | Costly misses |",
        "|---|---:|---|---:|---|---|",
        f"| competitor: {rival} | {pc(b['accuracy'])} | {iv(b['ci95'])} | | | |",
    ]
    for name in systems:
        e = result["systems"][name]
        c = e.get("costly")
        misses = f"{c['missed']} of {c['cases_that_matter']}" if c else "n/a"
        lines.append(
            f"| `{name}` | {pc(e['accuracy'])} | {iv(e['ci95'])} | {100 * e['diff_vs_baseline']:+.1f} | "
            f"{iv(e['diff_ci95'])} | {misses} |"
        )
    return "\n".join(lines)


def verdict_line(state: Mapping[str, Any]) -> str:
    out = state["outputs"]
    gate = "FAILED" if state["reasons"] else "passed"
    # Text glyphs, not colour emoji: they take the reader's text colour (brand kit: no other palettes)
    icon = "✗" if state["reasons"] else "✓"
    return f"{icon} **MBYT eval gate {gate}** · `{out['system']}` · decision **{out['decision-text']}** (`{out['decision']}`)"


def summary_text(state: Mapping[str, Any], page: str, artifact_url: str = "") -> str:
    fail_on = ", ".join(state["fail_on"]) or "none"
    parts = [verdict_line(state), "", f"Fails on: {fail_on}."]
    if state["reasons"]:
        parts += ["", *[f"- {r}" for r in state["reasons"]]]
    if state["note"]:
        parts += ["", state["note"]]
    parts += ["", state["table"], ""]
    if artifact_url:
        parts += [f"Report: [download the artifact]({artifact_url}).", ""]
    parts += [page.rstrip(), ""]
    return "\n".join(parts)


def comment_text(state: Mapping[str, Any], page: str, run_url: str = "", artifact_url: str = "") -> str:
    fail_on = ", ".join(state["fail_on"]) or "none"
    parts = [MARKER, verdict_line(state), "", f"Fails on: {fail_on}."]
    if state["reasons"]:
        parts += ["", *[f"- {r}" for r in state["reasons"]]]
    if state["note"]:
        parts += ["", state["note"]]
    parts += ["", state["table"], ""]
    links = []
    if artifact_url:
        what = "report and card" if state.get("card") else "report"
        links.append(f"[{what} (artifact)]({artifact_url})")
    if run_url:
        links.append(f"[workflow run]({run_url})")
    if links:
        parts += [" · ".join(links), ""]
    parts += ["<details><summary>One-page result</summary>", "", page.rstrip(), "", "</details>", ""]
    return "\n".join(parts)


# ------------------------------------------------------------------ GitHub plumbing


def set_outputs(values: Mapping[str, str], path: str | None) -> None:
    """Append to $GITHUB_OUTPUT with a delimiter, so any value is safe."""
    if not path:
        for k, v in values.items():
            print(f"{k}={v}")
        return
    with open(path, "a", encoding="utf-8") as f:
        for k, v in values.items():
            delim = f"MBYT_{uuid.uuid4().hex}"
            f.write(f"{k}<<{delim}\n{v}\n{delim}\n")


def pull_request(event_name: str, event: Mapping[str, Any], repository: str) -> tuple[int | None, str]:
    """(PR number, '') when a comment can be posted, else (None, why it is skipped)."""
    pr = event.get("pull_request")
    if event_name not in ("pull_request", "pull_request_target") or not isinstance(pr, Mapping):
        return None, f"not a pull request event ({event_name or 'unknown'})"
    head = ((pr.get("head") or {}).get("repo") or {}).get("full_name")
    if event_name == "pull_request" and head and head != repository:
        return None, f"pull request from a fork ({head}): the token cannot write comments"
    number = pr.get("number") or event.get("number")
    if not isinstance(number, int):
        return None, "the event has no pull request number"
    return number, ""


def _gh(args: Sequence[str], body: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["gh", "api", *args], input=body, capture_output=True, text=True, check=False, encoding="utf-8"
    )


def post_comment(repository: str, number: int, text: str) -> str:
    """Create or update the one comment with the marker. Returns what happened, for the log."""
    if shutil.which("gh") is None:
        return "skipped: the gh command is not installed on this runner"
    found = _gh(
        [
            "--paginate",
            f"repos/{repository}/issues/{number}/comments",
            "--jq",
            f'.[] | select(.body | contains("{MARKER}")) | .id',
        ]
    )
    if found.returncode != 0:
        return f"skipped: cannot read the comments ({found.stderr.strip() or 'no permission'})"
    ids = found.stdout.split()
    payload = json.dumps({"body": text})
    if ids:
        done = _gh(["--method", "PATCH", f"repos/{repository}/issues/comments/{ids[0]}", "--input", "-"], payload)
        action = "updated"
    else:
        done = _gh(["--method", "POST", f"repos/{repository}/issues/{number}/comments", "--input", "-"], payload)
        action = "posted"
    if done.returncode != 0:
        return (
            f"skipped: cannot write the comment ({done.stderr.strip() or 'no permission'}); grant pull-requests: write"
        )
    return f"{action} on pull request #{number}"


# ------------------------------------------------------------------ steps


def _run(cmd: Sequence[str]) -> subprocess.CompletedProcess[str]:
    print("+ " + " ".join(cmd), flush=True)
    return subprocess.run(list(cmd), capture_output=True, text=True, check=False, encoding="utf-8")


def _has_command(*cmd: str) -> bool:
    try:
        return _run([*cmd, "--help"]).returncode == 0
    except OSError:
        return False


def step_measure(env: Mapping[str, str]) -> int:
    inp = read_inputs(env)
    out = Path(inp["out"])
    out.mkdir(parents=True, exist_ok=True)
    labels = inp["labels"]
    if inp["adapter"] != "none":
        if not _has_command("mbyt", "convert"):
            raise ActionError(
                f"adapter '{inp['adapter']}' needs 'mbyt convert', which this version of the kit does not have"
            )
        converted = str(out / "labels.csv")
        done = _run(["mbyt", "convert", inp["adapter"], labels, "-o", converted])
        sys.stderr.write(done.stdout + done.stderr)
        if done.returncode != 0:
            raise ActionError(f"mbyt convert {inp['adapter']} failed on {labels}")
        labels = converted

    pre_limit = None
    if inp["expectations"]:
        try:
            expectations = json.loads(Path(inp["expectations"]).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ActionError(f"cannot read the expectations file {inp['expectations']}: {exc}") from None
        pre_limit = expectations.get("max_missed_costly")
        if inp["system"] and inp["system"] != expectations.get("system"):
            raise ActionError(
                f"system '{inp['system']}' differs from the system the expectations judge "
                f"('{expectations.get('system')}'): the decision is about the pre-registered system"
            )

    result_json, result_page = out / "result.json", out / "result.md"
    cmd = ["mbyt", "measure", labels, "--format", "json", "-o", str(result_json), "--page", str(result_page)]
    if inp["expectations"]:
        cmd += ["--expect", inp["expectations"]]
    if inp["vs"]:
        cmd += ["--vs", inp["vs"]]
    done = _run(cmd)
    sys.stderr.write(done.stderr)
    if done.returncode != 0:
        raise ActionError("mbyt measure failed: " + (done.stderr.strip().splitlines() or ["see the log"])[-1])
    result = json.loads(result_json.read_text(encoding="utf-8"))

    systems = inp["systems"] or list(result["systems"])
    missing = [s for s in systems if s not in result["systems"]]
    if missing:
        raise ActionError(f"systems: {', '.join(missing)} not on the sheet. Known: {', '.join(result['systems'])}")
    name = judged_system(result, inp["system"], inp["systems"])
    if name not in systems:
        systems.insert(0, name)

    page = result_page.read_text(encoding="utf-8")
    if not result.get("judged_system") and name != next(iter(result["systems"])):
        # Without expectations the page reports the first system; render it for the one asked for.
        try:
            from mbyt.report import result_page as render

            page = render(result, name)
        except Exception:  # an older kit: keep the page it wrote
            pass
    limit = inp["costly_miss_limit"] if inp["costly_miss_limit"] is not None else pre_limit
    note = override_note(inp["costly_miss_limit"], pre_limit)
    if note:
        page = page.rstrip() + "\n\n## Note added by the CI gate\n\n" + note + "\n"
    result_page.write_text(page, encoding="utf-8")

    values = outputs(result, name)
    reasons = evaluate(result, name, inp["fail_on"], limit)

    report_html = card_png = ""
    if inp["report"] or inp["card"]:
        if _has_command("mbyt", "report"):
            cmd = ["mbyt", "report", str(result_json), "-o", str(out / "report.html")]
            if inp["card"]:
                cmd += ["--card", str(out / "card.png")]
            done = _run(cmd)
            sys.stderr.write(done.stdout + done.stderr)
            if done.returncode == 0:
                report_html = str(out / "report.html")
                card_png = str(out / "card.png") if inp["card"] and (out / "card.png").exists() else ""
            else:
                print("::warning::mbyt report failed; the gate goes on without the HTML report")
        else:
            print("::notice::this version of the kit has no 'mbyt report': no HTML report is attached")

    values.update(
        {
            "result-json": str(result_json),
            "result-page": str(result_page),
            "report-html": report_html,
            "card-png": card_png,
            "passed": "false" if reasons else "true",
        }
    )
    state = {
        "outputs": values,
        "reasons": reasons,
        "fail_on": inp["fail_on"],
        "note": note,
        "table": table(result, systems),
        "comment": inp["comment"],
        "card": bool(card_png),
    }
    (out / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    set_outputs({**values, "state": str(out / "state.json")}, env.get("GITHUB_OUTPUT"))
    print(verdict_line(state))
    return 0


def step_finish(env: Mapping[str, str], state_path: str, artifact_url: str = "") -> int:
    state = json.loads(Path(state_path).read_text(encoding="utf-8"))
    page = Path(state["outputs"]["result-page"]).read_text(encoding="utf-8")
    summary = env.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(summary_text(state, page, artifact_url))

    if state["comment"]:
        repository = env.get("GITHUB_REPOSITORY", "")
        event: dict[str, Any] = {}
        if env.get("GITHUB_EVENT_PATH") and Path(env["GITHUB_EVENT_PATH"]).exists():
            event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        number, why = pull_request(env.get("GITHUB_EVENT_NAME", ""), event, repository)
        if number is None:
            print(f"PR comment skipped: {why}.")
        else:
            run_url = ""
            if env.get("GITHUB_RUN_ID"):
                server = env.get("GITHUB_SERVER_URL", "https://github.com")
                run_url = f"{server}/{repository}/actions/runs/{env['GITHUB_RUN_ID']}"
            what = post_comment(repository, number, comment_text(state, page, run_url, artifact_url))
            print(("::warning::" if what.startswith("skipped") else "") + f"PR comment {what}.")
    else:
        print("PR comment skipped: comment is false.")

    for reason in state["reasons"]:
        print(f"::error title=MBYT eval gate::{reason}")
    return 1 if state["reasons"] else 0


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    env = os.environ if env is None else env
    try:
        if args[:1] == ["measure"]:
            return step_measure(env)
        if args[:1] == ["finish"] and len(args) in (2, 3):
            return step_finish(env, args[1], args[2] if len(args) == 3 else "")
    except ActionError as exc:
        print(f"::error title=MBYT eval gate::{exc}")
        return 1
    print("usage: _action.py measure | finish STATE_JSON [ARTIFACT_URL]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
