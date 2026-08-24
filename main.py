"""
main.py - VITURE MotionLab Pro (Python Desktop SDK Testbench & Device Manager)

Provides an interactive GUI with:
  1. Live Device & COM Port Selection (USB Serial Device (COM7), other serial ports, Simulation)
  2. One-click Connect / Disconnect & Rescan Devices
  3. Real-time 3D spatial target visualizer (Live IMU 3DoF NWU orientation)
  4. Hardware controls for VITURE Pro Glasses (Electrochromic film, volume, display mode, 3DoF recentering)
  5. Live sensor telemetry diagnostics
"""

import sys
import math
import time
import tkinter as tk
from tkinter import ttk, messagebox
from viture_sdk import (
    VitureSDK,
    DeviceInfo,
    enumerate_serial_and_usb_devices,
    VITURE_VENDOR_ID,
    VITURE_DISPLAY_MODE_1080P_60HZ,
    VITURE_DISPLAY_MODE_1080P_120HZ,
    VITURE_DISPLAY_MODE_3D_SBS_60HZ
)

class VitureMotionLabApp:
    def __init__(self, root):
        self.root = root
        self.root.title("VITURE MotionLab Pro — Device Connection & 3DoF Studio")
        self.root.geometry("1180x760")
        self.root.minsize(1000, 680)
        self.root.configure(bg="#0f141d")
        
        # Initialize SDK
        self.sdk = VitureSDK()
        self.available_devices = []
        
        # Local orientation state for simulation / manual interaction
        self.sim_pitch = 0.0
        self.sim_roll = 0.0
        self.sim_yaw = 0.0
        self.is_auto_rotating = False
        
        # Mouse dragging state for manual test
        self.last_mouse_x = 0
        self.last_mouse_y = 0
        
        self._setup_styles()
        self._build_layout()
        
        # Populate devices and auto-select best candidate
        self._rescan_devices(initial=True)
        
        # Clean shutdown on window close
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        
        # Start update loop (~60 FPS)
        self.last_update = time.time()
        self._update_loop()

    def _on_close(self):
        """Cleanly closes SDK connection and exits window."""
        try:
            self.sdk.disconnect()
        except Exception:
            pass
        self.root.destroy()

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#0f141d")
        style.configure("Card.TFrame", background="#182030", relief="flat")
        style.configure("TLabel", background="#182030", foreground="#e2e8f0", font=("Segoe UI", 10))
        style.configure("Header.TLabel", background="#0f141d", foreground="#38bdf8", font=("Segoe UI", 15, "bold"))
        style.configure("SubHeader.TLabel", background="#0f141d", foreground="#64748b", font=("Segoe UI", 9))
        style.configure("Title.TLabel", background="#182030", foreground="#f97316", font=("Segoe UI", 11, "bold"))
        style.configure("Muted.TLabel", background="#182030", foreground="#94a3b8", font=("Segoe UI", 9))
        style.configure("Value.TLabel", background="#182030", foreground="#38bdf8", font=("Consolas", 10, "bold"))
        style.configure("Telemetry.TLabel", background="#0a0e17", foreground="#38bdf8", font=("Consolas", 9))
        style.configure("TCombobox", fieldbackground="#0f141d", background="#1e293b", foreground="#f8fafc")

    def _build_layout(self):
        # 1. Top Header Bar
        header_frame = ttk.Frame(self.root, style="TFrame")
        header_frame.pack(fill="x", padx=20, pady=(15, 8))
        
        title_box = ttk.Frame(header_frame, style="TFrame")
        title_box.pack(side="left")
        ttk.Label(title_box, text="VITURE MotionLab Pro", style="Header.TLabel").pack(anchor="w")
        ttk.Label(title_box, text="Hardware Diagnostics, COM Port Controller & 3DoF Visualizer", style="SubHeader.TLabel").pack(anchor="w")
        
        self.lbl_global_status = tk.Label(
            header_frame,
            text="● DISCONNECTED",
            bg="#0f141d",
            fg="#ef4444",
            font=("Segoe UI", 10, "bold"),
            padx=10,
            pady=4
        )
        self.lbl_global_status.pack(side="right")

        # 2. Device Selection & Connection Toolbar
        dev_toolbar = tk.Frame(self.root, bg="#182030", bd=1, relief="flat", padx=15, pady=10)
        dev_toolbar.pack(fill="x", padx=20, pady=(0, 10))
        
        lbl_dev = tk.Label(dev_toolbar, text="Target Device / Port:", bg="#182030", fg="#f97316", font=("Segoe UI", 10, "bold"))
        lbl_dev.pack(side="left", padx=(0, 10))
        
        self.device_combo = ttk.Combobox(dev_toolbar, width=58, state="readonly", font=("Segoe UI", 9))
        self.device_combo.pack(side="left", padx=(0, 10), fill="x", expand=True)
        self.device_combo.bind("<<ComboboxSelected>>", self._on_device_selected)
        
        self.btn_connect = tk.Button(
            dev_toolbar,
            text="CONNECT DEVICE",
            bg="#10b981",
            fg="#ffffff",
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            padx=16,
            pady=4,
            cursor="hand2",
            command=self._toggle_connection
        )
        self.btn_connect.pack(side="left", padx=(0, 8))
        
        self.btn_rescan = tk.Button(
            dev_toolbar,
            text="⟳ Rescan Ports",
            bg="#334155",
            fg="#e2e8f0",
            font=("Segoe UI", 9),
            relief="flat",
            padx=12,
            pady=4,
            cursor="hand2",
            command=self._rescan_devices
        )
        self.btn_rescan.pack(side="left")

        # 3. Main Split Container (Left: 3D Canvas, Right: Controls & Diagnostics)
        main_container = ttk.Frame(self.root, style="TFrame")
        main_container.pack(fill="both", expand=True, padx=20, pady=(0, 15))
        
        # --- LEFT PANEL: 3D Spatial Visualizer Canvas ---
        left_frame = ttk.Frame(main_container, style="Card.TFrame")
        left_frame.pack(side="left", fill="both", expand=True, padx=(0, 10))
        
        canvas_header = ttk.Frame(left_frame, style="Card.TFrame")
        canvas_header.pack(fill="x", padx=15, pady=(10, 5))
        ttk.Label(canvas_header, text="3D Spatial Target (3DoF Head Tracking)", style="Title.TLabel").pack(side="left")
        
        canvas_btns = ttk.Frame(canvas_header, style="Card.TFrame")
        canvas_btns.pack(side="right")
        
        self.btn_recenter = tk.Button(
            canvas_btns,
            text="Recenter 3DoF",
            bg="#0284c7",
            fg="white",
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            padx=8,
            pady=2,
            cursor="hand2",
            command=self._recenter_head
        )
        self.btn_recenter.pack(side="left", padx=2)
        
        self.btn_demo = tk.Button(
            canvas_btns,
            text="Toggle Auto-Demo",
            bg="#334155",
            fg="white",
            font=("Segoe UI", 8),
            relief="flat",
            padx=8,
            pady=2,
            cursor="hand2",
            command=self._toggle_auto_demo
        )
        self.btn_demo.pack(side="left", padx=2)

        self.canvas_3d = tk.Canvas(left_frame, bg="#0a0e17", highlightthickness=1, highlightbackground="#1e293b")
        self.canvas_3d.pack(fill="both", expand=True, padx=15, pady=8)
        
        # Mouse dragging for manual preview/simulation
        self.canvas_3d.bind("<B1-Motion>", self._on_canvas_drag)
        self.canvas_3d.bind("<Button-1>", self._on_canvas_click)

        # --- RIGHT PANEL: Device Diagnostics & Controls ---
        right_frame = ttk.Frame(main_container, style="Card.TFrame", width=440)
        right_frame.pack(side="right", fill="y")
        right_frame.pack_propagate(False)

        # A. Active Device Information Box
        ttk.Label(right_frame, text="Active Device Diagnostics", style="Title.TLabel").pack(anchor="w", padx=15, pady=(10, 4))
        
        diag_box = tk.Frame(right_frame, bg="#0a0e17", bd=1, relief="solid")
        diag_box.pack(fill="x", padx=15, pady=4)
        
        self.lbl_diag_name = tk.Label(diag_box, text="Device: Disconnected", bg="#0a0e17", fg="#38bdf8", font=("Segoe UI", 9, "bold"), anchor="w")
        self.lbl_diag_name.pack(fill="x", padx=8, pady=(4, 1))
        
        self.lbl_diag_port = tk.Label(diag_box, text="Port: None | VID: None | PID: None", bg="#0a0e17", fg="#94a3b8", font=("Consolas", 8), anchor="w")
        self.lbl_diag_port.pack(fill="x", padx=8, pady=1)

        self.lbl_diag_status = tk.Label(diag_box, text="Status: Ready to connect", bg="#0a0e17", fg="#10b981", font=("Segoe UI", 8), anchor="w")
        self.lbl_diag_status.pack(fill="x", padx=8, pady=(1, 4))

        # B. Hardware Controls (VITURE Pro)
        ttk.Label(right_frame, text="Hardware Controls (VITURE Pro)", style="Title.TLabel").pack(anchor="w", padx=15, pady=(10, 4))
        
        ctrl_box = ttk.Frame(right_frame, style="Card.TFrame")
        ctrl_box.pack(fill="x", padx=15, pady=2)
        
        # Electrochromic Tint Slider
        ttk.Label(ctrl_box, text="Electrochromic Lens Tint:").pack(anchor="w", pady=(2, 1))
        self.tint_var = tk.DoubleVar(value=0.0)
        self.tint_slider = ttk.Scale(ctrl_box, from_=0.0, to=1.0, variable=self.tint_var, command=self._on_tint_change)
        self.tint_slider.pack(fill="x", pady=1)
        self.lbl_tint_val = ttk.Label(ctrl_box, text="Tint: 0% (Clear Lens)", style="Muted.TLabel")
        self.lbl_tint_val.pack(anchor="w", pady=(0, 6))
        
        # Volume Control
        ttk.Label(ctrl_box, text="Audio Volume (0 - 8):").pack(anchor="w", pady=(2, 1))
        self.vol_var = tk.IntVar(value=5)
        self.vol_slider = ttk.Scale(ctrl_box, from_=0, to=8, variable=self.vol_var, command=self._on_vol_change)
        self.vol_slider.pack(fill="x", pady=1)
        self.lbl_vol_val = ttk.Label(ctrl_box, text="Volume: 5 / 8", style="Muted.TLabel")
        self.lbl_vol_val.pack(anchor="w", pady=(0, 6))
        
        # Display Mode Selector
        ttk.Label(ctrl_box, text="Display Mode:").pack(anchor="w", pady=(2, 1))
        self.mode_combo = ttk.Combobox(ctrl_box, values=[
            "1080p @ 120Hz (Standard)",
            "1080p @ 60Hz",
            "3D Side-by-Side 3840x1080 @ 60Hz"
        ], state="readonly", font=("Segoe UI", 9))
        self.mode_combo.current(0)
        self.mode_combo.bind("<<ComboboxSelected>>", self._on_mode_select)
        self.mode_combo.pack(fill="x", pady=(1, 8))

        # C. Live Sensor Telemetry
        ttk.Label(right_frame, text="Live IMU Sensor Telemetry", style="Title.TLabel").pack(anchor="w", padx=15, pady=(8, 2))
        
        telem_box = tk.Frame(right_frame, bg="#0a0e17", bd=1, relief="solid")
        telem_box.pack(fill="both", expand=True, padx=15, pady=(2, 10))
        
        self.lbl_telemetry = tk.Label(
            telem_box,
            text="Initializing sensor telemetry...",
            bg="#0a0e17",
            fg="#38bdf8",
            font=("Consolas", 8),
            justify="left",
            anchor="nw"
        )
        self.lbl_telemetry.pack(fill="both", expand=True, padx=8, pady=8)

    def _rescan_devices(self, initial=False):
        """Scans connected serial COM ports and USB devices."""
        self.available_devices = enumerate_serial_and_usb_devices()
        combo_labels = [d.label for d in self.available_devices]
        self.device_combo["values"] = combo_labels
        
        # Priority selection: Select USB Serial Device (COM7) or first VITURE hardware
        viture_idx = 0
        for idx, d in enumerate(self.available_devices):
            if d.port == "COM7" or (d.is_viture and not d.is_simulated):
                viture_idx = idx
                break

        if combo_labels:
            self.device_combo.current(viture_idx)
            
        if initial and self.available_devices:
            # Auto-connect to detected VITURE device on startup
            target = self.available_devices[viture_idx]
            self._connect_to_device(target)

    def _on_device_selected(self, event=None):
        pass

    def _toggle_connection(self):
        """Connects or disconnects the selected device."""
        if self.sdk.is_connected:
            self.sdk.disconnect()
            self._update_connection_ui()
        else:
            idx = self.device_combo.current()
            if 0 <= idx < len(self.available_devices):
                target = self.available_devices[idx]
                self._connect_to_device(target)

    def _connect_to_device(self, device: DeviceInfo):
        """Executes connection to a specific DeviceInfo instance."""
        success = self.sdk.connect(device)
        self._update_connection_ui()

    def _update_connection_ui(self):
        """Updates all labels, badges, and button states based on SDK connection state."""
        if self.sdk.is_connected:
            self.btn_connect.config(text="DISCONNECT", bg="#dc2626")
            self.device_combo.config(state="disabled")
            
            dev = self.sdk.connected_device
            if self.sdk.simulation_mode:
                self.lbl_global_status.config(text="● SIMULATION MODE", fg="#f59e0b")
                self.lbl_diag_name.config(text="Device: 3DoF Headset Simulator")
                self.lbl_diag_port.config(text="Mode: Virtual IMU Emulator")
                self.lbl_diag_status.config(text="Status: Active (Software Emulated 3DoF)", fg="#f59e0b")
            else:
                self.lbl_global_status.config(text=f"● CONNECTED ({dev.port})", fg="#10b981")
                self.lbl_diag_name.config(text=f"Device: {dev.name}")
                vid_str = f"0x{dev.vid:04X}" if dev.vid else "N/A"
                pid_str = f"0x{dev.pid:04X}" if dev.pid else "N/A"
                self.lbl_diag_port.config(text=f"Port: {dev.port} | VID: {vid_str} | PID: {pid_str}")
                self.lbl_diag_status.config(text="Status: Streaming 60Hz 3DoF IMU Pose Data", fg="#10b981")
        else:
            self.btn_connect.config(text="CONNECT DEVICE", bg="#10b981")
            self.device_combo.config(state="readonly")
            self.lbl_global_status.config(text="● DISCONNECTED", fg="#ef4444")
            self.lbl_diag_name.config(text="Device: Disconnected")
            self.lbl_diag_port.config(text="Port: None | VID: None | PID: None")
            self.lbl_diag_status.config(text="Status: Ready to connect", fg="#94a3b8")

    def _on_tint_change(self, val):
        opacity = float(val)
        percent = int(opacity * 100)
        self.lbl_tint_val.config(text=f"Tint: {percent}% ({'Darkened' if percent > 50 else 'Clear'})")
        self.sdk.set_electrochromic_film(opacity)

    def _on_vol_change(self, val):
        vol = int(float(val))
        self.lbl_vol_val.config(text=f"Volume: {vol} / 8")
        self.sdk.set_volume(vol)

    def _on_mode_select(self, event):
        idx = self.mode_combo.current()
        mode_enum = VITURE_DISPLAY_MODE_1080P_120HZ if idx == 0 else (VITURE_DISPLAY_MODE_1080P_60HZ if idx == 1 else VITURE_DISPLAY_MODE_3D_SBS_60HZ)
        self.sdk.set_display_mode(mode_enum)

    def _recenter_head(self):
        self.sim_pitch = 0.0
        self.sim_roll = 0.0
        self.sim_yaw = 0.0
        self.sdk.recenter_3dof()

    def _toggle_auto_demo(self):
        self.is_auto_rotating = not self.is_auto_rotating

    def _on_canvas_click(self, event):
        self.last_mouse_x = event.x
        self.last_mouse_y = event.y

    def _on_canvas_drag(self, event):
        dx = event.x - self.last_mouse_x
        dy = event.y - self.last_mouse_y
        self.sim_yaw += dx * 0.5
        self.sim_pitch -= dy * 0.5
        self.last_mouse_x = event.x
        self.last_mouse_y = event.y

    def _render_3d_headset(self, pitch_deg, roll_deg, yaw_deg):
        """Renders a 3D wireframe VITURE Pro headset object using 3D perspective projection."""
        self.canvas_3d.delete("all")
        
        w = self.canvas_3d.winfo_width()
        h = self.canvas_3d.winfo_height()
        if w < 10 or h < 10:
            return

        cx, cy = w / 2, h / 2
        
        # Electrochromic tint fill color calculation based on slider
        tint = self.tint_var.get()
        lens_r = int(30 * (1 - tint) + 10 * tint)
        lens_g = int(41 * (1 - tint) + 15 * tint)
        lens_b = int(59 * (1 - tint) + 25 * tint)
        lens_color = f"#{lens_r:02x}{lens_g:02x}{lens_b:02x}"
        
        # 3D Vertices for VITURE Pro Headset (facing forward / user-perspective view, balanced eye-level)
        raw_vertices = [
            # Front Lens Frame (-X, +X, -Y, +Y, Z) at Z = -40 (facing forward away from viewer)
            [-95, -25, -40], [ -12, -25, -40], [ -12,  25, -40], [-95,  25, -40], # 0..3: Left Lens
            [  12, -25, -40], [ 95, -25, -40], [ 95,  25, -40], [  12,  25, -40], # 4..7: Right Lens
            [ -12,  -5, -40], [  12,  -5, -40],                                   # 8, 9: Bridge
            [-100, -15, -40], [ 100, -15, -40],                                   # 10, 11: Temple arm front hinges
            [-105, -12,  60], [ 105, -12,  60],                                   # 12, 13: Temple arm rear (horizontal eye-level)
            [-105,   8,  75], [ 105,   8,  75]                                    # 14, 15: Ear hooks
        ]
        
        # Euler to Rotation Matrices (facing forward: pitch up tilts up, yaw left/right tracks correctly)
        p = math.radians(pitch_deg)
        r = math.radians(roll_deg)
        y = math.radians(yaw_deg)
        
        Rx = [[1, 0, 0], [0, math.cos(p), -math.sin(p)], [0, math.sin(p), math.cos(p)]]
        Rz = [[math.cos(r), -math.sin(r), 0], [math.sin(r), math.cos(r), 0], [0, 0, 1]]
        Ry = [[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]]
        
        transformed = []
        for vx, vy, vz in raw_vertices:
            # Apply Pitch
            x1 = vx
            y1 = vy * Rx[1][1] + vz * Rx[1][2]
            z1 = vy * Rx[2][1] + vz * Rx[2][2]
            
            # Apply Yaw
            x2 = x1 * Ry[0][0] + z1 * Ry[0][2]
            y2 = y1
            z2 = x1 * Ry[2][0] + z1 * Ry[2][2]
            
            # Apply Roll
            x3 = x2 * Rz[0][0] - y2 * Rz[0][1]
            y3 = x2 * Rz[1][0] + y2 * Rz[1][1]
            z3 = z2
            
            # Perspective projection
            fov = 350
            dist = 400
            scale = fov / max(50, (dist - z3))
            px = cx + x3 * scale
            py = cy + y3 * scale
            transformed.append((px, py, z3))
            
        # Draw Left Lens
        l_poly = [transformed[0][:2], transformed[1][:2], transformed[2][:2], transformed[3][:2]]
        self.canvas_3d.create_polygon(l_poly, fill=lens_color, outline="#f97316", width=2)
        
        # Draw Right Lens
        r_poly = [transformed[4][:2], transformed[5][:2], transformed[6][:2], transformed[7][:2]]
        self.canvas_3d.create_polygon(r_poly, fill=lens_color, outline="#f97316", width=2)
        
        # Draw Bridge
        self.canvas_3d.create_line(transformed[8][:2], transformed[9][:2], fill="#f97316", width=3)
        
        # Draw Temple Arms & Ear Hooks (from front lens hinges back horizontally to ears)
        self.canvas_3d.create_line(transformed[10][:2], transformed[12][:2], fill="#38bdf8", width=2)
        self.canvas_3d.create_line(transformed[12][:2], transformed[14][:2], fill="#38bdf8", width=2)
        self.canvas_3d.create_line(transformed[11][:2], transformed[13][:2], fill="#38bdf8", width=2)
        self.canvas_3d.create_line(transformed[13][:2], transformed[15][:2], fill="#38bdf8", width=2)
        
        # Orientation Axes Overlay
        self.canvas_3d.create_text(60, 20, text=f"PITCH: {pitch_deg:+.1f}°", fill="#38bdf8", font=("Consolas", 10, "bold"))
        self.canvas_3d.create_text(60, 40, text=f"ROLL:  {roll_deg:+.1f}°", fill="#38bdf8", font=("Consolas", 10, "bold"))
        self.canvas_3d.create_text(60, 60, text=f"YAW:   {yaw_deg:+.1f}°", fill="#38bdf8", font=("Consolas", 10, "bold"))

    def _update_loop(self):
        now = time.time()
        dt = now - self.last_update
        self.last_update = now
        
        # Determine orientation source (Live Hardware or Simulation / Demo)
        if self.sdk.is_connected and not self.sdk.simulation_mode and self.sdk.last_imu_timestamp_ns > 0:
            current_pitch = self.sdk.pitch
            current_roll = self.sdk.roll
            current_yaw = self.sdk.yaw
        else:
            if self.is_auto_rotating:
                self.sim_yaw += 40 * dt
                self.sim_pitch = math.sin(now * 2) * 15
                self.sim_roll = math.cos(now * 1.5) * 10
            self.sim_yaw %= 360
            current_pitch = self.sim_pitch
            current_roll = self.sim_roll
            current_yaw = self.sim_yaw
            self.sdk.pitch = current_pitch
            self.sdk.roll = current_roll
            self.sdk.yaw = current_yaw
            
        packet = self.sdk.get_current_packet()
        q = packet.quaternion
        
        # Render 3D spatial target
        self._render_3d_headset(current_pitch, current_roll, current_yaw)
        
        # Update Telemetry Display
        dev_info = self.sdk.connected_device
        dev_title = dev_info.label if dev_info else "None (Disconnected)"
        port_title = dev_info.port if dev_info else "N/A"
        pkts = self.sdk.packet_count
        
        telem_str = (
            f"=== VITURE PRO SENSOR TELEMETRY ===\n"
            f"Active Device : {port_title} ({'Hardware' if not self.sdk.simulation_mode else 'Simulated'})\n"
            f"Timestamp MS  : {packet.timestamp_ms}\n"
            f"Packet Count  : {pkts}\n\n"
            f"--- 3DoF QUATERNION (W,X,Y,Z) ---\n"
            f"W: {q.w:+.4f}   X: {q.x:+.4f}\n"
            f"Y: {q.y:+.4f}   Z: {q.z:+.4f}\n\n"
            f"--- EULER ANGLES ---\n"
            f"Pitch: {current_pitch:+.2f}°\n"
            f"Roll : {current_roll:+.2f}°\n"
            f"Yaw  : {current_yaw:+.2f}°\n\n"
            f"--- HARDWARE STATUS ---\n"
            f"Electrochromic Film : {int(self.tint_var.get() * 100)}%\n"
            f"Audio Volume Level  : {self.vol_var.get()}/8\n"
            f"Active Display Mode : {self.mode_combo.get().split()[0]}\n"
        )
        self.lbl_telemetry.config(text=telem_str)
        
        # Next frame (~60 FPS)
        self.root.after(16, self._update_loop)

if __name__ == "__main__":
    root = tk.Tk()
    app = VitureMotionLabApp(root)
    root.mainloop()
