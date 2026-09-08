import fs from 'node:fs';
import assert from 'node:assert/strict';
let extension;
globalThis.costTestApp = { registerExtension(value) { extension = value; } };
globalThis.costTestWidgets = { STRING(node, name) { const widget = { name, inputEl: { style: {} } }; node.widgets.push(widget); return { widget }; } };
const source = fs.readFileSync(new URL('../web/generationCost.js', import.meta.url),'utf8').replace('import { app } from "../../scripts/app.js";', 'const app = globalThis.costTestApp;').replace('import { ComfyWidgets } from "../../scripts/widgets.js";', 'const ComfyWidgets = globalThis.costTestWidgets;');
await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
class Node { constructor() { this.widgets = []; this.size = [400,200]; } computeSize() { return [400,260]; } setSize(size) { this.size=size; } setDirtyCanvas() {} }
await extension.beforeRegisterNodeDef(Node,{name:'ComfyUI-Nanobanana Nano Banana Pro'});
const node = new Node();
node.onExecuted({nanobanana_cost:['本次费用（预估）：$0.134400']});
assert.equal(node.widgets.length,1);
assert.equal(node.widgets[0].serialize,false);
assert.equal(node.widgets[0].inputEl.readOnly,true);
node.onExecuted({nanobanana_cost:['本次费用（预估）：暂无此服务商/模型的价格配置']});
assert.equal(node.widgets.length,1);
assert.match(node.widgets[0].value,/暂无/);
assert.equal(node.size[1],260);
console.log('Cost widget checks passed');
