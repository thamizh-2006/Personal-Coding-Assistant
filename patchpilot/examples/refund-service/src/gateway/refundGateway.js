function createRefundGateway() {
  return {
    refund(orderId, amount) {
      return Promise.resolve({ orderId, amount, status: "refunded" });
    },
  };
}

module.exports = { createRefundGateway };
