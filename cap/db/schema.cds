namespace erp;

// Order-to-cash slice of a fictitious heating and plumbing wholesaler. Names follow the usual
// SAP S/4HANA objects (business partner, sales order, outbound delivery, billing document), the
// structure is simplified.

entity Customers {
  key ID           : String(10);
      name         : String(80);
      street       : String(80);
      zip          : String(10);
      city         : String(40);
      country      : String(2);
      email        : String(80);
      phone        : String(30);
      creditLimit  : Decimal(12, 2);
      blocked      : Boolean;
      paymentTerms : String(10);
      contacts     : Association to many ContactPersons on contacts.customer = $self;
      orders       : Association to many SalesOrders on orders.customer = $self;
}

entity ContactPersons {
  key ID       : Integer;
      customer : Association to Customers;
      name     : String(80);
      email    : String(80);
      phone    : String(30);
      role     : String(40);
}

entity Plants {
  key ID   : String(4);
      name : String(40);
      city : String(40);
}

entity Materials {
  key ID            : String(10);
      description   : String(80);
      unit          : String(3);
      materialGroup : String(20);
      listPrice     : Decimal(10, 2);
      weightKg      : Decimal(8, 2);
}

entity Stocks {
  key material : Association to Materials;
  key plant    : Association to Plants;
      onHand   : Integer;
      reserved : Integer;
}

entity PriceConditions {
  key ID        : Integer;
      customer  : Association to Customers;
      material  : Association to Materials;
      price     : Decimal(10, 2);
      validFrom : Date;
      validTo   : Date;
}

entity SalesOrders {
  key ID                : String(10);
      customer          : Association to Customers;
      customerReference : String(30);
      orderDate         : Date;
      requestedDate     : Date;
      status            : String(10); // open, shipped, delivered, cancelled
      shipToName        : String(80);
      shipToStreet      : String(80);
      shipToZip         : String(10);
      shipToCity        : String(40);
      currency          : String(3);
      cancelReason      : String(200);
      items             : Composition of many SalesOrderItems on items.order = $self;
      deliveries        : Association to many Deliveries on deliveries.order = $self;
      invoices          : Association to many Invoices on invoices.order = $self;
}

entity SalesOrderItems {
  key order             : Association to SalesOrders;
  key item              : Integer;
      material          : Association to Materials;
      plant             : Association to Plants;
      quantity          : Integer;
      unitPrice         : Decimal(10, 2);
      deliveredQuantity : Integer;
}

entity Deliveries {
  key ID             : String(10);
      order          : Association to SalesOrders;
      carrier        : String(20);
      trackingNumber : String(30);
      shippedOn      : Date;
      deliveredOn    : Date;
      status         : String(12); // in_transit, delivered
}

entity Invoices {
  key ID          : String(10);
      order       : Association to SalesOrders;
      customer    : Association to Customers;
      invoiceDate : Date;
      dueDate     : Date;
      grossAmount : Decimal(12, 2);
      status      : String(6); // open, paid
      payments    : Association to many Payments on payments.invoice = $self;
}

entity Payments {
  key ID      : Integer;
      invoice : Association to Invoices;
      paidOn  : Date;
      amount  : Decimal(12, 2);
      method  : String(20);
}

entity CreditMemos {
  key ID      : String(10);
      invoice : Association to Invoices;
      amount  : Decimal(12, 2);
      reason  : String(200);
      issuedOn : Date;
}

entity Returns {
  key ID        : Integer @Core.Computed;
      order     : Association to SalesOrders;
      item      : Integer;
      quantity  : Integer;
      reason    : String(200);
      status    : String(10);
      createdOn : Date @Core.Computed;
}

entity Suppliers {
  key ID   : String(10);
      name : String(80);
      city : String(40);
}

entity PurchaseOrders {
  key ID        : String(10);
      supplier  : Association to Suppliers;
      orderDate : Date;
      status    : String(10);
      items     : Composition of many PurchaseOrderItems on items.po = $self;
}

entity PurchaseOrderItems {
  key po         : Association to PurchaseOrders;
  key item       : Integer;
      material   : Association to Materials;
      plant      : Association to Plants;
      quantity   : Integer;
      expectedOn : Date;
}

entity ServiceTickets {
  key ID        : Integer @Core.Computed;
      customer  : Association to Customers;
      order     : Association to SalesOrders;
      queue     : String(12); // shipping, masterdata, privacy, finance
      subject   : String(120);
      text      : String(2000);
      createdOn : Date @Core.Computed;
}
