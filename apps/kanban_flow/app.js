let tasks = JSON.parse(localStorage.getItem("saleha_tasks") || "[]");

if (tasks.length === 0) {
    tasks = [
        { id: "1", title: "Setup local environment", status: "done" },
        { id: "2", title: "Test Z3 formal verification", status: "progress" },
        { id: "3", title: "Deploy autonomous app", status: "todo" }
    ];
    save();
}

function save() {
    localStorage.setItem("saleha_tasks", JSON.stringify(tasks));
    render();
}

function render() {
    ["todo", "progress", "done"].forEach(st => {
        const list = document.getElementById(`list-${st}`);
        list.innerHTML = "";
        const filtered = tasks.filter(t => t.status === st);
        document.getElementById(`count-${st}`).textContent = filtered.length;
        filtered.forEach(t => {
            const card = document.createElement("div");
            card.className = "card";
            card.draggable = true;
            card.innerHTML = `<span>${t.title}</span><button onclick="removeTask('${t.id}')">✕</button>`;
            card.addEventListener("dragstart", (e) => e.dataTransfer.setData("text/plain", t.id));
            list.appendChild(card);
        });
    });
}

window.removeTask = function(id) {
    tasks = tasks.filter(t => t.id !== id);
    save();
};

document.querySelectorAll(".column").forEach(col => {
    col.addEventListener("dragover", e => e.preventDefault());
    col.addEventListener("drop", e => {
        e.preventDefault();
        const id = e.dataTransfer.getData("text/plain");
        const status = col.dataset.status;
        const task = tasks.find(t => t.id === id);
        if (task) {
            task.status = status;
            save();
        }
    });
});

document.getElementById("addTaskBtn").addEventListener("click", () => {
    const input = document.getElementById("taskInput");
    if (input.value.trim()) {
        tasks.push({ id: Date.now().toString(), title: input.value.trim(), status: "todo" });
        input.value = "";
        save();
    }
});

render();
