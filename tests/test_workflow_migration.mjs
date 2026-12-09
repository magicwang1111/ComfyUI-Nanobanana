import fs from 'node:fs';
import assert from 'node:assert/strict';
const source = fs.readFileSync(new URL('../web/workflow_migration.js', import.meta.url), 'utf8').replace('import { app } from "../../scripts/app.js";', 'const app = { registerExtension() {} };');
const { migrateWidgetValues } = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
const type = 'ComfyUI-Nanobanana Nano Banana Pro';
const advancedType = 'ComfyUI-Nanobanana Nano Banana 3 Advanced';
const oldReference = {type: advancedType, widgets_values: [], inputs: [{name:'images',link:1},{name:'references',link:2},{name:'mask',link:3}]};
migrateWidgetValues(oldReference);
assert.deepEqual(oldReference.inputs, [{name:'images',link:1},{name:'references.reference_1',link:2},{name:'mask',link:3}]);
const advancedOld = {type: advancedType, widgets_values: ['generate_edit', 'prompt', '2K', '1536x1024', '16:9', 'AUTO', 'medium', 42, 'fixed', true, false, 4, 'off']};
migrateWidgetValues(advancedOld);
assert.deepEqual(advancedOld.widgets_values, ['generate_edit', 'prompt', '2K', '16:9', 'AUTO', 'medium', 42, 'fixed', true, false, 4, 'off']);
const customOld = {type: advancedType, widgets_values: ['generate_edit', 'prompt', 'custom', '1536x1024', 'auto', 'AUTO']};
migrateWidgetValues(customOld);
assert.deepEqual(customOld.widgets_values, ['generate_edit', 'prompt', '1K', '3:2', 'AUTO']);
migrateWidgetValues(customOld);
assert.deepEqual(customOld.widgets_values, ['generate_edit', 'prompt', '1K', '3:2', 'AUTO']);
const expected = ['prompt', 42, 'randomize', 'auto', 'IMAGE+TEXT', 'system', 1, '2K', 'high'];
for (const provider of ['configured', 'google_official', 'vapeur', 'aihubmix']) {
    const node = { type, widgets_values: ['prompt', 42, 'randomize', 'auto', 'IMAGE+TEXT', provider, 'system', 'alias', 1, '2K', 'high'] };
    migrateWidgetValues(node);
    assert.deepEqual(node.widgets_values, expected);
    migrateWidgetValues(node);
    assert.deepEqual(node.widgets_values, expected);
}
for (const file of fs.readdirSync(new URL('../examples/', import.meta.url)).filter(n => n.endsWith('.json'))) {
    const graph = JSON.parse(fs.readFileSync(new URL(`../examples/${file}`, import.meta.url), 'utf8'));
    for (const node of graph.nodes) {
        const before = structuredClone(node);
        migrateWidgetValues(node);
        assert.deepEqual(node, before);
    }
}
console.log('Workflow migration checks passed');

const literalPrompt = { type, widgets_values: ['IMAGE', 42, 'randomize', 'auto', 'IMAGE+TEXT', 'configured', 'system', '', 1, '2K', 'high'] };
migrateWidgetValues(literalPrompt);
assert.deepEqual(literalPrompt.widgets_values, ['IMAGE', ...expected.slice(1)]);
