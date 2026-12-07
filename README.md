# openmetrics-text-check

Check saved OpenMetrics text files for errors before consuming them.

[![Checks](https://github.com/bde-labs/openmetrics-text-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/openmetrics-text-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen) ![MIT](https://img.shields.io/badge/license-MIT-blue)

## Quickstart

```sh
uvx --from git+https://github.com/bde-labs/openmetrics-text-check openmetrics-text-check samples/clean.om
pipx install git+https://github.com/bde-labs/openmetrics-text-check
python3 -B -m openmetrics_text_check samples/clean.om
```

```text
$ python3 -B -m openmetrics_text_check samples/clean.om
ok
$ python3 -B -m openmetrics_text_check samples/bad.om
fail: line 4: histogram-non-cumulative-bucket
```

## What it checks

The checker validates framing, metadata, names, labels, numbers, metric types, histogram points, and exemplars. It reports the first failure.

## Scope and non-goals

It reads one saved OpenMetrics 1.0 text exposition. It does not scrape endpoints, use the network, or write files.

## Contributing

Run `bash check` with Python 3.9 or newer. The project uses only the standard library.

Report bugs or request checks at https://github.com/bde-labs/openmetrics-text-check/issues. Ask questions and share fixtures at https://github.com/bde-labs/openmetrics-text-check/discussions.
