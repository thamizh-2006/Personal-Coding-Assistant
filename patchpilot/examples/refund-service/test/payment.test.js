const test = require("node:test");
const assert = require("node:assert/strict");
const { processRefund } = require("../src/services/payment");

test("refund succeeds for a valid order", async () => {
  const calls = [];
  await processRefund(
    { id: "order-123", amount: 25 },
    { refund: async (id, amount) => { calls.push([id, amount]); return { id }; } },
  );
  assert.deepEqual(calls, [["order-123", 25]]);
});

test("null order produces a clear validation error", async () => {
  await assert.rejects(
    () => processRefund(null, { refund: async () => ({}) }),
    /Order is required/,
  );
});

test("missing order id produces a clear validation error", async () => {
  await assert.rejects(
    () => processRefund(
      { id: null, amount: 25 },
      { refund: async () => ({}) },
    ),
    /Order id is required/,
  );
});
