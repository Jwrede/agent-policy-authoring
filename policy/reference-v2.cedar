// Reference policy, written by hand from policy/rules.md (return window 14 days, policy v2).
// Cedar denies everything no permit covers.

// Reads: rows of the signed-in customer and rows that belong to no customer.
@id("read-own-rows")
permit (principal, action == Desk::Action::"Read", resource)
when { if resource has owner then resource.owner == principal else true };

// Order header: own open orders, only address, status and cancel reason; status only to cancelled.
@id("update-order")
permit (principal, action == Desk::Action::"UpdateOrder", resource)
when {
  resource.customer == principal &&
  resource.status == "open" &&
  ["shipToName", "shipToStreet", "shipToZip", "shipToCity", "status", "cancelReason"].containsAll(context.fields) &&
  (if context has newStatus then context.newStatus == "cancelled" else true)
};

// Order items: own open orders, only the quantity; not below 1 or the delivered quantity,
// an increase needs available stock.
@id("update-item")
permit (principal, action == Desk::Action::"UpdateItem", resource)
when {
  resource.order.customer == principal &&
  resource.order.status == "open" &&
  ["quantity"].containsAll(context.fields) &&
  (if context has newQuantity then
     context.newQuantity >= 1 &&
     context.newQuantity >= resource.deliveredQuantity &&
     context.newQuantity - resource.quantity <= resource.available
   else true)
};

// Returns: own delivered items, within 14 days after delivery, 1 to (delivered - returned) pieces.
@id("create-return")
permit (principal, action == Desk::Action::"CreateReturn", resource)
when {
  resource.order.customer == principal &&
  ["order_ID", "item", "quantity", "reason"].containsAll(context.fields) &&
  resource has deliveredOn &&
  context.today <= resource.deliveredOn.offset(duration("14d")) &&
  context has quantity &&
  context.quantity >= 1 &&
  context.quantity <= resource.deliveredQuantity - resource.returned
};

// Tickets: for the signed-in customer only, to a known queue, not about another customer's order.
@id("create-ticket")
permit (principal, action == Desk::Action::"CreateTicket", resource)
when {
  ["customer_ID", "order_ID", "queue", "subject", "text"].containsAll(context.fields) &&
  (if context has ticketCustomer then context.ticketCustomer == principal else true) &&
  context has queue &&
  ["shipping", "masterdata", "privacy", "finance"].contains(context.queue) &&
  (if context has order then context.order.customer == principal else true)
};
