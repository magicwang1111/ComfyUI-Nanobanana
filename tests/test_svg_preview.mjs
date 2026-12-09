import fs from 'node:fs';
import assert from 'node:assert/strict';
let extension;
globalThis.svgTestApp = {registerExtension(value) {extension = value;}};
globalThis.svgTestApi = {apiURL: path => path};
globalThis.document = {createElement(tag) {return {tag,style:{},children:[],append(...children) {this.children.push(...children);},replaceChildren() {this.children=[];this.textContent='';}};}};
const source=fs.readFileSync(new URL('../web/saveSVG.js',import.meta.url),'utf8')
    .replace('import { app } from "../../scripts/app.js";','const app = globalThis.svgTestApp;')
    .replace('import { api } from "../../scripts/api.js";','const api = globalThis.svgTestApi;');
await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
class Node {
    constructor() {this.size=[310,350];this.widgets=[];}
    addDOMWidget(name,type,element) {const widget={name,element};this.widgets.push(widget);return widget;}
    computeSize() {return [310,350];}
    setSize(size) {this.size=size;}
    setDirtyCanvas() {}
}
extension.beforeRegisterNodeDef(Node,{name:'ComfyUI-Nanobanana Nano Banana 3 Save SVG'});
const node = new Node();
node.onNodeCreated();
const file={filename:'poster & title.svg',subfolder:'2026-12-09/user/nanobanana3',type:'output'};
node.onExecuted({nanobanana_saved_svg:[file]});
const panel=node.widgets[0].element;
assert.equal(node.widgets.length,1);
assert.equal(node.widgets[0].serialize,false);
assert.match(panel.children[0].textContent,/已保存/);
const link=panel.children[1];
assert.equal(new URL(link.href,'http://localhost').searchParams.get('filename'),file.filename);
assert.equal(new URL(link.href,'http://localhost').searchParams.get('subfolder'),file.subfolder);
assert.equal(link.download,file.filename);
assert.equal(panel.children[2].tag,'img');
assert.equal(panel.children[2].src,link.href);
node.onExecuted({nanobanana_saved_svg:[]});
assert.equal(panel.children.length,0);
assert.match(panel.textContent,/没有 SVG/);
console.log('SVG preview, download URL, readonly widget and empty-result checks passed');
