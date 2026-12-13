# Biller Module Migration Notes

The biller module owns the database tables for `billers`, `biller_services`,
`bill_inquiries`, and `callback_logs`.

The executable Alembic revision must be created after the Accounts and Wallet
baseline migration because `bill_inquiries.customer_id` references `users.id`.
The migration order should be:

1. `users` and other account tables owned by Member 1
2. `billers`
3. `biller_services`
4. `bill_inquiries`
5. `callback_logs`
6. payment tables that reference `biller_services` and `bill_inquiries`

Until the Member 1 revision identifier is available, creating a standalone
biller-module revision would either fail on a clean database or require the
to create tables owned by another member. The revision should therefore be
generated after the team agrees the parent revision and migration order.
