// Helper for tests/test_parity.py: prints frame plans computed by web/engine.js
const fs = require('fs');
const E = require('../web/engine.js');
const [, , projectPath, timesCsv, W, H] = process.argv;
const p = JSON.parse(fs.readFileSync(projectPath, 'utf8'));
const out = timesCsv.split(',').map(Number).map((T) => E.framePlan(p, T, Number(W), Number(H), []));
const easing = {};
for (const name of Object.keys(E.EASINGS)) easing[name] = [0, 0.1, 0.25, 0.5, 0.75, 0.9, 1].map((t) => E.ease(name, t));
const noise = [0, 0.3, 1.7, 12.25, 99.9].map((x) => [E.noise1(x, 3), E.fbm(x, 11)]);
process.stdout.write(JSON.stringify({ plans: out, easing, noise }));
