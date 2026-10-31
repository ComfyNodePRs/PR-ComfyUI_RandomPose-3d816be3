const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

let extension;
const source = fs.readFileSync('js/random_pose_node.js', 'utf8')
    .replace('import { app } from "../../scripts/app.js";', '');
vm.runInNewContext(source, {
    app: { registerExtension(value) { extension = value; } },
    setTimeout(callback) { callback(); },
});

async function check() {
    class Node {
        constructor() {
            this.comfyClass = 'RandomPoseNode';
            this.size = [200, 500];
            this.widgets = ['category', 'pose_mode', 'pose_allow_list', 'pose_fixed',
                'gesture_mode', 'gesture_allow_list', 'gesture_fixed'].map(name => ({
                name, value: 'random', options: { values: ['a_1', 'a_2', 'b_1'] },
            }));
        }
        configure(info) { this.restored = info; }
    }
    await extension.beforeRegisterNodeDef(Node, { name: 'RandomPoseNode', input: { required: {
        pose_fixed: [['a_1', 'a_2', 'b_1'], { pose_counts: { a: 2, b: 1 } }],
    } } });
    const node = new Node();
    node.onNodeCreated();
    assert.equal(node.size[0], 420);
    assert.equal(node.properties.rp_widget_layout, 2);
    const widget = name => node.widgets.find(item => item.name === name);
    assert.equal(widget('pose_fixed').hidden, true);
    assert.equal(widget('pose_allow_list').hidden, true);
    widget('pose_fixed').value = 'b_1';
    widget('pose_mode').value = 'fixed';
    widget('pose_mode').callback('fixed');
    widget('category').value = 'a';
    widget('category').callback('a');
    assert.deepEqual(Array.from(widget('pose_fixed').options.values), ['a_1', 'a_2']);
    assert.equal(widget('pose_fixed').value, 'b_1');
    assert.equal(widget('pose_fixed').hidden, false);
    assert.equal(widget('pose_fixed').serialize, undefined);
    widget('gesture_mode').value = 'allow_list';
    widget('gesture_mode').callback('allow_list');
    assert.equal(widget('gesture_allow_list').hidden, false);
    assert.equal(widget('gesture_fixed').hidden, true);
    widget('category').value = 'group:test';
    widget('category').callback('group:test');
    assert.deepEqual(Array.from(widget('pose_fixed').options.values), ['a_1', 'a_2', 'b_1']);
    node.configure({ widgets_values: ['saved'] });
    assert.deepEqual(Array.from(node.restored.widgets_values), ['saved']);
    await extension.nodeCreated(node);
    assert.equal(widget('pose_fixed').hidden, false);
}

check().catch(error => { console.error(error); process.exitCode = 1; });
