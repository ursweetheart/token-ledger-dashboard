# Loading data without losing history

Loading never empties a table. The database keeps days that `data/` no longer has, so it is
a history store of its own: back it up, and keep the raw pulls too.

| Source | What a load does |
|---|---|
| Monitoring tokens and requests | merges per measurement, the larger value wins |
| Monitoring latency | merges per day and agent, the pull with more samples wins |
| Billing | replaces the (project, day) blocks that the file has |
| TLA Contract, Ralli log | replaces the days that the file has |
| Users, units, accounts | adds or updates; an account keeps its id; a person missing from the file leaves the directory |

## When a load stops

`N stored rows are missing from the new file`: the file has a block but not all of its rows.
Download the file again. If the source really dropped those rows (a billing correction),
run again with `--accept-removed` (on `scripts/rebuild_db.py` or on one loader).

`first load after the upgrade needs the full merged pull`: rows loaded before migration
`018_monitoring_series_key` are replaced once. Load the merged folder that covers them
(`data/da_xu_ly/du_lieu_giam_sat/<date>-1m-gop`).

`HISTORY SHRANK`: `rebuild_db.py` compares dates and row counts of every source before and
after. Restore the backup and check which file is short.

## Backup and restore

```bash
docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -Fc token_ledger_v2' > var/backups/ledger-$(date +%F).dump

docker compose stop api
docker compose exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d token_ledger_v2 --clean --if-exists' < var/backups/ledger-YYYY-MM-DD.dump
docker compose up -d api
```

A backup holds personal data: keep it out of git and readable only by you.

## Limits

- A wrong Monitoring value stays if it is larger than the correct one. Remove it by hand.
- A full rebuild is not one transaction.
