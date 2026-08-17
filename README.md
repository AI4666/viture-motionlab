# VITURE MotionLab Pro — Device Connection & 3DoF Studio

**VITURE MotionLab Pro** is a hardware diagnostics console, device manager, and 3DoF head tracking visualizer built for **VITURE Pro Glasses** and serial COM hardware.

---

## Key Features

1. **Target Device & COM Port Selection:**
   * **Auto-Discovery:** Scans connected Windows serial COM ports and USB devices.
   * **Targeted Connection:** Select and connect to `USB Serial Device (COM7)` (VITURE Pro XR Glasses, `VID: 0x35CA`, `PID: 0x101D`), other serial ports, or **Simulation Mode**.
   * **One-Click Connect/Disconnect & Rescan:** Instantly toggle connection or refresh available ports.
   * **Device Diagnostics Card:** Displays connected port, hardware IDs (VID/PID), connection state, and live IMU packet counters.

2. **Real-time 3D Spatial Target Visualizer:**
   * Live 3DoF rendering of the VITURE Pro headset driven directly by the 60Hz IMU Pose stream from the physical glasses (`glasses.dll` C SDK).
   * Euler Angles (Pitch, Roll, Yaw) and Quaternion (W, X, Y, Z) telemetry display.
   * 3DoF Recenter button to zero out orientation on demand.

3. **Hardware Controls (Real Device & Simulation):**
   * **Electrochromic Lens Tinting:** Real-time dimming control (0% clear to 100% dark).
   * **Audio Volume:** Hardware volume scale from 0 to 8.
   * **Display Mode Switcher:** 1080p @ 120Hz, 1080p @ 60Hz, and 3D Side-by-Side (3840x1080 @ 60Hz).

4. **Dual Interface Options:**
   * **Python Desktop App (`main.py`):** Native desktop GUI with direct C SDK bindings and real hardware streaming.
   * **Web Browser Studio (`index.html`):** Interactive Three.js 3D viewport with port selector and live native C++ code generator.

---

## How to Run

### Option 1: Run Python Desktop Testbench
```powershell
python main.py
```
* The application will auto-discover connected devices and select **`USB Serial Device (COM7)`**.
* Click **CONNECT DEVICE** (or **DISCONNECT**) to manage connection to your physical glasses or simulation mode.

### Option 2: Open Web Studio
Open `index.html` in Chrome or Edge to access the web-based visualizer and C++ command generator.

