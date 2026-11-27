const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { test } = require("node:test");

const script = fs.readFileSync(path.join(__dirname, "../web/shot-motion.js"), "utf8");
const motion = vm.runInNewContext(script + "\nShotMotion");
const objects = [{label:"工单", kind:"ticket", initial:.2}, {label:"回执", kind:"envelope"}];
const first = {start:0, end:2, direction:{scene:"收发", layout:"compare", objects, beats:[
  {target:0, op:"progress", at:0, until:.5, value:.55},
  {target:0, op:"block", at:.5, until:1},
  {target:1, op:"return", at:.5, until:1}
]}};
const second = {start:2, end:3.5, direction:{scene:"收发", layout:"compare", objects, beats:[
  {target:0, op:"complete", at:.25, until:.75}
]}};

test("a blocked ticket holds its exact progress while the other object returns", () => {
  const tickets = first.direction.beats.filter(b => b.target === 0);
  const receipts = first.direction.beats.filter(b => b.target === 1);
  assert.equal(motion.stateAt(tickets, .65, .2).fill, .55);
  assert.equal(motion.stateAt(tickets, .85, .2).flag, "blocked");
  assert.ok(motion.stateAt(receipts, .85).x < motion.stateAt(receipts, .65).x);
});
test("adjacent scenes carry object state, including when seeking backwards", () => {
  const shots = [first, second];
  const timeline = motion.timeline(shots, 1);
  const ticket = timeline.plan.beats.filter(b => b.target === 0);
  const state = time => motion.stateAt(ticket, time/timeline.end, .2);
  const cold = state(2.1);
  assert.equal(cold.fill, .55);
  assert.equal(state(3.4).fill, 1);
  assert.deepEqual(state(2.1), cold);
  assert.deepEqual(timeline.plan.beats, motion.timeline(shots, 0).plan.beats);
  const changed = {...second, direction:{...second.direction, scene:"别处"}};
  assert.equal(motion.timeline([first, changed], 1).start, 2);
});
