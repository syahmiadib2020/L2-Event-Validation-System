# Sample signal files

This folder contains the project's existing CSV samples. Each event has four files with the same prefix:

- `Active_Control`
- `SWA_Indicator`
- `Is_Crash`
- `Airbag_Deploy`

For example, select all four files starting with `SWA_01_` to analyse that sample. Do not mix files from different event prefixes in one analysis.

The sample groups are ALC, SWA, eSWA and NR. Their expected validation results are recorded in `tests/baseline-results.json`. CSV filenames have been kept unchanged so related files remain easy to match.
