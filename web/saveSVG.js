import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

function panelFor(node) {
    if (node._nanobananaSVGPanel) return node._nanobananaSVGPanel;
    const panel = document.createElement("div");
    panel.style.cssText = "padding:10px;white-space:normal;overflow-wrap:anywhere;overflow:auto;font-size:13px;color:var(--input-text);";
    panel.textContent = "等待 SVG 输出；文件生成后会显示下载入口。";
    const widget = node.addDOMWidget("saved_svg", "NANOBANANA_SVG", panel, {
        getValue: () => "", setValue: () => {},
    });
    widget.serialize = false;
    widget.serializeValue = () => undefined;
    widget.computeSize = (width) => [width, 280];
    node._nanobananaSVGPanel = panel;
    return panel;
}

app.registerExtension({
    name: "ComfyUI-Nanobanana.SavedSVG",
    beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== "ComfyUI-Nanobanana Nano Banana 3 Save SVG") return;
        const created = nodeType.prototype.onNodeCreated;
        nodeType.prototype.onNodeCreated = function () {
            created?.apply(this, arguments);
            panelFor(this);
        };
        const executed = nodeType.prototype.onExecuted;
        nodeType.prototype.onExecuted = function (message) {
            executed?.apply(this, arguments);
            if (!Array.isArray(message?.nanobanana_saved_svg)) return;
            const panel = panelFor(this);
            panel.replaceChildren();
            if (!message.nanobanana_saved_svg.length) {
                panel.textContent = "本次没有 SVG 文件；非 SVG 模式会自动跳过。";
            }
            for (const file of message.nanobanana_saved_svg) {
                const status = document.createElement("div");
                status.textContent = `已保存：output/${file.subfolder}/${file.filename}`;
                const link = document.createElement("a");
                link.textContent = "下载 SVG 文件";
                link.href = api.apiURL(`/view?${new URLSearchParams({filename: file.filename, subfolder: file.subfolder, type: "output"})}`);
                link.download = file.filename;
                link.style.cssText = "display:block;margin-top:8px;color:#70b8ff;text-decoration:underline;";
                const preview = document.createElement("img");
                preview.src = link.href;
                preview.alt = "SVG 预览";
                preview.style.cssText = "display:block;width:100%;height:180px;object-fit:contain;margin-top:8px;";
                preview.onerror = () => { preview.hidden = true; link.textContent = "预览不可用，点击下载 SVG 文件"; };
                panel.append(status, link, preview);
            }
            const size = this.computeSize();
            this.setSize([Math.max(this.size[0], 310), Math.max(this.size[1], size[1])]);
            this.setDirtyCanvas(true, true);
        };
    },
});
