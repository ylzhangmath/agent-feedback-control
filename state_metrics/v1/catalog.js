// All entries and references are already present in the HTML.
function matchesMetric(row, filters) {
  return (!filters.tier || filters.tier === row.tier)
    && (!filters.time || filters.time === row.time)
    && (!filters.cost || filters.cost === row.cost)
    && (!filters.level || filters.level === row.level)
    && (!filters.task || row.tasks === "通用" || row.tasks.split(" ").includes(filters.task))
    && filters.q.trim().toLowerCase().split(/\s+/).every(word => row.text.includes(word));
}

function mountCatalog(root) {
  const controls = root.querySelector("#tools");
  const cards = Array.from(root.querySelectorAll("#catalog .card"), node => ({
    node, ...node.dataset, text: node.textContent.toLowerCase()
  }));
  const toggle = root.querySelector("#toggle");
  function showDetails(open) {
    for (const {node} of cards) node.open = open && !node.hidden;
    toggle.textContent = open ? "收起明细" : "展开所选";
  }
  function update() {
    const filters = Object.fromEntries(Array.from(controls.querySelectorAll("[name]"),
      input => [input.name, input.value]));
    let count = 0;
    for (const row of cards) {
      row.node.hidden = !matchesMetric(row, filters);
      if (!row.node.hidden) count++;
    }
    root.querySelector("output").textContent = "显示 " + count + " / " + cards.length + " 项";
    root.querySelector("#empty").hidden = count > 0;
    root.querySelector("#catalog").scrollTop = 0;
    toggle.disabled = count === 0;
    showDetails(false);
  }
  controls.addEventListener("input", update);
  root.querySelector("#clear").addEventListener("click", () => {
    for (const input of controls.querySelectorAll("[name]")) input.value = "";
    update();
  });
  toggle.addEventListener("click", () => {
    showDetails(cards.some(row => !row.node.hidden && !row.node.open));
  });
  update();
}
if (typeof document !== "undefined") mountCatalog(document.querySelector("#pool"));
if (typeof module !== "undefined") module.exports = {matchesMetric, mountCatalog};
