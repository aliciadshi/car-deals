const form = document.querySelector("#filter-form");
const resetButton = document.querySelector("#reset-filters");
const listingsRoot = document.querySelector("#listings");
const emptyState = document.querySelector("#empty-state");
const radiusInput = form.querySelector("[name=radius]");
const radiusValue = document.querySelector("#radius-value");
const mileageMinInput = form.querySelector("[name=mileage_min]");
const mileageMaxInput = form.querySelector("[name=mileage_max]");
const mileageValue = document.querySelector("#mileage-value");
const mileageFill = document.querySelector("#mileage-fill");
const yearMinInput = form.querySelector("[name=year_min]");
const yearMaxInput = form.querySelector("[name=year_max]");

function isOpenChoice(value, fallback) {
  const text = value.trim().toLowerCase();
  return text === "" || text === fallback;
}

function digitsOnly(value) {
  return String(value ?? "").replace(/\D/g, "");
}

function keepDigits(input, maxLength) {
  input.addEventListener("beforeinput", (event) => {
    if (event.data != null && event.data.length === 1 && /\D/.test(event.data)) {
      event.preventDefault();
    }
  });
  input.addEventListener("input", () => {
    const next = digitsOnly(input.value).slice(0, maxLength);
    if (input.value !== next) {
      input.value = next;
    }
  });
}

function matchesBounds(rowValue, minRaw, maxRaw) {
  if (rowValue == null || rowValue === "") {
    return false;
  }
  const value = Number(rowValue);
  const min = minRaw === "" || minRaw == null ? null : Number(minRaw);
  const max = maxRaw === "" || maxRaw == null ? null : Number(maxRaw);
  const lower = min != null && max != null ? Math.min(min, max) : min;
  const upper = min != null && max != null ? Math.max(min, max) : max;
  if (lower != null && value < lower) {
    return false;
  }
  if (upper != null && value > upper) {
    return false;
  }
  return true;
}

function money(value) {
  if (value == null || value === "") {
    return "—";
  }
  return Number(value).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  });
}

function miles(value) {
  if (value == null || value === "") {
    return "—";
  }
  return `${Number(value).toLocaleString("en-US")} mi`;
}

function searchParams(data) {
  const params = new URLSearchParams();
  const zip = digitsOnly(data.get("zip")).slice(0, 5);
  const make = String(data.get("make") || "").trim();
  const model = String(data.get("model") || "").trim();
  let priceMin = digitsOnly(data.get("price_min"));
  let priceMax = digitsOnly(data.get("price_max"));

  if (priceMin && priceMax && Number(priceMin) > Number(priceMax)) {
    [priceMin, priceMax] = [priceMax, priceMin];
  }

  if (zip) {
    params.set("zip_code", zip);
  }
  if (!isOpenChoice(make, "any make")) {
    params.set("make", make);
  }
  if (!isOpenChoice(model, "any model")) {
    params.set("model", model);
  }
  if (priceMax) {
    params.set("max_price", priceMax);
  }
  return params;
}

function matchesLocalFilters(car, data) {
  return (
    matchesBounds(car.year, data.get("year_min"), data.get("year_max")) &&
    matchesBounds(car.price, digitsOnly(data.get("price_min")), digitsOnly(data.get("price_max"))) &&
    matchesBounds(car.mileage, data.get("mileage_min"), data.get("mileage_max"))
  );
}

function renderListings(cars) {
  listingsRoot.querySelectorAll(".listing").forEach((row) => row.remove());
  cars.forEach((car) => {
    const row = document.createElement("a");
    row.className = "listing";
    row.href = `/detail?vin=${encodeURIComponent(car.vin)}`;
    [
      car.year,
      car.make,
      car.model,
      money(car.price),
      miles(car.mileage),
      car.location || "—",
    ].forEach((text) => {
      const cell = document.createElement("span");
      cell.textContent = text ?? "—";
      row.append(cell);
    });
    listingsRoot.append(row);
  });
  emptyState.hidden = cars.length > 0;
}

async function applyFilters() {
  const data = new FormData(form);
  emptyState.hidden = false;
  emptyState.textContent = "Loading cars…";
  renderListings([]);

  const params = searchParams(data);
  console.log("Filters from the form:", Object.fromEntries(data.entries()));
  console.log("Query before search:", params.toString());

  let cars = [];
  try {
    const response = await fetch(`/api/cars?${params}`);
    if (!response.ok) {
      throw new Error(`Search failed (${response.status})`);
    }
    cars = await response.json();
  } catch (error) {
    emptyState.textContent = "Could not load cars.";
    return;
  }

  const forSale = cars.filter(
    (car) => car.vin && matchesLocalFilters(car, data),
  );
  emptyState.textContent = "No cars match these filters.";
  renderListings(forSale);
}

function paintRange(input) {
  const min = Number(input.min);
  const max = Number(input.max);
  const pct = ((Number(input.value) - min) / (max - min)) * 100;
  input.style.setProperty("--fill", `${pct}%`);
}

function syncRadius() {
  paintRange(radiusInput);
  radiusValue.textContent = `${Number(radiusInput.value).toLocaleString("en-US")} mi`;
}

function syncMileage(active) {
  if (Number(mileageMinInput.value) > Number(mileageMaxInput.value)) {
    if (active === mileageMinInput) {
      mileageMinInput.value = mileageMaxInput.value;
    } else {
      mileageMaxInput.value = mileageMinInput.value;
    }
  }

  const min = Number(mileageMinInput.value);
  const max = Number(mileageMaxInput.value);
  const lo = Number(mileageMinInput.min);
  const hi = Number(mileageMinInput.max);
  const span = hi - lo;
  const start = ((min - lo) / span) * 100;
  const end = ((max - lo) / span) * 100;
  mileageFill.style.left = `${start}%`;
  mileageFill.style.width = `${Math.max(end - start, 0)}%`;
  mileageValue.textContent = `${min.toLocaleString("en-US")} – ${max.toLocaleString("en-US")} mi`;
}

const mileageRange = document.querySelector(".dual-range");

function mileageValueFromPointer(clientX) {
  const rect = mileageRange.getBoundingClientRect();
  const ratio = Math.min(1, Math.max(0, (clientX - rect.left) / rect.width));
  const lo = Number(mileageMinInput.min);
  const hi = Number(mileageMinInput.max);
  const step = Number(mileageMinInput.step) || 1;
  const snapped = Math.round((lo + ratio * (hi - lo)) / step) * step;
  return Math.min(hi, Math.max(lo, snapped));
}

function closerMileageInput(value) {
  const min = Number(mileageMinInput.value);
  const max = Number(mileageMaxInput.value);
  if (min === max) {
    const mid = (Number(mileageMinInput.min) + Number(mileageMinInput.max)) / 2;
    return min >= mid ? mileageMinInput : mileageMaxInput;
  }
  return Math.abs(value - min) <= Math.abs(value - max)
    ? mileageMinInput
    : mileageMaxInput;
}

mileageRange.addEventListener("pointerdown", (event) => {
  if (event.button !== 0) {
    return;
  }
  const active = closerMileageInput(mileageValueFromPointer(event.clientX));
  const drag = (next) => {
    active.value = String(mileageValueFromPointer(next.clientX));
    syncMileage(active);
  };
  drag(event);
  active.focus();
  mileageRange.setPointerCapture(event.pointerId);
  const endDrag = () => {
    mileageRange.removeEventListener("pointermove", drag);
    mileageRange.removeEventListener("pointerup", endDrag);
    mileageRange.removeEventListener("pointercancel", endDrag);
  };
  mileageRange.addEventListener("pointermove", drag);
  mileageRange.addEventListener("pointerup", endDrag);
  mileageRange.addEventListener("pointercancel", endDrag);
  event.preventDefault();
});

function keepYearOrder(active) {
  if (Number(yearMinInput.value) > Number(yearMaxInput.value)) {
    if (active === yearMinInput) {
      yearMaxInput.value = yearMinInput.value;
    } else {
      yearMinInput.value = yearMaxInput.value;
    }
  }
}

keepDigits(form.querySelector("[name=zip]"), 5);
keepDigits(form.querySelector("[name=price_min]"), 8);
keepDigits(form.querySelector("[name=price_max]"), 8);

radiusInput.addEventListener("input", syncRadius);
mileageMinInput.addEventListener("input", () => syncMileage(mileageMinInput));
mileageMaxInput.addEventListener("input", () => syncMileage(mileageMaxInput));
yearMinInput.addEventListener("change", () => keepYearOrder(yearMinInput));
yearMaxInput.addEventListener("change", () => keepYearOrder(yearMaxInput));

form.addEventListener("submit", (event) => {
  event.preventDefault();
  applyFilters();
});

resetButton.addEventListener("click", () => {
  form.reset();
  syncRadius();
  syncMileage();
  applyFilters();
});

syncRadius();
syncMileage();
applyFilters();
