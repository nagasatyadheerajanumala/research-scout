import test from "node:test";
import assert from "node:assert/strict";
import { initialState, advance } from "../server/agent.mjs";

test("the live planner's incomplete site filters never reach paid search", async () => {
  const question =
    "When should a startup use hybrid search instead of vector-only search?";
  const state = initialState(question);
  await advance(state, async () => ({
    data: {
      subquestions: [question],
      query: "site:docs OR site:learn OR site:developers hybrid search",
    },
    usage: {},
    cost: 0,
  }));
  await advance(state, async (stage, instructions, data) => {
    assert.equal(stage, "search");
    assert.equal(data.query, question);
    return { data: { sources: [], queries: [data.query] }, usage: {}, cost: 0 };
  });
});

test("complete domain restrictions remain valid search queries", async () => {
  const state = initialState("How does Elasticsearch hybrid search work?");
  const query = "site:elastic.co/docs hybrid search";
  await advance(state, async () => ({
    data: { subquestions: [state.question], query },
    usage: {},
    cost: 0,
  }));
  assert.equal(state.query, query);
});
