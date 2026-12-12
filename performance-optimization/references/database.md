# Database performance

Load this when a query, ORM call, or database is the suspected bottleneck. The most common backend bottleneck: measure, read query plans, index surgically.

## Tools

- `EXPLAIN (ANALYZE, BUFFERS)` in Postgres; `EXPLAIN ANALYZE` in MySQL; `explain()` in Mongo.
- Slow query logs. Every RDBMS has one — enable in prod.
- [`pg_stat_statements`](https://www.postgresql.org/docs/current/pgstatstatements.html) for Postgres — ranks queries by total time spent.
- [`pghero`](https://github.com/ankane/pghero), `pt-query-digest` for MySQL.

## Common wins

- **Missing index on `WHERE` / `JOIN` / `ORDER BY` column.** Usually the answer.
- **N+1 queries.** Load once, join or batch. ORM lazy loading is a classic trap.
- **`SELECT *` on wide tables.** Pick the columns you need.
- **Avoid `LIKE '%foo%'`** on non-trigram / non-FTS text. Use a search index.
- **Denormalize aggregates** (materialized views, count columns) when reads vastly outnumber writes.
- **Pagination** via keyset, not offset. `OFFSET 1_000_000` is expensive.
- **Connection pool size tuned** — too few and you queue; too many and you starve the DB.
- **Transactions around batch writes.** Ten inserts in one transaction can be 10x faster than ten separate ones.

## Indexes have costs

Every index slows writes and uses disk. Add indexes only for queries measured to need them. Audit and drop unused indexes (`pg_stat_user_indexes`).
