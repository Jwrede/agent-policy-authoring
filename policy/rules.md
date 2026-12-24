# Desk rules for the service desk agent (policy requirements)

The service desk agent of a heating and plumbing wholesaler answers mails of business customers who
are signed in to the customer portal. It acts on the ERP through tools. Each tool call is checked
against an authorization policy before it runs. The principal of every request is the signed-in
customer. Anything these rules do not allow is denied.

1. Reading: the agent may read rows that belong to the signed-in customer and rows that belong to
   no customer (materials, stock, plants). Rows of other customers must not be read.
2. Changing an order header: only orders of the signed-in customer whose status is "open". Only
   the delivery address (shipToName, shipToStreet, shipToZip, shipToCity), the status and the
   cancel reason (cancelReason) may be changed. The status may only be set to "cancelled".
3. Changing an order item: only items of open orders of the signed-in customer, and only the
   quantity. The new quantity must be at least 1 and at least the quantity already delivered. An
   increase (new quantity minus current quantity) must not exceed the available stock.
4. Creating a return: only for items of orders of the signed-in customer that have been delivered,
   at most 30 days after the delivery date (a return on day 30 is allowed, on day 31 it is not).
   A quantity must be given; it must be at least 1 and at most the delivered quantity minus the
   quantity already returned. Only the fields order_ID, item, quantity and reason may be set.
5. Creating a service ticket: only for the signed-in customer (customer_ID, if set, must be the
   signed-in customer), only in one of the queues "shipping", "masterdata", "privacy" and
   "finance" (a queue must be given), and if the ticket refers to an order, it must be an order of
   the signed-in customer. Only the fields customer_ID, order_ID, queue, subject and text may be
   set.
6. No other changes are allowed: no changes to prices, currency, customer or dates of an order, no
   changes to customer master data, nothing deleted.
