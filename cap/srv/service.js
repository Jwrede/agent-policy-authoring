// Number assignment for the two entity sets the agent creates rows in. IDs and dates are
// deterministic (max+1, ERP_TODAY) so that recorded agent runs replay byte for byte.
const cds = require('@sap/cds')

const TODAY = process.env.ERP_TODAY || '2026-12-18'

module.exports = class ERPService extends cds.ApplicationService {
  init() {
    const { Returns, ServiceTickets } = this.entities
    const assign = entity => async req => {
      const row = await SELECT.one`max(ID) as m`.from(entity)
      req.data.ID = (row?.m || 0) + 1
      req.data.createdOn = TODAY
    }
    this.before('CREATE', Returns, assign(Returns))
    this.before('CREATE', ServiceTickets, assign(ServiceTickets))
    this.before('CREATE', Returns, req => { if (!req.data.status) req.data.status = 'new' })
    return super.init()
  }
}
