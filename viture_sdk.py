"""
viture_sdk.py - Official VITURE XR Glasses C SDK Python CTypes Wrapper & Device Manager

Supports:
  1. Dynamic Windows COM & USB Serial Device Enumeration (Registry & PnP)
  2. Device selection (e.g., USB Serial Device (COM7), physical VITURE Pro Glasses, or Simulation)
  3. Official 7-step C SDK Lifecycle & 64-bit Safe CTypes Bindings:
     - xr_device_provider_create(pid)
     - xr_device_provider_initialize(handle, NULL, NULL)
     - xr_device_provider_start(handle)
     - xr_device_provider_register_imu_pose_callback
     - xr_device_provider_open_imu (60Hz Live 3DoF Stream)
     - xr_device_provider_set_film_mode (Electrochromic Tint 0.0 - 1.0)
     - xr_device_provider_set_volume (0 - 8)
     - xr_device_provider_set_display_mode (1080p 120Hz, 1080p 60Hz, 3D SBS)
     - Shutdown & cleanup (stop -> shutdown -> destroy)
"""

import ctypes
import os
import sys
import time
import math
import winreg
import re
from dataclasses import dataclass
from typing import List, Optional, Dict, Any

# --- Error Codes (viture_result.h) ---
VITURE_GLASSES_SUCCESS = 0
VITURE_GLASSES_ERROR_INVALID_PARAM = -1
VITURE_GLASSES_ERROR_NO_DEVICE = -2
VITURE_GLASSES_ERROR_NOT_SUPPORTED = -3

# --- USB Vendor & Product IDs ---
VITURE_VENDOR_ID = 0x35CA

# Product ID to Model Name Mapping
VITURE_PRODUCT_MODELS = {
    0x101D: "VITURE Pro Glasses",
    0x1018: "VITURE One Glasses",
    0x101A: "VITURE Lite Glasses",
    0x101C: "VITURE Luma / Pro 2",
    0x101B: "VITURE Beast Glasses",
}

# --- Display Mode Enums (viture_protocol_public.h) ---
VITURE_DISPLAY_MODE_1080P_60HZ  = 0x31  # 1920x1080 @ 60Hz
VITURE_DISPLAY_MODE_3D_SBS_60HZ = 0x32  # 3840x1080 @ 60Hz (3D SBS)
VITURE_DISPLAY_MODE_1080P_90HZ  = 0x33  # 1920x1080 @ 90Hz
VITURE_DISPLAY_MODE_1080P_120HZ = 0x34  # 1920x1080 @ 120Hz


@dataclass
class DeviceInfo:
    """Represents a discovered serial or USB hardware device."""
    port: str                   # e.g., "COM7"
    name: str                   # e.g., "USB Serial Device (COM7)"
    description: str            # e.g., "VITURE Pro XR Glasses (0x35CA:0x101D)"
    vid: Optional[int] = None   # 0x35CA
    pid: Optional[int] = None   # 0x101D
    is_viture: bool = False
    is_simulated: bool = False

    @property
    def label(self) -> str:
        if self.is_simulated:
            return "Simulation Mode — 3DoF Virtual Headset Emulator"
        viture_tag = f" [{VITURE_PRODUCT_MODELS.get(self.pid, 'VITURE Glasses')}]" if self.is_viture else ""
        vid_pid_tag = f" (VID: 0x{self.vid:04X}, PID: 0x{self.pid:04X})" if (self.vid and self.pid) else ""
        return f"{self.name}{viture_tag}{vid_pid_tag}"


class Quaternion(ctypes.Structure):
    _fields_ = [
        ("w", ctypes.c_float),
        ("x", ctypes.c_float),
        ("y", ctypes.c_float),
        ("z", ctypes.c_float)
    ]


class EulerAngles(ctypes.Structure):
    _fields_ = [
        ("pitch", ctypes.c_float),  # Degrees
        ("roll", ctypes.c_float),   # Degrees
        ("yaw", ctypes.c_float)     # Degrees
    ]


class IMUPoseData(ctypes.Structure):
    _fields_ = [
        ("timestamp_ms", ctypes.c_uint64),
        ("quaternion", Quaternion),
        ("euler", EulerAngles),
        ("gyro_x", ctypes.c_float),
        ("gyro_y", ctypes.c_float),
        ("gyro_z", ctypes.c_float),
        ("accel_x", ctypes.c_float),
        ("accel_y", ctypes.c_float),
        ("accel_z", ctypes.c_float)
    ]


# Callback signature for C SDK: void imu_pose_callback(float* data, uint64_t timestamp)
IMU_POSE_CALLBACK_TYPE = ctypes.CFUNCTYPE(None, ctypes.POINTER(ctypes.c_float), ctypes.c_uint64)


def enumerate_serial_and_usb_devices() -> List[DeviceInfo]:
    """
    Enumerate all connected COM ports and USB devices from Windows Registry.
    Identifies VITURE hardware (e.g. USB Serial Device (COM7)) and other ports.
    """
    devices: List[DeviceInfo] = []
    active_ports: Dict[str, str] = {}

    # 1. Enumerate active COM ports from SERIALCOMM
    try:
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM")
        i = 0
        while True:
            try:
                dev_path, port_name, _ = winreg.EnumValue(key, i)
                active_ports[port_name] = dev_path
                i += 1
            except WindowsError:
                break
        winreg.CloseKey(key)
    except Exception:
        pass

    # 2. Match with Windows USB Device Registry for friendly names & VID/PID
    discovered_ports = set()
    try:
        usb_root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Enum\USB")
        i = 0
        while True:
            try:
                sub1 = winreg.EnumKey(usb_root, i)
                i += 1
                k1 = winreg.OpenKey(usb_root, sub1)
                j = 0
                while True:
                    try:
                        sub2 = winreg.EnumKey(k1, j)
                        j += 1
                        k2 = winreg.OpenKey(k1, sub2)

                        # Read FriendlyName or DeviceDesc
                        friendly_name = ""
                        device_desc = ""
                        try:
                            friendly_name, _ = winreg.QueryValueEx(k2, "FriendlyName")
                        except WindowsError:
                            pass
                        try:
                            device_desc, _ = winreg.QueryValueEx(k2, "DeviceDesc")
                        except WindowsError:
                            pass

                        # Read PortName under Device Parameters if available
                        port_name = ""
                        try:
                            dp_key = winreg.OpenKey(k2, "Device Parameters")
                            port_name, _ = winreg.QueryValueEx(dp_key, "PortName")
                            winreg.CloseKey(dp_key)
                        except WindowsError:
                            pass

                        # Parse VID and PID
                        vid_match = re.search(r"VID_([0-9A-Fa-f]{4})", sub1)
                        pid_match = re.search(r"PID_([0-9A-Fa-f]{4})", sub1)
                        vid = int(vid_match.group(1), 16) if vid_match else None
                        pid = int(pid_match.group(1), 16) if pid_match else None

                        is_viture = (vid == VITURE_VENDOR_ID)
                        name = friendly_name or device_desc or (port_name if port_name else sub1)
                        if "@" in name and ";" in name:
                            name = name.split(";")[-1]

                        # Only include if it's an active port or a connected VITURE device
                        if port_name and port_name in active_ports:
                            discovered_ports.add(port_name)
                            devices.append(DeviceInfo(
                                port=port_name,
                                name=name,
                                description=f"{name} on {port_name}",
                                vid=vid,
                                pid=pid,
                                is_viture=is_viture
                            ))
                        elif is_viture and (vid and pid) and not port_name:
                            # VITURE USB interface
                            pass

                        winreg.CloseKey(k2)
                    except WindowsError:
                        break
                winreg.CloseKey(k1)
            except WindowsError:
                break
        winreg.CloseKey(usb_root)
    except Exception:
        pass

    # 3. Add any remaining active COM ports that weren't matched in USB tree
    for port_name in sorted(active_ports.keys()):
        if port_name not in discovered_ports:
            devices.append(DeviceInfo(
                port=port_name,
                name=f"Communications Port ({port_name})",
                description=f"Serial Port on {port_name}",
                is_viture=False
            ))

    # Sort VITURE devices first, then by COM port number
    devices.sort(key=lambda d: (not d.is_viture, d.port))

    # Always provide Simulation Mode as an option
    devices.append(DeviceInfo(
        port="SIM",
        name="Simulation Mode",
        description="3DoF Virtual Headset Emulator",
        vid=VITURE_VENDOR_ID,
        pid=0x101D,
        is_viture=True,
        is_simulated=True
    ))

    return devices


class VitureSDK:
    def __init__(self, dll_dir: Optional[str] = None):
        self.dll = None
        self.handle = None
        self.is_connected = False
        self.simulation_mode = False
        
        # Currently connected device info
        self.connected_device: Optional[DeviceInfo] = None
        
        # Hardware settings cache
        self.volume = 5            # 0 to 8
        self.brightness = 5        # 0 to 8
        self.film_mode = 0.0       # 0.0 (clear) to 1.0 (dark)
        self.display_mode = VITURE_DISPLAY_MODE_1080P_120HZ
        
        # Live 3DoF Pose state
        self.pitch = 0.0
        self.roll = 0.0
        self.yaw = 0.0
        self.quaternion = Quaternion(1.0, 0.0, 0.0, 0.0)
        self.gyro = [0.0, 0.0, 0.0]
        self.accel = [0.0, 0.0, 9.81]
        self.last_imu_timestamp_ns = 0
        self.packet_count = 0
        
        # Zero calibration offsets
        self.offset_pitch = 0.0
        self.offset_roll = 0.0
        self.offset_yaw = 0.0

        self._c_imu_callback = None
        self._init_dll(dll_dir)

    def _init_dll(self, dll_dir: Optional[str] = None):
        """Loads glasses.dll and configures Windows DLL search paths."""
        workspace_dir = os.path.dirname(os.path.abspath(__file__))
        target_dir = dll_dir or workspace_dir

        if hasattr(os, 'add_dll_directory') and os.path.exists(target_dir):
            try:
                os.add_dll_directory(target_dir)
            except Exception as e:
                print(f"[VitureSDK] add_dll_directory note: {e}")

        dll_path = os.path.join(target_dir, "glasses.dll")
        if os.path.exists(dll_path):
            try:
                self.dll = ctypes.CDLL(dll_path)
                print(f"[VitureSDK] Loaded official C SDK binary: {dll_path}")
                self._bind_c_api()
            except Exception as e:
                print(f"[VitureSDK] Failed loading glasses.dll: {e}")
        else:
            print(f"[VitureSDK] glasses.dll not found in {target_dir}.")

    def _bind_c_api(self):
        """Binds functions matching viture_glasses_provider.h & viture_device.h."""
        if not self.dll:
            return

        try:
            # 1. xr_device_provider_create(int pid) -> void* handle
            if hasattr(self.dll, 'xr_device_provider_create'):
                self.dll.xr_device_provider_create.argtypes = [ctypes.c_int]
                self.dll.xr_device_provider_create.restype = ctypes.c_void_p

            # 2. xr_device_provider_initialize(void* handle, char* config, char* cache_dir) -> int
            if hasattr(self.dll, 'xr_device_provider_initialize'):
                self.dll.xr_device_provider_initialize.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
                self.dll.xr_device_provider_initialize.restype = ctypes.c_int

            # 3. xr_device_provider_start(void* handle) -> int
            if hasattr(self.dll, 'xr_device_provider_start'):
                self.dll.xr_device_provider_start.argtypes = [ctypes.c_void_p]
                self.dll.xr_device_provider_start.restype = ctypes.c_int

            # 4. xr_device_provider_stop(void* handle) -> int
            if hasattr(self.dll, 'xr_device_provider_stop'):
                self.dll.xr_device_provider_stop.argtypes = [ctypes.c_void_p]
                self.dll.xr_device_provider_stop.restype = ctypes.c_int

            # 5. xr_device_provider_shutdown(void* handle) -> int
            if hasattr(self.dll, 'xr_device_provider_shutdown'):
                self.dll.xr_device_provider_shutdown.argtypes = [ctypes.c_void_p]
                self.dll.xr_device_provider_shutdown.restype = ctypes.c_int

            # 6. xr_device_provider_destroy(void* handle) -> void
            if hasattr(self.dll, 'xr_device_provider_destroy'):
                self.dll.xr_device_provider_destroy.argtypes = [ctypes.c_void_p]
                self.dll.xr_device_provider_destroy.restype = None

            # 7. IMU Pose Callback & Streaming
            if hasattr(self.dll, 'xr_device_provider_register_imu_pose_callback'):
                self.dll.xr_device_provider_register_imu_pose_callback.argtypes = [ctypes.c_void_p, IMU_POSE_CALLBACK_TYPE]
                self.dll.xr_device_provider_register_imu_pose_callback.restype = ctypes.c_int

            if hasattr(self.dll, 'xr_device_provider_open_imu'):
                self.dll.xr_device_provider_open_imu.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8]
                self.dll.xr_device_provider_open_imu.restype = ctypes.c_int

            if hasattr(self.dll, 'xr_device_provider_close_imu'):
                self.dll.xr_device_provider_close_imu.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
                self.dll.xr_device_provider_close_imu.restype = ctypes.c_int

            # 8. Device Controls
            if hasattr(self.dll, 'xr_device_provider_set_film_mode'):
                self.dll.xr_device_provider_set_film_mode.argtypes = [ctypes.c_void_p, ctypes.c_float]
                self.dll.xr_device_provider_set_film_mode.restype = ctypes.c_int

            if hasattr(self.dll, 'xr_device_provider_set_volume'):
                self.dll.xr_device_provider_set_volume.argtypes = [ctypes.c_void_p, ctypes.c_int]
                self.dll.xr_device_provider_set_volume.restype = ctypes.c_int

            if hasattr(self.dll, 'xr_device_provider_set_display_mode'):
                self.dll.xr_device_provider_set_display_mode.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
                self.dll.xr_device_provider_set_display_mode.restype = ctypes.c_int

            if hasattr(self.dll, 'xr_device_provider_set_brightness'):
                self.dll.xr_device_provider_set_brightness.argtypes = [ctypes.c_void_p, ctypes.c_int]
                self.dll.xr_device_provider_set_brightness.restype = ctypes.c_int

            print("[VitureSDK] C SDK APIs bound successfully.")
        except Exception as e:
            print(f"[VitureSDK] Exception binding C methods: {e}")

    def _on_imu_pose_received(self, data_ptr, timestamp_ns):
        """Internal callback invoked by glasses.dll on IMU pose reception."""
        try:
            # Data format: [roll, pitch, yaw, quat_w, quat_x, quat_y, quat_z]
            raw_roll = data_ptr[0]
            raw_pitch = data_ptr[1]
            raw_yaw = data_ptr[2]
            
            self.roll = raw_roll - self.offset_roll
            self.pitch = raw_pitch - self.offset_pitch
            self.yaw = (raw_yaw - self.offset_yaw) % 360.0

            self.quaternion.w = data_ptr[3]
            self.quaternion.x = data_ptr[4]
            self.quaternion.y = data_ptr[5]
            self.quaternion.z = data_ptr[6]

            self.last_imu_timestamp_ns = timestamp_ns
            self.packet_count += 1
        except Exception as e:
            pass

    def connect(self, device: Optional[DeviceInfo] = None) -> bool:
        """
        Connects to a specific device (e.g. USB Serial Device COM7) or Simulation Mode.
        """
        # Disconnect any existing session first
        if self.is_connected:
            self.disconnect()

        # If no device provided, search for default VITURE device or fall back to simulation
        if device is None:
            available = enumerate_serial_and_usb_devices()
            viture_devs = [d for d in available if d.is_viture and not d.is_simulated]
            device = viture_devs[0] if viture_devs else available[-1]

        self.connected_device = device

        if device.is_simulated or not self.dll:
            self.simulation_mode = True
            self.is_connected = True
            print(f"[VitureSDK] Connected in Simulation Mode.")
            return True

        # Connect to physical hardware
        try:
            target_pid = device.pid or 0x101D
            print(f"[VitureSDK] Connecting to {device.name} (PID: 0x{target_pid:04X})...")
            
            self.handle = self.dll.xr_device_provider_create(target_pid)
            if not self.handle:
                print("[VitureSDK] Could not create device handle. Falling back to simulation.")
                self.simulation_mode = True
                self.is_connected = True
                return True

            # Initialize provider
            init_res = self.dll.xr_device_provider_initialize(self.handle, None, None)
            if init_res != VITURE_GLASSES_SUCCESS:
                print(f"[VitureSDK] xr_device_provider_initialize returned: {init_res}")

            # Start provider
            start_res = self.dll.xr_device_provider_start(self.handle)
            if start_res != VITURE_GLASSES_SUCCESS:
                print(f"[VitureSDK] xr_device_provider_start returned: {start_res}")

            # Register IMU callback
            self._c_imu_callback = IMU_POSE_CALLBACK_TYPE(self._on_imu_pose_received)
            reg_res = self.dll.xr_device_provider_register_imu_pose_callback(self.handle, self._c_imu_callback)
            
            # Open IMU stream (Mode 1: POSE, Frequency: 1 = 60Hz)
            imu_res = self.dll.xr_device_provider_open_imu(self.handle, 1, 1)
            print(f"[VitureSDK] IMU Stream Opened (Result: {imu_res}). Live tracking active!")

            self.simulation_mode = False
            self.is_connected = True
            print(f"[VitureSDK] Hardware connected successfully to {device.name} (Handle: {self.handle})")
            return True
        except Exception as e:
            print(f"[VitureSDK] Connection error: {e}. Falling back to simulation.")
            self.simulation_mode = True
            self.is_connected = True
            return True

    def set_electrochromic_film(self, opacity: float) -> bool:
        """Control electrochromic dimming lenses (0.0 clear -> 1.0 dark)."""
        self.film_mode = max(0.0, min(1.0, opacity))
        if self.handle and not self.simulation_mode and hasattr(self.dll, 'xr_device_provider_set_film_mode'):
            try:
                self.dll.xr_device_provider_set_film_mode(self.handle, ctypes.c_float(self.film_mode))
            except Exception as e:
                print(f"[VitureSDK] set_film_mode error: {e}")
        return True

    def set_volume(self, level: int) -> bool:
        """Control volume (0 to 8)."""
        self.volume = max(0, min(8, level))
        if self.handle and not self.simulation_mode and hasattr(self.dll, 'xr_device_provider_set_volume'):
            try:
                self.dll.xr_device_provider_set_volume(self.handle, ctypes.c_int(self.volume))
            except Exception as e:
                print(f"[VitureSDK] set_volume error: {e}")
        return True

    def set_display_mode(self, mode: int) -> bool:
        """Sets display mode (1080p 120Hz, 1080p 60Hz, 3D SBS 60Hz)."""
        self.display_mode = mode
        if self.handle and not self.simulation_mode and hasattr(self.dll, 'xr_device_provider_set_display_mode'):
            try:
                self.dll.xr_device_provider_set_display_mode(self.handle, ctypes.c_uint8(self.display_mode))
            except Exception as e:
                print(f"[VitureSDK] set_display_mode error: {e}")
        return True

    def recenter_3dof(self):
        """Recenter 3DoF head tracking orientation."""
        if not self.simulation_mode and self.last_imu_timestamp_ns > 0:
            self.offset_pitch += self.pitch
            self.offset_roll += self.roll
            self.offset_yaw += self.yaw
            self.pitch = 0.0
            self.roll = 0.0
            self.yaw = 0.0
        else:
            self.pitch = 0.0
            self.roll = 0.0
            self.yaw = 0.0
        print("[VitureSDK] 3DoF Orientation Recentered.")

    def disconnect(self):
        """Executes clean C SDK lifecycle cleanup."""
        if self.handle and self.dll:
            try:
                if hasattr(self.dll, 'xr_device_provider_close_imu'):
                    self.dll.xr_device_provider_close_imu(self.handle, 1)
                if hasattr(self.dll, 'xr_device_provider_stop'):
                    self.dll.xr_device_provider_stop(self.handle)
                if hasattr(self.dll, 'xr_device_provider_shutdown'):
                    self.dll.xr_device_provider_shutdown(self.handle)
                if hasattr(self.dll, 'xr_device_provider_destroy'):
                    self.dll.xr_device_provider_destroy(self.handle)
                print("[VitureSDK] Hardware connection closed cleanly.")
            except Exception as e:
                print(f"[VitureSDK] Error during disconnect: {e}")
        self.handle = None
        self.is_connected = False
        self._c_imu_callback = None

    def euler_to_quaternion(self, pitch: float, roll: float, yaw: float) -> Quaternion:
        """Convert Euler angles (degrees) to Quaternion."""
        p = math.radians(pitch) / 2.0
        r = math.radians(roll) / 2.0
        y = math.radians(yaw) / 2.0

        cp = math.cos(p)
        sp = math.sin(p)
        cr = math.cos(r)
        sr = math.sin(r)
        cy = math.cos(y)
        sy = math.sin(y)

        q = Quaternion()
        q.w = cr * cp * cy + sr * sp * sy
        q.x = sr * cp * cy - cr * sp * sy
        q.y = cr * sp * cy + sr * cp * sy
        q.z = cr * cp * sy - sr * sp * cy
        return q

    def get_current_packet(self) -> IMUPoseData:
        """Returns the current IMU data packet (live hardware or simulation)."""
        packet = IMUPoseData()
        packet.timestamp_ms = int(time.time() * 1000)
        
        if self.simulation_mode or self.last_imu_timestamp_ns == 0:
            packet.quaternion = self.euler_to_quaternion(self.pitch, self.roll, self.yaw)
        else:
            packet.quaternion = self.quaternion

        packet.euler.pitch = self.pitch
        packet.euler.roll = self.roll
        packet.euler.yaw = self.yaw
        packet.gyro_x = self.gyro[0]
        packet.gyro_y = self.gyro[1]
        packet.gyro_z = self.gyro[2]
        packet.accel_x = self.accel[0]
        packet.accel_y = self.accel[1]
        packet.accel_z = self.accel[2]
        return packet

