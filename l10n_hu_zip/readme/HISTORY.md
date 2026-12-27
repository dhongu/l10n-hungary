## 20.0.1.1.5

- Migration to Odoo 20: the PostgreSQL concurrency errors to retry come from `odoo.sql_db`
  (`odoo.service.model.PG_CONCURRENCY_ERRORS_TO_RETRY` was removed) and the relink position
  uses `ir.config_parameter` `get_int` / `set_int`.
- Tests for the relink cron and for the concurrency errors; the chatter test is skipped when
  `mail` is not installed (`base_address_extended` no longer brings it).

## 19.0.1.1.5

- Hungarian translation (`i18n/hu.po`) for the server actions and the relink cron.
