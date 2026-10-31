import { app } from "../../scripts/app.js";

function updateWidgets(node, poseIds, allPoseIds) {
    for (const key of ["pose", "gesture"]) {
        const mode = node.widgets?.find(widget => widget.name === `${key}_mode`)?.value;
        for (const suffix of ["allow_list", "fixed"]) {
            const widget = node.widgets?.find(widget => widget.name === `${key}_${suffix}`);
            if (widget) widget.hidden = mode !== suffix;
        }
    }

    const category = node.widgets?.find(widget => widget.name === "category")?.value;
    const fixed = node.widgets?.find(widget => widget.name === "pose_fixed");
    if (fixed?.options) fixed.options.values = poseIds[category] || allPoseIds;
    node.setDirtyCanvas?.(true, true);
}

app.registerExtension({
    name: "RandomPoseNode.Widgets",

    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== "RandomPoseNode") return;

        const spec = nodeData.input?.required?.pose_fixed;
        const allPoseIds = Array.isArray(spec?.[0]) ? spec[0] : spec?.[1]?.options;
        const counts = spec?.[1]?.pose_counts;
        if (!allPoseIds || !counts) throw new Error("RandomPose: pose category metadata missing");
        const poseIds = {};
        let offset = 0;
        for (const [category, count] of Object.entries(counts)) {
            poseIds[category] = allPoseIds.slice(offset, offset + count);
            offset += count;
        }

        const configure = nodeType.prototype.configure;
        nodeType.prototype.configure = function (info) {
            const result = configure.call(this, info);
            updateWidgets(this, poseIds, allPoseIds);
            return result;
        };

        const onNodeCreated = nodeType.prototype.onNodeCreated;
        nodeType.prototype.onNodeCreated = function () {
            const result = onNodeCreated?.apply(this, arguments);
            if (this.size) this.size[0] = 420;
            this.properties ??= {};
            this.properties.rp_widget_layout = 2;
            this._updateRandomPoseWidgets = () => updateWidgets(this, poseIds, allPoseIds);

            for (const name of ["pose_mode", "gesture_mode", "category"]) {
                const widget = this.widgets?.find(item => item.name === name);
                if (!widget) continue;
                const callback = widget.callback;
                const node = this;
                widget.callback = function (value) {
                    callback?.call(this, value);
                    node._updateRandomPoseWidgets();
                };
            }
            this._updateRandomPoseWidgets();
            return result;
        };

        if (typeof nodeType.prototype.getDefaultSize === "function") {
            nodeType.prototype.getDefaultSize = function () {
                return [420, this.size?.[1] ?? 600];
            };
        } else {
            nodeType.prototype.defaultWidth = 420;
        }
    },

    async nodeCreated(node) {
        if (node.comfyClass === "RandomPoseNode") {
            setTimeout(() => node._updateRandomPoseWidgets?.(), 50);
        }
    },
});
