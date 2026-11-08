// Audio Context & Synthesizer State
let audioCtx = null;
let masterGain = null;
let filterNode = null;
let analyser = null;
let arpeggiatorTimer = null;
let isArpeggiating = false;

const NOTES = [
    { note: "C4", freq: 261.63, black: false },
    { note: "C#4", freq: 277.18, black: true },
    { note: "D4", freq: 293.66, black: false },
    { note: "D#4", freq: 311.13, black: true },
    { note: "E4", freq: 329.63, black: false },
    { note: "F4", freq: 349.23, black: false },
    { note: "F#4", freq: 369.99, black: true },
    { note: "G4", freq: 392.00, black: false },
    { note: "G#4", freq: 415.30, black: true },
    { note: "A4", freq: 440.00, black: false },
    { note: "A#4", freq: 466.16, black: true },
    { note: "B4", freq: 493.88, black: false },
    { note: "C5", freq: 523.25, black: false }
];

function initAudio() {
    if (!audioCtx) {
        audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        masterGain = audioCtx.createGain();
        filterNode = audioCtx.createBiquadFilter();
        analyser = audioCtx.createAnalyser();

        filterNode.type = "lowpass";
        filterNode.frequency.value = parseFloat(document.getElementById("cutoff").value);

        const vol = parseFloat(document.getElementById("volume").value) / 100;
        masterGain.gain.value = vol;

        filterNode.connect(analyser);
        analyser.connect(masterGain);
        masterGain.connect(audioCtx.destination);

        drawWaveform();
    }
}

function playTone(freq) {
    initAudio();
    const osc = audioCtx.createOscillator();
    const env = audioCtx.createGain();

    osc.type = document.getElementById("waveType").value;
    osc.frequency.setValueAtTime(freq, audioCtx.currentTime);

    // ADSR Envelope
    const now = audioCtx.currentTime;
    env.gain.setValueAtTime(0, now);
    env.gain.linearRampToValueAtTime(0.8, now + 0.05);
    env.gain.exponentialRampToValueAtTime(0.001, now + 0.5);

    osc.connect(env);
    env.connect(filterNode);

    osc.start(now);
    osc.stop(now + 0.55);
}

function buildKeyboard() {
    const container = document.getElementById("pianoKeyboard");
    NOTES.forEach(item => {
        const key = document.createElement("div");
        key.className = "key" + (item.black ? " black" : "");
        key.textContent = item.note;
        key.dataset.freq = item.freq;
        key.addEventListener("mousedown", () => {
            key.classList.add("pressed");
            playTone(item.freq);
        });
        key.addEventListener("mouseup", () => key.classList.remove("pressed"));
        key.addEventListener("mouseleave", () => key.classList.remove("pressed"));
        container.appendChild(key);
    });
}

function drawWaveform() {
    const canvas = document.getElementById("scopeCanvas");
    const ctx = canvas.getContext("2d");
    const bufferLength = analyser.frequencyBinCount;
    const dataArray = new Uint8Array(bufferLength);

    function render() {
        requestAnimationFrame(render);
        analyser.getByteTimeDomainData(dataArray);

        ctx.fillStyle = "#020617";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.lineWidth = 2;
        ctx.strokeStyle = "#38bdf8";
        ctx.beginPath();

        const sliceWidth = canvas.width * 1.0 / bufferLength;
        let x = 0;

        for (let i = 0; i < bufferLength; i++) {
            const v = dataArray[i] / 128.0;
            const y = v * canvas.height / 2;
            if (i === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
            x += sliceWidth;
        }

        ctx.lineTo(canvas.width, canvas.height / 2);
        ctx.stroke();
    }
    render();
}

document.getElementById("cutoff").addEventListener("input", (e) => {
    document.getElementById("cutoffVal").textContent = e.target.value;
    if (filterNode) filterNode.frequency.value = parseFloat(e.target.value);
});

document.getElementById("volume").addEventListener("input", (e) => {
    document.getElementById("volumeVal").textContent = e.target.value;
    if (masterGain) masterGain.gain.value = parseFloat(e.target.value) / 100;
});

document.getElementById("arpeggiatorBtn").addEventListener("click", (e) => {
    initAudio();
    isArpeggiating = !isArpeggiating;
    e.target.classList.toggle("active", isArpeggiating);
    if (isArpeggiating) {
        let idx = 0;
        arpeggiatorTimer = setInterval(() => {
            const note = NOTES[idx % NOTES.length];
            playTone(note.freq);
            idx++;
        }, 150);
    } else {
        clearInterval(arpeggiatorTimer);
    }
});

buildKeyboard();
