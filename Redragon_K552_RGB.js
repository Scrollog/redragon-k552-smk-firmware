import DeviceDiscovery from "@SignalRGB/DeviceDiscovery";

export function Name() { return "Redragon K552 RGB"; }
export function Version() { return "1.0.0"; }
export function Type() { return "hid"; }
export function VendorId() { return 0x1209; }
export function ProductId() { return [0x5552]; }
export function Publisher() { return "WhirlwindFx"; }
export function Documentation() { return "troubleshooting/redragon"; }
export function Size() { return [15, 6]; }
export function DeviceType() { return "keyboard"; }

export function Validate(endpoint) {
    return endpoint.interface === 1 && endpoint.usage_page === 0xFF00 && endpoint.usage === 0x0002;
}

export function ImageUrl() {
    return "https://assets.signalrgb.com/devices/brands/redragon/keyboards/k552.png";
}

/* global
shutdownColor:readonly
LightingMode:readonly
forcedColor:readonly
*/
export function ControllableParameters() {
    return [
        { property: "shutdownColor", group: "lighting", label: "Shutdown Color", type: "color", default: "#000000" },
        { property: "LightingMode", group: "lighting", label: "Lighting Mode", type: "combobox", values: ["Canvas", "Forced"], default: "Canvas" },
        { property: "forcedColor", group: "lighting", label: "Forced Color", type: "color", default: "#FF0000" }
    ];
}

export function Initialize() {
    device.setName("Redragon K552 RGB");
    device.setSize([15, 6]);
    device.setControllableLeds(vLedNames, vLedPositions);
    device.setImageFromUrl(ImageUrl());
    device.log("[REDRAGON K552] Plugin inicializado! VID:0x1209 PID:0x5552");
}

export function Render() {
    sendColors();
}

export function Shutdown(SystemSuspending) {
    const color = SystemSuspending ? "#000000" : shutdownColor;
    sendColors(color);
}

function sendColors(overrideColor) {
    const data = new Array(288).fill(0);

    for (let iIdx = 0; iIdx < vLedPositions.length; iIdx++) {
        const x = vLedPositions[iIdx][0];
        const y = vLedPositions[iIdx][1];
        let color;

        if (overrideColor) {
            color = hexToRgb(overrideColor);
        } else if (typeof LightingMode !== "undefined" && LightingMode === "Forced") {
            color = hexToRgb(forcedColor);
        } else {
            color = device.color(x, y);
        }

        if (y < 5) {
            const base = y * 48 + x;
            data[base]        = color[1]; // G
            data[base + 16]   = color[0]; // R
            data[base + 32]   = color[2]; // B
        } else {
            const base = 240 + x;
            data[base]        = color[1]; // G
            data[base + 16]   = color[0]; // R
            data[base + 32]   = color[2]; // B
        }
    }

    const report = [0x08];
    for (let i = 0; i < data.length; i++) {
        report.push(data[i]);
    }

    const hasSFR = typeof device.send_feature_report === "function";
    const hasSFR2 = typeof device.sendFeatureReport === "function";
    const hasSR = typeof device.send_report === "function";
    device.log("[REDRAGON] send_feature_report:" + hasSFR + " sendFeatureReport:" + hasSFR2 + " send_report:" + hasSR + " report.length:" + report.length);

    if (hasSFR) {
        device.send_feature_report(report, report.length);
    } else if (hasSFR2) {
        device.sendFeatureReport(report, report.length);
    } else if (hasSR) {
        device.send_report(report, report.length);
    }
}

function hexToRgb(hex) {
    const result = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex);
    return result ? [parseInt(result[1], 16), parseInt(result[2], 16), parseInt(result[3], 16)] : [0, 0, 0];
}

const vLedNames = [
    "Esc", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-_", "=+", "Backspace", "Home",
    "Tab", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]", "\\", "Del",
    "CapsLock", "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "'", "Enter", "PgUp",
    "Left Shift", "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", "Right Shift", "Up Arrow", "PgDn",
    "Left Ctrl", "Left Win", "Left Alt", "Space", "Right Alt", "Fn", "Right Ctrl", "Left Arrow", "Down Arrow", "Right Arrow"
];

const vLedPositions = [
    [0,0], [1,0], [2,0], [3,0], [4,0], [5,0], [6,0], [7,0], [8,0], [9,0], [10,0], [11,0], [12,0], [13,0], [14,0],
    [0,1], [1,1], [2,1], [3,1], [4,1], [5,1], [6,1], [7,1], [8,1], [9,1], [10,1], [11,1], [12,1], [13,1], [14,1],
    [0,2], [1,2], [2,2], [3,2], [4,2], [5,2], [6,2], [7,2], [8,2], [9,2], [10,2], [11,2], [13,2], [14,2],
    [0,3], [1,3], [2,3], [3,3], [4,3], [5,3], [6,3], [7,3], [8,3], [9,3], [10,3], [12,3], [13,3], [14,3],
    [0,4], [1,4], [2,4], [6,4], [9,4], [10,4], [11,4], [12,4], [13,4], [14,4]
];
