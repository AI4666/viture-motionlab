// Three.js Scene Setup
let scene, camera, renderer, headsetMesh;
let isAutoDemo = true;
let isConnected = true;
let currentDevice = "COM7";
let pitch = 0, roll = 0, yaw = 0;

const DEVICES_DATA = {
    "COM7": {
        name: "USB Serial Device (COM7)",
        ids: "Port: COM7 | VID: 0x35CA | PID: 0x101D (VITURE Pro)",
        link: "● Streaming 60Hz 3DoF IMU Pose Data",
        isSim: false
    },
    "COM3": {
        name: "Intel(R) Active Management Technology - SOL (COM3)",
        ids: "Port: COM3 | Hardware Serial Port",
        link: "● Connected (Auxiliary Serial Port)",
        isSim: false
    },
    "COM1": {
        name: "Communications Port (COM1)",
        ids: "Port: COM1 | Standard Serial Port",
        link: "● Connected (Standby)",
        isSim: false
    },
    "SIM": {
        name: "3DoF Virtual Headset Emulator",
        ids: "Virtual Software Device (Emulated 0x35CA:0x101D)",
        link: "● Active (Software Emulated 3DoF)",
        isSim: true
    }
};

function init3D() {
    const container = document.getElementById('canvas-container');
    const width = container.clientWidth;
    const height = container.clientHeight;

    scene = new THREE.Scene();
    camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 1000);
    camera.position.set(0, 0, 5);

    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(window.devicePixelRatio);
    container.appendChild(renderer.domElement);

    // Lighting
    const ambientLight = new THREE.AmbientLight(0xffffff, 0.7);
    scene.add(ambientLight);

    const dirLight = new THREE.DirectionalLight(0xf97316, 1.2);
    dirLight.position.set(5, 5, 5);
    scene.add(dirLight);

    // Create 3D VITURE Pro Headset Model
    const group = new THREE.Group();

    // Lenses (Left & Right)
    const lensGeo = new THREE.BoxGeometry(1.2, 0.7, 0.1);
    const lensMat = new THREE.MeshStandardMaterial({
        color: 0x38bdf8,
        roughness: 0.2,
        metalness: 0.8,
        transparent: true,
        opacity: 0.5
    });

    const leftLens = new THREE.Mesh(lensGeo, lensMat);
    leftLens.position.set(-0.7, 0, 0);
    group.add(leftLens);

    const rightLens = new THREE.Mesh(lensGeo, lensMat);
    rightLens.position.set(0.7, 0, 0);
    group.add(rightLens);

    // Frame Bridge
    const bridgeGeo = new THREE.BoxGeometry(0.3, 0.1, 0.1);
    const frameMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.5 });
    const bridge = new THREE.Mesh(bridgeGeo, frameMat);
    bridge.position.set(0, 0.2, 0);
    group.add(bridge);

    // Temple Arms (extending backwards toward viewer)
    const armGeo = new THREE.BoxGeometry(0.1, 0.1, 2.0);
    const leftArm = new THREE.Mesh(armGeo, frameMat);
    leftArm.position.set(-1.3, 0.2, 1.0);
    group.add(leftArm);

    const rightArm = new THREE.Mesh(armGeo, frameMat);
    rightArm.position.set(1.3, 0.2, 1.0);
    group.add(rightArm);

    headsetMesh = group;
    scene.add(headsetMesh);

    window.addEventListener('resize', onWindowResize);
    setupDeviceControls();
    animate();
}

function updateHeadsetRotation() {
    if (!headsetMesh) return;
    headsetMesh.rotation.x = THREE.MathUtils.degToRad(pitch);
    headsetMesh.rotation.z = THREE.MathUtils.degToRad(-roll);
    headsetMesh.rotation.y = THREE.MathUtils.degToRad(yaw);

    document.getElementById('tele-pitch').textContent = (pitch >= 0 ? '+' : '') + pitch.toFixed(1) + '°';
    document.getElementById('tele-roll').textContent  = (roll >= 0  ? '+' : '') + roll.toFixed(1)  + '°';
    document.getElementById('tele-yaw').textContent   = (yaw >= 0   ? '+' : '') + yaw.toFixed(1)   + '°';
}

function animate() {
    requestAnimationFrame(animate);

    if (isConnected && isAutoDemo) {
        yaw = (yaw + 0.8) % 360;
        pitch = Math.sin(Date.now() * 0.002) * 15;
        roll = Math.cos(Date.now() * 0.0015) * 10;
        updateHeadsetRotation();
    }

    renderer.render(scene, camera);
}

function onWindowResize() {
    const container = document.getElementById('canvas-container');
    camera.aspect = container.clientWidth / container.clientHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(container.clientWidth, container.clientHeight);
}

function setupDeviceControls() {
    const devSelect = document.getElementById('device-select');
    const btnConnect = document.getElementById('btn-device-connect');
    const btnRescan = document.getElementById('btn-device-rescan');
    const statusText = document.getElementById('connection-status');
    const statusDot = document.getElementById('status-dot');
    const diagName = document.getElementById('diag-name');
    const diagIds = document.getElementById('diag-ids');
    const diagLink = document.getElementById('diag-link');

    function updateDeviceUI() {
        const devKey = devSelect.value;
        const dev = DEVICES_DATA[devKey] || DEVICES_DATA["COM7"];

        if (isConnected) {
            btnConnect.textContent = "DISCONNECT";
            btnConnect.classList.add('btn-disconnect');
            devSelect.disabled = true;

            if (dev.isSim) {
                statusText.textContent = "SIMULATION MODE (Virtual 3DoF)";
                statusText.style.color = "#f59e0b";
                statusDot.style.backgroundColor = "#f59e0b";
                statusDot.style.boxShadow = "0 0 8px #f59e0b";
                diagStatusColor = "#f59e0b";
            } else {
                statusText.textContent = `CONNECTED: ${dev.name}`;
                statusText.style.color = "#10b981";
                statusDot.style.backgroundColor = "#10b981";
                statusDot.style.boxShadow = "0 0 8px #10b981";
            }

            diagName.textContent = dev.name;
            diagIds.textContent = dev.ids;
            diagLink.textContent = dev.link;
            diagLink.style.color = dev.isSim ? "#f59e0b" : "#10b981";
        } else {
            btnConnect.textContent = "CONNECT DEVICE";
            btnConnect.classList.remove('btn-disconnect');
            devSelect.disabled = false;

            statusText.textContent = "DISCONNECTED";
            statusText.style.color = "#ef4444";
            statusDot.style.backgroundColor = "#ef4444";
            statusDot.style.boxShadow = "0 0 8px #ef4444";

            diagName.textContent = "Device: Disconnected";
            diagIds.textContent = "Port: None | VID: None | PID: None";
            diagLink.textContent = "Status: Ready to connect";
            diagLink.style.color = "#94a3b8";
        }
    }

    btnConnect.addEventListener('click', () => {
        isConnected = !isConnected;
        updateDeviceUI();
    });

    btnRescan.addEventListener('click', () => {
        btnRescan.textContent = "Scanning...";
        setTimeout(() => {
            btnRescan.textContent = "⟳ Rescan Ports";
            updateDeviceUI();
        }, 400);
    });

    devSelect.addEventListener('change', () => {
        if (isConnected) updateDeviceUI();
    });

    updateDeviceUI();
}

// UI Event Listeners & C++ Snippet Generator
document.getElementById('btn-recenter').addEventListener('click', () => {
    pitch = 0; roll = 0; yaw = 0;
    updateHeadsetRotation();
});

document.getElementById('btn-autodemo').addEventListener('click', () => {
    isAutoDemo = !isAutoDemo;
});

const filmTintInput = document.getElementById('film-tint');
const volumeInput = document.getElementById('volume-control');
const displayModeSelect = document.getElementById('display-mode');

function updateCodeSnippet() {
    const filmVal = (filmTintInput.value / 100).toFixed(2);
    const volVal = volumeInput.value;
    const modeIdx = displayModeSelect.value;
    const modeStr = modeIdx === "2" ? "VITURE_DISPLAY_MODE_1080P_120HZ" : (modeIdx === "0" ? "VITURE_DISPLAY_MODE_1080P_60HZ" : "VITURE_DISPLAY_MODE_3D_SBS_60HZ");

    document.getElementById('film-val').textContent = `${filmTintInput.value}% (${filmTintInput.value > 50 ? 'Darkened' : 'Clear'})`;
    document.getElementById('vol-val').textContent = `${volVal} / 8`;

    document.getElementById('cpp-snippet').textContent = 
`// Generated Native C++ SDK Commands
xr_device_provider_set_film_mode(handle, ${filmVal}f);
xr_device_provider_set_volume(handle, ${volVal});
xr_device_provider_set_display_mode(handle, ${modeStr});`;
}

filmTintInput.addEventListener('input', updateCodeSnippet);
volumeInput.addEventListener('input', updateCodeSnippet);
displayModeSelect.addEventListener('change', updateCodeSnippet);

window.onload = init3D;

