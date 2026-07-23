import DeviceDiscovery from "@SignalRGB/DeviceDiscovery";

export function Name() { return "Redragon K552 RGB"; }
export function Version() { return "1.4.1"; }
export function Type() { return "hid"; }
export function VendorId() { return 0x1209; }
export function ProductId() { return [0x5552]; }
export function Publisher() { return "WhirlwindFx"; }
export function Documentation() { return "troubleshooting/redragon"; }
export function Size() { return [17, 6]; }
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
    device.setSize([17, 6]);
    device.setControllableLeds(vLedNames, vLedPositions);
    device.setImageFromUrl(ImageUrl());
    device.log("[REDRAGON K552] Plugin v1.4.1 inicializado! (Column-Corrected TKL com Swap)");
}

export function Render() {
    sendColors();
}

export function Shutdown(SystemSuspending) {
    const color = SystemSuspending ? "#000000" : shutdownColor;
    sendColors(color);
}

function sendColors(overrideColor) {
    // 306 bytes = 6 rows x 3 channels (GRB) x 17 cols (51 bytes per row)
    const data = new Array(306).fill(0);

    for (let iIdx = 0; iIdx < vLedPositions.length; iIdx++) {
        const x = vLedPositions[iIdx][0]; // col (0-16)
        const y = vLedPositions[iIdx][1]; // row (0-5)
        let color;

        if (overrideColor) {
            color = hexToRgb(overrideColor);
        } else if (typeof LightingMode !== "undefined" && LightingMode === "Forced") {
            color = hexToRgb(forcedColor);
        } else {
            color = device.color(x, y);
        }

        let r = color[0];
        let g = color[1];
        let b = color[2];

        // Calculate base index using the matrix coordinate (iIdx), not the visual canvas coordinate (x, y)
        const hardware_row = Math.floor(iIdx / 17);
        const hardware_col = iIdx % 17;
        const base = hardware_row * 51 + hardware_col;
        
        data[base]        = g; // G sink
        data[base + 17]   = r; // R sink
        data[base + 34]   = b; // B sink
    }

    sendReport(data);
}

function sendReport(data) {
    const report = [0x08].concat(data);

    if (typeof device.write === "function") {
        device.write(report, report.length);
    } else {
        device.log("ERRO: SignalRGB não disponibiliza write() para este dispositivo!");
    }
}

function hexToRgb(hex) {
    const result = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex);
    return result ? [parseInt(result[1], 16), parseInt(result[2], 16), parseInt(result[3], 16)] : [0, 0, 0];
}

// -----------------------------------------------------------------------------
// Redragon K552 TKL Full 6-Row x 17-Column Layout
// -----------------------------------------------------------------------------

const vLedNames = [
    // Row 0 — cols 0-16 (17 keys)
    "Esc", "Esc 2", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12", "Print Screen", "Scroll Lock", "Pause",
    // Row 1 — cols 0-16 (17 keys)
    "Tilde", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "Minus", "Equals", "Backspace", "Insert", "Home", "PgUp",
    // Row 2 — cols 0-16 (17 keys)
    "Tab", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "Left Bracket", "Right Bracket", "ISO #", "Del", "End", "PgDn",
    // Row 3 — cols 0-16 (17 keys)
    "CapsLock", "A", "S", "D", "F", "G", "H", "J", "K", "L", "Semicolon", "Quote", "Non-US #", "Enter", "R3C14", "R3C15", "R3C16",
    // Row 4 — cols 0-16 (17 keys)
    "Left Shift", "Z", "X", "C", "V", "B", "N", "M", ",", ".", "Forward Slash", "ISO <", "ABNT2_/", "Right Shift", "Up Arrow", "R4C15", "R4C16",
    // Row 5 — cols 0-16 (17 keys)
    "Left Ctrl", "Left Win", "Left Alt", "No_Key_5_3", "No_Key_5_4", "Space", "No_Key_5_6", "No_Key_5_7", "Right Alt", "Fn", "Menu", "No_Key_5_11", "No_Key_5_12", "Right Ctrl", "Left Arrow", "Down Arrow", "Right Arrow"
];

const vLedPositions = [
    // Row 0
    [0,0], [1,0], [2,0], [3,0], [4,0], [5,0], [6,0], [7,0], [8,0], [9,0], [10,0], [11,0], [12,0], [13,0], [14,0], [15,0], [16,0],
    // Row 1
    [0,1], [1,1], [2,1], [3,1], [4,1], [5,1], [6,1], [7,1], [8,1], [9,1], [10,1], [11,1], [12,1], [13,1], [14,1], [15,1], [16,1],
    // Row 2
    [0,2], [1,2], [2,2], [3,2], [4,2], [5,2], [6,2], [7,2], [8,2], [9,2], [10,2], [11,2], [12,2], [13,2], [14,2], [15,2], [16,2],
    // Row 3 (17 keys)
    [0,3], [1,3], [2,3], [3,3], [4,3], [5,3], [6,3], [7,3], [8,3], [9,3], [10,3], [11,3], [12,3], [13,3], [14,3], [15,3], [16,3],
    // Row 4 (17 keys - VISUAL REORDERING FOR ABNT2)
    // Hardware cols: LShift(0), Z(1), X(2), C(3), V(4), B(5), N(6), M(7), ,(8), .(9), ;:(10), \|(11), /?(12), RShift(13), Up(14)
    // Visual X pos :      0,    2,    3,    4,    5,    6,    7,    8,   9,   10,    11,     1,      12,       13,        14
    [0,4], [2,4], [3,4], [4,4], [5,4], [6,4], [7,4], [8,4], [9,4], [10,4], [11,4], [1,4], [12,4], [13,4], [14,4], [15,4], [16,4],
    // Row 5 (17 keys)
    [0,5], [1,5], [2,5], [3,5], [4,5], [5,5], [6,5], [7,5], [8,5], [9,5], [10,5], [11,5], [12,5], [13,5], [14,5], [15,5], [16,5]
];

