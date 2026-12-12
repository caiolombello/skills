# Migration framework notes

Load this when the migration runs through Alembic, Rails, Prisma, golang-migrate, Liquibase or Flyway and you need the tool-specific way to run non-transactional or online DDL.

## Postgres + Alembic

- `op.add_column('users', Column('email_norm', Text))` — fine.
- `CREATE INDEX CONCURRENTLY` cannot run in a transaction. Wrap it in an autocommit block (note it commits the migration's transaction first; consider `transaction_per_migration=True` in `context.configure()` in `env.py`):
  ```python
  def upgrade():
      with op.get_context().autocommit_block():
          op.create_index('idx_users_email_norm', 'users', ['email_norm'],
                          postgresql_concurrently=True)
  ```
- For mixed transactional + non-transactional DDL, split into two migrations.

## Rails / ActiveRecord

- `add_column :users, :email_norm, :text, null: true` — fine.
- `add_index :users, :email_norm, algorithm: :concurrently` — set `disable_ddl_transaction!` at the top of the migration.
- Use the [`strong_migrations`](https://github.com/ankane/strong_migrations) gem to lint destructive migrations at CI time.

## Prisma Migrate

- Prisma generates SQL but does not know about online DDL. Audit generated files; rewrite when needed.
- `prisma migrate deploy` runs pending migrations in order; wrap in a K8s Job for production.

## golang-migrate

- Plain SQL files; full control. Use separate files for transactional and non-transactional steps.
- `migrate -path ./migrations -database $DATABASE_URL up 1` applies exactly one.

## Liquibase / Flyway

- Rich plugin ecosystems for many DBs. For destructive changes, Flyway's `repair` / Liquibase's `rollback` must be tested before relying on them.
