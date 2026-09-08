import { app } from "../../scripts/app.js";

// Remove old selection values before LiteGraph assigns widgets by position.
export function migrateWidgetValues(node) {
    if (!node.type?.startsWith("ComfyUI-Nanobanana Nano Banana")) return;
    const values = node.widgets_values;
    if (!Array.isArray(values)) return;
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
