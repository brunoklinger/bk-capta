(() => {
  const serviceDate = document.getElementById("id_service_date");
  const warrantyText = document.getElementById("id_warranty_text");
  const warrantyUntil = document.getElementById("id_warranty_until");
  const maintenanceInterval = document.getElementById("id_maintenance_interval_months");
  const maintenanceDue = document.getElementById("id_maintenance_due_date");

  if (!serviceDate) return;

  const parseDate = (value) => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value || "")) return null;
    const [year, month, day] = value.split("-").map(Number);
    const date = new Date(Date.UTC(year, month - 1, day));
    return Number.isNaN(date.getTime()) ? null : date;
  };

  const formatDate = (date) => {
    const year = date.getUTCFullYear();
    const month = String(date.getUTCMonth() + 1).padStart(2, "0");
    const day = String(date.getUTCDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
  };

  const addMonths = (date, months) => {
    const sourceDay = date.getUTCDate();
    const first = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + months, 1));
    const lastDay = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0)).getUTCDate();
    first.setUTCDate(Math.min(sourceDay, lastDay));
    return first;
  };

  const calculateWarranty = () => {
    if (!warrantyText || !warrantyUntil || warrantyUntil.dataset.manual === "1") return;
    const base = parseDate(serviceDate.value);
    const normalized = (warrantyText.value || "")
      .trim()
      .toLowerCase()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "");
    const match = normalized.match(/(\d+)\s*(dia(?:s)?|mes(?:es)?|ano(?:s)?)/);
    if (!base || !match) return;

    const amount = Number(match[1]);
    const unit = match[2];
    let result;
    if (unit.startsWith("dia")) {
      result = new Date(base.getTime());
      result.setUTCDate(result.getUTCDate() + amount);
    } else if (unit.startsWith("mes")) {
      result = addMonths(base, amount);
    } else {
      result = addMonths(base, amount * 12);
    }
    warrantyUntil.value = formatDate(result);
  };

  const calculateMaintenance = () => {
    if (!maintenanceInterval || !maintenanceDue || maintenanceDue.dataset.manual === "1") return;
    const base = parseDate(serviceDate.value);
    const months = Number(maintenanceInterval.value || 0);
    if (!base || !months) {
      if (!months) maintenanceDue.value = "";
      return;
    }
    maintenanceDue.value = formatDate(addMonths(base, months));
  };

  if (warrantyUntil) {
    warrantyUntil.addEventListener("input", () => {
      warrantyUntil.dataset.manual = "1";
    });
  }
  if (maintenanceDue) {
    maintenanceDue.addEventListener("input", () => {
      maintenanceDue.dataset.manual = "1";
    });
  }

  serviceDate.addEventListener("change", () => {
    calculateWarranty();
    calculateMaintenance();
  });
  if (warrantyText) warrantyText.addEventListener("input", calculateWarranty);
  if (maintenanceInterval) {
    maintenanceInterval.addEventListener("change", () => {
      if (maintenanceDue) maintenanceDue.dataset.manual = "0";
      calculateMaintenance();
    });
  }

  if (warrantyUntil && !warrantyUntil.value) calculateWarranty();
  if (maintenanceDue && !maintenanceDue.value) calculateMaintenance();
})();
