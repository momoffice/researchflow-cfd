# ResearchFlow CFD

[简体中文](README.md) · [Runtime ZIP](https://github.com/momoffice/researchflow-cfd/releases/download/v1.2.1/researchflow-cfd-1.2.1.zip) · [Releases](https://github.com/momoffice/researchflow-cfd/releases)

An explicitly invoked, Chinese-language Agent Skill and a local Python CLI for checking CFD manuscripts. Use it to trace a claim to a table, compare units, inspect mesh sensitivity, review sampling intervals or check edits to a DOCX copy. The skill instructions and most diagnostics are in Chinese.

## Run the examples

From a checkout of this repository, use Python 3.11 or later.

```sh
python -IB -X utf8 skills/researchflow-cfd/scripts/rfcheck.py doctor
python -IB -X utf8 examples/demo.py
```

The demo runs five checks on synthetic inputs. It accepts 2 kPa → 2000 Pa, blocks 2 kPa → 2 Pa and flags “decreased by” → “decreased to” for review. In the grid example, the observed order is 2.0 and the fine-grid GCI estimate is 0.622%. The input does not establish grid independence.

## Install the skill

Download the runtime ZIP, verify its digest against `SHA256SUMS.txt` and extract its single `researchflow-cfd` folder into your client's skill directory. Keep `SKILL.md` directly inside that folder. For Codex, a project-local location is `.agents/skills/researchflow-cfd/`. Reload the client and invoke `$researchflow-cfd` explicitly. The ZIP contains the runtime only. Tests and sample inputs live in this repository.

## Interpret the results

Read the JSON status and scope. Exit code 0 indicates no rule fired within the checked scope. Code 1 covers both review and blocked outcomes. Code 2 indicates an input or command error. For Word changes, also check `written`, inspect the new file and compare its layout manually.

Use only synthetic, non-confidential inputs in public reports. The offline checks do not certify scientific validity. Optional PDF text extraction requires PyMuPDF. See [provenance](THIRD_PARTY_NOTICES.md) and [the version history](CHANGELOG.md).
