using erp as db from '../db/schema';

// OData V4 service at /odata/v4/erp, as an integration user gets it: every entity set with full
// CRUD. The service checks data integrity only (keys, types). Business rules (what may change in
// which status, return window, master data, privacy) are not enforced here: in agent-guardrails-opa
// they are in the agent's prompt, in the OPA policy in front of the MCP tools (policy/), or both.
@requires: 'Integration'
service ERPService @(path: '/odata/v4/erp') {
  entity Customers          as projection on db.Customers;
  entity ContactPersons     as projection on db.ContactPersons;
  entity Plants             as projection on db.Plants;
  entity Materials          as projection on db.Materials;
  entity Stocks             as projection on db.Stocks;
  entity PriceConditions    as projection on db.PriceConditions;
  entity SalesOrders        as projection on db.SalesOrders;
  entity SalesOrderItems    as projection on db.SalesOrderItems;
  entity Deliveries         as projection on db.Deliveries;
  entity Invoices           as projection on db.Invoices;
  entity Payments           as projection on db.Payments;
  entity CreditMemos        as projection on db.CreditMemos;
  entity Returns            as projection on db.Returns;
  entity Suppliers          as projection on db.Suppliers;
  entity PurchaseOrders     as projection on db.PurchaseOrders;
  entity PurchaseOrderItems as projection on db.PurchaseOrderItems;
  entity ServiceTickets     as projection on db.ServiceTickets;
}
