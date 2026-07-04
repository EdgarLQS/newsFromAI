const candidate = JSON.parse(document.getElementById("candidate-data").textContent);
const selectedCount = document.getElementById("selected-count");

function allItems() {
  return Object.values(candidate.categories).flatMap((category) => category.items || []);
}

function updateCount() {
  const count = document.querySelectorAll(".select-item:checked").length;
  selectedCount.textContent = `已选 ${count} 条`;
}

document.addEventListener("change", (event) => {
  if (event.target.classList.contains("select-item")) updateCount();
});

document.addEventListener("click", (event) => {
  const action = event.target.dataset.action;
  const category = event.target.dataset.category;
  if (!action || !category) return;
  const section = document.querySelector(`[data-category="${category}"]`);
  const boxes = section.querySelectorAll(".select-item");
  boxes.forEach((box) => {
    if (action === "select-category") box.checked = true;
    if (action === "invert-category") box.checked = !box.checked;
  });
  updateCount();
});

document.getElementById("download-selected").addEventListener("click", () => {
  const checked = new Set([...document.querySelectorAll(".select-item:checked")].map((box) => box.dataset.itemId));
  const selected = {
    date: candidate.date,
    selected_at: new Date().toISOString(),
    items: allItems().filter((item) => checked.has(item.id)),
  };
  const blob = new Blob([JSON.stringify(selected, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "selected.json";
  link.click();
  URL.revokeObjectURL(url);
});

updateCount();

