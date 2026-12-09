import { app } from "../../scripts/app.js";

// Remove old selection values before LiteGraph assigns widgets by position.
export function migrateWidgetValues(node) {
    if (!node.type?.startsWith("ComfyUI-Nanobanana Nano Banana")) return;
    const values = node.widgets_values;
    if (!Array.isArray(values)) return;
    if (node.type === "ComfyUI-Nanobanana Nano Banana 3 Advanced") {
        for (const input of node.inputs ?? []) {
            if (input.name === "references") input.name = "references.reference_1";
        }
        if (typeof values[3] === "string" && /^\d+x\d+$/i.test(values[3])) {
            if (values[2] === "custom") {
                const [width, height] = values[3].toLowerCase().split("x").map(Number);
                const tiers = [1, 2, 4, 8];
                const nearest = tiers.reduce((a, b) => Math.abs(Math.log(width * height / (b * 1024) ** 2)) < Math.abs(Math.log(width * height / (a * 1024) ** 2)) ? b : a);
                values[2] = `${nearest}K`;
                const ratios = ["1:1", "1:4", "1:8", "2:3", "3:2", "3:4", "4:1", "4:3", "4:5", "5:4", "8:1", "9:16", "16:9", "21:9"];
                const distance = ratio => { const [w, h] = ratio.split(":").map(Number); return Math.abs(Math.log((w / h) / (width / height))); };
                values[4] = ratios.reduce((a, b) => distance(b) < distance(a) ? b : a);
            }
            values.splice(3, 1);
        }
        return;
    }
    const responseIndex = values.findIndex((value, index) => index >= 3 && (value === "IMAGE" || value === "IMAGE+TEXT"));
    if (responseIndex < 0) return;
    const sourceIndex = responseIndex + 1;
    if (["configured", "google_official", "vapeur", "aihubmix"].includes(values[sourceIndex])) {
        values.splice(sourceIndex, 1);
    }
    // In older workflows model_override follows system_prompt; parallel_requests is numeric.
    const overrideIndex = responseIndex + 2;
    if (typeof values[overrideIndex] === "string" && !["1K", "2K", "4K"].includes(values[overrideIndex])) {
        values.splice(overrideIndex, 1);
    }
}

app.registerExtension({
    name: "ComfyUI-Nanobanana.WorkflowMigration",
    beforeConfigureGraph(graphData) {
        for (const node of graphData.nodes ?? []) migrateWidgetValues(node);
    },
});
