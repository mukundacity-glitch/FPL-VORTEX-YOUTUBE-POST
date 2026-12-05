# FPL-FDR historical evidence recovery

The authoritative backup is the existing Drive `FORECAST-EVIDENCE/{season}` collection of original content-addressed JSON.gz run snapshots. The annual state file is a convenience index, not proof of original forecast availability. Actions artifacts expire after 30 days; permanent evidence files do not depend on those artifacts.

On each publishing run the pipeline paginates that exact season folder, verifies cached originals against current provider receipts and downloads only missing files. It creates/reconciles `.fdr-cache/history/history.sqlite3`. Source repositories, original Drive files and valid historical records are not deleted or overwritten. The annual graphics and state delivery process is unchanged.

For an offline recovery exercise, retain each original `*.json.gz` and its adjacent `*.json.gz.metadata.json` receipt from an authenticated Drive read. Receipts contain `id`, `name`, `createdTime`, `modifiedTime`, `md5Checksum`, `size`; do not invent missing server timestamps. Then run:

```bash
python -m fpl_fdr.history --archives /path/to/originals --database /path/to/new-history.sqlite3 --season 2026-27
```

Restore requires a new database path. Validate the printed integrity, original archive count, distinct match count and live evidence count against the previous report. Repeat into another new path to confirm identical results. The production pipeline automatically rebuilds a missing database from available original archives. A corrupted database or conflicting receipt fails closed; preserve it for investigation and restore into a new path instead of deleting it. Recovery never reconstructs absent live forecasts.

Original snapshots include the raw match input/hash, training labels, original official snapshots, paired forecasts and source receipts when available. From Stage 3 onward they additionally include the historical backtest prediction rows/report. Older archives lacking these historical report fields are retained unchanged; do not claim their metrics recoverable from nonexistent fields. Archive MD5 verifies provider bytes; the SHA-256 in the original name verifies decompressed content. Modified files and post-deadline storage cannot provide promotion evidence. Missing or unavailable Drive evidence blocks verification rather than granting a model promotion.

No database or compressed raw backup is stored in public source control or the annual published output directory. Only integrity/count/metric reports are exported there. New historical ingestion still requires source-specific permission evidence under the permanent registry.

Live scoring requires a currently listed archive carrying the existing private Drive OAuth application marker. Unmarked matching files are counted but not downloaded or admitted. This is an application-scope check, not a cryptographic signature of model execution; access to the same OAuth application remains a trust boundary. Offline receipts are operator-attested, not provider-confirmed until reconciliation. Local cache writes are atomic and never replace an original; pre-existing corruption still fails closed. Invalid optional official difficulty values are excluded from rank diagnostics without losing valid paired outcome scores.
