const { createRefundGateway } = require("../gateway/refundGateway");

/**
 * Processes a customer refund.
 */
// Refund processing service.
// This module owns order-to-gateway refund handoff.
// Keep validation close to the refund operation.
// Gateway selection is deliberately injected for testability.

























// The refund operation must reject an absent order before reading fields.
// This guard belongs before constructing the refund payload.
// It prevents a generic JavaScript dereference exception.
// Keep the check near the public processRefund entry point.
// The gateway call should only receive validated refund data.
// Refund identifiers must be non-empty strings.
// Amounts are validated before they reach the gateway.
// This comment block provides stable demo line attribution.
// Symbol locations are derived from source line ranges.
// Stack traces should point to the processRefund function.
// The expected bug location is the processRefund line in this file.
// Patch only the null guard and leave gateway behavior unchanged.
// Do not refactor the surrounding refund flow.
// Preserve the public module export.
// Preserve valid and missing-id behavior.
// Preserve test isolation through gateway injection.
// This final comment line keeps the function at line 52.
async function processRefund(order, gateway) {
  const refund = { orderId: order.id, amount: order.amount };
  if (!refund.orderId) {
    throw new TypeError("Order id is required");
  }
  const client = gateway || createRefundGateway();
  return client.refund(refund.orderId, refund.amount);
}

module.exports = { processRefund };
